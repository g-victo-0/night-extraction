"""Title, pause and settings screens for the game."""
import json
import os
from pathlib import Path

import pico2d as p

from capture_scene import CaptureScene
from game import Game
from gallery import Gallery
from vault import Vault
from player import Reporter
from room import Archive
from restoration import Restoration
from ui import DARK, GOLD, LIGHT, MUTED, Text, frame, panel


ACCENT = (220, 184, 113)
SHADE = (9, 17, 21)
FOCUS = (47, 51, 43)
BRIGHTNESS = ("어둡게", "기본", "밝게")
CONTROLS = (
    ("W A S D", "이동하고 바라보는 방향 바꾸기"),
    ("E", "대상 앞에서 조사 · 숨기 · 문 열기"),
    ("Tab  /  1·2", "가방 열기 · 장착 칸 선택"),
    ("R", "장착한 도구 사용"),
    ("J", "취재 수첩 열기"),
    ("Caps Lock", "찾은 지도 펼치기"),
    ("Shift", "누른 채 이동하면 발소리가 줄어듦"),
    ("Esc", "열린 창 닫기 · 일시정지"),
    ("F1", "리허설 켜기 / 끄기 · 무적 · 문 잠금 생략"),
)


class Settings:
    def __init__(self, path=None):
        folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config")
        self.path = path if path is not None else folder / "NightExtraction" / "settings.json"
        self.brightness = 1
        self.guard_hint = True
        self.alarm_audio = True
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            brightness = data.get("brightness")
            guard_hint = data.get("guard_hint")
            if type(brightness) is int and 0 <= brightness < len(BRIGHTNESS):
                self.brightness = brightness
            if isinstance(guard_hint, bool):
                self.guard_hint = guard_hint
            if isinstance(data.get("alarm_audio"), bool):
                self.alarm_audio = data["alarm_audio"]

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"brightness": self.brightness, "guard_hint": self.guard_hint,
                                                  "alarm_audio": self.alarm_audio}),
                                 encoding="utf-8")
        except OSError:
            return False
        return True


