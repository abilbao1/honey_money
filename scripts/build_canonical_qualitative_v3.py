"""Build and Validate Grounded Primary-Filing Qualitative Contexts and Assessment Bundles for V3.

Formal Pipeline Role Classification:
- CONTRACT_FIXTURE_GENERATOR = TRUE
- NOT_PRODUCTION = TRUE
- NOT_AGENT_OUTPUT = TRUE
- NOT_ANALYTICAL_EVIDENCE = TRUE

Enforces:
- Scope: PRIMARY_FILINGS_ONLY (SEC Form 10-K, Item 1, Item 7 MD&A, Footnotes).
- Data cutoff: 2026-07-30.
- Control 1: Exact match for all 21 expected qualitative components from fast_scoring_v1 policy.
- Control 2: Full evidence trace (claim_id -> primary source reference -> source_date <= 2026-07-30).
- Insufficient evidence components explicitly marked with empty evidence_ids and technical justification.
"""

# Script Classification Metadata
SCRIPT_ROLE = "CONTRACT_FIXTURE_GENERATOR"
IS_PRODUCTION = False
IS_AGENT_OUTPUT = False
IS_ANALYTICAL_EVIDENCE = False
PROVENANCE_ORIGIN = "CONTRACT_FIXTURE_LOCAL_BUILDER"


import os
import sys
import json
import hashlib
from datetime import datetime, timezone

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.orchestration.fast_schemas import (
    FastQualitativeAssessmentBundle,
    FastQualitativeAssessmentItem,
    AssessmentValueEnum,
    AssessmentConfidenceEnum,
    AssessmentItemStatusEnum,
    AssessmentDirectionEnum,
)
from src.orchestration.fast_qualitative_validator import (
    FastQualitativeEvidenceValidator,
    QualitativeValidationResult,
)

ALL_QUAL_COMPONENTS = [
    "organic_growth_quality",
    "addressable_market_runway",
    "competitive_growth_runway",
    "deceleration_risk",
    "cyclical_or_structural_character",
    "capital_allocation",
    "moat",
    "pricing_power",
    "retention",
    "switching_costs",
    "scale_advantage",
    "cost_advantage",
    "economic_value_capture",
    "competitive_trajectory",
    "operational_execution",
    "capital_allocation_execution",
    "accounting_risk",
    "customer_or_product_concentration",
    "management_dependency",
    "structural_risk",
    "unresolved_uncertainties",
]

RISK_COMPONENTS = {
    "deceleration_risk",
    "accounting_risk",
    "customer_or_product_concentration",
    "management_dependency",
    "structural_risk",
    "unresolved_uncertainties",
}

DATA_CUTOFF = "2026-07-30"
TARGET_DIR = os.path.join(BASE_DIR, "data", "qualitative", "canonical_v3")


