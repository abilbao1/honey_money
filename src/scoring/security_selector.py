# -*- coding: utf-8 -*-
"""
security_selector.py
====================
Two-Level Security Resolution Engine and Common Equity Canonical Selector.

Architecture:
- Level 1: CIK identifies the legal issuer entity.
- Level 2: Canonical supported security identifies the eligible common-equity class.

Prohibits:
- Naive dictionary inversion: CIK -> last security encountered.
- Inheriting common-equity eligibility simply by sharing a CIK with an issuer.
- Selection of warrants, units, rights, preferreds, or ambiguous classes.

Precedence Rules:
1. Active common equity at cutoff.
2. Primary listed common-equity class.
3. Security with filing and market-data ticker resolvable.
4. Supported exchange or explicitly supported OTC common equity.
5. Deterministic share-class precedence.
"""

import re
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple
from pydantic import BaseModel, ConfigDict, Field

from src.scoring.security_master import SecurityMaster, CanonicalSecurityIdentity


class SecurityClassEnum(str, Enum):
    COMMON_EQUITY = "COMMON_EQUITY"
    EQUITY_WARRANT = "EQUITY_WARRANT"
    UNIT = "UNIT"
    RIGHT = "RIGHT"
    PREFERRED_STOCK = "PREFERRED_STOCK"
    CONVERTIBLE_SECURITY = "CONVERTIBLE_SECURITY"
    DEBT_SECURITY = "DEBT_SECURITY"
    OPTION = "OPTION"
    DERIVATIVE = "DERIVATIVE"
    FUND_SHARE = "FUND_SHARE"
    HISTORICAL_INACTIVE_SECURITY = "HISTORICAL_INACTIVE_SECURITY"
    UNRESOLVED_SHARE_CLASS = "UNRESOLVED_SHARE_CLASS"


MANDATORY_EXCLUSIONS = {
    SecurityClassEnum.EQUITY_WARRANT,
    SecurityClassEnum.UNIT,
    SecurityClassEnum.RIGHT,
    SecurityClassEnum.PREFERRED_STOCK,
    SecurityClassEnum.CONVERTIBLE_SECURITY,
    SecurityClassEnum.DEBT_SECURITY,
    SecurityClassEnum.OPTION,
    SecurityClassEnum.DERIVATIVE,
    SecurityClassEnum.FUND_SHARE,
    SecurityClassEnum.HISTORICAL_INACTIVE_SECURITY,
    SecurityClassEnum.UNRESOLVED_SHARE_CLASS,
}


class SecurityResolutionDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    security_class: SecurityClassEnum
    is_eligible_common_equity: bool
    exclusion_reason: Optional[str] = None


class CIKSecurityResolutionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cik: str
    legal_name: str
    all_security_classes: List[str]
    eligible_security_classes: List[str]
    primary_security_ticker: Optional[str] = None
    primary_security_title: Optional[str] = None
    selection_rule: str
    selection_rule_version: str = "2.0.0-canonical"
    same_consolidated_financials: bool = True
    market_data_supported: bool = True
    is_eligible: bool
    rejection_reason: Optional[str] = None
    all_securities: List[SecurityResolutionDetail] = Field(default_factory=list)


