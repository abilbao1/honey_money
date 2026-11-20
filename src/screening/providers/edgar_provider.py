import os
import json
import logging
import zipfile
import urllib.request
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timezone
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from src.screening.config.settings import settings
from src.screening.offline import OfflineIsolationError
from src.screening.foreign_issuer_support import (
    IFRS_TAG_TO_STAGE1_CONCEPT,
    resolve_issuer_reporting_profile,
)

logger = logging.getLogger(__name__)

class EdgarProvider:
    def __init__(self, offline_mode: bool = True):
        self.offline_mode = offline_mode
        self.user_agent = settings.SEC_USER_AGENT
        if not self.user_agent or self.user_agent == "investment_bot@example.com":
            logger.warning("SEC_USER_AGENT is set to default. Please use a real email for SEC EDGAR.")
            
        self.headers = {"User-Agent": self.user_agent}
        self.facts_zip_path = settings.FACTS_ZIP_PATH
        
        self.sic_cache_path = settings.SEC_DIR / "sic_cache.json"
        
        # Build synonym map from edgartools if available
        # Reverse mapping: tag_name (lowercase) -> concept_name
        self.tag_to_concept = {}
        self.concept_to_tags = {}
        try:
            from edgar.standardization.synonym_groups import _get_builtin_groups_cached
            builtin_groups = _get_builtin_groups_cached()
        except Exception:
            builtin_groups = []

        for group in builtin_groups:
            concept = group.name
            self.concept_to_tags[concept] = [t.lower() for t in group.synonyms]
            for tag in group.synonyms:
                self.tag_to_concept[tag.lower()] = concept

        # Custom overrides (fix edgartools blending point-in-time and weighted averages)
        custom_mappings = {
            'stock_split_ratio': [
                'stockholdersequitynotestocksplitconversionratio1',
                'stockholdersequitynotestocksplitconversionratio',
            ],
            'shares_outstanding_point_in_time': [
                'commonstocksharesoutstanding', 
                'numberofsharesoutstanding', 
                'entitycommonstocksharesoutstanding'
            ],
            'shares_diluted_weighted_avg': [
                'weightedaveragenumberofdilutedsharesoutstanding', 
                'weightedaveragenumberofsharesoutstandingdiluted'
            ],
            'shares_basic_weighted_avg': [
                'weightedaveragenumberofsharesoutstandingbasic',
                'weightedaveragenumberofsharesoutstanding'
            ],
            'finance_lease_liability': [
                'financeleaseliability',
                'financeleaseliabilitycurrent',
                'financeleaseliabilitynoncurrent',
                'capitalleaseobligations',
                'capitalleaseslessee'
            ],
            'net_income_attributable_to_common': [
                'netincomelossavailabletocommonstockholdersbasic',
                'netincomelossallocatedtocommonstockholdersbasic'
            ],
            'stock_based_compensation': [
                'sharebasedcompensation',
                'stockbasedcompensation',
                'sharebasedcompensationarrangementbysharebasedpaymentawardequityinstrumentsotherthannetoptionsnonvestedweightedavggrantdatefairvalue',
                'allocatedsharebasedcompensationexpense'
            ],
            'sales_and_marketing': [
                'sellingandmarketingexpense',
                'marketingexpense'
            ],
            'general_and_administrative': [
                'generalandadministrativeexpense'
            ],
            'restructuring_charges': [
                'restructuringcharges',
                'restructuringcosts'
            ],
            'impairment_charges': [
                'assetimpairmentcharges',
                'impairmentofintangibleassets',
                'goodwillimpairmentloss'
            ],
            'amortization_of_intangibles': [
                'amortizationofintangibleassets'
            ],
            'acquisition_related_costs': [
                'businesscombinationacquisitionrelatedcosts'
            ],
            
            # --- New Sector-Specific Tags ---
            # Banks
            'provision_for_credit_losses': [
                'provisionforloanleaselosses',
                'provisionforcreditlosses'
            ],
            'loans_and_leases': [
                'loansandleasesreceivablenetreportedamount',
                'notesreceivablenet',
                'loansandleasesreceivablenetofdeferredincome'
            ],
            'noninterest_expense': [
                'noninterestexpense'
            ],
            'noninterest_income': [
                'noninterestincome'
            ],
            'interest_and_dividend_income': [
                'interestanddividendincomeoperating'
            ],
            
            # Insurance
            'incurred_claims': [
                'incurredclaimspropertycasualty',
                'policyholderbenefitsandclaimsincurrednet'
            ],
            'premiums_earned': [
                'premiumsearnednet',
                'premiumsearned'
            ],
            
            # Biotech
            'research_and_development': [
                'researchanddevelopmentexpense'
            ],
            'cash_from_financing': [
                'netcashprovidedbyusedinfinancingactivities'
            ],
            'restricted_cash': [
                'restrictedcash',
                'restrictedcashandcashequivalents',
                'restrictedcashandcashandcashequivalents'
            ],
            'deferred_revenue_current': [
                'contractwithcustomerliabilitycurrent',
                'deferredrevenuecurrent'
            ],
            'deferred_revenue_noncurrent': [
                'contractwithcustomerliabilitynoncurrent',
                'deferredrevenuenoncurrent'
            ],
            'other_current_assets': [
                'otherassetscurrent'
            ],
            'other_current_liabilities': [
                'otherliabilitiescurrent'
            ],
            'preferred_equity': [
                'preferredstockvalue'
            ],
            'pension_liabilities': [
                'pensionandotherpostretirementdefinedbenefitplansliabilitiesnoncurrent'
            ],
            'noncontrolling_interests': [
                'minorityinterest'
            ],
            'purchases_of_intangible_assets': [
                'paymentstoacquireintangibleassets'
            ],
            'capitalized_software': [
                'capitalizedcomputersoftwareadditions'
            ],
            'shares_issued': [
                'proceedsfromissuanceofcommonstock'
            ],
            'acquisitions_net_of_cash': [
                'paymentstoacquirebusinessesnetofcashacquired'
            ],
            'total_debt': [
                'debtlongtermandshorttermcombinedamount',
                'debtinstrumentcarryingamount'
            ],
            'interest_paid': [
                'interestpaid',
                'interestpaidnet',
                'interestpaidduringperiod',
                'cashinterestpaid'
            ],
            'income_tax_expense': [
                'incometaxexpensebenefit',
                'incometaxexpensecontinuingoperations'
            ],
            'cash_taxes_paid': [
                'incometaxespaidnet',
                'incometaxespaid',
                'cashtaxespaid'
            ],
            'pretax_income': [
                'incomelossfromcontinuingoperationsbeforeincometaxesminorityinterestandincomelossfromequitymethodinvestments',
                'incomelossfromcontinuingoperationsbeforeincometaxesextraordinaryitemsnoncontrollinginterest',
                'incomelossfromcontinuingoperationsbeforeincometaxes',
                'incomelossfromcontinuingoperationsbeforeincometaxesdomestic'
            ],
            'interest_expense': [
                'interestexpense',
                'interestexpensenonoperating',
                'interestexpensedebt',
                'interestanddebtexpense',
                'interestincomeexpensenet',
                'interestexpenseoperating'
            ],
            'capex': [
                'paymentstoacquirepropertyplantandequipment',
                'paymentstoacquireproductiveassets',
                'capitalexpenditures',
                'purchaseofpropertyplantandequipment',
                'paymentstoexploreanddevelopoilandgasproperties',
                'additionstooilandgasproperties',
            ],
            'revenue': [
                'revenuefromcontractwithcustomerexcludingassessedtax',
                'salesrevenuenet',
                'revenuefromcontractwithcustomerincludingassessedtax',
                'revenues',
                'revenuewithcontractwithcustomerexcludingassessedtax',
                'revenuemineralsales',
                'oilandgasrevenue'
            ],
            'operating_income': [
                'operatingincomeloss'
            ],
            'gross_profit': [
                'grossprofit'
            ],
            'net_income': [
                'netincomeloss',
                'profitloss'
            ],
            'operating_cash_flow': [
                'netcashprovidedbyusedinoperatingactivities',
                'netcashprovidedbyusedinoperatingactivitiescontinuingoperations'
            ],
            'depreciation_and_amortization': [
                'depreciationdepletionandamortization',
                'depreciationandamortization',
                'depreciation',
                'amortizationofintangibleassets'
            ],
            'cash_and_equivalents': [
                'cashandcashequivalentsatcarryingvalue',
                'cashandcashequivalents',
                'cash'
            ],
            'short_term_debt': [
                'longtermdebtcurrent',
                'debtcurrent',
                'shorttermborrowings',
                'notespayablecurrent'
            ],
            'long_term_debt': [
                'longtermdebtnoncurrent',
                'longtermdebt',
                'longtermdebtandcapitalleaseobligations',
                'longtermborrowings',
                'longtermnotesandloans'
            ],
            'operating_lease_liability': [
                'operatingleaseliability',
                'operatingleaseliabilitycurrent',
                'operatingleaseliabilitynoncurrent'
            ],
            'total_assets': [
                'assets',
                'assetstotal'
            ],
            'total_current_assets': [
                'assetscurrent'
            ],
            'total_current_liabilities': [
                'liabilitiescurrent'
            ],
            'short_term_investments': [
                'shortterminvestments',
                'marketablesecuritiescurrent',
                'availableforsalesecuritiesdebtsecuritiescurrent',
                'availableforsalesecuritiescurrent',
                'availablesalesecuritiescurrent',
                'availablesaleresecuritiescurrent',
                'tradingsecuritiescurrent',
            ],
            'current_finance_lease_liabilities': [
                'financeleaseliabilitycurrent',
                'capitalleaseliabilitiescurrent',
                'capitalleaseobligationscurrent'
            ],
            'noncurrent_finance_lease_liabilities': [
                'financeleaseliabilitynoncurrent',
                'capitalleaseliabilitiesnoncurrent',
                'capitalleaseobligationsnoncurrent'
            ],
            'current_operating_lease_liabilities': [
                'operatingleaseliabilitycurrent'
            ],
            'noncurrent_operating_lease_liabilities': [
                'operatingleaseliabilitynoncurrent'
            ],
            'total_noncurrent_liabilities': [
                'liabilitiesnoncurrent'
            ],
            'total_liabilities': [
                'liabilities',
                'liabilitiestotal'
            ],
            'noncurrent_deferred_revenue': [
                'deferredrevenuenoncurrent',
                'contractwithcustomerliabilitynoncurrent'
            ],
            'noncurrent_deferred_tax_liabilities': [
                'deferredincometaxliabilitiesnet',
                'deferredincometaxliabilities',
                'deferredtaxliabilitiesnoncurrent'
            ],
            'other_noncurrent_liabilities': [
                'otherliabilitiesnoncurrent'
            ],
            'pension_liabilities_noncurrent': [
                'pensionandotherpostretirementdefinedbenefitplansliabilitiesnoncurrent',
                'pensionliabilitiesnoncurrent'
            ],
            'goodwill': [
                'goodwill'
            ],
            'intangibles': [
                'intangibleassetsnetexcludinggoodwill',
                'finitelivedintangibleassetsnet'
            ],
            'stockholders_equity': [
                'stockholdersequity',
                'stockholdersequityincludingportionattributabletononcontrollinginterest'
            ]
        }
        
        for concept, tags in custom_mappings.items():
            self.concept_to_tags[concept] = [t.lower() for t in tags]
            for tag in tags:
                self.tag_to_concept[tag.lower()] = concept

        self.ifrs_tag_to_concept = dict(IFRS_TAG_TO_STAGE1_CONCEPT)

    def _fetch_sic(self, cik: int) -> Optional[str]:
        """Fetches the SIC code from the SEC submissions endpoint for a single CIK."""
        if self.offline_mode:
            raise OfflineIsolationError("NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Live SIC fetch prohibited in offline mode")

        padded_cik = str(cik).zfill(10)
        url = f"https://data.sec.gov/submissions/CIK{padded_cik}.json"
        req = urllib.request.Request(url, headers=self.headers)
        try:
            with urllib.request.urlopen(req) as response:
                data = json.loads(response.read())
                return data.get("sic")
        except Exception as e:
            logger.debug(f"Error fetching SIC for CIK {padded_cik}: {e}")
            return None

    def get_us_universe(self, data_cutoff: Optional[str] = None) -> List[dict]:
        """Download or load US universe from frozen snapshots/local caches.

        In offline_mode (default):
        - Loads from local frozen universe snapshot in data/universe/universe_snapshot_{cutoff}.json
          or the latest data/universe/universe_snapshot_*.json on disk without making network calls.
        - If no local snapshot or local ticker cache exists, raises OfflineIsolationError.
        In online mode (offline_mode=False):
        - Downloads company_tickers_exchange.json from SEC EDGAR and filters exchanges.
        """
        if self.offline_mode:
            repo_root = Path(__file__).resolve().parent.parent.parent.parent
            univ_dir = repo_root / "data" / "universe"
            target_snapshot = None

            if data_cutoff:
                cutoff_date = data_cutoff[:10] if len(data_cutoff) >= 10 else data_cutoff
                candidates = [
                    univ_dir / f"universe_snapshot_{cutoff_date}.json",
                    univ_dir / f"universe_snapshot_{data_cutoff}.json",
                ]
                for c in candidates:
                    if c.exists():
                        target_snapshot = c
                        break

            if target_snapshot is None and univ_dir.exists():
                json_files = sorted(univ_dir.glob("universe_snapshot_*.json"), key=lambda p: p.name, reverse=True)
                if json_files:
                    target_snapshot = json_files[0]

            if target_snapshot is not None and target_snapshot.exists():
                logger.info(f"Loading US universe from local frozen snapshot: {target_snapshot}")
                with open(target_snapshot, "r", encoding="utf-8") as f:
                    snap_data = json.load(f)

                if isinstance(snap_data, dict) and "canonical_issuers" in snap_data:
                    sic_cache = {}
                    if self.sic_cache_path.exists():
                        try:
                            with open(self.sic_cache_path, "r", encoding="utf-8") as f:
                                sic_cache = json.load(f)
                        except Exception:
                            sic_cache = {}
                    snap_meta = snap_data.get("metadata") or {}
                    snap_sha256 = snap_meta.get("snapshot_sha256")
                    snap_total = snap_meta.get("total_canonical_issuers")
                    raw_issuers = snap_data["canonical_issuers"]
                    universe = []
                    for u in raw_issuers:
                        cik_norm = str(u.get("cik", "")).strip().zfill(10)
                        sym = u.get("symbol") or u.get("ticker")
                        sic_val = u.get("sic")
                        if sic_val is None and sic_cache:
                            unpadded = cik_norm.lstrip("0") or "0"
                            sic_val = (
                                sic_cache.get(cik_norm)
                                or sic_cache.get(unpadded)
                                or sic_cache.get(str(u.get("cik", "")))
                            )
                        entry = dict(u)
                        entry["cik"] = cik_norm
                        entry["symbol"] = sym
                        entry["name"] = u.get("name") or u.get("company_name", "")
                        entry["exchange"] = u.get("exchange", "")
                        entry["marketCap"] = u.get("marketCap", 0)
                        entry["sic"] = sic_val
                        entry["secondary_securities"] = list(u.get("secondary_securities") or [])
                        entry["classes_included"] = list(u.get("classes_included") or ([sym] if sym else []))
                        entry["excluded_non_common_securities"] = list(u.get("excluded_non_common_securities") or [])
                        entry["_from_canonical_universe_snapshot"] = True
                        entry["_source_snapshot_sha256"] = snap_sha256
                        entry["_source_snapshot_meta"] = snap_meta if snap_total == len(raw_issuers) else None
                        universe.append(entry)
                    return universe
                elif isinstance(snap_data, list):
                    return snap_data

            # Fallback to local SEC_DIR company_tickers_exchange.json if available
            local_tickers = settings.SEC_DIR / "company_tickers_exchange.json"
            if local_tickers.exists():
                logger.info(f"Loading US universe from local cache: {local_tickers}")
                with open(local_tickers, "r", encoding="utf-8") as f:
                    data = json.load(f)
                universe = []
                valid_exchanges = {'Nasdaq', 'NYSE', 'CBOE'}
                for item in data.get('data', []):
                    cik, name, ticker, exchange = item
                    if exchange in valid_exchanges:
                        universe.append({
                            "cik": cik,
                            "symbol": ticker,
                            "name": name,
                            "exchange": exchange,
                            "marketCap": 0,
                            "sic": None
                        })
                # Enrich with local SIC cache if available
                if self.sic_cache_path.exists():
                    try:
                        with open(self.sic_cache_path, "r", encoding="utf-8") as f:
                            sic_cache = json.load(f)
                        for u in universe:
                            u["sic"] = sic_cache.get(str(u["cik"]))
                    except Exception:
                        pass
                return universe

            raise OfflineIsolationError(
                "NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Local universe snapshot missing in offline mode"
            )

        logger.info("Fetching US universe from SEC...")
        req = urllib.request.Request(settings.SEC_TICKERS_URL, headers=self.headers)
        
        try:
            with urllib.request.urlopen(req) as response:
                data = json.loads(response.read())
        except Exception as e:
            logger.error(f"Error fetching SEC universe: {e}")
            return []
            
        universe = []
        valid_exchanges = {'Nasdaq', 'NYSE', 'CBOE'}
        
        for item in data.get('data', []):
            cik, name, ticker, exchange = item
            if exchange in valid_exchanges:
                universe.append({
                    "cik": cik,
                    "symbol": ticker,
                    "name": name,
                    "exchange": exchange,
                    "marketCap": 0,
                    "sic": None
                })
                
        logger.info(f"SEC returned {len(universe)} symbols on valid exchanges. Fetching SIC codes...")
        
        # Load SIC cache
        sic_cache = {}
        if self.sic_cache_path.exists():
            try:
                with open(self.sic_cache_path, "r", encoding="utf-8") as f:
                    sic_cache = json.load(f)
            except Exception as e:
                logger.error(f"Error loading sic_cache.json: {e}")
                
        # Determine missing SICs
        missing_ciks = []
        for u in universe:
            cik_str = str(u['cik'])
            if cik_str in sic_cache:
                u['sic'] = sic_cache[cik_str]
            else:
                missing_ciks.append(u['cik'])
                
        if missing_ciks:
            logger.info(f"Fetching {len(missing_ciks)} missing SIC codes (Max 10 req/s)...")
            fetched_count = 0
            with ThreadPoolExecutor(max_workers=8) as executor:
                future_to_cik = {executor.submit(self._fetch_sic, cik): cik for cik in missing_ciks}
                for future in as_completed(future_to_cik):
                    cik = future_to_cik[future]
                    cik_str = str(cik)
                    sic = future.result()
                    sic_cache[cik_str] = sic
                    
                    fetched_count += 1
                    if fetched_count % 100 == 0:
                        logger.info(f"Fetched SICs: {fetched_count}/{len(missing_ciks)}")
                        with open(self.sic_cache_path, "w", encoding="utf-8") as f:
                            json.dump(sic_cache, f)
                            
                    time.sleep(0.12)
                    
            with open(self.sic_cache_path, "w", encoding="utf-8") as f:
                json.dump(sic_cache, f)
                
            for u in universe:
                if u['sic'] is None:
                    u['sic'] = sic_cache.get(str(u['cik']))
                    
        return universe

    def download_companyfacts_zip(self):
        """Downloads companyfacts.zip if it doesn't exist or is older than 1 day.

        In offline_mode=True: verifies local companyfacts.zip exists and > 0 bytes.
        Never calls urllib.request.urlopen or checks mtime. Raises OfflineIsolationError if missing.
        """
        if self.offline_mode:
            if self.facts_zip_path.exists() and self.facts_zip_path.stat().st_size > 0:
                logger.info(f"Using local companyfacts.zip snapshot in offline mode ({self.facts_zip_path})")
                return
            raise OfflineIsolationError(
                f"NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Local companyfacts.zip snapshot missing at {self.facts_zip_path}"
            )

        download_needed = True
        if self.facts_zip_path.exists() and self.facts_zip_path.stat().st_size > 0:
            mtime = datetime.fromtimestamp(self.facts_zip_path.stat().st_mtime)
            if (datetime.now() - mtime).days < 1:
                logger.info(f"Using cached companyfacts.zip from {mtime}")
                download_needed = False
                
        if download_needed:
            logger.info(f"Downloading companyfacts.zip from {settings.SEC_FACTS_URL} (this may take a while)...")
            req = urllib.request.Request(settings.SEC_FACTS_URL, headers=self.headers)
            try:
                with urllib.request.urlopen(req) as response:
                    content = response.read()
                    if content:
                        os.makedirs(os.path.dirname(os.path.abspath(self.facts_zip_path)), exist_ok=True)
                        with open(self.facts_zip_path, 'wb') as f:
                            f.write(content)
                        logger.info("Download complete.")
            except Exception as e:
                logger.error(f"Error downloading companyfacts.zip: {e}")

    def _extract_annual_fact(
        self,
        fact_node: dict,
        source_tag: str,
        concept: str,
        data_cutoff: Optional[str] = None,
        limit_years: Optional[int] = None,
        taxonomy: str = "US_GAAP",
    ) -> List[dict]:
        """
        Extracts annual facts from a specific EDGAR tag node following canonical hierarchy:
        1. Exclude facts filed after data_cutoff.
        2. Require valid forms (10-K, 10-K/A, 20-F, 20-F/A, 40-F, 40-F/A, 6-K, 6-K/A).
        3. Distinguish duration (flow) metrics from instant (point-in-time) metrics.
        4. Discard quarterly/interim (< 330 days) facts inside 10-K/6-K. Classify annual boundaries.
        5. Group by canonical period key: (start, end) for flows, (end) for points in time.
        6. Resolve amendments/restatements per period without blind amendment override.
        7. Sort resolved annual periods by end date descending.
        8. Apply limit_years strictly to resolved annual periods, never raw XBRL facts.
        """
        if not fact_node or 'units' not in fact_node:
            return []

        norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else data_cutoff
        facts_by_period: Dict[str, List[dict]] = {}

        for unit_name, units in fact_node['units'].items():
            for u in units:
                form = u.get('form', '')
                if form not in ['10-K', '10-K/A', '10-KT', '10-K/T', '20-F', '20-F/A', '40-F', '40-F/A', '6-K', '6-K/A']:
                    continue

                filed = u.get('filed', '')
                if norm_cutoff and filed and filed[:10] > norm_cutoff:
                    continue

                val = u.get('val')
                if val is None:
                    continue

                start = u.get('start')
                end = u.get('end')
                if not end:
                    continue

                period_key = end
                duration_class = "INSTANT"

                if start and start != end:
                    try:
                        d_days = (datetime.strptime(end, '%Y-%m-%d') - datetime.strptime(start, '%Y-%m-%d')).days
                        if 350 <= d_days <= 380:
                            duration_class = "ANNUAL_NORMAL"
                        elif 330 <= d_days < 350:
                            duration_class = "SHORT_FISCAL_YEAR"
                        elif 381 <= d_days <= 400:
                            duration_class = "LONG_FISCAL_YEAR"
                        elif d_days < 330:
                            # Quarterly or interim facts included in tables
                            continue
                        elif 401 <= d_days <= 500:
                            duration_class = "TRANSITION_PERIOD"
                        else:
                            duration_class = "UNRESOLVED_DURATION"
                        period_key = f"{start}_{end}"
                    except Exception:
                        period_key = f"{start}_{end}"

                fact_dict = {
                    'source_tag': source_tag,
                    'concept': concept,
                    'taxonomy': taxonomy,
                    'start': start,
                    'end': end,
                    'val': val,
                    'unit': unit_name,
                    'fy': u.get('fy'),
                    'fp': u.get('fp'),
                    'form': form,
                    'filed': filed,
                    'frame': u.get('frame'),
                    'accession_number': u.get('accn'),
                    'duration_class': duration_class,
                    'period_key': period_key,
                }
                if form in ['6-K', '6-K/A']:
                    fact_dict['filing_6k_classification'] = '6K_ANNUAL_FINANCIAL_STATEMENTS'
                    fact_dict['derivation_status'] = 'DIRECTLY_REPORTED'

                if period_key not in facts_by_period:
                    facts_by_period[period_key] = []
                facts_by_period[period_key].append(fact_dict)

        resolved_periods: List[dict] = []
        for p_key, cand_list in facts_by_period.items():
            # Sort candidate facts for this period: latest filed first, 10-K/A amendment priority on tie, then accession
            cand_list.sort(key=lambda x: (x.get('filed') or '', 1 if '/A' in str(x.get('form') or '').upper() else 0, x.get('accession_number') or ''), reverse=True)
            winner = cand_list[0].copy()
            winner['earliest_val'] = cand_list[-1]['val']
            winner['earliest_filed'] = cand_list[-1].get('filed', '')
            winner['filing_history'] = [
                {
                    'val': c['val'],
                    'filed': c.get('filed', ''),
                    'form': c.get('form', ''),
                    'accession_number': c.get('accession_number', '')
                }
                for c in cand_list
            ]

            if len(cand_list) > 1:
                has_different_values = any(c['val'] != winner['val'] for c in cand_list[1:])
                if has_different_values:
                    # Check if the later filing was explicitly 10-K/A, 20-F/A or 40-F/A modifying the value
                    if any(a in (winner.get('form') or '') for a in ['10-K/A', '20-F/A', '40-F/A']):
                        winner['restatement_status'] = 'AMENDED_RESTATED'
                    elif cand_list[0].get('filed') == cand_list[1].get('filed'):
                        winner['restatement_status'] = 'FACT_SELECTION_CONFLICT'
                    else:
                        winner['restatement_status'] = 'SUBSEQUENT_FILING_REVISED'
                else:
                    winner['restatement_status'] = 'CONFIRMED'
            else:
                winner['restatement_status'] = 'ORIGINAL'

            resolved_periods.append(winner)

        # Sort resolved periods by end date descending
        resolved_periods.sort(key=lambda x: x['end'], reverse=True)

        if limit_years is not None and limit_years > 0:
            resolved_periods = resolved_periods[:limit_years]

        return resolved_periods

    def build_canonical_universe(
        self,
        raw_universe: List[dict],
        data_cutoff: Optional[str] = None,
        snapshot_dir: Optional[str] = None,
        persist_snapshot: bool = True,
    ) -> Tuple[List[dict], dict]:
        """
        Builds a canonical, deduplicated universe at issuer grain (1 row per CIK).
         and sec-identity-resolution skill.
        
        Rules:
        1. 10-digit CIK normalization (str(cik).zfill(10)).
        2. Strictly exclude derivatives: warrants (W, WS, WW, WT), units (U, UN), rights (R, RT),
           preferreds (P, PR), debt / senior notes (e.g. FGN, FGSN under CIK 0001934850).
        3. If multiple common equity classes exist for same CIK:
           Apply deterministic resolution (prefer Class A / primary liquid listed line).
        4. Preserve secondary excluded securities in metadata for auditability.
        5. Persist frozen snapshot JSON with SHA-256 hash.
        """
        from collections import defaultdict
        import hashlib

        if raw_universe and all(
            isinstance(u, dict) and u.get("_from_canonical_universe_snapshot")
            for u in raw_universe
        ):
            canonical_issuers = []
            seen_ciks = set()
            source_hashes = set()
            source_meta = None
            for u in raw_universe:
                cik_norm = str(u.get("cik", "")).strip().zfill(10)
                if cik_norm in seen_ciks:
                    continue
                seen_ciks.add(cik_norm)
                sym = u.get("symbol") or u.get("ticker")
                if u.get("_source_snapshot_sha256"):
                    source_hashes.add(u.get("_source_snapshot_sha256"))
                if source_meta is None and isinstance(u.get("_source_snapshot_meta"), dict):
                    source_meta = u.get("_source_snapshot_meta")
                entry = {k: v for k, v in u.items() if not str(k).startswith("_")}
                entry["cik"] = cik_norm
                entry["symbol"] = sym
                entry["classes_included"] = list(u.get("classes_included") or ([sym] if sym else []))
                entry["secondary_securities"] = list(u.get("secondary_securities") or [])
                entry["excluded_non_common_securities"] = list(u.get("excluded_non_common_securities") or [])
                canonical_issuers.append(entry)

            canonical_issuers.sort(key=lambda x: x["cik"])
            norm_cutoff = (
                data_cutoff
                or (source_meta or {}).get("data_cutoff")
                or datetime.now(timezone.utc).strftime("%Y-%m-%d")
            )[:10]
            if (
                source_meta
                and len(source_hashes) == 1
                and source_meta.get("total_canonical_issuers") == len(canonical_issuers)
            ):
                snapshot_meta = dict(source_meta)
                snapshot_meta["snapshot_sha256"] = next(iter(source_hashes))
            else:
                snapshot_meta = {
                    "universe_snapshot_id": f"sec_canonical_universe_snapshot_{norm_cutoff}",
                    "data_cutoff": norm_cutoff,
                    "created_at_utc": datetime.now(timezone.utc).isoformat(),
                    "total_raw_securities": len(raw_universe),
                    "total_canonical_issuers": len(canonical_issuers),
                    "excluded_derivatives_count": int((source_meta or {}).get("excluded_derivatives_count", 0)),
                    "canonical_resolution_rule": "SEC_IDENTITY_RESOLUTION_V1",
                    "grain": "ONE_ROW_PER_CIK_ISSUER",
                }
                payload_bytes = json.dumps(
                    {"metadata": snapshot_meta, "canonical_issuers": canonical_issuers},
                    sort_keys=True,
                    indent=2,
                ).encode("utf-8")
                snapshot_meta["snapshot_sha256"] = hashlib.sha256(payload_bytes).hexdigest()

            if persist_snapshot and snapshot_dir is not None:
                os.makedirs(snapshot_dir, exist_ok=True)
                snapshot_file = os.path.join(snapshot_dir, f"universe_snapshot_{norm_cutoff}.json")
                with open(snapshot_file, "w", encoding="utf-8") as f:
                    f.write(
                        json.dumps(
                            {"metadata": snapshot_meta, "canonical_issuers": canonical_issuers},
                            sort_keys=True,
                            indent=2,
                        )
                    )
                logger.info(
                    f"Persisted canonical universe snapshot copy to {snapshot_file} (SHA256: {snapshot_meta.get('snapshot_sha256')})"
                )

            return canonical_issuers, snapshot_meta

        # Group by 10-digit normalized CIK
        by_cik = defaultdict(list)
        for u in raw_universe:
            cik_norm = str(u.get('cik', '')).strip().zfill(10)
            by_cik[cik_norm].append(u)
            
        canonical_issuers = []
        excluded_derivatives = []
        
        from src.screening.multiclass_capitalization import classify_and_resolve_issuer_securities

        for cik_norm, sec_list in by_cik.items():
            res = classify_and_resolve_issuer_securities(sec_list, cik_norm)
            for ex in res["excluded_non_common_securities"]:
                excluded_derivatives.append({"cik": cik_norm, "symbol": ex["symbol"], "reason": ex["reason"]})

            if not res["winner"]:
                continue

            winner = res["winner"]
            canonical_entry = dict(winner)
            canonical_entry['cik'] = cik_norm
            canonical_entry['classes_included'] = res['classes_included']
            canonical_entry['excluded_non_common_securities'] = res['excluded_non_common_securities']
            canonical_entry['secondary_securities'] = res['secondary_securities']
            canonical_issuers.append(canonical_entry)
                
        # Sort canonical universe deterministically by CIK ASC
        canonical_issuers.sort(key=lambda x: x['cik'])
        
        # Build snapshot metadata and compute hash
        norm_cutoff = (data_cutoff or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]
        snapshot_meta = {
            "universe_snapshot_id": f"sec_canonical_universe_snapshot_{norm_cutoff}",
            "data_cutoff": norm_cutoff,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "total_raw_securities": len(raw_universe),
            "total_canonical_issuers": len(canonical_issuers),
            "excluded_derivatives_count": len(excluded_derivatives),
            "canonical_resolution_rule": "SEC_IDENTITY_RESOLUTION_V1",
            "grain": "ONE_ROW_PER_CIK_ISSUER"
        }
        
        snapshot_payload = {
            "metadata": snapshot_meta,
            "canonical_issuers": canonical_issuers
        }
        
        payload_bytes = json.dumps(snapshot_payload, sort_keys=True, indent=2).encode('utf-8')
        snapshot_hash = hashlib.sha256(payload_bytes).hexdigest()
        snapshot_meta["snapshot_sha256"] = snapshot_hash
        snapshot_payload["metadata"]["snapshot_sha256"] = snapshot_hash
        
        if persist_snapshot:
            target_dir = snapshot_dir or os.path.join(
                str(Path(__file__).resolve().parents[3]),
                "data", "universe"
            )
            os.makedirs(target_dir, exist_ok=True)
            snapshot_file = os.path.join(target_dir, f"universe_snapshot_{norm_cutoff}.json")
            with open(snapshot_file, "w", encoding="utf-8") as f:
                f.write(json.dumps(snapshot_payload, sort_keys=True, indent=2))
            logger.info(f"Persisted canonical universe snapshot to {snapshot_file} (SHA256: {snapshot_hash})")
        
        return canonical_issuers, snapshot_meta

    def _extract_quarterly_fact(
        self,
        fact_node: dict,
        source_tag: str,
        concept: str,
        data_cutoff: Optional[str] = None,
        taxonomy: str = "US_GAAP",
        allow_foreign_6k: bool = False,
    ) -> List[dict]:
        """
        Extracts facts for TTM calculations.
        Returns all frames to let the metrics engine do the YTD subtraction.
        Preserves all XBRL metadata and taxonomy.
        Filters out any fact filed after data_cutoff.
        """
        if not fact_node or 'units' not in fact_node:
            return []
            
        norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else data_cutoff
        q_data = []
        for unit_name, units in fact_node['units'].items():
            for u in units:
                form = str(u.get('form') or '').upper()
                filing_6k_cls = None
                deriv_status = "DIRECTLY_REPORTED"
                if form in ['6-K', '6-K/A']:
                    if not allow_foreign_6k:
                        continue
                    st = str(u.get('start') or '')[:10]
                    en = str(u.get('end') or '')[:10]
                    if st and en and st != en:
                        try:
                            d_days = (datetime.strptime(en, '%Y-%m-%d') - datetime.strptime(st, '%Y-%m-%d')).days
                            if 80 <= d_days <= 105:
                                filing_6k_cls = '6K_QUARTERLY_FINANCIAL_STATEMENTS'
                            elif 170 <= d_days <= 195:
                                filing_6k_cls = '6K_SEMIANNUAL_FINANCIAL_STATEMENTS'
                            elif 260 <= d_days <= 285:
                                filing_6k_cls = '6K_CUMULATIVE_YTD_UNRESOLVED'
                            elif 350 <= d_days <= 380:
                                filing_6k_cls = '6K_ANNUAL_FINANCIAL_STATEMENTS'
                            else:
                                continue
                        except Exception:
                            continue
                    else:
                        filing_6k_cls = '6K_QUARTERLY_FINANCIAL_STATEMENTS'

                filed = u.get('filed', '')
                if norm_cutoff and filed and filed[:10] > norm_cutoff:
                    continue
                q_fact = {
                    'source_tag': source_tag,
                    'concept': concept,
                    'taxonomy': taxonomy,
                    'start': u.get('start'),
                    'end': u['end'],
                    'val': u['val'],
                    'unit': unit_name,
                    'fy': u.get('fy'),
                    'fp': u.get('fp'),
                    'form': u.get('form'),
                    'filed': filed,
                    'frame': u.get('frame'),
                    'accession_number': u.get('accn')
                }
                if filing_6k_cls:
                    q_fact['filing_6k_classification'] = filing_6k_cls
                    q_fact['derivation_status'] = deriv_status
                q_data.append(q_fact)
            
        q_data.sort(key=lambda x: x['end'], reverse=True)
        return q_data

    def _extract_split_facts(self, fact_node: dict, source_tag: str, data_cutoff: Optional[str] = None) -> List[dict]:
        """
        Extracts raw split ratio facts across all unit buckets (pure, shares, etc.).
        Filters out any fact filed after data_cutoff.
        """
        if not fact_node or 'units' not in fact_node:
            return []
        norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else data_cutoff
        split_facts = []
        for unit_name, units in fact_node['units'].items():
            for u in units:
                filed = u.get('filed', '')
                if norm_cutoff and filed and filed[:10] > norm_cutoff:
                    continue
                val = u.get('val')
                if val is None:
                    continue
                split_facts.append({
                    'source_tag': source_tag,
                    'start': u.get('start'),
                    'end': u.get('end'),
                    'val': val,
                    'unit': unit_name,
                    'fy': u.get('fy'),
                    'fp': u.get('fp'),
                    'form': u.get('form'),
                    'filed': filed,
                    'frame': u.get('frame'),
                    'accession_number': u.get('accn'),
                })
        split_facts.sort(key=lambda x: (str(x.get('end') or ''), str(x.get('filed') or '')))
        return split_facts

    def _facts_targets(self, universe: List[dict]) -> List[Dict[str, Any]]:
        """Zip entries of the universe's CIKs (zip order) with their symbols and share classes."""
        from src.screening.multiclass_capitalization import resolve_common_share_classes_from_universe_entry

        by_file: Dict[str, Dict[str, Any]] = {}
        for u in universe:
            raw_cik = str(u.get('cik', '')).strip().zfill(10)
            filename = f"CIK{raw_cik}.json"
            sym = u.get('symbol') or u.get('ticker') or ''
            t = by_file.setdefault(filename, {"filename": filename, "symbols": [], "canonical_issuer_key": raw_cik})
            t["symbols"].append(sym)
            t["classes_included"] = resolve_common_share_classes_from_universe_entry(u) or ([sym] if sym else [])
        with zipfile.ZipFile(self.facts_zip_path, 'r') as z:
            infos = [i for i in z.infolist() if i.filename in by_file]
        targets = []
        for info in infos:
            t = by_file[info.filename]
            t["crc"] = info.CRC
            targets.append(t)
        return targets

    def prepare_company_facts(
        self,
        universe: List[dict],
        concepts: Optional[List[str]] = None,
        data_cutoff: Optional[str] = None,
        requested_years: Optional[int] = None,
    ) -> Dict[str, bool]:
        """Makes sure every company's facts are extracted into the facts cache.

        Companies already cached for the same facts are skipped; the rest are extracted in
        parallel worker processes. Returns {symbol: has annual or quarterly facts} for the
        companies found in companyfacts.zip (parse errors are logged and left out).
        """
        self.download_companyfacts_zip()
        try:
            targets = self._facts_targets(universe)
        except Exception as e:
            logger.error(f"Error processing zip file: {e}")
            return {}
        logger.info(f"Extracting financial facts for {len(targets)} companies from {self.facts_zip_path}...")
        out: Dict[str, bool] = {}
        extracted = 0
        for t, status in _run_workers(_prepare_chunk, str(self.facts_zip_path), targets, concepts, data_cutoff, requested_years):
            if isinstance(status, str):
                logger.error(f"Error parsing {t['filename']} for {t['symbols']}: {status}")
                continue
            has_data, was_extracted = status
            extracted += was_extracted
            for sym in t["symbols"]:
                out[sym] = has_data
        logger.info(f"Facts cache: {len(targets) - extracted} companies reused, {extracted} extracted.")
        return out

    def process_company_facts_bulk(
        self,
        universe: List[dict],
        concepts: List[str] = None,
        data_cutoff: Optional[str] = None,
        requested_years: Optional[int] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Reads companyfacts.zip and extracts financial statements for all CIKs in the universe.
        Returns a dict: { ticker: { "annual": {...}, "quarterly": {...}, "split_facts": [...], "split_events": [...] } }
        """
        from src.screening.facts_cache import FactsCache

        found = self.prepare_company_facts(universe, concepts, data_cutoff, requested_years)
        if not found:
            return {}
        cache = FactsCache(concepts, requested_years)
        results = {}
        for t in self._facts_targets(universe):
            if not any(sym in found for sym in t["symbols"]):
                continue
            mapped = cache.get(t["filename"], t["crc"], data_cutoff)
            mapped["canonical_issuer_key"] = t["canonical_issuer_key"]
            mapped["classes_included"] = t["classes_included"]
            for sym in t["symbols"]:
                results[sym] = dict(mapped)
        return results

    def calculate_metrics_bulk(
        self,
        universe: List[dict],
        market_data: Dict[str, Dict[str, Any]],
        concepts: Optional[List[str]] = None,
        data_cutoff: Optional[str] = None,
    ) -> Dict[str, Any]:
        """calculate_edgar_metrics for every symbol of universe, in worker processes.

        Facts come from the facts cache (call prepare_company_facts first); only the
        resulting metrics travel back to this process.
        """
        targets = self._facts_targets(universe)
        wanted = {u.get('symbol') or u.get('ticker') or '' for u in universe}
        for t in targets:
            t["market"] = {sym: market_data.get(sym, {}) for sym in t["symbols"] if sym in wanted}
        out: Dict[str, Any] = {}
        for t, metrics in _run_workers(_metrics_chunk, str(self.facts_zip_path), targets, concepts, data_cutoff, None):
            out.update(metrics)
        return out

    def map_company_facts(
        self,
        data: Dict[str, Any],
        concepts: Optional[List[str]] = None,
        data_cutoff: Optional[str] = None,
        requested_years: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Annual / quarterly facts, split facts and events of one company's companyfacts JSON."""
        profile_info = resolve_issuer_reporting_profile(data, data_cutoff=data_cutoff or "")
        is_fpi = (profile_info.get("filer_category") == "FOREIGN_PRIVATE_ISSUER")

        mapped = {
            "annual": {},
            "quarterly": {},
            "split_facts": [],
            "split_events": [],
            "reporting_profile_info": profile_info,
        }
        
        all_split_facts = []
        taxonomy_names = ('us-gaap', 'dei', 'ifrs-full')
        for tax_name in taxonomy_names:
            tax_node = data.get('facts', {}).get(tax_name, {})
            if not tax_node:
                continue
            if tax_name == 'ifrs-full':
                tax_meta = 'IFRS'
                concept_map = self.ifrs_tag_to_concept
            elif tax_name == 'dei':
                tax_meta = 'DEI'
                concept_map = self.tag_to_concept
            else:
                tax_meta = 'US_GAAP'
                concept_map = self.tag_to_concept

            for tag, node in tax_node.items():
                tag_lower = tag.lower()
                if tag_lower in (
                    'stockholdersequitynotestocksplitconversionratio1',
                    'stockholdersequitynotestocksplitconversionratio',
                ):
                    split_f = self._extract_split_facts(node, source_tag=tag, data_cutoff=data_cutoff)
                    all_split_facts.extend(split_f)

                concept = concept_map.get(tag_lower)
                if concept:
                    if concepts is not None and concept not in concepts:
                        continue
                    annual = self._extract_annual_fact(
                        node,
                        source_tag=tag,
                        concept=concept,
                        data_cutoff=data_cutoff,
                        limit_years=requested_years,
                        taxonomy=tax_meta,
                    )
                    if annual:
                        if concept not in mapped["annual"]:
                            mapped["annual"][concept] = []
                        mapped["annual"][concept].extend(annual)
                        if tag_lower not in mapped["annual"]:
                            mapped["annual"][tag_lower] = []
                        mapped["annual"][tag_lower].extend(annual)
                    
                    quarterly = self._extract_quarterly_fact(
                        node,
                        source_tag=tag,
                        concept=concept,
                        data_cutoff=data_cutoff,
                        taxonomy=tax_meta,
                        allow_foreign_6k=is_fpi,
                    )
                    if quarterly:
                        if concept not in mapped["quarterly"]:
                            mapped["quarterly"][concept] = []
                        mapped["quarterly"][concept].extend(quarterly)
                        if tag_lower not in mapped["quarterly"]:
                            mapped["quarterly"][tag_lower] = []
                        mapped["quarterly"][tag_lower].extend(quarterly)

        mapped["split_facts"] = all_split_facts
        if all_split_facts:
            mapped["annual"]["stock_split_ratio"] = all_split_facts
            mapped["quarterly"]["stock_split_ratio"] = all_split_facts

        from src.screening.split_normalizer import discover_split_events, normalize_share_facts
        all_shares_for_discovery = []
        for share_concept in (
            'shares_diluted_weighted_avg',
            'shares_basic_weighted_avg',
            'shares_outstanding_point_in_time',
        ):
            all_shares_for_discovery.extend(mapped["annual"].get(share_concept, []))
            all_shares_for_discovery.extend(mapped["quarterly"].get(share_concept, []))

        split_events = discover_split_events(
            all_split_facts,
            share_facts=all_shares_for_discovery,
            data_cutoff=data_cutoff or "",
        )
        mapped["split_events"] = split_events

        share_concept_bases = {
            'shares_diluted_weighted_avg': 'DILUTED_WEIGHTED_AVG',
            'weightedaveragenumberofdilutedsharesoutstanding': 'DILUTED_WEIGHTED_AVG',
            'weightedaveragenumberofsharesoutstandingdiluted': 'DILUTED_WEIGHTED_AVG',
            'adjustedweightedaverageshares': 'DILUTED_WEIGHTED_AVG',
            'shares_basic_weighted_avg': 'BASIC_WEIGHTED_AVG',
            'weightedaveragenumberofsharesoutstandingbasic': 'BASIC_WEIGHTED_AVG',
            'weightedaveragenumberofsharesoutstanding': 'BASIC_WEIGHTED_AVG',
            'weightedaverageshares': 'BASIC_WEIGHTED_AVG',
            'shares_outstanding_point_in_time': 'POINT_IN_TIME_OUTSTANDING',
            'commonstocksharesoutstanding': 'POINT_IN_TIME_OUTSTANDING',
            'entitycommonstocksharesoutstanding': 'POINT_IN_TIME_OUTSTANDING',
            'numberofsharesoutstanding': 'POINT_IN_TIME_OUTSTANDING',
            'numberofordinaryshares': 'POINT_IN_TIME_OUTSTANDING',
        }
        for sc_name, sc_basis in share_concept_bases.items():
            if sc_name in mapped["annual"]:
                normalize_share_facts(
                    mapped["annual"][sc_name],
                    split_events,
                    share_basis=sc_basis,
                    data_cutoff=data_cutoff or "",
                )
            if sc_name in mapped["quarterly"]:
                normalize_share_facts(
                    mapped["quarterly"][sc_name],
                    split_events,
                    share_basis=sc_basis,
                    data_cutoff=data_cutoff or "",
                )

        return mapped

    def get_submission_details(self, cik: str, strict_online_required: bool = False, data_cutoff: str = "") -> dict:
        padded_cik = str(cik).zfill(10)

        if self.offline_mode:
            if strict_online_required:
                raise OfflineIsolationError(
                    "NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Live submission details request prohibited in offline mode"
                )

            # 1. Check local submissions file
            local_sub = settings.SEC_DIR / f"CIK{padded_cik}.json"
            if local_sub.exists():
                try:
                    with open(local_sub, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    filings = data.get("filings", {}).get("recent", {})
                    forms = filings.get("form", [])
                    accessions = filings.get("accessionNumber", [])

                    last_10k = None
                    last_10q = None
                    last_8k = None

                    for i, form in enumerate(forms):
                        if not last_10k and form in ["10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"]:
                            last_10k = accessions[i]
                        if not last_10q and form in ["10-Q", "10-Q/A"]:
                            last_10q = accessions[i]
                        if not last_8k and form in ["8-K", "8-K/A"]:
                            last_8k = accessions[i]

                    return {
                        "sic": data.get("sic"),
                        "sic_description": data.get("sicDescription"),
                        "primary_exchange": data.get("exchanges", [None])[0] if data.get("exchanges") else None,
                        "entity_type": data.get("entityType"),
                        "last_10k_accession": last_10k,
                        "last_10q_accession": last_10q,
                        "last_8k_accession": last_8k
                    }
                except Exception:
                    pass

            # 2. Check documentary snapshot (cutoff-specific first) and foreign documentary snapshot
            cutoff_iso = str(data_cutoff)[:10] if data_cutoff else ""
            if not hasattr(self, "_doc_snap_entities_by_path"):
                self._doc_snap_entities_by_path = {}
            cutoff_doc_path = (
                settings.SEC_DIR / f"sec_documentary_evidence_snapshot_{cutoff_iso}.json"
                if cutoff_iso
                else None
            )
            doc_snap_path = (
                cutoff_doc_path
                if (cutoff_doc_path is not None and cutoff_doc_path.exists())
                else (settings.SEC_DIR / "sec_documentary_evidence_snapshot_v1.json")
            )
            doc_snap_key = str(doc_snap_path)
            if doc_snap_key not in self._doc_snap_entities_by_path:
                if doc_snap_path.exists():
                    try:
                        with open(doc_snap_path, "r", encoding="utf-8") as f:
                            snap_data = json.load(f)
                            self._doc_snap_entities_by_path[doc_snap_key] = snap_data.get("entities", {})
                    except Exception:
                        self._doc_snap_entities_by_path[doc_snap_key] = {}
                else:
                    self._doc_snap_entities_by_path[doc_snap_key] = {}
            doc_entities_cache = self._doc_snap_entities_by_path[doc_snap_key]

            if not hasattr(self, "_foreign_doc_snap_entities_cache"):
                self._foreign_doc_snap_entities_cache = None
                foreign_snap_path = settings.SEC_DIR / "foreign_issuer_documentary_snapshot_v1.json"
                if foreign_snap_path.exists():
                    try:
                        with open(foreign_snap_path, "r", encoding="utf-8") as f:
                            fsnap_data = json.load(f)
                            self._foreign_doc_snap_entities_cache = fsnap_data.get("entities", {})
                    except Exception:
                        self._foreign_doc_snap_entities_cache = {}
                else:
                    self._foreign_doc_snap_entities_cache = {}

            unpadded_cik = padded_cik.lstrip("0") or "0"
            for cache in (doc_entities_cache, self._foreign_doc_snap_entities_cache):
                if cache:
                    ent = cache.get(padded_cik) or cache.get(str(cik)) or cache.get(unpadded_cik)
                    if ent and ent.get("sic"):
                        return {
                            "sic": str(ent.get("sic")),
                            "sic_description": None,
                            "primary_exchange": None,
                            "entity_type": None,
                            "last_10k_accession": None,
                            "last_10q_accession": None,
                            "last_8k_accession": None
                        }

            # 3. Check local sic_cache
            if self.sic_cache_path.exists():
                try:
                    with open(self.sic_cache_path, "r", encoding="utf-8") as f:
                        sic_cache = json.load(f)
                    unpadded_cik = padded_cik.lstrip("0") or "0"
                    sic_val = sic_cache.get(str(cik)) or sic_cache.get(padded_cik) or sic_cache.get(unpadded_cik)
                    if sic_val:
                        return {
                            "sic": str(sic_val),
                            "sic_description": None,
                            "primary_exchange": None,
                            "entity_type": None,
                            "last_10k_accession": None,
                            "last_10q_accession": None,
                            "last_8k_accession": None
                        }
                except Exception:
                    pass

            return {}

        url = f"https://data.sec.gov/submissions/CIK{padded_cik}.json"
        req = urllib.request.Request(url, headers=self.headers)
        
        try:
            with urllib.request.urlopen(req) as response:
                data = json.loads(response.read())
                
                filings = data.get("filings", {}).get("recent", {})
                forms = filings.get("form", [])
                accessions = filings.get("accessionNumber", [])
                
                last_10k = None
                last_10q = None
                last_8k = None
                
                for i, form in enumerate(forms):
                    if not last_10k and form in ["10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"]:
                        last_10k = accessions[i]
                    if not last_10q and form in ["10-Q", "10-Q/A"]:
                        last_10q = accessions[i]
                    if not last_8k and form in ["8-K", "8-K/A"]:
                        last_8k = accessions[i]
                        
                return {
                    "sic": data.get("sic"),
                    "sic_description": data.get("sicDescription"),
                    "primary_exchange": data.get("exchanges", [None])[0] if data.get("exchanges") else None,
                    "entity_type": data.get("entityType"),
                    "last_10k_accession": last_10k,
                    "last_10q_accession": last_10q,
                    "last_8k_accession": last_8k
                }
        except Exception as e:
            return {}


# ---------------------------------------------------------------------------
# Worker processes (each opens the zip once, only if it has to extract)
# ---------------------------------------------------------------------------

_WORKER: Dict[str, Any] = {}


def _worker_init(zip_path: str) -> None:
    _WORKER.clear()
    _WORKER["zip_path"] = zip_path


def _company_facts(t: Dict[str, Any], concepts, data_cutoff, requested_years) -> Tuple[Dict[str, Any], bool]:
    """(mapped facts, extracted now) for one zip entry, from the facts cache or the zip."""
    from src.screening.facts_cache import FactsCache, filed_dates

    key = (tuple(sorted(concepts)) if concepts is not None else None, requested_years)
    caches = _WORKER.setdefault("caches", {})
    if key not in caches:
        caches[key] = FactsCache(concepts, requested_years)
    cache = caches[key]
    mapped = cache.get(t["filename"], t["crc"], data_cutoff)
    if mapped is not None:
        return mapped, False
    if "zip" not in _WORKER:
        _WORKER["zip"] = zipfile.ZipFile(_WORKER["zip_path"], "r")
        _WORKER["provider"] = EdgarProvider(offline_mode=True)
    with _WORKER["zip"].open(t["filename"]) as f:
        data = json.load(f)
    mapped = _WORKER["provider"].map_company_facts(data, concepts, data_cutoff, requested_years)
    cache.put(t["filename"], t["crc"], filed_dates(data), data_cutoff, mapped)
    return mapped, True


def _prepare_chunk(args) -> List[tuple]:
    targets, concepts, data_cutoff, requested_years = args
    out = []
    for t in targets:
        try:
            mapped, extracted = _company_facts(t, concepts, data_cutoff, requested_years)
            out.append((t, (bool(mapped["annual"] or mapped["quarterly"]), extracted)))
        except Exception as e:
            out.append((t, str(e)))
    return out


def _metrics_chunk(args) -> List[tuple]:
    from src.screening.metrics import calculate_edgar_metrics

    targets, concepts, data_cutoff, _ = args
    out = []
    for t in targets:
        mapped, _ = _company_facts(t, concepts, data_cutoff, None)
        mapped["canonical_issuer_key"] = t["canonical_issuer_key"]
        mapped["classes_included"] = t["classes_included"]
        metrics = {
            sym: calculate_edgar_metrics(sym, dict(mapped), mkt, data_cutoff=data_cutoff)
            for sym, mkt in t["market"].items()
        }
        out.append((t, metrics))
    return out


def _run_workers(fn, zip_path, targets, concepts, data_cutoff, requested_years):
    """Yields fn's (target, result) pairs in the order of targets."""
    from src.screening.parallel import chunked, parallel_map

    if not targets:
        return
    chunks = [(c, concepts, data_cutoff, requested_years) for c in chunked(targets)]
    done = 0
    for res in parallel_map(fn, chunks, initializer=_worker_init, initargs=(zip_path,)):
        yield from res
        prev, done = done, done + len(res)
        if done // 1000 != prev // 1000 or done == len(targets):
            logger.info(f"Processed {done}/{len(targets)} companies...")
