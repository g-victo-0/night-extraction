"""Clue data and deduction rules for the last two rooms."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Shipment:
    mark: str
    minute: int
    gate: str
    seal: int

    @property
    def clock(self):
        return f"{self.minute // 60:02}:{self.minute % 60:02}"


SHIPMENTS = (
    Shipment("달", 19 * 60 + 40, "북문", 4),
    Shipment("눈", 20 * 60 + 10, "동문", 4),
    Shipment("열쇠", 20 * 60 + 20, "북문", 7),
    Shipment("별", 20 * 60 + 10, "북문", 4),
)
CUTOFF = 20 * 60
GATE = "북문"
SEAL = 4
SYMBOLS = ("달", "눈", "열쇠", "별")


def matches_report(shipment):
    return shipment.minute > CUTOFF and shipment.gate == GATE and shipment.seal == SEAL


# Each column is a piece of testimony the player attaches to the selected record.
EVIDENCE_FIELDS = (
    ("교대 기준", ("교대 전", f"{CUTOFF // 60:02}:00 이후"), 1),
    ("열린 출입문", (GATE, "동문"), 0),
    ("봉인 끝자리", ("7", str(SEAL)), 1),
)


def correct_evidence(choices):
    return tuple(choices) == tuple(field[2] for field in EVIDENCE_FIELDS)
