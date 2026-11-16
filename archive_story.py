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
    "북서쪽 정리표에 송금 전표의 거래처 조각이 끼워져 있다.",
    "남동쪽 자료철에 찢어진 송금 전표를 복원하는 틀이 있다.",
)
UV_CLUE = (
    "계좌 변경을 승인하기 전에 돈을 보냈습니다.",
    "봉투 안에 북문 개방표를 넣고 송금 전표를 찢어 숨겼습니다.",
    "남동쪽 자료철에서 UV로 수취계좌 조각을 비춰 주세요.",
)
NORTH_PASS = (
    "조작된 전표의 보관 봉투에서 개방표를 회수했다.",
    "승인번호 0719 · 복원실 방면 북문",
    "북문 단말 앞에서 E로 개방표를 제시한다.",
)
