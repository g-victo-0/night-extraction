"""A solvable paper trail, derived from account validity rather than a fixed answer slot."""
from dataclasses import dataclass
import random


SOURCE_NAMES = ("집행 대장", "거래처 카드", "정정 기록", "은행 사본")
SOURCE_LABELS = (("집행", "대장"), ("거래처", "카드"), ("정정", "기록"), ("은행", "사본"))
REASONS = (
    ("amount", "송금액이 집행 대장의 금액과 다르다."),
    ("approval", "변경 승인 전에 새 계좌로 송금했다."),
    ("duplicate", "같은 전표 번호로 두 번 송금했다."),
)


def clock(minutes):
    return "--" if minutes is None else f"{minutes // 60:02d}:{minutes % 60:02d}"


@dataclass(frozen=True)
class Transfer:
    reference: str
    vendor: str
    amount: int
    paid_at: int
    registered: str
    actual: str
    changed: str | None
    requested_at: int | None
    approved_at: int | None

    def valid_account(self):
        if self.changed and self.approved_at is not None and self.approved_at <= self.paid_at:
            return self.changed
        return self.registered


class LedgerCase:
    def __init__(self, seed=None):
        self.seed = seed if seed is not None else random.SystemRandom().randrange(2 ** 30)
        rng = random.Random(self.seed)
        vendors = rng.sample(["한결전기", "청림설비", "서림운송", "대원자재", "명진공사", "우림상사"], 3)
        accounts = [str(n) for n in rng.sample(range(1100, 9900), 5)]
        numbers = sorted(rng.sample(range(11, 90), 3))
        roles = ["unchanged", "approved", "premature"]
        rng.shuffle(roles)
        records = []
        for i, role in enumerate(roles):
            paid_at = 21 * 60 + (i + 1) * 10
            changed = accounts[3 if role == "approved" else 4] if role != "unchanged" else None
            approval = paid_at - 10 if role == "approved" else paid_at + 20 if role == "premature" else None
            records.append(Transfer(
                reference=f"T{numbers[i]}", vendor=vendors[i], amount=rng.choice([36, 42, 48, 56, 64, 72]),
                paid_at=paid_at, registered=accounts[i], actual=changed or accounts[i],
                changed=changed, requested_at=paid_at - 30 if changed else None, approved_at=approval))
        self.records = tuple(records)
        self.bank_order = list(range(3))
        rng.shuffle(self.bank_order)
        self.reasons = list(REASONS)
        rng.shuffle(self.reasons)
        # Every generated case has exactly one unsupported recipient account.
        assert len(self.anomalies()) == 1

    def anomalies(self):
        return [i for i, record in enumerate(self.records) if record.actual != record.valid_account()]

    def adjudicate(self, record_index, reason_index):
        record = self.records[record_index]
        return (self.reasons[reason_index][0] == "approval" and record.changed is not None
                and record.actual == record.changed and record.approved_at is not None
                and record.paid_at < record.approved_at and record.actual != record.valid_account())

    def source_note(self, source, bank_visible=False):
        if source == 0:
            return tuple(f"{r.reference} {r.vendor} · {r.amount}만원 · {clock(r.paid_at)}" for r in self.records)
        if source == 1:
            return tuple(f"{r.vendor} · 등록 계좌 {r.registered}" for r in self.records)
        if source == 2:
            return tuple(f"{r.vendor} · {r.changed} · 접수 {clock(r.requested_at)} / 승인 {clock(r.approved_at)}"
                         if r.changed else f"{r.vendor} · 계좌 변경 없음" for r in self.records)
        if bank_visible:
            return tuple(f"{self.records[i].reference} · {self.records[i].amount}만원 · 실계좌 {self.records[i].actual}"
                         for i in self.bank_order)
        return ("금액과 전표 번호는 보이지만 실수취계좌는 여백에 UV 잉크로 적혀 있다.",)

    def conclusion(self, selected):
        record = self.records[selected]
        return (
            f"{record.reference} · {record.vendor} · {record.amount}만원",
            f"송금 {clock(record.paid_at)} / 변경 승인 {clock(record.approved_at)}",
            f"송금 당시 유효 계좌는 {record.registered}, 실제 수취는 {record.actual}.",
            "접수된 변경을 승인된 것처럼 처리한 흔적이다.",
        )

    def ownership_note(self):
        record = self.records[self.anomalies()[0]]
        return (f"수취 계좌 {record.actual}의 실소유자는 대표 개인 회사다.",
                "거래처 명의와 다른 회사가 돈을 받았다.",
                "송금 조작과 연결할 정황이다. 원본 증거는 더 필요하다.")
