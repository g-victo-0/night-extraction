"""Edit the room JSON that the game loads. Run: python tools/map_editor.py"""
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from map_geometry import FOOT_HALF_DEPTH, FOOT_HALF_WIDTH, feet_overlap, footprint, object_size

ROOT = PROJECT / "assets"
ROOMS = {"서고": "archive", "복원실": "restoration", "감시회랑": "gallery", "기밀문서고": "vault"}
LAYERS = {
    "floorBounds": ("이동 경계", "#b6e0bd"),
    "fixedObstacles": ("벽 / 가구 충돌", "#f1a476"),
    "furniture": ("가구 배치", "#ffc674"),
    "hazards": ("함정", "#fa7766"),
    "stations": ("조사 지점", "#86d3ea"),
    "locker": ("사물함", "#86d3ea"),
    "exit": ("북문", "#86d3ea"),
    "spawn": ("입구", "#9bdc99"),
    "returnSpawn": ("귀환 지점", "#9bdc99"),
    "hearingPatrol": ("청각 경비 순찰", "#87c1e7"),
    "reservePatrol": ("증원 순찰", "#ed9688"),
    "patrol": ("초기 순찰", "#f0d084"),
    "fullPatrol": ("전체 순찰", "#c6a1f0"),
}
LAYER_KEYS = {label: key for key, (label, _) in LAYERS.items()}
RECTS = {"floorBounds", "fixedObstacles", "hazards"}
OBJECTS = ("exit", "locker", "furniture", "stations")
SINGLE = {"floorBounds", "spawn", "returnSpawn", "locker", "exit"}
PATROLS = ("patrol", "fullPatrol", "hearingPatrol", "reservePatrol")
APPENDABLE = ("fixedObstacles", "hazards", *PATROLS)


