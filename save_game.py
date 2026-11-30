"""Autosave checkpoints written each time the reporter enters a room."""
from dataclasses import asdict, fields
import json
import os
from pathlib import Path

from archive_story import ArchiveProgress
from game import Game
from photo import Photo
from gallery import Gallery
from restoration import Restoration
from vault import Vault


VERSION = 1


def default_path():
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config")
    return folder / "NightExtraction" / "save.json"


class SaveSlot:
    """One autosave file. A slot without a path keeps the save in memory only."""

    def __init__(self, path=None):
        self.path = path
        self.memory = None

    def read(self):
        if self.path is None:
            return self.memory
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("version") == VERSION else None

    @property
    def exists(self):
        return self.read() is not None

    def write(self, data):
        if self.path is None:
            self.memory = data
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            return False
        return True

    def clear(self):
        self.memory = None
        if self.path is not None:
            try:
                self.path.unlink()
            except OSError:
                pass


def gate_open(room):
    return room.north_gate_open


def open_gate(room, opened):
    if opened:
        room.north_door.open_amount = 1


def snapshot(app, entry):
    """Collect what the next session needs to rebuild the run from a room entrance."""
    archive = app.archive
    game = app.game
    data = {
        "version": VERSION,
        "entry": entry,
        "seed": archive.case.seed,
        "stats": {"elapsed": game.run_stats.elapsed, "retries": game.run_stats.retries,
                  "camera_alarms": game.run_stats.camera_alarms},
        "progress": asdict(game.progress),
        "journal": [[key, title, list(lines)] for key, (title, lines) in game.journal.entries.items()],
        # Pixels stay in memory; a continued run keeps each photo's caption and evidence.
        "photos": [[photo.room, photo.caption, photo.evidence, photo.file] for photo in game.album.photos],
        "run_id": game.album.run_id,
        "shots": game.album.shots,
        "film": game.album.film,
        "tipped": sorted(game.album.tipped),
        "rehearsal": game.rehearsal,
        "archive": {
            "map_clue_found": archive.room.map_clue_found,
            "map_collected": archive.room.map_collected,
            "searched": sorted(archive.room.searched_shelves),
            "paper_found": sorted(archive.archive_paper.found),
            "paper_slots": list(archive.archive_paper.slots),
            "gate": gate_open(archive.room),
        },
    }
    if app.restoration is not None:
        workshop = app.restoration
        data["restoration"] = {
            "fragments": sorted(workshop.fragments),
            "fitted": sorted(workshop.fitted),
            "switch_known": workshop.switch_known,
            "power": workshop.room.power,
            "map_collected": workshop.room.map_collected,
            "gate": gate_open(workshop.room),
        }
    if app.gallery is not None:
        gallery = app.gallery
        data["campaign"] = asdict(gallery.campaign)
        data["gallery"] = {
            "dial_found": sorted(gallery.dial.found),
            "offsets": list(gallery.dial.offsets),
            "solved": gallery.solved,
            "permit": gallery.permit,
            "supplies_taken": gallery.supplies_taken,
            "returning": gallery.returning,
            "map_collected": gallery.room.map_collected,
            "gate": gate_open(gallery.room),
        }
    if app.vault is not None:
        vault = app.vault
        data["vault"] = {
            "code": list(vault.code),
            "seal_found": sorted(vault.seal.found),
            "known": vault.known,
            "safe_open": vault.safe_open,
            "map_collected": vault.room.map_collected,
        }
    return data


