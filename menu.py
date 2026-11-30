"""Title, pause and settings screens for the game."""
import json
import os
from pathlib import Path

import pico2d as p

from capture_scene import CaptureScene
from effects import flashlight_beam
from game import BACKTRACK_DESTINATIONS, BACKTRACK_DURATION, FORWARD_DESTINATIONS, FORWARD_DURATION, Game
from gallery import Gallery
from guard import SightGuard
from vault import Vault
from player import Reporter
from passage_camera import PassageCamera
from room import SCALE, WIDTH, Archive
from restoration import Restoration
from scene_camera import SceneCamera
from ui import DARK, GOLD, LIGHT, MUTED, Interface, Text, frame, panel
from soundscape import Soundtrack, set_effects_volume
from save_game import SaveSlot, restore, snapshot
from scrapbook import Scrapbook, export_page
import photo
from photo import Photo
from newspaper import KIND_HINTS, KIND_LABELS, KINDS


ACCENT = (220, 184, 113)
SHADE = (9, 17, 21)
FOCUS = (47, 51, 43)
BRIGHTNESS = ("어둡게", "기본", "밝게")
TITLE_BUTTONS = tuple((76, 342 - i * 59, 295, 49) for i in range(4))
CONTINUE_TITLE_BUTTONS = tuple((76, 401 - i * 59, 295, 49) for i in range(5))
FULL_TITLE_BUTTONS = tuple((76, 400 - i * 54, 295, 46) for i in range(6))
PAPER = (223, 207, 173)
INK = (43, 39, 32)
RUST = (126, 53, 37)
TITLE_TRANSITION = .9
CONTROLS = (
    ("W A S D", "이동하고 바라보는 방향 바꾸기"),
    ("E", "대상 앞에서 조사 · 숨기 · 문 열기"),
    ("R / F", "손전등 켜기/끄기 / 사진 찍기 (항상 휴대)"),
    ("Tab  /  Space", "가방 열기 / 가방의 아이템 사용"),
    ("J", "취재 수첩 열기"),
    ("Caps Lock", "찾은 지도 펼치기"),
    ("Shift", "누른 채 이동하면 발소리가 줄어듦"),
    ("Esc / Q", "일시정지·계속 / 열린 창 닫기"),
    ("F1", "리허설 켜기 / 끄기 · 무적 · 문 잠금 생략"),
)


class Settings:
    def __init__(self, path=None):
        folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config")
        self.path = path if path is not None else folder / "NightExtraction" / "settings.json"
        self.brightness = 1
        self.music_volume = 60
        self.effects_volume = 70
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            brightness = data.get("brightness")
            if type(brightness) is int and 0 <= brightness < len(BRIGHTNESS):
                self.brightness = brightness
            for name in ("music_volume", "effects_volume"):
                value = data.get(name)
                if type(value) is int and 0 <= value <= 100:
                    setattr(self, name, value)

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"brightness": self.brightness,
                                            "music_volume": self.music_volume,
                                            "effects_volume": self.effects_volume}),
                                 encoding="utf-8")
        except OSError:
            return False
        return True


