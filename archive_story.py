"""Persistent evidence for the archive; documents can be reopened in the notebook."""
from dataclasses import dataclass


@dataclass
class ArchiveProgress:
    uv_owned: bool = False
    catalogue_read: bool = False
    uv_clue_read: bool = False
    north_code_found: bool = False
    bonus_record: bool = False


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
    "길을 찾는 이에게.",
    "남문을 등지고 왼편, 가장 가까운 책장.",
    "아랫칸의 낡은 책 두 권 사이에",
    "이 서고의 길을 접어 두었다.",
)
CATALOGUE = (
    "청색 등표는 기부금, 녹색은 시설비 장부다.",
    "원본에는 원형 검인, 사본에는 사각 검인을 찍는다.",
    "장부의 상·하반기 표시는 표지 라벨에 적는다.",
)
UV_CLUE = (
    "북문 개방표는 기부금 장부에 옮겨 두었다.",
    "하반기 원본의 안쪽 덧장을 확인할 것.",
    "사본에는 개방표를 남기지 않았다.",
)
NORTH_PASS = (
    "기부금 장부의 덧장에서 북문 개방표를 찾았다.",
    "승인번호 0719 · 복원실 방면 북문",
    "북문 단말 앞에서 E로 개방표를 제시한다.",
)
BONUS_RECORD = (
    "재단의 기부금 지급액과 실제 입금액이 다르다.",
    "차액은 대표 개인 회사의 계좌로 넘어갔다.",
    "이 사본만으로는 부족하다. 원본 증거를 더 찾아야 한다.",
)
BOOKS = (
    {"period": "상반기", "stamp": "○", "color": "청색"},
    {"period": "하반기", "stamp": "○", "color": "녹색"},
    {"period": "하반기", "stamp": "□", "color": "청색"},
    {"period": "하반기", "stamp": "○", "color": "청색"},
)
CORRECT_BOOK = 3
