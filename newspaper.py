"""Decide the first edition from what the reporter photographed and how quietly they escaped.

Three layers make up the page:
- evidence photos choose the headline (first matching rule wins),
- stealth chooses the subheadline,
- bonus records choose whether the story was cross-checked.
"""
from dataclasses import dataclass


ALL_EVIDENCE = {"transfer", "circuit", "ledger", "vault"}


@dataclass(frozen=True)
class Edition:
    kind: str
    headline: str
    lead: str
    subhead: str | None = None
    verified: bool = False


HEADLINES = (
    # (kind, rule, headline, lead)
    ("scoop", lambda shots: ALL_EVIDENCE <= shots,
     "기부금 빼돌려 야간 반출… 지시 서명까지 포착",
     "송금 전표부터 금고 속 서명까지, 현장 사진 네 장이 비리의 전 과정을 보여 준다."),
    ("core", lambda shots: {"transfer", "vault"} <= shots,
     "기부금 유용 의혹, 서명 문서 공개",
     "자금이 흘러간 전표와 금고 속 서명 문서가 현장 사진으로 확인됐다."),
    ("half", lambda shots: "vault" in shots,
     "저택 금고 속 기밀문서… 자금 흐름은 미확인",
     "금고에서 서명 문서를 확인했지만 돈이 어디로 갔는지는 밝히지 못했다."),
    ("disputed", lambda shots: bool(shots),
     "저택 측 '위조 문서' 반박… 진실 공방",
     "문서를 입수했지만 금고 현장 사진이 없어 저택 측이 위조라고 맞서고 있다."),
    ("brief", lambda shots: True,
     "재력가 비리 의혹, 증거 부족으로 단신 처리",
     "기밀문서를 들고 나왔지만 이를 뒷받침할 현장 사진이 없다."),
)

# Scrapbook order, label and the hint shown while a page is still empty.
KINDS = ("scoop", "core", "half", "disputed", "brief")
KIND_LABELS = {"scoop": "특종", "core": "핵심 보도", "half": "반쪽 보도",
               "disputed": "진위 논란", "brief": "단신"}
KIND_HINTS = {
    "scoop": "네 구역의 증거 사진을 모두 찍는다",
    "core": "돈의 흐름과 금고 속 문서를 찍는다",
    "half": "금고 속 문서는 찍었지만 돈의 흐름은 없다",
    "disputed": "증거는 찍었지만 금고 사진이 없다",
    "brief": "증거 사진 없이 탈출한다",
}
# Result screen colour per ending, from the best story to the thinnest.
KIND_COLORS = {"scoop": (238, 200, 112), "core": (214, 226, 190), "half": (226, 214, 186),
               "disputed": (232, 160, 120), "brief": (170, 184, 176)}
CLEAN_ESCAPE = "흔적 없이 빠져나온 기자"
EXPOSED = "저택 측 침입자 신고… 기자 신원 노출 우려"
EXPOSED_ALARMS = 3


def subhead(retries, camera_alarms):
    if retries == 0 and camera_alarms == 0:
        return CLEAN_ESCAPE
    if camera_alarms >= EXPOSED_ALARMS:
        return EXPOSED
    return None


def edition(evidence, bonus_records, retries, camera_alarms):
    shots = set(evidence)
    kind, _, headline, lead = next(rule for rule in HEADLINES if rule[1](shots))
    return Edition(kind, headline, lead, subhead(retries, camera_alarms), bonus_records == 3)