class Application:
    def __init__(self, settings=None, save_slot=None, scrapbook=None):
        self.settings = settings if settings is not None else Settings()
        self.scrapbook = scrapbook if scrapbook is not None else Scrapbook()
        self.clipping_photos = {}
        # Tests and tools pass no slot and keep the autosave in memory.
        self.save_slot = save_slot if save_slot is not None else SaveSlot()
        self.can_continue = self.save_slot.exists
        self.saved_run = False
        self.settings.music_volume = getattr(self.settings, "music_volume", 60)
        self.settings.effects_volume = getattr(self.settings, "effects_volume", 70)
        set_effects_volume(self.settings.effects_volume)
        self.audio = Soundtrack()
        self.game = self.archive = self.restoration = self.gallery = self.vault = None
        self.capture = None
        self.screen = self.parent_screen = "title"
        self.paused_screen = "play"
        self.has_played = False
        self.selected = self.parent_selection = 0
        self.save_failed = False
        self.title_camera = SceneCamera()
        self.passage_camera = PassageCamera()
        self.title_transition = None
        self.title_start_label = "게임 시작"
        self.prepare_title()
        self.title_font = Text(84)
        self.heading = Text(40)
        self.label = Text(24)
        self.small = Text(16)

    def title_choices(self):
        label = "다시 하기" if self.has_played else "게임 시작"
        choices = (("new_game", "새 게임" if self.can_continue else label),
                   ("scrapbook", f"스크랩북  {len(self.scrapbook)}/{len(KINDS)}"),
                   ("controls", "조작 방법"), ("settings", "설정"), ("exit", "게임 종료"))
        return (("continue", "이어하기"), *choices) if self.can_continue else choices

    def title_buttons(self):
        return FULL_TITLE_BUTTONS if self.can_continue else CONTINUE_TITLE_BUTTONS

    def choices(self):
        if self.screen == "title":
            return self.title_choices()
        if self.screen == "game_over":
            return (("retry", "다시 시도"), ("title", "타이틀로"))
        if self.screen == "pause":
            return (("resume", "계속하기"), ("controls", "조작 방법"), ("settings", "설정"), ("title", "타이틀로"))
        if self.screen == "settings":
            return (("brightness", "화면 밝기"), ("music_volume", "배경음악"),
                    ("effects_volume", "효과음"), ("back", "뒤로"))
        return (("back", "뒤로"),)

    def buttons(self):
        # All rectangles use the canvas's bottom-left coordinate system.
        if self.screen == "title":
            return self.title_buttons()
        if self.screen == "game_over":
            x = self.failure_menu_x()
            return [(x, 279 - i * 58, 275, 48) for i in range(2)]
        if self.screen == "pause":
            return [(430, 403 - i * 66, 420, 52) for i in range(4)]
        if self.screen == "settings":
            return [(334, 425 - i * 71, 612, 52) for i in range(3)] + [(334, 206, 168, 46)]
        if self.screen == "scrapbook":
            return [(64, 40, 168, 46)]
        return [(334, 133, 168, 46)]

    def show(self, screen, selected=0):
        self.screen, self.selected = screen, selected

    def prepare_title(self):
        self.backdrop = Archive()
        self.title_reporter = Reporter(self.backdrop.spawn)
        self.title_guard = SightGuard(self.backdrop)
        # Keep the title patrol north of the player's starting point, even after a long wait.
        self.title_guard.route = self.backdrop.patrol[:2]
        self.title_guard.patrol(.65)

    def finish_title_transition(self):
        self.title_transition = None
        self.title_camera.close()

    def reset_to_title(self):
        self.close_cinematics()
        self.can_continue = self.save_slot.exists
        self.game = self.archive = self.restoration = self.gallery = self.vault = None
        self.prepare_title()
        self.show("title")

    def close_cinematics(self):
        self.finish_title_transition()
        self.passage_camera.close()
        if isinstance(self.game, Restoration):
            self.game.finish_shutdown()
        if self.capture is not None:
            self.capture.close()
            self.capture = None
        if isinstance(self.game, Gallery) and self.game.ending_scene is not None:
            self.game.ending_scene.close()
            self.game.ending_scene = None
        if isinstance(self.game, Vault) and self.game.intro is not None:
            self.game.intro.close()
            self.game.intro = None

    def pause(self):
        if self.title_transition is not None:
            self.finish_title_transition()
        self.paused_screen = self.screen
        self.show("pause")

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
            self.show(self.paused_screen)
        elif self.screen in ("controls", "settings", "scrapbook"):
            self.show(self.parent_screen, self.parent_selection)
        else:
            return False
        return True

    def adjust_brightness(self, direction):
        self.settings.brightness = (self.settings.brightness + direction) % len(BRIGHTNESS)
        self.save_failed = not self.settings.save()

    def adjust_setting(self, action, direction):
        if action == "brightness":
            self.adjust_brightness(direction)
        else:
            value = getattr(self.settings, action)
            setattr(self.settings, action, max(0, min(100, value + direction * 10)))
            set_effects_volume(self.settings.effects_volume)
            self.save_failed = not self.settings.save()

    def activate(self):
        action, _ = self.choices()[self.selected]
        if action == "retry":
            self.game.retry()
            self.show("play")
        elif action == "title":
            self.reset_to_title()
        elif action == "continue":
            self.continue_game()
        elif action == "new_game":
            self.save_slot.clear()
            # The old run's photos are no longer needed unless the scrapbook shows them.
            photo.prune(self.scrapbook.files())
            self.can_continue = False
            self.title_start_label = self.title_choices()[0][1]
            self.archive = self.game = Game(room=self.backdrop)
            self.title_guard.route = self.backdrop.patrol
            self.title_guard.delay = 0
            self.game.guard = self.title_guard
            self.game.guards = [self.title_guard]
            self.title_transition = 0.0
            self.has_played = True
            self.show("play")
        elif action == "resume":
            self.show(self.paused_screen)
        elif action in ("controls", "settings", "scrapbook"):
            self.parent_screen, self.parent_selection = self.screen, self.selected
            self.show(action)
        elif action in ("brightness", "music_volume", "effects_volume"):
            self.adjust_setting(action, 1)
        elif action == "back":
            return self.back()
        elif action == "exit":
            return False
        return True

    def handle_event(self, event):
        if event.type == p.SDL_QUIT:
            self.close_cinematics()
            return False
        if (event.type == p.SDL_KEYDOWN and event.key == p.SDLK_F1
                and self.screen in ("play", "capture", "game_over")
                and getattr(self.game, "next_room", None) != "ending"):
            self.toggle_rehearsal()
            return True
        if self.screen == "capture":
            if event.type == p.SDL_KEYDOWN:
                if event.key == p.SDLK_ESCAPE:
                    self.pause()
                elif event.key == p.SDLK_SPACE:
                    self.finish_capture()
            return True
        if self.screen == "play":
            if event.type == p.SDL_KEYDOWN and event.key == p.SDLK_ESCAPE:
                if self.game.next_room == "ending" and self.game.ending_scene is None:
                    self.reset_to_title()
                else:
                    self.pause()
                return True
            if isinstance(self.game, Gallery) and self.game.ending_scene is not None:
                if event.type == p.SDL_KEYDOWN and event.key == p.SDLK_SPACE:
                    self.game.finish_ending()
                elif event.type == p.SDL_KEYDOWN and event.key == p.SDLK_s:
                    self.export_front_page()
                return True
            if (event.type == p.SDL_KEYDOWN and event.key == p.SDLK_s
                    and self.game.next_room == "ending"):
                self.export_front_page()
                return True
            if event.type in (
                    p.SDL_MOUSEMOTION, p.SDL_MOUSEBUTTONDOWN, p.SDL_MOUSEBUTTONUP):
                self.game.handle_pointer(event)
                return True
            if event.type != p.SDL_KEYDOWN:
                return True
            if event.key == p.SDLK_q and self.game.modal_open:
                self.game.handle_key(p.SDLK_ESCAPE)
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
                        if action in ("brightness", "music_volume", "effects_volume"):
                            self.adjust_setting(action, -1 if event.x < x + width - 103 else 1)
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
                if action in ("brightness", "music_volume", "effects_volume"):
                    self.adjust_setting(action, -1 if key == p.SDLK_LEFT else 1)
        return True

    def continue_game(self):
        data = self.save_slot.read()
        try:
            restore(self, data)
        except (KeyError, TypeError, ValueError, AttributeError):
            # A damaged save should not trap the player on the title screen.
            self.save_slot.clear()
            self.can_continue = False
            self.show("title")
            return
        self.has_played = self.saved_run = True
        self.show("play")
        self.passage_camera.arrive()

    def collect_edition(self):
        game = self.game
        page = game.edition()
        photos = game.album.front_page()
        folder = game.album.folder
        new = self.scrapbook.record(page, game.run_stats, len(game.album.evidence),
                                    photos[0].file if photos else None,
                                    str(folder / "front-page.png") if folder is not None else None)
        label = KIND_LABELS[page.kind]
        total = f"{len(self.scrapbook)}/{len(KINDS)}"
        game.scrapbook_result = (f"스크랩북에 새 신문 · {label}  ({total})" if new
                                 else f"이미 모은 신문 · {label}  ({total})")

    def export_front_page(self):
        game = self.game
        scene = getattr(game, "ending_scene", None)
        if scene is not None:
            scene.ensure_page()
        saved = export_page(getattr(game, "front_page_file", None))
        game.export_message = (f"사진 폴더에 저장했다 · 야간 반출\\{saved.name}" if saved
                               else "1면 이미지를 저장하지 못했다")

    def autosave(self, entry):
        if self.archive is None:
            return
        self.saved_run = self.save_slot.write(snapshot(self, entry)) or self.saved_run

    def advance(self):
        rehearsal = self.game.rehearsal
        flashlight_on = self.game.flashlight_on
        boost = self.game.boost
        destination = getattr(self.game, "next_room", None)
        if destination == "restoration":
            if self.restoration is None:
                self.restoration = Restoration(self.game)
            else:
                self.restoration.resume_room()
            self.game = self.restoration
        elif destination == "archive-return":
            self.archive.resume_room(from_north=True)
            self.game = self.archive
        elif destination == "gallery":
            if self.gallery is None:
                self.gallery = Gallery(self.game)
            else:
                self.gallery.resume_room()
            self.game = self.gallery
        elif destination == "restoration-return":
            self.restoration.resume_room(from_north=True)
            self.game = self.restoration
        elif destination == "vault":
            if self.vault is None:
                self.vault = Vault(self.game)
            else:
                self.vault.reenter()
            self.game = self.vault
        elif destination == "gallery-return":
            self.gallery.come_back()
            self.game = self.gallery
        self.game.rehearsal = rehearsal
        self.game.flashlight_on = flashlight_on
        self.game.boost = boost
        if rehearsal or destination in FORWARD_DESTINATIONS:
            self.game.toast_time = 0
        self.autosave(destination)

    def update(self, dt, horizontal, vertical, quiet=False):
        if self.screen == "title":
            self.title_guard.patrol(dt)
        if self.screen == "play":
            if (self.game.next_room == "ending" and hasattr(self.game, "edition")
                    and not getattr(self.game, "scrapbook_result", None)):
                self.collect_edition()
            if self.saved_run and self.game.next_room == "ending":
                # A finished story should not be offered as a checkpoint.
                self.save_slot.clear()
                self.saved_run = False
            self.passage_camera.update(dt)
            self.game.reporter.quiet = quiet
            self.game.update(dt, horizontal, vertical)
            if self.game.caught:
                self.passage_camera.close()
                self.capture = CaptureScene(self.game)
                self.show("capture")
            elif self.game.stage_complete and self.game.transition_ready():
                self.advance()
                self.passage_camera.arrive()
            elif self.passage_camera.arrival_time is not None and (self.game.modal_open or self.game.stage_complete):
                self.passage_camera.close()
            if self.title_transition is not None:
                self.title_transition += dt
                if (self.title_transition >= TITLE_TRANSITION or self.game is not self.archive
                        or self.game.modal_open or self.game.caught or self.game.stage_complete):
                    self.finish_title_transition()
        elif self.screen == "capture" and self.capture.update(dt):
            self.finish_capture()
        self.audio.update(dt, self)

    def draw(self):
        if self.screen == "capture":
            self.capture.draw()
            return
        if self.screen == "game_over":
            self.game.room.draw(self.game.reporter, *self.game.guards)
            self.draw_game_over()
            self.draw_buttons()
            return
        paused = self.screen == "pause" or (
            self.screen in ("controls", "settings") and self.parent_screen == "pause")
        starting = (self.screen == "play" and self.title_transition is not None
                    and self.game is self.archive and not self.game.modal_open
                    and not self.game.stage_complete and not self.game.caught)
        if paused and self.paused_screen == "capture":
            self.capture.draw()
        elif starting:
            progress = self.title_transition / TITLE_TRANSITION
            ease = progress * progress * (3 - 2 * progress)
            beam = flashlight_beam if self.game.flashlight_on and not self.game.reporter.hidden else None
            self.draw_title_world(self.game.reporter, 1 - ease, flashlight=beam)
        elif paused or self.screen == "play":
            self.draw_play()
        elif self.screen == "title":
            self.draw_title_world(self.title_reporter, 1)
        else:
            self.backdrop.draw_overview(0, 0, 1280)

        if self.settings.brightness == 0:
            panel(0, 0, 1280, 720, (0, 0, 0), 52)
        elif self.settings.brightness == 2:
            panel(0, 0, 1280, 720, (220, 226, 225), 26)
        if self.screen == "play":
            if starting:
                self.draw_title(opacity=max(0, 1 - progress / .7), offset=round(-72 * ease),
                                start_label=self.title_start_label, selected=0)
                return
            if self.passage_camera.arrival_time is not None and not self.game.modal_open:
                return
            if self.game.rehearsal and not (self.game.modal_open or self.game.stage_complete):
                frame(22, 615, 154, 28)
                self.small.draw(99, 630, "F1   리허설", ACCENT, "center")
            return
        if self.screen == "title":
            self.draw_title(selected=self.selected)
            return
        self.draw_overlay()
        self.draw_buttons()

    def draw_play(self):
        game = self.game
        if game.stage_complete and game.next_room in FORWARD_DESTINATIONS:
            self.passage_camera.draw_departure(game, north=True, duration=FORWARD_DURATION)
        elif game.stage_complete and game.next_room in BACKTRACK_DESTINATIONS:
            self.passage_camera.draw_departure(game, north=False, duration=BACKTRACK_DURATION)
        elif self.passage_camera.arrival_time is not None and not game.modal_open:
            self.passage_camera.draw_arrival(game)
        else:
            game.draw()

    def failure_menu_x(self):
        return 76 if self.game.reporter.x >= WIDTH / 2 else 858

    def draw_game_over(self):
        x = self.failure_menu_x()
        shade = (10, 16, 20)
        panel(0, 0, 1280, 720, shade, 62)
        if x == 76:
            panel(0, 0, 446, 720, shade)
            for i in range(25):
                panel(446 + i * 6, 0, 6, 720, shade, 255 * (1 - i / 25) ** 1.7)
        else:
            panel(834, 0, 446, 720, shade)
            for i in range(25):
                panel(828 - i * 6, 0, 6, 720, shade, 255 * (1 - i / 25) ** 1.7)

        title = self.heading.fit(self.game.capture_reason, 350)
        self.heading.draw(x, 463, title, LIGHT)
        self.small.draw(x, 402, "확보한 기록과 도구는 유지됩니다.", MUTED)
        panel(x, 367, 260, 1, (66, 68, 62))
        self.small.draw(x, 155, "방향키 선택   Enter 확인", MUTED)

    def draw_title_world(self, reporter, framing, *, flashlight=None):
        def world():
            self.backdrop.draw(reporter, self.title_guard, flashlight=flashlight)

        self.title_camera.draw(world, 1 + .14 * framing,
                               640 - 62 * framing, 360 + 20 * framing)

    def draw_title(self, opacity=1, offset=0, *, start_label=None, selected=0):
        shade = (11, 18, 21)
        alpha = round(255 * opacity)
        if alpha <= 0:
            return
        panel(0, 0, 1280, 720, shade, 45 * opacity)
        panel(offset, 0, 487, 720, shade, alpha)
        for i in range(28):
            panel(offset + 487 + i * 6, 0, 6, 720, shade, alpha * (1 - i / 28) ** 1.45)
        self.title_font.draw(76 + offset, 526, "야간 반출", LIGHT, alpha=alpha)
        panel(80 + offset, 461, 280, 1, (78, 84, 74), alpha)
        self.small.draw(80 + offset, 69, "방향키 선택   Enter 확인", MUTED, alpha=alpha)
        for index, ((_, label), (x, y, _, height)) in enumerate(zip(self.title_choices(), self.title_buttons())):
            if index == 0 and start_label is not None:
                label = start_label
            focused = index == selected
            if focused:
                panel(x + offset, y + 8, 3, height - 16, ACCENT, alpha)
            self.label.draw(x + offset + 20, y + height / 2, label,
                            LIGHT if focused else MUTED, alpha=alpha)

    def draw_scrapbook(self):
        panel(0, 0, 1280, 720, SHADE, 214)
        self.heading.draw(64, 662, "스크랩북")
        self.small.draw(64, 624, f"모은 신문  {len(self.scrapbook)} / {len(KINDS)}   ·   "
                                 "엔딩마다 1면이 이곳에 모인다", MUTED)
        self.small.draw(1216, 662, "Esc  뒤로", MUTED, "right")
        width, height, gap = 224, 470, 14
        left = (1280 - len(KINDS) * width - (len(KINDS) - 1) * gap) / 2
        for index, kind in enumerate(KINDS):
            x, y = left + index * (width + gap), 116
            page = self.scrapbook.pages.get(kind)
            self.draw_clipping(x, y, width, height, kind, page)

    def interface(self):
        # The scrapbook borrows the game's photo drawing; build it only when first needed.
        if getattr(self, "_interface", None) is None:
            self._interface = Interface()
        return self._interface

    def draw_clipping(self, x, y, width, height, kind, page):
        top = y + height
        label = KIND_LABELS[kind]
        if page is None:
            panel(x, y, width, height, (24, 32, 34))
            panel(x + 1, y + 1, width - 2, height - 2, (14, 21, 24))
            self.small.draw(x + width / 2, top - 34, label, MUTED, "center")
            self.title_font.draw(x + width / 2, y + height / 2 + 36, "?", (52, 62, 62), "center")
            self.small.draw(x + width / 2, y + 150, "아직 모으지 못한 신문", MUTED, "center")
            for row, line in enumerate(self.small.wrap("조건 · " + KIND_HINTS[kind], width - 32)):
                self.small.draw(x + 16, y + 104 - row * 22, line, (150, 164, 156))
            return
        panel(x + 5, y - 5, width, height, (4, 9, 12))
        panel(x, y, width, height, PAPER)
        self.small.draw(x + width / 2, top - 28, "새벽일보", INK, "center")
        panel(x + 14, top - 46, width - 28, 2, INK)
        panel(x + 14, top - 50, width - 28, 1, INK)
        panel(x + 14, top - 82, 74, 22, RUST)
        self.small.draw(x + 51, top - 71, label, PAPER, "center")
        if page.get("verified"):
            panel(x + 94, top - 82, 74, 22, INK)
            self.small.draw(x + 131, top - 71, "교차 검증", PAPER, "center")
        row_y = top - 112
        for line in self.label.wrap(page["headline"], width - 28)[:4]:
            self.label.draw(x + 14, row_y, line, INK)
            row_y -= 30
        if page.get("subhead"):
            for line in self.small.wrap(page["subhead"], width - 28)[:2]:
                self.small.draw(x + 14, row_y - 4, line, RUST)
                row_y -= 21
        file = page.get("photo")
        if file:
            if file not in self.clipping_photos:
                self.clipping_photos[file] = Photo("", "", file=file)
            image = self.clipping_photos[file].picture()
            if image is not None:
                tilt = -6 if KINDS.index(kind) % 2 else 6
                self.interface().polaroid(image, "", x + width / 2, y + 185, tilt, width=108, height=86)
        panel(x + 14, y + 126, width - 28, 1, (160, 135, 101))
        elapsed = page.get("elapsed", 0)
        details = (f"현장 {elapsed // 60:02}:{elapsed % 60:02}  ·  재시도 {page.get('retries', 0)}",
                   f"증거 사진 {page.get('evidence', 0)}/4",
                   f"{page.get('date', '')}  ·  {page.get('count', 1)}회 발행")
        for row, line in enumerate(details):
            self.small.draw(x + 14, y + 100 - row * 26, line, INK)

    def draw_overlay(self):
        if self.screen == "scrapbook":
            self.draw_scrapbook()
            return
        panel(0, 0, 1280, 720, SHADE, 182)
        if self.screen == "pause":
            x, y, width, height = 392, 122, 496, 476
            heading, title_y = "일시정지", 529
        elif self.screen == "settings":
            x, y, width, height = 300, 145, 680, 450
            heading, title_y = "설정", 551
        else:
            x, y, width, height = 300, 101, 680, 518
            heading, title_y = "조작 방법", 556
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
            self.small.draw(338, 499, "화면과 소리를 각각 조절합니다. 0%는 음소거입니다.", MUTED)
            note = "설정을 저장할 수 없습니다. 이번 실행에만 적용됩니다." if self.save_failed else "좌우 방향키 또는 클릭으로 변경"
            self.small.draw(338, 174, note, MUTED)
        else:
            self.small.draw(640, 158, "Esc  계속하기", MUTED, "center")

    def draw_buttons(self):
        for index, ((action, label), (x, y, width, height)) in enumerate(zip(self.choices(), self.buttons())):
            focused = index == self.selected
            if self.screen == "game_over":
                if focused:
                    panel(x, y, width, height, (33, 41, 41))
                    panel(x, y + 8, 3, height - 16, ACCENT)
                self.label.draw(x + 20, y + height / 2, label, LIGHT if focused else MUTED)
                continue
            panel(x, y, width, height, GOLD if focused else (49, 63, 62))
            panel(x + 1, y + 1, width - 2, height - 2, FOCUS if focused else DARK)
            if focused:
                panel(x, y, 3, height, ACCENT)
            self.label.draw(x + 20, y + height / 2 + 1, label, LIGHT if focused else MUTED)
            if action in ("brightness", "music_volume", "effects_volume"):
                value = BRIGHTNESS[self.settings.brightness] if action == "brightness" else f"{getattr(self.settings, action)}%"
                self.small.draw(x + width - 103, y + height / 2, value, ACCENT, "center")
                self.small.draw(x + width - 165, y + height / 2, "<", ACCENT, "center")
                self.small.draw(x + width - 41, y + height / 2, ">", ACCENT, "center")