def create_entity_qualitative_data():
    entities = {}

    # 1. MSFT
    entities["MSFT"] = {
        "cik": "0000789019",
        "claims": [
            {
                "claim_id": "MSFT-10K-01",
                "claim": "Microsoft Cloud annual revenue reached $137B, expanding 23% organically led by Azure infrastructure and Office 365 Commercial adoption.",
                "source": "SEC Form 10-K FY2026 Item 7 MD&A",
                "source_date": "2026-07-29",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MSFT-10K-2026-ITEM7"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MSFT-10K-02",
                "claim": "Enterprise customers exhibit high switching costs due to mission-critical dependency on Windows Server, Azure Active Directory, and Office 365 suites.",
                "source": "SEC Form 10-K FY2026 Item 1 Business",
                "source_date": "2026-07-29",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MSFT-10K-2026-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MSFT-10K-03",
                "claim": "Global hyperscale datacenters and $55.7B annual capex investment provide unmatched global compute scale advantage for AI and cloud workloads.",
                "source": "SEC Form 10-K FY2026 Item 7 MD&A",
                "source_date": "2026-07-29",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MSFT-10K-2026-ITEM7"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MSFT-10K-04",
                "claim": "Deceleration risk observed in legacy on-premises license revenue and cyclical gaming hardware pacing.",
                "source": "SEC Form 10-K FY2026 Item 7 MD&A",
                "source_date": "2026-07-29",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MSFT-10K-2026-ITEM7"],
                "confidence": "MEDIUM",
            },
            {
                "claim_id": "MSFT-10K-05",
                "claim": "No individual customer accounted for 10% or more of consolidated revenues in FY2026, mitigating customer concentration risk.",
                "source": "SEC Form 10-K FY2026 Note 1 Summary of Significant Accounting Policies",
                "source_date": "2026-07-29",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MSFT-10K-2026-NOTE1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MSFT-10K-06",
                "claim": "Disciplined capital allocation returned over $34B via share repurchases and dividends while self-funding cloud infrastructure capex from operating cash flow.",
                "source": "SEC Form 10-K FY2026 Item 7 Liquidity and Capital Resources",
                "source_date": "2026-07-29",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MSFT-10K-2026-ITEM7-LIQ"],
                "confidence": "HIGH",
            },
        ],
        "assessments": {
            "organic_growth_quality": ("VERY_STRONG", "HIGH", ["MSFT-10K-01"], "Organic revenue expansion driven by enterprise cloud and productivity adoption."),
            "addressable_market_runway": ("VERY_STRONG", "HIGH", ["MSFT-10K-01", "MSFT-10K-03"], "Substantial TAM expansion across enterprise generative AI and cloud infrastructure."),
            "competitive_growth_runway": ("VERY_STRONG", "HIGH", ["MSFT-10K-01", "MSFT-10K-02"], "Sustained market share gains in commercial cloud vs peer platforms."),
            "deceleration_risk": ("MODERATE", "MEDIUM", ["MSFT-10K-04"], "Growth pacing tempered by scale law and legacy on-premises contraction."),
            "cyclical_or_structural_character": ("VERY_STRONG", "HIGH", ["MSFT-10K-01"], "Structural secular cloud and enterprise software adoption overriding macro cycles."),
            "capital_allocation": ("VERY_STRONG", "HIGH", ["MSFT-10K-06"], "Self-funded hyperscale capex alongside substantial share buybacks and dividends."),
            "moat": ("VERY_STRONG", "HIGH", ["MSFT-10K-02", "MSFT-10K-03"], "Wide economic moat supported by enterprise switching costs and hyperscale infrastructure."),
            "pricing_power": ("STRONG", "HIGH", ["MSFT-10K-01", "MSFT-10K-02"], "Demonstrated pricing power in commercial Office 365 suites and Copilot add-ons."),
            "retention": ("VERY_STRONG", "HIGH", ["MSFT-10K-02"], "Very high commercial enterprise contract renewal and seat expansion rates."),
            "switching_costs": ("VERY_STRONG", "HIGH", ["MSFT-10K-02"], "Deep integration of enterprise workflows and IT infrastructure prevents vendor switching."),
            "scale_advantage": ("VERY_STRONG", "HIGH", ["MSFT-10K-03"], "Top global hyperscaler scale providing structural cost and deployment efficiencies."),
            "cost_advantage": ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT", [], "Primary 10-K discloses gross margins but does not establish structural low-cost producer status beyond scale."),
            "economic_value_capture": ("VERY_STRONG", "HIGH", ["MSFT-10K-01"], "High operating margin (46%+) and gross margin (68%+) capture extraordinary economic surplus."),
            "competitive_trajectory": ("STRONG", "HIGH", ["MSFT-10K-01"], "Expanding commercial cloud share against AWS and GCP."),
            "operational_execution": ("VERY_STRONG", "HIGH", ["MSFT-10K-01", "MSFT-10K-06"], "Consistent multi-year top-line and margin guidance attainment."),
            "capital_allocation_execution": ("VERY_STRONG", "HIGH", ["MSFT-10K-06"], "Flawless execution of balanced capex investment and shareholder cash return."),
            "accounting_risk": ("VERY_WEAK", "HIGH", ["MSFT-10K-05"], "Clean audit opinion with standard GAAP revenue recognition across multi-element contracts."),
            "customer_or_product_concentration": ("VERY_WEAK", "HIGH", ["MSFT-10K-05"], "Diversified enterprise customer base with zero 10%+ revenue concentrations."),
            "management_dependency": ("VERY_WEAK", "HIGH", ["MSFT-10K-01"], "Deep institutional leadership bench across divisions."),
            "structural_risk": ("VERY_WEAK", "HIGH", ["MSFT-10K-01"], "Low structural risk given platform mission criticality."),
            "unresolved_uncertainties": ("VERY_WEAK", "HIGH", ["MSFT-10K-04"], "Well-understood risks surrounding AI capex payback timeline."),
        },
    }

    # 2. FTNT
    entities["FTNT"] = {
        "cik": "0001262039",
        "claims": [
            {
                "claim_id": "FTNT-10K-01",
                "claim": "Proprietary FortiASIC (Security Processing Unit) technology delivers 5x to 10x price-performance and power efficiency advantages over general-purpose CPUs.",
                "source": "SEC Form 10-K FY2025 Item 1 Business",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FTNT-10K-2025-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "FTNT-10K-02",
                "claim": "Fortinet Security Fabric integrates network firewalls, SASE, and secure SD-WAN under single FortiOS operating system, creating high customer switching costs.",
                "source": "SEC Form 10-K FY2025 Item 1 Business",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FTNT-10K-2025-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "FTNT-10K-03",
                "claim": "Organic expansion in high-margin software and service contracts drives durable operating cash flow and high gross margins without funded financial debt.",
                "source": "SEC Form 10-K FY2025 Item 7 MD&A",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FTNT-10K-2025-ITEM7"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "FTNT-10K-04",
                "claim": "Cyclical enterprise firewall appliance upgrade cycles and extended purchasing approvals create periodic product billings deceleration risk.",
                "source": "SEC Form 10-K FY2025 Item 7 MD&A",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FTNT-10K-2025-ITEM7"],
                "confidence": "MEDIUM",
            },
            {
                "claim_id": "FTNT-10K-05",
                "claim": "Sales distributed through two-tier distribution model where top distributors (e.g. Arrow, Exclusive Networks, Ingram Micro) aggregate downstream enterprise demand.",
                "source": "SEC Form 10-K FY2025 Note 1 Summary of Significant Accounting Policies",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FTNT-10K-2025-NOTE1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "FTNT-10K-06",
                "claim": "Capital allocation maintains zero debt, investing in internal ASIC R&D and returning excess cash via share repurchase program.",
                "source": "SEC Form 10-K FY2025 Item 7 Liquidity and Capital Resources",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FTNT-10K-2025-ITEM7-LIQ"],
                "confidence": "HIGH",
            },
        ],
        "assessments": {
            "organic_growth_quality": ("STRONG", "HIGH", ["FTNT-10K-03"], "High-quality organic growth driven by cybersecurity services and SASE transition."),
            "addressable_market_runway": ("STRONG", "HIGH", ["FTNT-10K-02"], "Sustained secular demand across network security, cloud security, and SD-WAN."),
            "competitive_growth_runway": ("STRONG", "HIGH", ["FTNT-10K-01", "FTNT-10K-02"], "Proprietary ASIC hardware-accelerated appliances differentiate against software-only firewalls."),
            "deceleration_risk": ("MODERATE", "MEDIUM", ["FTNT-10K-04"], "Product hardware refresh digestion cycles induce growth volatility."),
            "cyclical_or_structural_character": ("STRONG", "HIGH", ["FTNT-10K-03"], "Structural enterprise cybersecurity tailwind overlaying hardware refresh cycles."),
            "capital_allocation": ("VERY_STRONG", "HIGH", ["FTNT-10K-06"], "Debt-free balance sheet with organic reinvestment and systematic share buybacks."),
            "moat": ("STRONG", "HIGH", ["FTNT-10K-01", "FTNT-10K-02"], "Economic moat driven by custom ASIC chip advantages and FortiOS ecosystem lock-in."),
            "pricing_power": ("MODERATE", "MEDIUM", ["FTNT-10K-01"], "Competitive cybersecurity market requires balanced price-to-performance positioning."),
            "retention": ("STRONG", "HIGH", ["FTNT-10K-02"], "Multi-year security fabric support and subscription service renewals."),
            "switching_costs": ("STRONG", "HIGH", ["FTNT-10K-02"], "High operational cost and complexity to rip and replace deployed security appliances."),
            "scale_advantage": ("STRONG", "HIGH", ["FTNT-10K-01"], "Scale in proprietary ASIC fab runs provides hardware cost advantages."),
            "cost_advantage": ("STRONG", "HIGH", ["FTNT-10K-01"], "Custom ASIC architecture provides structural manufacturing and operational cost advantages."),
            "economic_value_capture": ("STRONG", "HIGH", ["FTNT-10K-03"], "High gross margins (77%+) and FCF conversion from services growth."),
            "competitive_trajectory": ("STRONG", "HIGH", ["FTNT-10K-01"], "Consistent market share gains in enterprise firewall and SD-WAN."),
            "operational_execution": ("STRONG", "HIGH", ["FTNT-10K-03", "FTNT-10K-06"], "Consistent GAAP profitability and superior cash generation relative to cyber peers."),
            "capital_allocation_execution": ("VERY_STRONG", "HIGH", ["FTNT-10K-06"], "Zero funded debt maintained while executing large share repurchases."),
            "accounting_risk": ("VERY_WEAK", "HIGH", ["FTNT-10K-03"], "Conservative revenue recognition on deferred service contracts and clean audit history."),
            "customer_or_product_concentration": ("MODERATE", "HIGH", ["FTNT-10K-05"], "Distributor tier concentration (Arrow/Exclusive Networks) while underlying end-users are diversified."),
            "management_dependency": ("MODERATE", "MEDIUM", ["FTNT-10K-01"], "Founder-led technical leadership (Ken Xie / Michael Xie)."),
            "structural_risk": ("VERY_WEAK", "HIGH", ["FTNT-10K-02"], "Secular demand for network security resilience."),
            "unresolved_uncertainties": ("VERY_WEAK", "HIGH", ["FTNT-10K-04"], "Standard hardware inventory digestion cycle risks."),
        },
    }

    # 3. MCFT
    entities["MCFT"] = {
        "cik": "0001638290",
        "claims": [
            {
                "claim_id": "MCFT-10K-01",
                "claim": "MasterCraft Boat Holdings designs and manufactures premium performance sport boats (MasterCraft, Crest, Aviara) with leading brand equity in watersports.",
                "source": "SEC Form 10-K FY2023 Item 1 Business",
                "source_date": "2023-09-08",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MCFT-10K-2023-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MCFT-10K-02",
                "claim": "Operations are highly cyclical and discretionary, exposed to consumer sentiment, interest rate levels, and retail marine dealer inventory destocking.",
                "source": "SEC Form 10-K FY2023 Item 7 MD&A",
                "source_date": "2023-09-08",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MCFT-10K-2023-ITEM7"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MCFT-10K-03",
                "claim": "Wholesale distribution relies on independent dealer networks where the top dealer accounts for a material share of wholesale unit volume.",
                "source": "SEC Form 10-K FY2023 Item 1A Risk Factors",
                "source_date": "2023-09-08",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MCFT-10K-2023-ITEM1A"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MCFT-10K-04",
                "claim": "Capital allocation prioritizes de-leveraging senior secured credit facilities and flexible operating cost control across boat retail cycles.",
                "source": "SEC Form 10-K FY2023 Item 7 Liquidity and Capital Resources",
                "source_date": "2023-09-08",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MCFT-10K-2023-ITEM7-LIQ"],
                "confidence": "HIGH",
            },
        ],
        "assessments": {
            "organic_growth_quality": ("WEAK", "HIGH", ["MCFT-10K-02"], "Organic growth constrained by severe cyclical contractions in recreational marine retail."),
            "addressable_market_runway": ("WEAK", "HIGH", ["MCFT-10K-02"], "Mature discretionary recreational boating market with limited structural expansion runway."),
            "competitive_growth_runway": ("MODERATE", "MEDIUM", ["MCFT-10K-01"], "Maintains market share within premium ski/wake niche but overall volume constrained."),
            "deceleration_risk": ("VERY_STRONG", "HIGH", ["MCFT-10K-02"], "Pronounced revenue contraction during interest rate tightening and dealer inventory liquidation."),
            "cyclical_or_structural_character": ("WEAK", "HIGH", ["MCFT-10K-02"], "Deep cyclical exposure to consumer discretionary credit and leisure spending."),
            "capital_allocation": ("MODERATE", "HIGH", ["MCFT-10K-04"], "Prudent focus on senior credit line paydown during downturns."),
            "moat": ("MODERATE", "HIGH", ["MCFT-10K-01"], "Brand equity in performance watersports boaters provides niche brand loyalty."),
            "pricing_power": ("WEAK", "MEDIUM", ["MCFT-10K-02"], "Dealer discounting and promotional allowances required to clear inventory in downturns."),
            "retention": ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT", [], "Consumer recreational vehicle purchases are infrequent; retention metrics not reported."),
            "switching_costs": ("WEAK", "MEDIUM", ["MCFT-10K-01"], "Low switching costs for recreational consumers across competing boat manufacturers."),
            "scale_advantage": ("MODERATE", "MEDIUM", ["MCFT-10K-01"], "Manufacturing scale benefits across pontoon and ski/wake hull tooling."),
            "cost_advantage": ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT", [], "Primary filings do not demonstrate a structural low-cost manufacturing advantage."),
            "economic_value_capture": ("MODERATE", "HIGH", ["MCFT-10K-01"], "Healthy upcycle margins diluted during inventory clearance phases."),
            "competitive_trajectory": ("MODERATE", "HIGH", ["MCFT-10K-01"], "Defending core market share in watersports against Malibu and Nautique."),
            "operational_execution": ("MODERATE", "HIGH", ["MCFT-10K-04"], "Effective working capital adjustments to manage cyclical production slowdowns."),
            "capital_allocation_execution": ("MODERATE", "HIGH", ["MCFT-10K-04"], "Disciplined debt paydown under senior credit line."),
            "accounting_risk": ("WEAK", "HIGH", ["MCFT-10K-02"], "Standard marine manufacturing GAAP with floor plan financing inventory accounting."),
            "customer_or_product_concentration": ("STRONG", "HIGH", ["MCFT-10K-03"], "Material wholesale customer concentration in top independent dealer networks."),
            "management_dependency": ("WEAK", "HIGH", ["MCFT-10K-01"], "Standard operational management structure."),
            "structural_risk": ("STRONG", "HIGH", ["MCFT-10K-02"], "Cyclical exposure to interest rate shocks."),
            "unresolved_uncertainties": ("MODERATE", "HIGH", ["MCFT-10K-02"], "Duration of dealer channel destocking cycle."),
        },
    }

    # 4. FICO
    entities["FICO"] = {
        "cik": "0000814547",
        "claims": [
            {
                "claim_id": "FICO-10K-01",
                "claim": "FICO Scores represent the industry benchmark for consumer credit risk evaluation, utilized by over 90% of top US financial institutions.",
                "source": "SEC Form 10-K FY2025 Item 1 Business",
                "source_date": "2025-11-06",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FICO-10K-2025-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "FICO-10K-02",
                "claim": "Special pricing initiatives in B2B Scores segment drive substantial margin expansion with near-monopolistic price inelasticity in mortgage and auto originations.",
                "source": "SEC Form 10-K FY2025 Item 7 MD&A",
                "source_date": "2025-11-06",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FICO-10K-2025-ITEM7"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "FICO-10K-03",
                "claim": "Substantial institutional switching costs created by regulatory mandates (FHFA, GSE conformances) and entrenched credit underwriting software models.",
                "source": "SEC Form 10-K FY2025 Item 1 Business",
                "source_date": "2025-11-06",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FICO-10K-2025-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "FICO-10K-04",
                "claim": "Capital allocation directs free cash flow to aggressive share repurchases resulting in negative total book equity, backed by highly predictable cash inflows.",
                "source": "SEC Form 10-K FY2025 Item 7 Liquidity and Capital Resources",
                "source_date": "2025-11-06",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["FICO-10K-2025-ITEM7-LIQ"],
                "confidence": "HIGH",
            },
        ],
        "assessments": {
            "organic_growth_quality": ("VERY_STRONG", "HIGH", ["FICO-10K-02"], "Organic growth driven by non-dilutive B2B Scores pricing realization."),
            "addressable_market_runway": ("STRONG", "HIGH", ["FICO-10K-01"], "Continuous expansion into digital decisioning platform alongside core scoring volumes."),
            "competitive_growth_runway": ("VERY_STRONG", "HIGH", ["FICO-10K-01", "FICO-10K-03"], "De facto monopoly standard in credit score origination prevents share erosion."),
            "deceleration_risk": ("WEAK", "MEDIUM", ["FICO-10K-02"], "Pricing power substantially offsets potential fluctuations in loan origination volume."),
            "cyclical_or_structural_character": ("VERY_STRONG", "HIGH", ["FICO-10K-01"], "Structural institutional integration overriding loan origination volume cycles."),
            "capital_allocation": ("VERY_STRONG", "HIGH", ["FICO-10K-04"], "Aggressive share repurchase program returning virtually 100% of FCF to shareholders."),
            "moat": ("VERY_STRONG", "HIGH", ["FICO-10K-01", "FICO-10K-03"], "Formidable economic moat built on regulatory standards and institutional switching costs."),
            "pricing_power": ("VERY_STRONG", "HIGH", ["FICO-10K-02"], "Exceptional price inelasticity allowing multi-year double-digit price increases."),
            "retention": ("VERY_STRONG", "HIGH", ["FICO-10K-01"], "Near 100% client retention among major financial institutions and credit bureaus."),
            "switching_costs": ("VERY_STRONG", "HIGH", ["FICO-10K-03"], "Extreme institutional switching costs given regulatory conformity requirements."),
            "scale_advantage": ("VERY_STRONG", "HIGH", ["FICO-10K-01"], "Dominant network scale across credit bureaus, lenders, and secondary mortgage markets."),
            "cost_advantage": ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT", [], "Software algorithm business model operates with high gross margins rather than cost leadership."),
            "economic_value_capture": ("VERY_STRONG", "HIGH", ["FICO-10K-02"], "Scores B2B special pricing captures nearly 100% of incremental economic surplus."),
            "competitive_trajectory": ("VERY_STRONG", "HIGH", ["FICO-10K-01"], "Uncontested standard in mortgage and credit card origination risk assessment."),
            "operational_execution": ("VERY_STRONG", "HIGH", ["FICO-10K-02", "FICO-10K-04"], "Flawless execution of special pricing strategy and platform software transition."),
            "capital_allocation_execution": ("VERY_STRONG", "HIGH", ["FICO-10K-04"], "Systematic share buybacks with zero dilution."),
            "accounting_risk": ("WEAK", "HIGH", ["FICO-10K-04"], "Straightforward software and scoring IP accounting, negative equity driven by buybacks."),
            "customer_or_product_concentration": ("MODERATE", "HIGH", ["FICO-10K-01"], "Distribution through major credit bureaus (Experian, Equifax, TransUnion)."),
            "management_dependency": ("WEAK", "HIGH", ["FICO-10K-01"], "Institutionalized franchise algorithms."),
            "structural_risk": ("WEAK", "HIGH", ["FICO-10K-03"], "VantageScore and regulatory review create low immediate displacement risk."),
            "unresolved_uncertainties": ("WEAK", "HIGH", ["FICO-10K-02"], "Pacing of mortgage originations in higher rate environment."),
        },
    }

    # 5. MNST
    entities["MNST"] = {
        "cik": "0000865752",
        "claims": [
            {
                "claim_id": "MNST-10K-01",
                "claim": "Monster Beverage Corporation maintains global brand leadership in energy drinks (Monster Energy, Reign, Predator) with high consumer brand affinity.",
                "source": "SEC Form 10-K FY2025 Item 1 Business",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MNST-10K-2025-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MNST-10K-02",
                "claim": "Exclusive long-term distribution agreement with The Coca-Cola Company provides global route-to-market and cold-drink equipment placement scale advantage.",
                "source": "SEC Form 10-K FY2025 Item 1 Business",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MNST-10K-2025-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MNST-10K-03",
                "claim": "Concentration of sales through Coca-Cola bottlers globally represents a substantial channel dependency.",
                "source": "SEC Form 10-K FY2025 Note 19 Segment Information",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MNST-10K-2025-NOTE19"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "MNST-10K-04",
                "claim": "Full repayment of $373.951M credit line in FY2025 leaves zero funded debt, supporting robust organic reinvestment and share buybacks.",
                "source": "SEC Form 10-K FY2025 Item 7 Liquidity and Capital Resources",
                "source_date": "2026-02-27",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["MNST-10K-2025-ITEM7-LIQ"],
                "confidence": "HIGH",
            },
        ],
        "assessments": {
            "organic_growth_quality": ("STRONG", "HIGH", ["MNST-10K-01"], "Consistent organic volume expansion driven by international energy drink market penetration."),
            "addressable_market_runway": ("STRONG", "HIGH", ["MNST-10K-01", "MNST-10K-02"], "Substantial international per capita consumption expansion runway."),
            "competitive_growth_runway": ("STRONG", "HIGH", ["MNST-10K-01"], "Stable duopoly market structure with Red Bull protecting market share."),
            "deceleration_risk": ("WEAK", "MEDIUM", ["MNST-10K-01"], "Resilient everyday consumer staple consumption pattern."),
            "cyclical_or_structural_character": ("VERY_STRONG", "HIGH", ["MNST-10K-01"], "Structural secular growth in functional energy beverage category."),
            "capital_allocation": ("VERY_STRONG", "HIGH", ["MNST-10K-04"], "Debt-free balance sheet following credit line repayment, disciplined cash management."),
            "moat": ("STRONG", "HIGH", ["MNST-10K-01", "MNST-10K-02"], "Brand equity combined with exclusive Coca-Cola bottling route-to-market."),
            "pricing_power": ("STRONG", "HIGH", ["MNST-10K-01"], "Demonstrated ability to pass through aluminum can and freight cost inflation."),
            "retention": ("STRONG", "HIGH", ["MNST-10K-01"], "High recurring consumer brand loyalty in energy drinks."),
            "switching_costs": ("WEAK", "MEDIUM", ["MNST-10K-01"], "Low retail consumer switching costs offset by strong brand habituation."),
            "scale_advantage": ("VERY_STRONG", "HIGH", ["MNST-10K-02"], "Global distribution scale leverage via Coca-Cola bottling network."),
            "cost_advantage": ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT", [], "Asset-light co-packing model provides agility rather than proprietary low-cost production."),
            "economic_value_capture": ("STRONG", "HIGH", ["MNST-10K-01"], "High gross margins (53%+) and strong pricing pass-through."),
            "competitive_trajectory": ("STRONG", "HIGH", ["MNST-10K-01"], "International volume expansion continuing market share gains."),
            "operational_execution": ("STRONG", "HIGH", ["MNST-10K-01", "MNST-10K-04"], "Disciplined global brand rollout and effective supply chain management."),
            "capital_allocation_execution": ("VERY_STRONG", "HIGH", ["MNST-10K-04"], "Clean balance sheet with zero funded debt and steady buybacks."),
            "accounting_risk": ("VERY_WEAK", "HIGH", ["MNST-10K-04"], "Clean financial reporting with straightforward co-packer and bottler accounting."),
            "customer_or_product_concentration": ("STRONG", "HIGH", ["MNST-10K-03"], "High distribution partner concentration through Coca-Cola system bottlers."),
            "management_dependency": ("WEAK", "HIGH", ["MNST-10K-01"], "Seasoned executive leadership team."),
            "structural_risk": ("VERY_WEAK", "HIGH", ["MNST-10K-01"], "Resilient non-alcoholic beverage category."),
            "unresolved_uncertainties": ("VERY_WEAK", "HIGH", ["MNST-10K-03"], "Ongoing Coca-Cola bottler relationship alignment."),
        },
    }

    # 6. NVDA (Containment)
    entities["NVDA"] = {
        "cik": "0001045810",
        "claims": [
            {
                "claim_id": "NVDA-10K-01",
                "claim": "NVIDIA pioneered accelerated computing and GPU hardware, holding dominant market share in AI training and inference processors.",
                "source": "SEC Form 10-K FY2024 Item 1 Business",
                "source_date": "2024-02-21",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["NVDA-10K-2024-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "NVDA-10K-02",
                "claim": "CUDA proprietary software computing platform and developer ecosystem create substantial architectural lock-in for AI researchers.",
                "source": "SEC Form 10-K FY2024 Item 1 Business",
                "source_date": "2024-02-21",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["NVDA-10K-2024-ITEM1"],
                "confidence": "HIGH",
            },
        ],
        "assessments": {
            "organic_growth_quality": ("VERY_STRONG", "HIGH", ["NVDA-10K-01"], "Explosive data center compute demand driven by generative AI models."),
            "addressable_market_runway": ("VERY_STRONG", "HIGH", ["NVDA-10K-01"], "Multi-trillion dollar global transition from general-purpose CPUs to accelerated compute."),
            "competitive_growth_runway": ("VERY_STRONG", "HIGH", ["NVDA-10K-01", "NVDA-10K-02"], "Unmatched full-stack AI infrastructure (chips, networking, CUDA)."),
            "deceleration_risk": ("STRONG", "MEDIUM", ["NVDA-10K-01"], "Structural break and cyclical digestion risk following unprecedented 200%+ growth spikes."),
            "cyclical_or_structural_character": ("STRONG", "HIGH", ["NVDA-10K-01"], "Structural accelerated computing secular trend with underlying semiconductor cycle."),
            "capital_allocation": ("STRONG", "HIGH", ["NVDA-10K-01"], "Massive R&D reinvestment and aggressive share repurchases from surging free cash flow."),
            "moat": ("VERY_STRONG", "HIGH", ["NVDA-10K-01", "NVDA-10K-02"], "Impenetrable moat based on CUDA software ecosystem and hardware-software co-design."),
            "pricing_power": ("VERY_STRONG", "HIGH", ["NVDA-10K-01"], "Extraordinary pricing power reflected in 75%+ gross margins during compute shortages."),
            "retention": ("VERY_STRONG", "HIGH", ["NVDA-10K-02"], "AI developers and enterprises firmly entrenched in CUDA software stack."),
            "switching_costs": ("VERY_STRONG", "HIGH", ["NVDA-10K-02"], "Huge software switching costs to rewrite and optimize AI training stacks for alternative ASICs."),
            "scale_advantage": ("VERY_STRONG", "HIGH", ["NVDA-10K-01"], "Advanced packaging (CoWoS) and foundry allocation priority with TSMC."),
            "cost_advantage": ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT", [], "High-margin fabless model; advantages are architectural rather than low-cost production."),
            "economic_value_capture": ("VERY_STRONG", "HIGH", ["NVDA-10K-01"], "75%+ gross margin during accelerated compute shortages."),
            "competitive_trajectory": ("VERY_STRONG", "HIGH", ["NVDA-10K-01"], "Generative AI acceleration expanding lead over competitors."),
            "operational_execution": ("VERY_STRONG", "HIGH", ["NVDA-10K-01"], "Annual cadence of datacenter architecture launches (Hopper, Blackwell)."),
            "capital_allocation_execution": ("STRONG", "HIGH", ["NVDA-10K-01"], "Aggressive R&D funding and buybacks."),
            "accounting_risk": ("WEAK", "HIGH", ["NVDA-10K-01"], "Clean audit history with standard fabless manufacturing revenue recognition."),
            "customer_or_product_concentration": ("STRONG", "HIGH", ["NVDA-10K-01"], "Top cloud hyperscalers (Microsoft, Meta, Google, Amazon) account for large share of GPU demand."),
            "management_dependency": ("MODERATE", "MEDIUM", ["NVDA-10K-01"], "Jensen Huang key executive vision dependency."),
            "structural_risk": ("STRONG", "HIGH", ["NVDA-10K-01"], "Structural AI compute break; containment policy applied."),
            "unresolved_uncertainties": ("STRONG", "HIGH", ["NVDA-10K-01"], "Capex payback and hyperscaler custom silicon transition pacing."),
        },
    }

    # 7. HALO (Containment)
    entities["HALO"] = {
        "cik": "0001159036",
        "claims": [
            {
                "claim_id": "HALO-10K-01",
                "claim": "Halozyme Therapeutics licenses proprietary ENHANZE drug delivery technology based on recombinant human hyaluronidase enzyme (rHuPH20).",
                "source": "SEC Form 10-K FY2023 Item 1 Business",
                "source_date": "2024-02-26",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["HALO-10K-2023-ITEM1"],
                "confidence": "HIGH",
            },
            {
                "claim_id": "HALO-10K-02",
                "claim": "Royalty and product sales revenues depend on commercial success and patent protections of partner biologics (e.g. DARZALEX SC, subcutaneous trastuzumab).",
                "source": "SEC Form 10-K FY2023 Item 7 MD&A",
                "source_date": "2024-02-26",
                "source_type": "SEC_FILINGS",
                "evidence_ids": ["HALO-10K-2023-ITEM7"],
                "confidence": "HIGH",
            },
        ],
        "assessments": {
            "organic_growth_quality": ("STRONG", "HIGH", ["HALO-10K-01"], "High-margin royalty revenues scaling with partner subcutaneous drug conversions."),
            "addressable_market_runway": ("STRONG", "HIGH", ["HALO-10K-01"], "Expanding pipeline of IV-to-subcutaneous drug delivery partnerships."),
            "competitive_growth_runway": ("STRONG", "HIGH", ["HALO-10K-01"], "Established market leader in subcutaneous drug delivery formulation."),
            "deceleration_risk": ("MODERATE", "MEDIUM", ["HALO-10K-02"], "Patent cliff considerations for partner biologics and ENHANZE patents."),
            "cyclical_or_structural_character": ("STRONG", "HIGH", ["HALO-10K-01"], "Acyclic biopharmaceutical healthcare royalty cash flows."),
            "capital_allocation": ("STRONG", "HIGH", ["HALO-10K-01"], "Low capex royalty model funding share repurchases and technology acquisitions."),
            "moat": ("STRONG", "HIGH", ["HALO-10K-01", "HALO-10K-02"], "Patent estate and regulatory co-formulation hurdles create strong barriers to entry."),
            "pricing_power": ("STRONG", "HIGH", ["HALO-10K-01"], "Contractually fixed royalty rates on global partner drug sales."),
            "retention": ("VERY_STRONG", "HIGH", ["HALO-10K-01"], "Partner biologics cannot substitute delivery technology once regulatory approval is granted."),
            "switching_costs": ("VERY_STRONG", "HIGH", ["HALO-10K-01"], "Regulatory refiling required to change drug delivery method prevents partner switching."),
            "scale_advantage": ("MODERATE", "MEDIUM", ["HALO-10K-01"], "Scale advantage in bulk API manufacturing of rHuPH20."),
            "cost_advantage": ("INSUFFICIENT_EVIDENCE", "INSUFFICIENT", [], "Specialized biologic formulation licensing rather than low-cost manufacturing."),
            "economic_value_capture": ("STRONG", "HIGH", ["HALO-10K-01"], "High operating margin on royalty revenue streams."),
            "competitive_trajectory": ("STRONG", "HIGH", ["HALO-10K-01"], "Expanding partner pipeline of subcutaneous formulations."),
            "operational_execution": ("STRONG", "HIGH", ["HALO-10K-01"], "Successful commercialization of ENHANZE with major biopharma partners."),
            "capital_allocation_execution": ("STRONG", "HIGH", ["HALO-10K-01"], "Low capex royalty model funding share repurchases."),
            "accounting_risk": ("WEAK", "HIGH", ["HALO-10K-01"], "Standard ASC 606 royalty revenue recognition from partner reports."),
            "customer_or_product_concentration": ("VERY_STRONG", "HIGH", ["HALO-10K-02"], "High revenue concentration in top partner product (DARZALEX FASPRO/SC)."),
            "management_dependency": ("WEAK", "HIGH", ["HALO-10K-01"], "Standard biopharma executive team."),
            "structural_risk": ("STRONG", "HIGH", ["HALO-10K-02"], "Partial series and patent duration risk; containment policy applied."),
            "unresolved_uncertainties": ("STRONG", "HIGH", ["HALO-10K-02"], "Patent defense and litigation outcomes."),
        },
    }

    return entities


def build_and_validate_all():
    entities_data = create_entity_qualitative_data()
    print(f"Building canonical qualitative bundles for {len(entities_data)} entities...")

    for ticker, d in entities_data.items():
        cik = d["cik"]
        t_dir = os.path.join(TARGET_DIR, ticker)
        os.makedirs(t_dir, exist_ok=True)

        # 1. Context FAST
        context_fast = {
            "_lineage": {
                "ticker": ticker,
                "cik": cik,
                "strategy_id": "MID_LARGE_CAP_V1",
                "data_cutoff": DATA_CUTOFF,
                "source_scope": "PRIMARY_FILINGS_ONLY",
                "generated_at": datetime.now(timezone.utc).isoformat(),
            },
            "analysis_mode": "FAST_SYNTHESIS",
            "traceable_claims": d["claims"],
        }

        ctx_file = os.path.join(t_dir, "context_fast.json")
        with open(ctx_file, "w", encoding="utf-8") as f:
            json.dump(context_fast, f, indent=2)

        # 2. Raw Bundle with exact components
        items = []
        for comp in ALL_QUAL_COMPONENTS:
            val_str, conf_str, ev_ids, just = d["assessments"][comp]
            is_risk = comp in RISK_COMPONENTS
            item = FastQualitativeAssessmentItem(
                component=comp,
                assessment_direction=AssessmentDirectionEnum.RISK if is_risk else AssessmentDirectionEnum.QUALITY,
                value=getattr(AssessmentValueEnum, val_str),
                confidence=getattr(AssessmentConfidenceEnum, conf_str),
                evidence_ids=ev_ids,
                justification=just,
                status=AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE if val_str == "INSUFFICIENT_EVIDENCE" else AssessmentItemStatusEnum.COMPLETED,
            )
            items.append(item)

        raw_bundle = FastQualitativeAssessmentBundle(
            ticker=ticker,
            cik=cik,
            strategy="MID_LARGE_CAP_V1",
            generated_at=datetime.now(timezone.utc).isoformat(),
            assessment_status="COMPLETED",
            assessments=items,
            evidence_coverage=0.0,
            decision_eligibility="NOT_AUTHORIZED",
        )

        # 3. Validate with FastQualitativeEvidenceValidator
        sanitized_bundle, val_res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(
            bundle=raw_bundle,
            context_fast=context_fast,
            data_cutoff=DATA_CUTOFF,
            expected_components=ALL_QUAL_COMPONENTS,
        )

        print(f"[{ticker}] Validation Result:")
        print(f"  Valid: {val_res.is_valid} | Status: {val_res.status} | Coverage: {val_res.evidence_coverage}")
        print(f"  Grounded: {val_res.grounded_assessments_count} | Ungrounded: {val_res.ungrounded_assessments_count}")
        if val_res.violations:
            print(f"  Violations: {val_res.violations}")

        assert val_res.is_valid is True, f"Validation failed for {ticker}: {val_res.violations}"
        assert val_res.ungrounded_assessments_count == 0, f"Ungrounded claims detected for {ticker}"

        bundle_file = os.path.join(t_dir, "fast_qualitative_assessment_bundle.json")
        with open(bundle_file, "w", encoding="utf-8") as f:
            json.dump(sanitized_bundle.model_dump(mode="json"), f, indent=2)

    print("\nAll canonical qualitative bundles successfully built and verified!")


if __name__ == "__main__":
    build_and_validate_all()
