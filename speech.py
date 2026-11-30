"""Short guard speech bubbles: what a guard says when its state changes."""
import random
from pathlib import Path

from room import SCALE
from ui import Text, panel

# mood: "doubt" draws a ? badge, "alert" a ! badge, "plain" none.
LINES = {
    "flash": ("doubt", ("뭐지?", "빛?", "방금 뭐야?")),
    "footstep": ("doubt", ("응?", "누구야?")),
    "flashlight": ("doubt", ("불빛?", "저게 뭐지?")),
    "bell": ("doubt", ("종소리?", "누가 쳤지?")),
    "drawer": ("doubt", ("달칵?", "서랍인가?")),
    "footprints": ("doubt", ("발자국?", "누가 지나갔다")),
    "chase": ("alert", ("거기 서!", "잡아!", "저기다!")),
    "camera": ("alert", ("카메라다!", "침입자다!")),
    "flash_face": ("alert", ("사진?!", "기자다!")),
    "vault": ("alert", ("금고가 털렸다!", "문서를 찾아!")),
    "clear": ("plain", ("잘못 봤나", "기분 탓이군")),
    "lost": ("plain", ("놓쳤다", "어디 갔지?", "빠르군")),
    "patrol": ("plain", ("순찰 계속", "별일 없군")),
}
CHATTER = {
    "서고": ("오늘따라 조용하네", "하암…"),
    "복원실": ("함정 조심해야지", "기름 냄새…"),
    "감시회랑": ("장부 건드리지 마", "교대 언제야"),
    "기밀문서고": ("금고 이상 무", "회장님 물건이라던데"),
}
HUD_TOP = 640
SHOW_TIME = 1.6
FADE_TIME = .3
COOLDOWN = 3.0
CHATTER_GAP = (20.0, 30.0)
# Malgun Gothic ships with Windows. The pixel font is the fallback elsewhere.
SYSTEM_FONT = Path("C:/Windows/Fonts/malgunbd.ttf")

PAPER = (247, 243, 232)
INK = (38, 34, 28)
EDGE = (78, 70, 58)
ALERT = (198, 56, 42)
DOUBT = (222, 172, 70)


class Bubble:
    def __init__(self, text, mood):
        self.text, self.mood = text, mood
        self.time = SHOW_TIME


