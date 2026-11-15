"""Persistent evidence for the archive; documents can be reopened in the notebook."""
from dataclasses import dataclass


@dataclass
class ArchiveProgress:
    uv_owned: bool = False
    catalogue_read: bool = False
    uv_clue_read: bool = False
    north_code_found: bool = False
    bonus_record: bool = False
    guard_badge: bool = False


class Journal:
    def __init__(self):
        self.entries = {}

    def add(self, key, title, *paragraphs):
        self.entries[key] = (title, paragraphs)

    def __len__(self):
        return len(self.entries)

    def at(self, index):
        return list(self.entries.values())[index]


MAP_NOTE = (
    "제보한 회계 담당자입니다.",
    "남문을 등지고 왼편, 가장 가까운 책장.",
    "아랫칸의 낡은 책 두 권 사이에",
    "이 서고의 길을 접어 두었다.",
)
CATALOGUE = (
    "남동쪽 서가에는 같은 날의 자료 네 철이 있다.",
    "집행 대장에는 업체·금액·송금 시각을 적는다.",
    "거래처 카드와 정정 기록으로 유효 계좌를 확인한다.",
    "은행 사본은 실제로 돈을 받은 계좌를 보여준다.",
)
UV_CLUE = (
    "금액 합계는 맞춰 두었습니다. 계좌 변경 시점을 보세요.",
    "변경 접수와 승인은 다릅니다. 송금 당시의 계좌가 중요합니다.",
    "실계좌는 은행 사본 여백에 UV 잉크로 옮겼습니다.",
    "조작된 전표 봉투에 북문 개방표도 함께 숨겼습니다.",
)
NORTH_PASS = (
    "조작된 전표의 보관 봉투에서 개방표를 회수했다.",
    "승인번호 0719 · 복원실 방면 북문",
    "북문 단말 앞에서 E로 개방표를 제시한다.",
)
