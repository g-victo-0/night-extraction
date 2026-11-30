"""Newspapers collected across runs. Each ending kind fills one page of the scrapbook."""
import json
import os
import shutil
from datetime import date, datetime
from pathlib import Path

from newspaper import KINDS


def default_path():
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config")
    return folder / "NightExtraction" / "scrapbook.json"


def pictures_folder():
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    return home / "Pictures" / "야간 반출"


def export_page(source):
    """Copy a saved front page into the user's Pictures folder. Return the new path or None."""
    if not source or not Path(source).exists():
        return None
    target = pictures_folder() / f"새벽일보_{datetime.now():%Y%m%d_%H%M%S}.png"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    except OSError:
        return None
    return target


class Scrapbook:
    """Without a path the scrapbook lives in memory only (tests and tools)."""

    def __init__(self, path=None):
        self.path = path
        self.pages = {}
        if path is None:
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            self.pages = {kind: page for kind, page in data.items() if kind in KINDS and isinstance(page, dict)}

    def __len__(self):
        return len(self.pages)

    def files(self):
        """Image files the scrapbook still shows, so photo cleanup keeps them."""
        return [page[key] for page in self.pages.values() for key in ("photo", "page") if page.get(key)]

    def record(self, page, stats, evidence, photo=None, front_page=None):
        """Keep the latest edition of this kind. Return True when the kind is new."""
        new = page.kind not in self.pages
        count = 1 if new else self.pages[page.kind].get("count", 0) + 1
        self.pages[page.kind] = {
            "headline": page.headline,
            "subhead": page.subhead,
            "verified": page.verified,
            "elapsed": int(stats.elapsed),
            "retries": stats.retries,
            "evidence": evidence,
            "date": date.today().isoformat(),
            "count": count,
            "photo": photo,
            "page": front_page,
        }
        self.save()
        return new

    def save(self):
        if self.path is None:
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.pages, ensure_ascii=False), encoding="utf-8")
        except OSError:
            return False
        return True
