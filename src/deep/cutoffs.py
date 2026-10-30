"""Explicit cutoffs and point-in-time boundary convention.

Convention (DRAFT, pending Direction approval): a document is available at a cutoff
date D only if its authoritative instant is <= D 23:59:59 UTC. Timestamps must carry an
explicit offset. This is deliberately conservative: a filing accepted after the US close
on D (which falls on D+1 in UTC) is NOT available at D.
"""

from datetime import date, datetime, time, timezone
from typing import List

from pydantic import BaseModel, ConfigDict, model_validator

from src.deep.errors import ValidationReport

CUTOFF_FIELDS = ("financial_cutoff", "filings_cutoff", "market_cutoff", "price_date")


class Cutoffs(BaseModel):
    """The four analytic dates. Retrieval and generation instants live on sources / artifacts."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    financial_cutoff: date
    filings_cutoff: date
    market_cutoff: date
    price_date: date

    @model_validator(mode="after")
    def _price_not_after_market_cutoff(self) -> "Cutoffs":
        if self.price_date > self.market_cutoff:
            raise ValueError("price_date cannot be later than market_cutoff")
        return self

    @property
    def latest(self) -> date:
        return max(getattr(self, f) for f in CUTOFF_FIELDS)


def cutoff_end_utc(d: date) -> datetime:
    return datetime.combine(d, time(23, 59, 59), tzinfo=timezone.utc)


def instant_within_cutoff(instant: datetime, cutoff: date) -> bool:
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return instant.astimezone(timezone.utc) <= cutoff_end_utc(cutoff)


def date_within_cutoff(d: date, cutoff: date) -> bool:
    return d <= cutoff


def check_generation_instant(cutoffs: Cutoffs, generated_at: datetime) -> ValidationReport:
    """generated_at must not precede the latest cutoff day (no artifact predates its own data)."""
    rep = ValidationReport()
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        rep.block("T-GENERATED-NAIVE", "generated_at", "generated_at must be timezone-aware")
        return rep
    if generated_at.astimezone(timezone.utc).date() < cutoffs.latest:
        rep.block(
            "T-GENERATED-BEFORE-CUTOFF",
            "generated_at",
            f"generated_at {generated_at.isoformat()} is earlier than latest cutoff {cutoffs.latest}",
        )
    return rep


def cutoffs_widened(child: Cutoffs, parent: Cutoffs) -> List[str]:
    """Names of cutoff fields where the child is LATER than the parent (information widening)."""
    return [f for f in CUTOFF_FIELDS if getattr(child, f) > getattr(parent, f)]