class Speech:
    def __init__(self, room_name, rng=None):
        self.room_name = room_name
        self.rng = rng or random.Random()
        self.bubbles = {}
        self.quiet = {}
        self.states = {}
        self.chatter = self.rng.uniform(*CHATTER_GAP)
        self.font = None

    def say(self, guard, kind):
        """Show one line of this kind. Alert lines may interrupt; others wait for the cooldown."""
        mood, lines = LINES[kind]
        if self.quiet.get(guard, 0) > 0 and mood != "alert":
            return False
        self.say_text(guard, self.rng.choice(lines), mood)
        return True

    def say_text(self, guard, text, mood):
        self.bubbles[guard] = Bubble(text, mood)
        self.quiet[guard] = COOLDOWN

    def clear(self):
        self.bubbles.clear()
        self.quiet.clear()
        self.states.clear()

    def observe(self, guards, alarm=False):
        """Speak on state changes the game did not announce itself."""
        for guard in guards:
            if not guard.active:
                continue
            before = self.states.get(guard, (guard.state, guard.light_look > 0, guard.tracking_footprints))
            now = (guard.state, guard.light_look > 0, guard.tracking_footprints)
            self.states[guard] = now
            state, was_state = now[0], before[0]
            if state == "chase" and was_state != "chase":
                self.say(guard, "chase")
            elif was_state == "chase" and state == "search":
                guard.speech_after_chase = True
                self.say(guard, "lost")
            elif now[1] and not before[1]:
                self.say(guard, "flashlight")
            elif now[2] and not before[2]:
                self.say(guard, "footprints")
            elif state == "search" and was_state in ("patrol", "return"):
                self.say(guard, "footstep")
            elif state == "return" and was_state == "search":
                if not getattr(guard, "speech_after_chase", False):
                    self.say(guard, "clear")
                guard.speech_after_chase = False
            elif state == "patrol" and was_state == "return" and not alarm:
                if self.rng.random() < .5:
                    self.say(guard, "patrol")

    def update(self, dt, guards, alarm=False):
        for guard in list(self.bubbles):
            bubble = self.bubbles[guard]
            bubble.time -= dt
            if bubble.time <= 0 or not guard.active:
                del self.bubbles[guard]
        for guard in list(self.quiet):
            self.quiet[guard] = max(0.0, self.quiet[guard] - dt)
        self.observe(guards, alarm)
        lines = CHATTER.get(self.room_name)
        if not lines or alarm:
            return
        self.chatter -= dt
        if self.chatter > 0:
            return
        self.chatter = self.rng.uniform(*CHATTER_GAP)
        idle = [guard for guard in guards if guard.active and guard.state == "patrol"
                and guard.delay <= 0 and guard not in self.bubbles]
        if idle:
            self.say_text(self.rng.choice(idle), self.rng.choice(lines), "plain")

    def text(self):
        if self.font is None:
            self.font = Text(17, SYSTEM_FONT if SYSTEM_FONT.exists() else None)
        return self.font

    def draw(self):
        for guard, bubble in self.bubbles.items():
            alpha = 255 * min(1.0, bubble.time / FADE_TIME)
            above = (guard.y + 112) * SCALE
            # Near the top edge the room heading would cover it, so hang it under the feet instead.
            if above + 34 > HUD_TOP:
                draw_bubble(self.text(), guard.x * SCALE, guard.y * SCALE - 44, bubble, alpha, below=True)
            else:
                draw_bubble(self.text(), guard.x * SCALE, above, bubble, alpha)


def rounded(x, y, width, height, color, alpha, radius=4):
    """A filled rectangle with stepped corners, which reads as rounded at this size."""
    panel(x + radius, y, width - 2 * radius, height, color, alpha)
    for step in range(radius):
        inset = radius - int((radius * radius - (radius - step - .5) ** 2) ** .5)
        panel(x + inset, y + step, radius - inset, height - 2 * step, color, alpha)
        panel(x + width - radius, y + step, radius - inset, height - 2 * step, color, alpha)


def draw_bubble(font, anchor_x, anchor_y, bubble, alpha, below=False):
    text_width = font.measure(bubble.text)[0]
    badge = bubble.mood in ("alert", "doubt")
    width = text_width + 24 + (24 if badge else 0)
    height = 30
    x = max(8, min(1272 - width, anchor_x - width / 2))
    y = anchor_y
    edge = ALERT if bubble.mood == "alert" else EDGE
    rounded(x + 2, y - 3, width, height, (0, 0, 0), alpha * .35)
    rounded(x - 1.5, y - 1.5, width + 3, height + 3, edge, alpha, 5)
    rounded(x, y, width, height, PAPER, alpha)
    # Tail toward the guard: down to the head, or up to the feet when hung below.
    tip_x = max(x + 12, min(x + width - 12, anchor_x))
    for step in range(8):
        half = 7 - step
        row = y + height + step if below else y - 1 - step
        panel(tip_x - half - 1.5, row + (0 if below else 0), 2 * half + 3, 1, edge, alpha)
        if half > 0:
            panel(tip_x - half, row - (1 if below else -1), 2 * half, 1, PAPER, alpha)
    text_x = x + 12
    if badge:
        color = ALERT if bubble.mood == "alert" else DOUBT
        rounded(x + 8, y + 6, 18, 18, color, alpha, 3)
        font.draw(x + 17, y + height / 2 + 1, "!" if bubble.mood == "alert" else "?",
                  PAPER if bubble.mood == "alert" else INK, "center", alpha=alpha)
        text_x = x + 32
    font.draw(text_x, y + height / 2 + 1, bubble.text, ALERT if bubble.mood == "alert" else INK, alpha=alpha)
