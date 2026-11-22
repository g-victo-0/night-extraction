"""Rules and evidence for the second investigation, independent of rendering."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Transfer:
    time: str
    door: str
    clerk: str

    @property
    def label(self):
        return f"{self.time} · {self.door} · {self.clerk}"


TRANSFERS = (
    Transfer("21:10", "동쪽 문", "한 주임"),
    Transfer("21:10", "정비 통로", "윤 주임"),
    Transfer("21:20", "동쪽 문", "윤 주임"),
)
DEADLINE = 85.0


@dataclass
class SecondCase:
    target: int
    clues: set = field(default_factory=set)
    evidence: set = field(default_factory=set)
    elapsed: float = 0.0
    identified: bool = False
    recovered: bool = False
    checkpoint_wait: float | None = None

    @property
    def transfer(self):
        return TRANSFERS[self.target]

    @property
    def original_available(self):
        return not self.recovered

    def clue(self, key):
        value = getattr(self.transfer, key)
        return f"문서 회수 기록: {value}"

    def submit(self, index):
        if not {"time", "door"} <= self.clues:
            return False
        self.identified = index == self.target
        return self.identified

    @property
    def headline(self):
        if {"original", "signature"} <= self.evidence:
            return "비밀 거래와 지시자의 서명 확보"
        if "original" in self.evidence:
            return "비밀 거래 원본 확보"
        if {"copy", "signature"} <= self.evidence:
            return "사본과 별도 서명 기록 확보"
        return "반출 사본 확보 · 지시자 확인 보류"
