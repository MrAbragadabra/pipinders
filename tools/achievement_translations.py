"""Generate the public achievement dictionary from the bundled BACAP resource pack."""
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
LANG = "assets/minecraft/lang/ru_ru.json"


def dictionary(site):
    site = Path(site)
    with ZipFile(site / "resources/BACAP.zip") as archive:
        # BACAP's language file contains # comments and one JSON pair per line.
        lines = archive.read(LANG).decode("utf-8-sig").splitlines()
    titles = {}
    for line in lines:
        line = line.strip()
        if line.startswith('"'):
            titles.update(json.loads("{" + line.rstrip(",") + "}"))
    titles = {key: value for key, value in titles.items()
              if isinstance(value, str) and value.strip()}
    if not titles:
        raise ValueError("Empty BACAP Russian translation dictionary")

    # Historical definitions give exact ID aliases for translation-component keys
    # returned by Paper. Do not guess if the same ID changed names across seasons.
    candidates = {}
    for season in (1, 2):
        history = site / "assets/history" / f"season-{season}.json"
        if not history.exists():
            continue
        data = json.loads(history.read_text(encoding="utf-8"))
        for records in (data["catalog"], data["categories"]):
            for key, entry in records.items():
                translation = titles.get(entry["title"])
                if translation:
                    candidates.setdefault(key, set()).add(translation)
    ids = {key: next(iter(values)) for key, values in candidates.items() if len(values) == 1}
    return {"titles": titles, "ids": ids}


def write_dictionary(site, destination):
    destination.write_text(json.dumps(dictionary(site), ensure_ascii=False,
                                      sort_keys=True, separators=(",", ":")) + "\n",
                           encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    write_dictionary(ROOT / "site", args.destination)
