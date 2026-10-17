import os
import json
import logging
import zipfile
import urllib.request
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime, date, timezone
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from src.stage1.config.settings import settings

logger = logging.getLogger(__name__)

class EdgarProvider:
    def __init__(self):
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
                'availablesaleresecuritiescurrent',
                'tradingsecuritiescurrent',
                'otherinvestments'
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

    def _fetch_sic(self, cik: int) -> Optional[str]:
        """Fetches the SIC code from the SEC submissions endpoint for a single CIK."""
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

    def get_us_universe(self) -> List[dict]:
        """
        Download company_tickers_exchange.json and filter to NASDAQ, NYSE, CBOE.
        Enriches universe with SIC codes from data.sec.gov/submissions (cached).
        Returns a list of dicts with basic info: CIK, Ticker, Name, Exchange, SIC.
        """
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
            # We must respect SEC 10 requests/sec limit.
            # Using 8 workers to stay safely below 10 req/sec limit.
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
                        # Save periodically
                        with open(self.sic_cache_path, "w", encoding="utf-8") as f:
                            json.dump(sic_cache, f)
                            
                    time.sleep(0.12) # Rate limiting delay to be extra safe
                    
            # Final save
            with open(self.sic_cache_path, "w", encoding="utf-8") as f:
                json.dump(sic_cache, f)
                
            # Assign newly fetched SICs
            for u in universe:
                if u['sic'] is None:
                    u['sic'] = sic_cache.get(str(u['cik']))
                    
        return universe

    def download_companyfacts_zip(self):
        """
        Downloads companyfacts.zip if it doesn't exist or is older than 1 day.
        """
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
    ) -> List[dict]:
        """
        Extracts annual facts from a specific EDGAR tag node following canonical hierarchy:
        1. Exclude facts filed after data_cutoff.
        2. Require valid forms (10-K, 10-K/A).
        3. Distinguish duration (flow) metrics from instant (point-in-time) metrics.
        4. Discard quarterly/interim (< 330 days) facts inside 10-K. Classify annual boundaries.
        5. Group by canonical period key: (start, end) for flows, (end) for points in time.
        6. Resolve amendments/restatements per period without blind 10-K/A override.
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
                if form not in ['10-K', '10-K/A', '10-KT', '10-K/T', '20-F', '20-F/A', '40-F', '40-F/A']:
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
                            # Quarterly or interim facts included in 10-K tables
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
        Mandated by Project Governance, DEC-20260922-016, and sec-identity-resolution skill.
        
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
        
        # Group by 10-digit normalized CIK
        by_cik = defaultdict(list)
        for u in raw_universe:
            cik_norm = str(u.get('cik', '')).strip().zfill(10)
            by_cik[cik_norm].append(u)
            
        canonical_issuers = []
        excluded_derivatives = []
        
        for cik_norm, sec_list in by_cik.items():
            if len(sec_list) == 1:
                item = sec_list[0]
                sym = str(item.get('symbol', '')).upper()
                # Check if single security is itself a warrant/unit/note/preferred
                if sym.endswith(('-WT', '.WT', 'WS', 'WW', '+', '/WS')) or (sym.endswith('W') and len(sym) > 3):
                    excluded_derivatives.append({"cik": cik_norm, "symbol": sym, "reason": "EQUITY_WARRANT"})
                    continue
                if sym.endswith(('-UN', '.UN', '-U', '=')) or (sym.endswith('U') and len(sym) > 3):
                    excluded_derivatives.append({"cik": cik_norm, "symbol": sym, "reason": "UNIT"})
                    continue
                if sym.endswith(('-RT', '.RT')) or (sym.endswith('R') and len(sym) > 4):
                    excluded_derivatives.append({"cik": cik_norm, "symbol": sym, "reason": "RIGHT"})
                    continue
                if any(p in sym for p in ['-P', '.PR', '-PR', '/PR']) or (sym.endswith('P') and len(sym) > 4):
                    excluded_derivatives.append({"cik": cik_norm, "symbol": sym, "reason": "PREFERRED_STOCK"})
                    continue
                
                canonical_entry = dict(item)
                canonical_entry['cik'] = cik_norm
                canonical_entry['secondary_securities'] = []
                canonical_issuers.append(canonical_entry)
            else:
                # Multiple securities for same CIK: need canonical resolution
                # Filter out obvious warrants, units, rights, preferreds
                eligible = []
                secondary = []
                for s in sec_list:
                    sym = str(s.get('symbol', '')).upper()
                    if sym.endswith(('-WT', '.WT', 'WS', 'WW', '+', '/WS')) or (sym.endswith('W') and len(sym) > 3):
                        secondary.append({"symbol": sym, "reason": "EQUITY_WARRANT"})
                    elif sym.endswith(('-UN', '.UN', '-U', '=')) or (sym.endswith('U') and len(sym) > 3):
                        secondary.append({"symbol": sym, "reason": "UNIT"})
                    elif sym.endswith(('-RT', '.RT')) or (sym.endswith('R') and len(sym) > 4):
                        secondary.append({"symbol": sym, "reason": "RIGHT"})
                    elif any(p in sym for p in ['-P', '.PR', '-PR', '/PR']) or (sym.endswith('P') and len(sym) > 4):
                        secondary.append({"symbol": sym, "reason": "PREFERRED_STOCK"})
                    else:
                        eligible.append(s)
                
                # Check for debt/senior notes that are extensions of a base ticker (e.g. FG vs FGN, FGSN)
                if len(eligible) > 1:
                    symbols = [e['symbol'].upper() for e in eligible]
                    shortest = min(symbols, key=len)
                    filtered_eligible = []
                    for e in eligible:
                        sym = e['symbol'].upper()
                        if sym != shortest and sym.startswith(shortest):
                            suffix = sym[len(shortest):]
                            if suffix in {'N', 'SN', 'B', 'C', 'D'} and len(suffix) <= 2:
                                if suffix in {'N', 'SN'}:
                                    secondary.append({"symbol": sym, "reason": "DEBT_NOTE"})
                                    continue
                        filtered_eligible.append(e)
                    if filtered_eligible:
                        eligible = filtered_eligible

                if not eligible:
                    for s in sec_list:
                        excluded_derivatives.append({"cik": cik_norm, "symbol": s['symbol'], "reason": "ALL_DERIVATIVES"})
                    continue
                
                # Deterministic tie-breaker
                def _precedence_rank(cand):
                    sym = cand['symbol'].upper()
                    if sym.endswith('A') or sym.endswith('L'):
                        return 0
                    if sym.endswith('B'):
                        return 2
                    return 1

                eligible.sort(key=lambda x: (_precedence_rank(x), len(x['symbol']), x['symbol']))
                winner = eligible[0]
                other_symbols = [s['symbol'] for s in sec_list if s['symbol'] != winner['symbol']]
                
                canonical_entry = dict(winner)
                canonical_entry['cik'] = cik_norm
                canonical_entry['secondary_securities'] = other_symbols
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

    def _extract_quarterly_fact(self, fact_node: dict, source_tag: str, concept: str, data_cutoff: Optional[str] = None) -> List[dict]:
        """
        Extracts facts for TTM calculations.
        Returns all frames to let the metrics engine do the YTD subtraction.
        Preserves all XBRL metadata.
        Filters out any fact filed after data_cutoff.
        """
        if not fact_node or 'units' not in fact_node:
            return []
            
        norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else data_cutoff
        q_data = []
        for unit_name, units in fact_node['units'].items():
            for u in units:
                form = str(u.get('form') or '').upper()
                if form in ['6-K', '6-K/A']:
                    # Mandate: 6-K requires express certified contract; do NOT convert 6-K to 10-Q
                    continue
                filed = u.get('filed', '')
                if norm_cutoff and filed and filed[:10] > norm_cutoff:
                    continue
                q_data.append({
                    'source_tag': source_tag,
                    'concept': concept,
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
                })
            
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
        self.download_companyfacts_zip()
        
        # We need a fast lookup mapping CIK (zero-padded) -> list of tickers
        cik_to_tickers = {}
        for u in universe:
            padded_cik = f"CIK{str(u['cik']).zfill(10)}.json"
            cik_to_tickers.setdefault(padded_cik, []).append(u['symbol'])
            
        results = {}
        logger.info(f"Extracting financial facts for {len(cik_to_tickers)} companies from {self.facts_zip_path}...")
        
        try:
            with zipfile.ZipFile(self.facts_zip_path, 'r') as z:
                target_files = [f for f in z.namelist() if f in cik_to_tickers]
                
                count = 0
                for filename in target_files:
                    symbols = cik_to_tickers[filename]
                    try:
                        with z.open(filename) as f:
                            data = json.load(f)
                            
                        mapped = {
                            "annual": {},
                            "quarterly": {},
                            "split_facts": [],
                            "split_events": [],
                        }
                        
                        all_split_facts = []
                        taxonomy_names = ('us-gaap', 'dei')
                        for tax_name in taxonomy_names:
                            tax_node = data.get('facts', {}).get(tax_name, {})
                            for tag, node in tax_node.items():
                                tag_lower = tag.lower()
                                if tag_lower in (
                                    'stockholdersequitynotestocksplitconversionratio1',
                                    'stockholdersequitynotestocksplitconversionratio',
                                ):
                                    split_f = self._extract_split_facts(node, source_tag=tag, data_cutoff=data_cutoff)
                                    all_split_facts.extend(split_f)

                                concept = self.tag_to_concept.get(tag_lower)
                                if concept:
                                    if concepts is not None and concept not in concepts:
                                        continue
                                    annual = self._extract_annual_fact(
                                        node,
                                        source_tag=tag,
                                        concept=concept,
                                        data_cutoff=data_cutoff,
                                        limit_years=requested_years,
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
                                        data_cutoff=data_cutoff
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

                        from src.stage1.split_normalizer import discover_split_events, normalize_share_facts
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
                            'shares_basic_weighted_avg': 'BASIC_WEIGHTED_AVG',
                            'weightedaveragenumberofsharesoutstandingbasic': 'BASIC_WEIGHTED_AVG',
                            'weightedaveragenumberofsharesoutstanding': 'BASIC_WEIGHTED_AVG',
                            'shares_outstanding_point_in_time': 'POINT_IN_TIME_OUTSTANDING',
                            'commonstocksharesoutstanding': 'POINT_IN_TIME_OUTSTANDING',
                            'entitycommonstocksharesoutstanding': 'POINT_IN_TIME_OUTSTANDING',
                            'numberofsharesoutstanding': 'POINT_IN_TIME_OUTSTANDING',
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

                        for sym in symbols:
                            results[sym] = mapped
                    except Exception as e:
                        logger.error(f"Error parsing {filename} for {symbols}: {e}")
                        
                    count += 1
                    if count % 100 == 0:
                        logger.info(f"Processed {count}/{len(target_files)} companies from zip...")
                        
        except Exception as e:
            logger.error(f"Error processing zip file: {e}")
            
        return results

    def get_submission_details(self, cik: str) -> dict:
        padded_cik = str(cik).zfill(10)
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
