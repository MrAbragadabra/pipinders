import argparse
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

SEASONS = ("season-1", "season-2")


def verify_history(root):
    paths = [root / "assets/history" / f"season-{n}.json" for n in (1, 2)]
    if not any(path.exists() for path in paths):
        print("Historical statistics not published; screenshot galleries remain available.")
        return
    for season, path in enumerate(paths, 1):
        if not path.is_file() or path.is_symlink():
            raise SystemExit(f"Missing or unsafe history file: {path.name}")
        raw = path.read_text(encoding="utf-8")
        if re.search(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", raw, re.I):
            raise SystemExit("UUID must not appear in static history")
        data = json.loads(raw)
        if set(data) != {"schema", "season", "pack", "players", "categories", "catalog"} or data["schema"] != 1 or data["season"] != season:
            raise SystemExit("Invalid history schema")
        if not data["players"]:
            raise SystemExit("Empty history")
        names = set()
        earned = set()
        for player in data["players"]:
            if set(player) != {"nickname", "stats", "earned"} or not isinstance(player["nickname"], str) or player["nickname"] in names:
                raise SystemExit("Invalid historical player")
            names.add(player["nickname"])
            if set(player["stats"]) != {"ticks", "walkCm", "mined", "mobs", "kills", "jumps", "deaths"} or any(type(v) is not int or v < 0 or v >= 2**53 for v in player["stats"].values()):
                raise SystemExit("Invalid historical statistics")
            ids = player["earned"]
            if len(set(ids)) != len(ids) or not set(ids) <= data["catalog"].keys():
                raise SystemExit("Unknown or duplicate earned advancement")
            earned.update(ids)
        for key, award in data["catalog"].items():
            if set(award) != {"title", "root", "hidden"} or award["root"] not in data["categories"] or (award["hidden"] and key not in earned):
                raise SystemExit("Invalid or unearned secret advancement")
        for cat in data["categories"].values():
            if set(cat) != {"title", "total"} or type(cat["total"]) is not int or cat["total"] <= 0:
                raise SystemExit("Invalid historical category")
    print("Historical statistics verified")


def verify(root):
    root = root.resolve()
    for name in ("players.html", "index.html", "404.html", "gallery.html", "privacy.html", "consent.html", "gallery/manifest.json", "CNAME"):
        if not (root / name).is_file():
            raise SystemExit(f"Missing file: {name}")
    manifest = json.loads((root / "gallery/manifest.json").read_text(encoding="utf-8"))
    if manifest.get("version") != 1:
        raise SystemExit("Unsupported gallery manifest version")
    for season in SEASONS:
        for item in manifest["seasons"][season]:
            for key, folder in (("src", f"gallery/{season}"), ("thumb", f"assets/images/gallery-thumbs/{season}")):
                url = urlsplit(item[key])
                prefix = f"./{folder}/"
                if url.scheme or url.netloc or url.query or url.fragment or not url.path.startswith(prefix):
                    raise SystemExit(f"Invalid gallery path: {item[key]}")
                name = unquote(url.path[len(prefix):], errors="strict")
                if not name or name.startswith(".") or any(c in name for c in ("/", "\\", "\x00")):
                    raise SystemExit(f"Invalid gallery filename: {name!r}")
                path = root / folder / name
                if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                    raise SystemExit(f"Missing or unsafe gallery asset: {path}")
    verify_history(root)
    print("Website and gallery verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent / "_site")
    verify(parser.parse_args().root)
