from enum import Enum


class ConfidenceEnum(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class AvailabilityStatusEnum(str, Enum):
    REPORTED_VALUE = "REPORTED_VALUE"
    EXPLICIT_ZERO = "EXPLICIT_ZERO"
    NOT_REPORTED = "NOT_REPORTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNRESOLVED = "UNRESOLVED"

class HistoricalSeriesStatusEnum(str, Enum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INVALID_CONTRACT = "INVALID_CONTRACT"
    NOT_PROVIDED = "NOT_PROVIDED"


class FatalFlawStatusEnum(str, Enum):
    PRESENT = "PRESENT"
    NOT_PRESENT = "NOT_PRESENT"
    UNRESOLVED = "UNRESOLVED"
    NOT_ASSESSED = "NOT_ASSESSED"