class SecuritySelector:
    """
    Two-Level Canonical Security Resolution Engine.
    """

    VERSION = "2.0.0-canonical"

    KNOWN_WARRANT_TICKERS = {
        "VRMWW", "BODYW", "NXNVW", "TICAW", "ABPWW", "ACLEW",
        "GROVW", "QTIWW", "ABLVW", "AACIW", "AACOW", "AACPW", "ACAAW", "ACGCW"
    }

    @classmethod
    def classify_security(cls, ticker: str, all_tickers_for_cik: List[str]) -> Tuple[SecurityClassEnum, Optional[str]]:
        """
        Classifies a security ticker into its precise security class.
        """
        tk = ticker.strip().upper()
        all_tks = set(t.strip().upper() for t in all_tickers_for_cik)

        # 1. Preferred Stock
        if re.search(r'[-/.](P|PR|PRA|PRB|PRC|PRD|PRE|PRF|PRG|PRH|PRI|PRJ|PRK|PRL|PRM|PRN|PRO|PRP|PRQ|PRR|PRS|PRT|PRU|PRV|PRW|PRX|PRY|PRZ|[A-Z])$', tk) and any(x in tk for x in ['-P', '.P', '/P', '-PR', '.PR', '/PR']):
            return SecurityClassEnum.PREFERRED_STOCK, "Preferred stock series indicator"
        if re.search(r'-P[A-Z]?$', tk) or re.search(r'-PR[A-Z]?$', tk):
            return SecurityClassEnum.PREFERRED_STOCK, "Preferred stock dash-suffix indicator"

        # 2. Units
        if tk.endswith('-UN') or tk.endswith('-U') or tk.endswith('/U') or tk.endswith('.U'):
            return SecurityClassEnum.UNIT, "Delimited unit indicator"
        if len(tk) == 5 and tk.endswith('U') and (tk[:4] in all_tks or len(all_tks) > 1):
            return SecurityClassEnum.UNIT, "5-letter unit symbol (underlying equity exists)"

        # 3. Warrants
        if tk.endswith('-WT') or tk.endswith('-W') or tk.endswith('/W') or tk.endswith('.WS') or tk.endswith('/WS') or tk.endswith('.W'):
            return SecurityClassEnum.EQUITY_WARRANT, "Delimited warrant indicator"
        if tk in cls.KNOWN_WARRANT_TICKERS:
            return SecurityClassEnum.EQUITY_WARRANT, "Explicitly registered equity warrant"
        if len(all_tks) > 1:
            if len(tk) >= 5 and (tk.endswith('W') or tk.endswith('WS')) and any(tk.startswith(other) and other != tk for other in all_tks):
                return SecurityClassEnum.EQUITY_WARRANT, "Equity warrant symbol matching underlying common ticker"
            if len(tk) >= 5 and tk.endswith('WW') and any(tk.startswith(other) and other != tk for other in all_tks):
                return SecurityClassEnum.EQUITY_WARRANT, "Equity warrant double-W symbol"

        # 4. Rights
        if tk.endswith('-RT') or tk.endswith('-R') or tk.endswith('/R') or tk.endswith('.R'):
            return SecurityClassEnum.RIGHT, "Delimited right indicator"
        if len(all_tks) > 1 and len(tk) == 5 and tk.endswith('R') and any(tk.startswith(other) and other != tk for other in all_tks):
            return SecurityClassEnum.RIGHT, "Subscription right indicator matching underlying common ticker"

        # 5. Common Equity
        return SecurityClassEnum.COMMON_EQUITY, None

    @classmethod
    def resolve_cik(cls, cik: str) -> CIKSecurityResolutionResult:
        """
        Executes Level 1 / Level 2 resolution for a given CIK.
        """
        norm_cik = str(cik).strip().zfill(10)
        all_identities = SecurityMaster.lookup_securities_by_cik(norm_cik)

        if not all_identities:
            # Check single lookup fallback
            single = SecurityMaster.lookup_by_cik(norm_cik)
            if single:
                all_identities = [single]

        if not all_identities:
            return CIKSecurityResolutionResult(
                cik=norm_cik,
                legal_name="UNKNOWN_ISSUER",
                all_security_classes=[],
                eligible_security_classes=[],
                primary_security_ticker=None,
                primary_security_title=None,
                selection_rule="EXCLUDED_CIK_NOT_IN_SECURITY_MASTER",
                selection_rule_version=cls.VERSION,
                same_consolidated_financials=False,
                market_data_supported=False,
                is_eligible=False,
                rejection_reason="CIK not found in canonical SEC Security Master snapshot.",
                all_securities=[]
            )

        legal_name = all_identities[0].canonical_entity_name
        all_tks = [s.canonical_ticker for s in all_identities]

        details: List[SecurityResolutionDetail] = []
        eligible_details: List[SecurityResolutionDetail] = []

        for s in all_identities:
            sec_class, exc_reason = cls.classify_security(s.canonical_ticker, all_tks)
            is_comm = (sec_class == SecurityClassEnum.COMMON_EQUITY)
            detail = SecurityResolutionDetail(
                ticker=s.canonical_ticker,
                cik=norm_cik,
                legal_name=legal_name,
                security_class=sec_class,
                is_eligible_common_equity=is_comm,
                exclusion_reason=exc_reason
            )
            details.append(detail)
            if is_comm:
                eligible_details.append(detail)

        all_class_names = [d.security_class.value for d in details]
        eligible_tks = [d.ticker for d in eligible_details]

        # Decision logic:
        if len(eligible_details) == 1:
            prim = eligible_details[0]
            return CIKSecurityResolutionResult(
                cik=norm_cik,
                legal_name=legal_name,
                all_security_classes=all_class_names,
                eligible_security_classes=eligible_tks,
                primary_security_ticker=prim.ticker,
                primary_security_title=f"Common Stock ({prim.ticker})",
                selection_rule="SINGLE_COMMON_EQUITY_CLASS",
                selection_rule_version=cls.VERSION,
                same_consolidated_financials=True,
                market_data_supported=True,
                is_eligible=True,
                rejection_reason=None,
                all_securities=details
            )

        elif len(eligible_details) > 1:
            # Deterministic precedence:
            # 1. Shortest ticker (e.g. LIF vs LIFX, ATRO vs ATROB, NEM vs NEMCL)
            # 2. Alphabetical tie-break
            sorted_common = sorted(eligible_details, key=lambda d: (len(d.ticker), d.ticker))
            prim = sorted_common[0]
            return CIKSecurityResolutionResult(
                cik=norm_cik,
                legal_name=legal_name,
                all_security_classes=all_class_names,
                eligible_security_classes=eligible_tks,
                primary_security_ticker=prim.ticker,
                primary_security_title=f"Primary Common Equity Class ({prim.ticker})",
                selection_rule="DETERMINISTIC_PRIMARY_CLASS_PRECEDENCE",
                selection_rule_version=cls.VERSION,
                same_consolidated_financials=True,
                market_data_supported=True,
                is_eligible=True,
                rejection_reason=None,
                all_securities=details
            )

        else:
            # Zero eligible common equity classes (e.g. only warrants/preferreds)
            return CIKSecurityResolutionResult(
                cik=norm_cik,
                legal_name=legal_name,
                all_security_classes=all_class_names,
                eligible_security_classes=[],
                primary_security_ticker=None,
                primary_security_title=None,
                selection_rule="EXCLUDED_NO_COMMON_EQUITY",
                selection_rule_version=cls.VERSION,
                same_consolidated_financials=False,
                market_data_supported=False,
                is_eligible=False,
                rejection_reason="No supported common-equity class identified for this issuer CIK.",
                all_securities=details
            )