def restore(app, data):
    """Rebuild every visited room and place the reporter at the saved entrance."""
    archive = Game(seed=data["seed"])
    progress = archive.progress
    for field in fields(ArchiveProgress):
        setattr(progress, field.name, bool(data["progress"].get(field.name, False)))
    archive.run_stats.elapsed = float(data["stats"]["elapsed"])
    archive.run_stats.retries = int(data["stats"]["retries"])
    archive.run_stats.camera_alarms = int(data["stats"].get("camera_alarms", 0))
    saved = data["archive"]
    archive.room.map_clue_found = saved["map_clue_found"]
    archive.room.map_collected = saved["map_collected"]
    archive.room.searched_shelves = set(saved["searched"])
    archive.archive_paper.found = set(saved["paper_found"])
    archive.archive_paper.slots[:] = saved["paper_slots"]
    open_gate(archive.room, saved["gate"])
    app.archive = archive
    app.restoration = app.gallery = app.vault = None

    if "restoration" in data:
        saved = data["restoration"]
        workshop = app.restoration = Restoration(archive)
        workshop.fragments = set(saved["fragments"])
        workshop.fitted = set(saved["fitted"])
        workshop.switch_known = saved["switch_known"]
        workshop.room.power = saved["power"]
        workshop.room.map_collected = saved["map_collected"]
        open_gate(workshop.room, saved["gate"])
    if "gallery" in data:
        saved = data["gallery"]
        gallery = app.gallery = Gallery(app.restoration)
        for name, value in data["campaign"].items():
            setattr(gallery.campaign, name, bool(value))
        gallery.dial.found = set(saved["dial_found"])
        gallery.dial.offsets[:] = saved["offsets"]
        gallery.dial.display_offsets[:] = saved["offsets"]
        gallery.solved = saved["solved"]
        gallery.permit = saved["permit"]
        gallery.supplies_taken = saved["supplies_taken"]
        gallery.room.map_collected = saved["map_collected"]
        gallery.targets["star-drawer"].enabled = gallery.solved
        open_gate(gallery.room, saved["gate"])
        if saved["returning"]:
            gallery.returning = True
            gallery.targets["emergency-key"].enabled = gallery.campaign.key_hint and not gallery.campaign.key
            gallery.reinforcement()
    if "vault" in data:
        saved = data["vault"]
        vault = app.vault = Vault(app.gallery)
        vault.code = list(saved["code"])
        vault.seal.found = set(saved["seal_found"])
        vault.known = saved["known"]
        vault.room.map_collected = saved["map_collected"]
        if saved["safe_open"]:
            vault.safe_open = True
            vault.safe_time = vault.SAFE_OPEN_DURATION
            vault.room.north_door.open_amount = 1
        if vault.campaign.documents:
            vault.room.north_door.occupied = False
            vault.reinforcement()

    # Restore the notebook last so room constructors cannot add entries out of order.
    archive.journal.entries = {key: (title, tuple(lines)) for key, title, lines in data["journal"]}
    archive.album.photos[:] = [Photo(room, caption, evidence, file=rest[0] if rest else None)
                               for room, caption, evidence, *rest in data.get("photos", [])]
    archive.album.run_id = data.get("run_id", archive.album.run_id)
    archive.album.shots = int(data.get("shots", len(archive.album.photos)))
    archive.album.film = int(data.get("film", archive.album.film))
    archive.album.tipped = set(data.get("tipped", []))

    entry = data["entry"]
    if entry == "archive-return":
        archive.resume_room(from_north=True)
        game = archive
    elif entry == "restoration":
        app.restoration.resume_room()
        game = app.restoration
    elif entry == "restoration-return":
        app.restoration.resume_room(from_north=True)
        game = app.restoration
    elif entry == "gallery":
        app.gallery.resume_room()
        game = app.gallery
    elif entry == "gallery-return":
        app.gallery.come_back()
        game = app.gallery
    elif entry == "vault":
        app.vault.reenter()
        game = app.vault
    else:
        raise ValueError(f"unknown save entry: {entry}")
    game.rehearsal = bool(data.get("rehearsal", False))
    game.journal_index = max(0, len(game.journal) - 1)
    game.toast_time = 0
    game.notify(f"{game.room.name}에서 이어서 진행한다.")
    app.game = game
    return game
