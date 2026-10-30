"""Exceptions and validation report shared by every DEEP foundation module."""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Tuple


class DeepError(Exception):
    """Base class for DEEP foundation errors."""


class FailClosedError(DeepError):
    """A blocking validation issue was found; the artifact must not be used."""

    def __init__(self, message: str, codes: Tuple[str, ...] = ()):
        super().__init__(message)
        self.codes = codes


class IntegrityError(DeepError):
    """A hash, seal or lineage check failed."""


class Severity(str, Enum):
    BLOCKING = "BLOCKING"
    WARNING = "WARNING"


@dataclass(frozen=True)
class Issue:
    code: str
    severity: Severity
    path: str
    message: str


@dataclass
class ValidationReport:
    issues: List[Issue] = field(default_factory=list)

    def add(self, code: str, severity: Severity, path: str, message: str) -> None:
        self.issues.append(Issue(code, severity, path, message))

    def block(self, code: str, path: str, message: str) -> None:
        self.add(code, Severity.BLOCKING, path, message)

    def warn(self, code: str, path: str, message: str) -> None:
        self.add(code, Severity.WARNING, path, message)

    def extend(self, other: "ValidationReport") -> None:
        self.issues.extend(other.issues)

    @property
    def blocking(self) -> List[Issue]:
        return [i for i in self.issues if i.severity is Severity.BLOCKING]

    @property
    def warnings(self) -> List[Issue]:
        return [i for i in self.issues if i.severity is Severity.WARNING]

    @property
    def ok(self) -> bool:
        return not self.blocking

    def codes(self, severity: Severity = Severity.BLOCKING) -> List[str]:
        return [i.code for i in self.issues if i.severity is severity]

    def assert_ok(self) -> None:
        if not self.ok:
            codes = tuple(i.code for i in self.blocking)
            detail = "; ".join(f"{i.code} @ {i.path}: {i.message}" for i in self.blocking)
            raise FailClosedError(f"Blocking validation issues: {detail}", codes)