class Application:
    def __init__(self, settings=None):
        self.settings = settings if settings is not None else Settings()
        self.game = self.gallery = self.vault = None
        self.capture = None
        self.alarm_music = None
        self.alarm_playing = False
        self.screen = self.parent_screen = "title"
        self.selected = self.parent_selection = 0
        self.save_failed = False
        self.backdrop = Archive()
        self.title_reporter = Reporter((835, 395))
        self.title_font = Text(96)
        self.heading = Text(40)
        self.label = Text(24)
        self.small = Text(16)

    def choices(self):
        if self.screen == "title":
            play = "이어 하기" if self.game is not None else "게임 시작"
            return (("play", play), ("controls", "조작 방법"), ("settings", "설정"), ("exit", "게임 종료"))
        if self.screen == "game_over":
            return (("retry", "다시 시도"), ("discard", "타이틀로"))
        if self.screen == "pause":
            return (("play", "계속하기"), ("controls", "조작 방법"), ("settings", "설정"), ("title", "타이틀로"))
        if self.screen == "settings":
            return (("brightness", "화면 밝기"), ("guard_hint", "경비 상태 표시"), ("alarm_audio", "경보 소리"), ("back", "뒤로"))
        return (("back", "뒤로"),)

    def buttons(self):
        # All rectangles use the canvas's bottom-left coordinate system.
        if self.screen == "title":
            return [(166 + i * 242, 111, 220, 52) for i in range(4)]
        if self.screen == "game_over":
            return [(390, 246, 240, 53), (650, 246, 240, 53)]
        if self.screen == "pause":
            return [(430, 403 - i * 66, 420, 52) for i in range(4)]
        if self.screen == "settings":
            return [(334, 424, 612, 60), (334, 330, 612, 60), (334, 236, 612, 60), (334, 145, 168, 46)]
        return [(334, 133, 168, 46)]

    def show(self, screen, selected=0):
        self.screen, self.selected = screen, selected

    def reset_to_title(self):
        self.game = self.gallery = self.vault = None
        self.show("title")

    def finish_capture(self):
        self.capture.close()
        self.capture = None
        self.show("game_over")

    def toggle_rehearsal(self):
        game = self.game
        if self.screen == "capture":
            self.finish_capture()
        if self.screen == "game_over":
            game.rehearsal = True
            game.retry()
            self.show("play")
        else:
            game.rehearsal = not game.rehearsal
            if game.rehearsal:
                game.close_panels()
        game.notify("리허설 모드 · 켜짐" if game.rehearsal else "리허설 모드 · 꺼짐")

    def back(self):
        if self.screen == "game_over":
            self.reset_to_title()
        elif self.screen == "pause":
            self.show("play")
        elif self.screen in ("controls", "settings"):
            self.show(self.parent_screen, self.parent_selection)
        else:
            return False
        return True

    def change_setting(self, action, direction):
        if action == "brightness":
            self.settings.brightness = (self.settings.brightness + direction) % len(BRIGHTNESS)
        elif action == "guard_hint":
            self.settings.guard_hint = not self.settings.guard_hint
        else:
            self.settings.alarm_audio = not self.settings.alarm_audio
        self.save_failed = not self.settings.save()

    def activate(self):
        action, _ = self.choices()[self.selected]
        if action == "retry":
            self.game.retry()
            self.show("play")
        elif action == "discard":
            self.reset_to_title()
        elif action == "play":
            if self.game is None:
                self.game = Game()
            self.show("play")
        elif action in ("controls", "settings"):
            self.parent_screen, self.parent_selection = self.screen, self.selected
            self.show(action)
        elif action in ("brightness", "guard_hint", "alarm_audio"):
            self.change_setting(action, 1)
        elif action == "back":
            return self.back()
        elif action == "exit":
            return False
        else:
            self.show("title")
        return True

    def handle_event(self, event):
        if event.type == p.SDL_QUIT:
            if self.capture is not None:
                self.capture.close()
            if isinstance(self.game, Gallery) and self.game.ending_scene is not None:
                self.game.finish_ending()
            return False
        if (event.type == p.SDL_KEYDOWN and event.key == p.SDLK_F1
                and self.screen in ("play", "capture", "game_over")
                and getattr(self.game, "next_room", None) != "ending"):
            self.toggle_rehearsal()
            return True
        if self.screen == "capture":
            if event.type == p.SDL_KEYDOWN and event.key in (p.SDLK_SPACE, p.SDLK_ESCAPE):
                self.finish_capture()
            return True
        if self.screen == "play":
            if isinstance(self.game, Gallery) and self.game.ending_scene is not None:
                if event.type == p.SDL_KEYDOWN and event.key == p.SDLK_SPACE:
                    self.game.finish_ending()
                return True
            if event.type in (
                    p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN, p.SDL_MOUSEBUTTONUP):
                self.game.handle_pointer(event)
                return True
            if event.type != p.SDL_KEYDOWN:
                return True
            if event.key == p.SDLK_e and self.game.stage_complete and self.game.complete_time >= 0.9:
                self.advance()
                return True
            if event.key == p.SDLK_ESCAPE:
                if self.game.stage_complete:
                    self.reset_to_title()
                    return True
                if not self.game.modal_open:
                    self.game.reporter.stop()
                    self.show("pause")
                    return True
            return self.game.handle_key(event.key)

        if event.type in (p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN):
            if event.type == p.SDL_MOUSEBUTTONDOWN and event.button != p.SDL_BUTTON_LEFT:
                return True
            for index, (x, y, width, height) in enumerate(self.buttons()):
                if x <= event.x < x + width and y <= 719 - event.y < y + height:
                    self.selected = index
                    if event.type == p.SDL_MOUSEBUTTONDOWN:
                        action, _ = self.choices()[index]
                        if action in ("brightness", "guard_hint", "alarm_audio"):
                            self.change_setting(action, -1 if event.x < x + width - 152 else 1)
                            return True
                        return self.activate()
                    break
        elif event.type == p.SDL_KEYDOWN:
            key = event.key
            if key == p.SDLK_ESCAPE:
                return self.back()
            if key in (p.SDLK_UP, p.SDLK_w, p.SDLK_DOWN, p.SDLK_s) or (
                    self.screen in ("title", "game_over") and key in (p.SDLK_LEFT, p.SDLK_RIGHT)):
                step = -1 if key in (p.SDLK_UP, p.SDLK_w, p.SDLK_LEFT) else 1
                self.selected = (self.selected + step) % len(self.choices())
            elif key in (p.SDLK_RETURN, p.SDLK_KP_ENTER, p.SDLK_SPACE):
                return self.activate()
            elif key in (p.SDLK_LEFT, p.SDLK_RIGHT) and self.screen == "settings":
                action, _ = self.choices()[self.selected]
                if action in ("brightness", "guard_hint", "alarm_audio"):
                    self.change_setting(action, -1 if key == p.SDLK_LEFT else 1)
        return True

    def advance(self):
        rehearsal = self.game.rehearsal
        destination = getattr(self.game, "next_room", None)
        if type(self.game) is Game:
            # The vault uses this kit even if rehearsal is switched off after the archive.
            if rehearsal and not self.game.progress.uv_owned:
                self.game.progress.uv_owned = True
                self.game.record("uv", "UV 키트", ("리허설 진입 장비. 1번 장착 칸에서 R로 사용한다.",))
            self.game = Restoration(self.game)
        elif isinstance(self.game, Restoration):
            self.gallery = self.game = Gallery(self.game)
        elif destination == "vault":
            self.vault = self.game = Vault(self.game)
        elif destination == "gallery-return":
            self.gallery.come_back()
            self.game = self.gallery
        elif destination == "vault-return":
            self.vault.reenter()
            self.game = self.vault
        self.game.rehearsal = rehearsal
        if rehearsal:
            self.game.toast_time = 0

    def sync_alarm(self):
        campaign = getattr(self.game, "campaign", None)
        audible = bool(campaign and campaign.alarm and self.settings.alarm_audio and self.screen == "play"
                       and getattr(self.game, "next_room", None) != "ending")
        if audible and not self.alarm_playing:
            if self.alarm_music is None:
                try:
                    self.alarm_music = p.load_music(str(Path(__file__).parent / "assets/sound/alarm.wav"))
                    self.alarm_music.set_volume(30)
                except (OSError, AttributeError):
                    self.alarm_music = False
            if self.alarm_music:
                self.alarm_music.play(-1)
            self.alarm_playing = True
        elif not audible and self.alarm_playing:
            if self.alarm_music:
                self.alarm_music.stop()
            self.alarm_playing = False

    def update(self, dt, horizontal, vertical, quiet=False):
        if self.screen == "play":
            self.game.reporter.quiet = quiet
            if hasattr(self.game, "alarm_audio"):
                self.game.alarm_audio = self.settings.alarm_audio
            self.game.update(dt, horizontal, vertical)
            if self.game.caught:
                self.capture = CaptureScene(self.game)
                self.show("capture")
            elif (self.game.rehearsal and self.game.stage_complete and self.game.complete_time >= .9
                  and getattr(self.game, "next_room", None) != "ending"):
                self.advance()
        elif self.screen == "capture" and self.capture.update(dt):
            self.finish_capture()
        self.sync_alarm()

    def draw(self):
        if self.screen == "capture":
            self.capture.draw()
            return
        if self.screen == "game_over":
            self.game.room.draw(self.game.reporter, *self.game.guards)
            self.draw_game_over()
            self.draw_buttons()
            return
        live_scene = self.screen == "play" or self.screen == "pause" or (
            self.screen in ("controls", "settings") and self.parent_screen == "pause")
        if live_scene:
            self.game.draw(show_guard_status=self.settings.guard_hint)
        elif self.screen == "title":
            self.backdrop.draw(self.title_reporter)
        else:
            self.backdrop.draw_overview(0, 0, 1280)

        if self.settings.brightness == 0:
            panel(0, 0, 1280, 720, (0, 0, 0), 52)
        elif self.settings.brightness == 2:
            panel(0, 0, 1280, 720, (220, 226, 225), 26)
        if self.screen == "play":
            if self.game.rehearsal and not (self.game.modal_open or self.game.stage_complete):
                frame(22, 615, 154, 28)
                self.small.draw(99, 630, "F1   리허설", ACCENT, "center")
            return
        if self.screen == "title":
            self.draw_title()
        else:
            self.draw_overlay()
        self.draw_buttons()

    def draw_game_over(self):
        panel(0, 0, 1280, 720, (10, 12, 18), 197)
        frame(352, 188, 576, 346, (21, 26, 30))
        panel(354, 529, 572, 3, (168, 67, 54))
        self.small.draw(640, 490, "GAME OVER", (221, 146, 120), "center")
        self.heading.draw(640, 433, self.game.capture_reason, LIGHT, "center")
        self.small.draw(640, 371, self.game.room.name + "  /  취재 중단", MUTED, "center")
        self.small.draw(640, 329, "다시 시도하면 발견한 물건과 기록을 유지한다.", MUTED, "center")
        self.small.draw(640, 216, "방향키 선택 · Enter 확인", MUTED, "center")

    def draw_title(self):
        panel(0, 0, 1280, 720, (6, 12, 17), 35)
        # Darken the edges like an in-engine camera vignette and leave the archive visible.
        for i in range(46):
            alpha = round(249 * (1 - i / 46) ** 1.7)
            panel(0, 198 + i * 5, 1280, 5, SHADE, alpha)
        panel(0, 0, 1280, 198, SHADE)
        for i in range(18):
            alpha = round(170 * (1 - i / 18) ** 2)
            panel(0, 715 - i * 5, 1280, 5, SHADE, alpha)
        self.title_font.draw(642, 288, "야간 반출", (10, 14, 17), "center")
        self.title_font.draw(640, 292, "야간 반출", LIGHT, "center")
        panel(416, 221, 125, 1, GOLD)
        panel(739, 221, 125, 1, GOLD)
        self.small.draw(640, 220, "NIGHT EXTRACTION", ACCENT, "center")
        self.small.draw(640, 56, "W / S 또는 방향키   ·   Enter 확인", MUTED, "center")

    def draw_overlay(self):
        panel(0, 0, 1280, 720, SHADE, 182)
        if self.screen == "pause":
            x, y, width, height = 392, 122, 496, 476
            heading, title_y = "일시정지", 529
        else:
            x, y, width, height = 300, 101, 680, 518
            heading = "조작 방법" if self.screen == "controls" else "설정"
            title_y = 556
        panel(x + 5, y - 5, width, height, (5, 10, 13), 190)
        panel(x, y, width, height, GOLD)
        panel(x + 1, y + 1, width - 2, height - 2, DARK)
        self.heading.draw(640, title_y, heading, align="center")
        if self.screen == "controls":
            for index, (key, description) in enumerate(CONTROLS):
                row = 488 - index * 36
                panel(334, row - 16, 144, 32, (30, 45, 47))
                self.small.draw(406, row, key, ACCENT, "center")
                self.small.draw(503, row, description)
        elif self.screen == "settings":
            self.small.draw(338, 406, "게임 화면의 밝기를 조절합니다.", MUTED)
            self.small.draw(338, 311, "경비 머리 위의 의심·추격·수색 표시를 조절합니다.", MUTED)
            note = "설정을 저장할 수 없습니다. 이번 실행에만 적용됩니다." if self.save_failed else "좌우 방향키 또는 클릭으로 변경"
            self.small.draw(338, 217, "경보 상태의 사이렌을 켜거나 끕니다.", MUTED)
            self.small.draw(338, 123, note, MUTED)
        else:
            self.small.draw(640, 158, "Esc  계속하기", MUTED, "center")

    def draw_buttons(self):
        for index, ((action, label), (x, y, width, height)) in enumerate(zip(self.choices(), self.buttons())):
            focused = index == self.selected
            panel(x, y, width, height, GOLD if focused else (49, 63, 62))
            panel(x + 1, y + 1, width - 2, height - 2, FOCUS if focused else DARK)
            if focused:
                panel(x, y, 3, height, ACCENT)
            title_button = self.screen in ("title", "game_over")
            self.label.draw(x + width / 2 if title_button else x + 20, y + height / 2 + 1, label,
                            LIGHT if focused else MUTED, "center" if title_button else "left")
            if action in ("brightness", "guard_hint", "alarm_audio"):
                value = (BRIGHTNESS[self.settings.brightness] if action == "brightness"
                         else ("켜기" if getattr(self.settings, action) else "끄기"))
                self.small.draw(x + width - 103, y + height / 2, value, ACCENT, "center")
                self.small.draw(x + width - 165, y + height / 2, "<", ACCENT, "center")
                self.small.draw(x + width - 41, y + height / 2, ">", ACCENT, "center")
