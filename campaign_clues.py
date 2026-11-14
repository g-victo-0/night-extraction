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
REASONS = (
    "교대 이후 · 북문 · 복원한 봉인 일치",
    "반출 시각이 가장 늦은 기록",
    "봉인 끝자리가 가장 큰 기록",
)
SYMBOLS = ("달", "눈", "열쇠", "별")


def correct_shipment(index, reason):
    row = SHIPMENTS[index]
    return reason == 0 and row.minute > CUTOFF and row.gate == GATE and row.seal == SEAL