class Editor:
    def __init__(self, root):
        self.root = root
        self.data = None
        self.selected = None
        self.drag = None
        self.dirty = False
        self.photos = {}
        self.image_scale = None
        root.title("야간 반출 | 맵 에디터")
        root.geometry("1370x720")
        root.minsize(920, 540)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-s>", lambda _: self.save())

        bar = ttk.Frame(root, padding=9)
        bar.pack(fill="x")
        self.room = tk.StringVar(value="서고")
        picker = ttk.Combobox(bar, textvariable=self.room, values=list(ROOMS), width=12, state="readonly")
        picker.pack(side="left")
        picker.bind("<<ComboboxSelected>>", self.change_room)
        ttk.Button(bar, text="저장  Ctrl+S", command=self.save).pack(side="left", padx=9)
        self.status = tk.StringVar()
        ttk.Label(bar, textvariable=self.status).pack(side="left")
        body = ttk.Frame(root, padding=(9, 0, 9, 9))
        body.pack(fill="both", expand=True)
        side = ttk.Frame(body, padding=(10, 0, 0, 0))
        side.pack(side="right", fill="y")
        self.canvas = tk.Canvas(body, bg="#121c20", highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.canvas.bind("<Button-1>", self.pick)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", lambda _: setattr(self, "drag", None))

        ttk.Label(side, text="레이어와 개체").pack(anchor="w")
        self.layer = tk.StringVar(value=next(iter(LAYER_KEYS)))
        layer_picker = ttk.Combobox(side, textvariable=self.layer, values=list(LAYER_KEYS), state="readonly", width=23)
        layer_picker.pack(fill="x", pady=5)
        layer_picker.bind("<<ComboboxSelected>>", lambda _: self.refresh_items())
        self.items = tk.Listbox(side, height=8, exportselection=False)
        self.items.pack(fill="x")
        self.items.bind("<<ListboxSelect>>", self.pick_list)
        self.fields = ttk.Frame(side)
        self.fields.pack(fill="x", pady=7)
        ttk.Button(side, text="좌표 적용", command=self.apply).pack(fill="x", pady=2)
        ttk.Button(side, text="현재 레이어에 추가", command=self.add).pack(fill="x", pady=2)
        ttk.Button(side, text="선택 삭제", command=self.remove).pack(fill="x", pady=2)
        ttk.Label(side, text="선택한 레이어의 개체를 끌어서 이동\n충돌·함정 크기는 좌표로 조절\n저장 후 게임을 다시 실행해 반영").pack(anchor="w", pady=10)
        self.load("서고")

    def active_layer(self):
        return LAYER_KEYS[self.layer.get()]

    def entries(self, key):
        if key in SINGLE:
            return [self.data[key]] if key in self.data else []
        return self.data.get(key, [])

    def coords(self, key, index):
        entry = self.entries(key)[index]
        return entry["position"] if key in OBJECTS else entry

    def change_room(self, _):
        name = self.room.get()
        if self.confirm_discard():
            self.load(name)
        else:
            self.room.set(self.name)

    def confirm_discard(self):
        return not self.dirty or messagebox.askyesno("저장하지 않은 변경", "변경을 버리고 계속할까요?")

    def close(self):
        if self.confirm_discard():
            self.root.destroy()

    def load(self, name):
        self.name = name
        self.path = ROOT / "maps" / f"{ROOMS[name]}-layout.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8"))
        self.background = Image.open(ROOT / "maps" / self.data["background"]).convert("RGBA")
        self.images = {}
        for key in OBJECTS:
            for entry in self.entries(key):
                filename = entry.get("image")
                if filename and filename not in self.images:
                    self.images[filename] = Image.open(ROOT / "props" / filename).convert("RGBA")
        self.photos.clear()
        self.dirty = False
        self.status.set(f"{name} 불러옴")
        self.refresh_items()

    def refresh_items(self, index=0):
        key = self.active_layer()
        self.items.delete(0, "end")
        for i, entry in enumerate(self.entries(key)):
            name = entry.get("id", LAYERS[key][0]) if isinstance(entry, dict) else LAYERS[key][0]
            self.items.insert("end", f"{i + 1}. {name}")
        self.selected = None
        if self.items.size():
            self.choose(key, min(index, self.items.size() - 1))
        else:
            self.refresh_fields()
            self.draw()

    def choose(self, key, index):
        self.selected = (key, index)
        self.items.selection_clear(0, "end")
        self.items.selection_set(index)
        self.refresh_fields()
        self.draw()

    def pick_list(self, _):
        if self.items.curselection():
            self.choose(self.active_layer(), self.items.curselection()[0])

    def refresh_fields(self):
        for child in self.fields.winfo_children():
            child.destroy()
        self.values = []
        if self.selected is None:
            return
        key, index = self.selected
        labels = ("왼쪽 X", "아래 Y", "오른쪽 X", "위 Y") if key in RECTS else ("X", "Y")
        for i, (label, value) in enumerate(zip(labels, self.coords(key, index))):
            ttk.Label(self.fields, text=label, width=10).grid(row=i, column=0, sticky="w")
            variable = tk.StringVar(value=str(value))
            entry = ttk.Entry(self.fields, textvariable=variable, width=10)
            entry.grid(row=i, column=1, pady=2)
            entry.bind("<Return>", lambda _: self.apply())
            self.values.append(variable)

    def update_coords(self, key, index, values):
        limit_x, limit_y = self.data["size"]
        if not all(0 <= v <= (limit_x if i % 2 == 0 else limit_y) for i, v in enumerate(values)):
            return False
        if key in RECTS and not (values[2] > values[0] and values[3] > values[1]):
            return False
        current = self.coords(key, index)
        if current != values:
            current[:] = values
            self.changed()
        return True

    def apply(self):
        if self.selected is None:
            return
        try:
            values = [int(value.get()) for value in self.values]
        except ValueError:
            messagebox.showwarning("좌표", "정수 좌표를 입력하세요.")
            return
        if not self.update_coords(*self.selected, values):
            messagebox.showwarning("좌표", "맵 범위와 사각형의 좌우·상하 순서를 확인하세요.")
        self.refresh_fields()
        self.draw()

    def add(self):
        key = self.active_layer()
        if key not in APPENDABLE:
            self.status.set("새로 추가할 수 있는 레이어: 충돌 · 함정 · 순찰")
            return
        if key in PATROLS and key not in self.data:
            self.status.set("이 구역에서 사용하지 않는 순찰 레이어입니다.")
            return
        items = self.data.setdefault(key, [])
        items.append([768, 430, 904, 490] if key in RECTS else [836, 460])
        self.changed()
        self.refresh_items(len(items) - 1)

    def remove(self):
        if not self.selected:
            return
        key, index = self.selected
        if key not in APPENDABLE or (key in PATROLS and len(self.entries(key)) <= 2):
            self.status.set("기본 개체와 순찰점 두 개는 유지해야 합니다.")
            return
        del self.data[key][index]
        self.changed()
        self.refresh_items(index)

    def changed(self):
        self.dirty = True
        self.status.set(f"{self.name} · 저장하지 않은 변경")

    def save(self):
        left, bottom, right, top = self.data["floorBounds"]
        if right - left < 40 or top - bottom < 40:
            messagebox.showwarning("이동 경계", "이동 경계의 폭과 높이는 각각 40 이상이어야 합니다.")
            return
        obstacles = self.data["fixedObstacles"] + [
            footprint(entry) for layer in ("furniture", "locker", "stations")
            for entry in self.entries(layer) if "footprint" in entry
        ]
        for key in ("spawn", "returnSpawn", *PATROLS):
            if any(not (left + FOOT_HALF_WIDTH <= x <= right - FOOT_HALF_WIDTH
                        and bottom + FOOT_HALF_DEPTH <= y <= top - FOOT_HALF_DEPTH)
                   for x, y in self.entries(key)):
                messagebox.showwarning("이동 경계", f"{LAYERS[key][0]} 위치가 이동 경계 밖에 있습니다.")
                return
            if any(feet_overlap(x, y, obstacle)
                   for x, y in self.entries(key) for obstacle in obstacles):
                messagebox.showwarning("충돌 영역", f"{LAYERS[key][0]} 위치가 가구나 벽과 겹칩니다.")
                return
        temporary = self.path.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(self.data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(self.path)
        except OSError as error:
            messagebox.showerror("저장 실패", str(error))
            return
        self.dirty = False
        self.status.set(f"{self.name} · {self.path.name} 저장 완료")

    def screen(self, x, y):
        return self.ox + x * self.scale, self.oy + (self.data["size"][1] - y) * self.scale

    def draw(self):
        if not self.data:
            return
        canvas = self.canvas
        canvas.delete("all")
        w, h = self.data["size"]
        self.scale = min(max(1, canvas.winfo_width()) / w, max(1, canvas.winfo_height()) / h)
        width, height = max(1, round(w * self.scale)), max(1, round(h * self.scale))
        if self.image_scale != self.scale:
            self.image_scale = self.scale
            self.photos.clear()
        self.ox = (canvas.winfo_width() - width) / 2
        self.oy = (canvas.winfo_height() - height) / 2
        self.draw_image(self.background, self.ox, self.oy, width, height)
        props = [entry for key in OBJECTS for entry in self.entries(key) if entry.get("image")]
        for entry in sorted(props, key=lambda entry: -entry["position"][1]):
            source = self.images[entry["image"]]
            prop_w, prop_h = object_size(entry, source.width, source.height)
            x, y = self.screen(entry["position"][0] - prop_w / 2, entry["position"][1] + prop_h)
            self.draw_image(source, x, y, max(1, round(prop_w * self.scale)), max(1, round(prop_h * self.scale)))
        current = self.active_layer()
        for key in [key for key in LAYERS if key != current] + [current]:
            self.draw_layer(key, key == current)

    def draw_image(self, source, x, y, width, height):
        key = (id(source), width, height)
        if key not in self.photos:
            self.photos[key] = ImageTk.PhotoImage(source.resize((width, height), Image.Resampling.BILINEAR))
        self.canvas.create_image(x, y, image=self.photos[key], anchor="nw")

    def draw_layer(self, key, active):
        canvas = self.canvas
        color = LAYERS[key][1]
        entries = self.entries(key)
        if key in PATROLS and len(entries) > 1:
            path = [v for point in [*entries, entries[0]] for v in self.screen(*point)]
            canvas.create_line(*path, fill=color, dash=(5, 5), width=2 if active else 1)
        for i, _ in enumerate(entries):
            coords = self.coords(key, i)
            tags = (f"object-{i}",) if active else ()
            line = 3 if self.selected == (key, i) else 1
            if key in RECTS:
                x0, y0 = self.screen(coords[0], coords[3])
                x1, y1 = self.screen(coords[2], coords[1])
                canvas.create_rectangle(x0, y0, x1, y1, outline=color, width=line, tags=tags,
                                        fill="#983b31" if key == "hazards" else "",
                                        stipple="gray25" if key == "hazards" else "")
            else:
                x, y = self.screen(*coords)
                if key in OBJECTS and "footprint" in entries[i]:
                    l, b, r, t = footprint(entries[i])
                    x0, y0 = self.screen(l, t)
                    x1, y1 = self.screen(r, b)
                    canvas.create_rectangle(x0, y0, x1, y1, outline=color, width=line, tags=tags)
                canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=color, outline="#11191b", width=line, tags=tags)
                if active:
                    canvas.create_text(x + 9, y + 9, text=str(i + 1), fill=color, anchor="nw")

    def pick(self, event):
        key = self.active_layer()
        for item in reversed(self.canvas.find_overlapping(event.x - 5, event.y - 5, event.x + 5, event.y + 5)):
            for tag in self.canvas.gettags(item):
                if tag.startswith("object-"):
                    index = int(tag[7:])
                    self.choose(key, index)
                    self.drag = (event.x, event.y, list(self.coords(key, index)))
                    return
        if key in RECTS:
            # The inside of an outline is selectable as well as its edges.
            for index in reversed(range(len(self.entries(key)))):
                left, bottom, right, top = self.coords(key, index)
                x0, y0 = self.screen(left, top)
                x1, y1 = self.screen(right, bottom)
                if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                    self.choose(key, index)
                    self.drag = (event.x, event.y, list(self.coords(key, index)))
                    return

    def move(self, event):
        if not self.drag:
            return
        x, y, previous = self.drag
        dx = round((event.x - x) / self.scale)
        dy = round((y - event.y) / self.scale)
        coords = [value + (dy if i % 2 else dx) for i, value in enumerate(previous)]
        if self.update_coords(*self.selected, coords):
            for variable, value in zip(self.values, coords):
                variable.set(str(value))
            self.draw()


if __name__ == "__main__":
    window = tk.Tk()
    Editor(window)
    window.mainloop()
