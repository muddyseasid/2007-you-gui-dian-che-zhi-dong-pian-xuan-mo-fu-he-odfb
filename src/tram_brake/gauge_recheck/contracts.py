from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class GaugeBatch:
    batch: str
    deviation: float


@dataclass(frozen=True)
class Recheck:
    ticket: str
    thickness: float
    instrument: str
    received: datetime
