import pico2d

from player import Reporter
from room import Archive
from ui import Interface, frame, panel


class Game:
    def __init__(self):
        self.room = Archive()
        self.reporter = Reporter(self.room.spawn)
        self.ui = Interface()
        self.reading = None
        self.map_open = False
        self.toast = ""
        self.toast_time = 0.0
        self.focus_name = None
        self.focus_time = 0.0

    def notify(self, text):
        self.toast = text
        self.toast_time = 2.5

    def read(self, title, *lines):
        self.reading = (title, lines)
        self.reporter.stop()
        self.focus_name = None
        self.focus_time = 0.0

    def investigate(self):
        item = self.room.interaction(self.reporter)
        if item is None:
            return
        if self.room.read_note(self.reporter):
            self.read(
                "누군가 남긴 쪽지",
                "길을 찾는 이에게.",
                "남문을 등지고 왼편, 가장 가까운 책장.",
                "아랫칸의 낡은 책 두 권 사이에",
                "이 서고의 길을 접어 두었다.",
            )
        elif self.room.take_map(self.reporter):
            self.room.searched_shelves.add(item.name)
            self.read(
                "접힌 서고 지도",
                "책 사이에서 접힌 종이를 꺼냈다.",
                "서가와 출입문이 표시된 서고 지도다.",
                "지도를 가방에 챙겼다.",
                "Caps Lock을 눌러 펼쳐 볼 수 있다.",
            )
        else:
            self.room.searched_shelves.add(item.name)
            if self.room.map_collected:
                result = "더 챙길 만한 것은 보이지 않는다."
            elif self.room.map_clue_found:
                result = "쪽지에 적힌 책장은 다른 곳인 듯하다."
            else:
                result = "이 많은 책을 무작정 뒤질 수는 없겠다."
            self.read("책장 조사", "오래된 장부와 먼지 쌓인 책이 빼곡하다.", result)

    def handle_key(self, key):
        if self.reading is not None:
            if key in (pico2d.SDLK_ESCAPE, pico2d.SDLK_e):
                self.reading = None
            return True
        if key == pico2d.SDLK_ESCAPE:
            if self.map_open:
                self.map_open = False
                return True
            return False
        if key == pico2d.SDLK_CAPSLOCK:
            if self.room.map_collected:
                self.map_open = not self.map_open
                self.reporter.stop()
            else:
                self.notify("서고의 지도를 아직 찾지 못했다.")
        elif key == pico2d.SDLK_e and not self.map_open:
            self.investigate()
        return True

    def update(self, dt, horizontal, vertical):
        self.toast_time = max(0, self.toast_time - dt)
        if not self.map_open and self.reading is None:
            self.reporter.update(dt, horizontal, vertical, self.room)
        target = self.room.interaction(self.reporter) if not self.map_open and self.reading is None else None
        name = target.name if target else None
        if name != self.focus_name:
            self.focus_name = name
            self.focus_time = 0.0
        if target:
            self.focus_time = min(0.16, self.focus_time + dt)

    def draw_map(self):
        frame(208, 75, 864, 570)
        self.ui.heading.draw(242, 610, "서고 지도")
        self.ui.small.draw(1036, 610, "Caps Lock / Esc  닫기", align="right")
        factor = 760 / 1672
        x_offset, y_offset = 260, 136
        self.room.draw_overview(x_offset, y_offset, 760)
        panel(x_offset + self.reporter.x * factor - 5, y_offset + self.reporter.y * factor - 5,
              10, 10, (243, 211, 132))
        self.ui.map_label(640, 551, "북문")
        self.ui.map_label(640, 166, "남문")
        self.ui.small.draw(244, 108, "금색 표시  현재 위치", (234, 210, 148))
        self.ui.small.draw(1036, 108, "책장과 벽  이동 불가", align="right")

    def draw(self):
        self.room.draw(self.reporter)
        if self.map_open:
            self.draw_map()
            return
        if self.reading is not None:
            title, lines = self.reading
            self.ui.document(title, lines, self.reporter.x)
            return
        self.ui.room_heading(self.room.map_collected)
        if self.toast_time > 0:
            self.ui.toast(self.toast)
        item = self.room.interaction(self.reporter)
        if item is not None:
            label = "글 자세히 보기" if item.name == "reading-table" else "책장 조사하기"
            if item.name == "reading-table":
                title = "쪽지 · 읽음" if self.room.map_clue_found else "중앙 열람대"
            elif item.name == self.room.map_shelf and self.room.map_collected:
                title = "책장 · 지도 발견"
            else:
                title = "책장 · 조사함" if item.name in self.room.searched_shelves else "서고 책장"
            progress = self.focus_time / 0.16 if self.focus_name == item.name else 0
            self.ui.interaction(self.reporter, item, title, label, progress)
