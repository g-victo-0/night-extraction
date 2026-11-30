"""The reporter's camera: judge what a shot shows and keep the photos for the first edition."""
from dataclasses import dataclass
import ctypes
import math

import pico2d

from direction import DIRECTIONS
from room import SCALE


# Evidence photos in the order the newspaper lays them out.
EVIDENCE = (
    ("transfer", "복원한 송금 전표"),
    ("circuit", "차단된 함정 회로"),
    ("ledger", "야간 반출 장부"),
    ("vault", "열린 금고 속 기밀문서"),
)
EVIDENCE_TITLES = dict(EVIDENCE)
# Notebook entries that show the matching evidence photo: the photo note and the clue it proves.
EVIDENCE_ENTRIES = {
    "transfer": ("photo-transfer", "deduction"),
    "circuit": ("photo-circuit", "workshop-power"),
    "ledger": ("photo-ledger", "gallery-deduction"),
    "vault": ("photo-vault", "documents"),
}
REACH = 330
HALF_ANGLE = math.radians(42)
FRAME_WIDTH, FRAME_HEIGHT = 300, 210
FRAME_AHEAD = 125
FILM = 8
FLASH_RADIUS = 360


@dataclass
class Photo:
    room: str
    caption: str
    evidence: str | None = None
    image: object = None


class Album:
    """Photos shared by every room in one run."""

    def __init__(self):
        self.photos = []
        self.film = FILM
        self.tipped = set()

    def add(self, photo):
        if photo.evidence:
            # A retake of the same evidence replaces the earlier shot.
            self.photos = [old for old in self.photos if old.evidence != photo.evidence]
        self.photos.append(photo)

    def for_entry(self, key):
        """The evidence photo attached to a notebook entry, if the reporter took one."""
        for evidence, entries in EVIDENCE_ENTRIES.items():
            if key in entries:
                return next((photo for photo in self.photos if photo.evidence == evidence), None)
        return None

    @property
    def evidence(self):
        return {photo.evidence for photo in self.photos if photo.evidence}

    def front_page(self, count=3):
        order = [key for key, _ in EVIDENCE]
        evidence = sorted((photo for photo in self.photos if photo.evidence),
                          key=lambda photo: order.index(photo.evidence))
        others = [photo for photo in reversed(self.photos) if not photo.evidence]
        return (evidence + others)[:count]


def object_particle(word):
    """을 after a final consonant, 를 after a vowel."""
    last = word[-1]
    has_final = "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 != 0
    return "을" if has_final else "를"


def flash_witnesses(game):
    """Active guards close enough to see the camera flash with nothing in between."""
    origin = game.reporter.x, game.reporter.y
    return [guard for guard in game.guards
            if guard.active and guard.delay <= 0
            and math.dist(origin, (guard.x, guard.y)) <= FLASH_RADIUS
            and game.room.line_clear((guard.x, guard.y), origin)]


def frame_center(reporter):
    dx, dy = DIRECTIONS[reporter.direction]
    return reporter.x + dx * FRAME_AHEAD, reporter.y + dy * FRAME_AHEAD + 40


def in_shot(reporter, item, room):
    """True when the item sits ahead of the reporter, close enough and not behind a wall."""
    dx, dy = item.x - reporter.x, item.y - reporter.y
    distance = math.hypot(dx, dy)
    if distance > REACH:
        return False
    if distance > 1:
        fx, fy = DIRECTIONS[reporter.direction]
        if (dx * fx + dy * fy) / distance < math.cos(HALF_ANGLE):
            return False
        # Aim at the side of the item that faces the reporter, since its own footprint blocks.
        offset = min(45, distance)
        item_front = item.x - dx / distance * offset, item.y - dy / distance * offset
    else:
        item_front = item.x, item.y
    return room.line_clear((reporter.x, reporter.y), item_front)


def judge(game):
    """Return (evidence key, caption) for what the shot would show."""
    reporter = game.reporter
    subjects = game.photo_subjects()
    candidates = [item for item in game.room.targets
                  if item.name in subjects and in_shot(reporter, item, game.room)]
    if candidates:
        if not game.flashlight_on:
            return None, "너무 어두워 알아볼 수 없다"
        cx, cy = frame_center(reporter)
        item = min(candidates, key=lambda item: math.dist((item.x, item.y), (cx, cy)))
        key = subjects[item.name]
        return key, EVIDENCE_TITLES[key]
    return None, f"{game.room.name}의 한 장면"


def screen_rect(reporter):
    cx, cy = frame_center(reporter)
    width, height = FRAME_WIDTH * SCALE, FRAME_HEIGHT * SCALE
    left = max(0, min(1280 - width, cx * SCALE - width / 2))
    bottom = max(0, min(720 - height, cy * SCALE - height / 2))
    return left, bottom, width, height


def capture(rect):
    """Copy a canvas area (bottom-left coordinates) into a new image."""
    renderer = pico2d.clear_canvas.__globals__["renderer"]
    x, y, w, h = (round(value) for value in rect)
    pitch = w * 4
    pixels = ctypes.create_string_buffer(pitch * h)
    area = pico2d.SDL_Rect(x, 720 - y - h, w, h)
    if pico2d.SDL_RenderReadPixels(renderer, area, pico2d.SDL_PIXELFORMAT_ABGR8888, pixels, pitch) != 0:
        return None
    texture = pico2d.SDL_CreateTexture(renderer, pico2d.SDL_PIXELFORMAT_ABGR8888,
                                       pico2d.SDL_TEXTUREACCESS_STATIC, w, h)
    if not texture:
        return None
    pico2d.SDL_UpdateTexture(texture, None, pixels, pitch)
    return pico2d.Image(texture)
