"""Enrich a private history review with matching historical datapacks.
Never writes to the live database or publishes pack contents.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

PATH = re.compile(r'data/([^/]+)/advancements?/(.+)\.json')


def catalog(path):
    definitions = {}
    repaired = []
    with ZipFile(path) as pack:
        meta = json.loads(pack.read('pack.mcmeta'))
        for entry in pack.infolist():
            match = PATH.fullmatch(entry.filename)
            if not match:
                continue
            if entry.file_size > 16 * 1024 * 1024:
                raise ValueError('Oversized advancement definition')
            key = match[1] + ':' + match[2]
            if key in definitions:
                raise ValueError('Duplicate advancement: ' + key)
            raw = pack.read(entry).decode('utf-8-sig')
            try:
                definition = json.loads(raw)
            except json.JSONDecodeError:
                # Historical pack 1.18.1 contains invalid escaped apostrophes in SNBT strings.
                # Normalize for metadata reading only; never modify the original pack.
                if "\\'" not in raw:
                    raise
                definition = json.loads(raw.replace("\\'", "'"))
                repaired.append(key)
            definitions[key] = definition
    def root(key):
        visited = set()
        while key in definitions and key not in visited:
            visited.add(key)
            parent = definitions[key].get('parent')
            if not parent:
                return key
            key = parent if ':' in parent else 'minecraft:' + parent
        raise ValueError('Unresolved advancement parent: ' + key)
    def title(display):
        value = display['title']
        if isinstance(value, str):
            return value
        return value.get('fallback') or value.get('text') or value['translate']
    visible = {}
    for key, definition in definitions.items():
        display = definition.get('display')
        if not isinstance(display, dict):
            continue
        visible[key] = dict(title=title(display), root=root(key), frame=display.get('frame', 'task'),
                            hidden=display.get('hidden') in (True, 'true'))
    counts = Counter(item['root'] for item in visible.values())
    categories = {key: dict(title=visible[key]['title'], total=count) for key, count in sorted(counts.items())}
    return definitions, visible, categories, dict(pack_format=meta['pack']['pack_format'],
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(), normalized_metadata=repaired)


def enrich(review, source, packs):
    if {s['season'] for s in review['seasons']} != {1, 2}:
        raise ValueError('Expected exactly two historical seasons')
    with ZipFile(source) as world:
        for season in review['seasons']:
            number = season['season']
            definitions, visible, categories, meta = catalog(packs[number])
            unknown = Counter()
            holders = Counter()
            for player in season['players']:
                path = f"{number}/advancements/{player['archive_id']}.json"
                if world.getinfo(path).file_size > 32 * 1024 * 1024:
                    raise ValueError('Oversized player advancements')
                data = json.loads(world.read(path))
                completed = {key for key, val in data.items() if isinstance(val, dict) and val.get('done') is True}
                if len(completed) != player['completed_raw']:
                    raise ValueError('Review and source differ: ' + path)
                unknown.update(key for key in completed if key not in definitions and not key.startswith('minecraft:recipes/'))
                player['achievement_ids'] = sorted(completed & visible.keys())
                player['completed_without_display'] = len(completed & definitions.keys() - visible.keys())
                holders.update(player['achievement_ids'])
            season['catalog'] = {key: dict(item, holders=holders[key]) for key, item in visible.items()}
            season['categories'] = categories
            season['pack'] = meta
            season['unknown_nonrecipe_completed'] = dict(unknown)
    review['format'] = 2
    review['note'] = 'Achievements matched to supplied season-specific display definitions and actual parent roots. Counts include earned hidden advancements. Unknown non-recipe IDs are reported separately. Offline identities remain unverified for login.'
    return review


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('review', 'source', 'pack1', 'pack2', 'output'):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    result = enrich(json.loads(a.review.read_text(encoding='utf-8')), a.source, {1: a.pack1, 2: a.pack2})
    with a.output.open('x', encoding='utf-8') as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    for s in result['seasons']:
        print(f"Season {s['season']}: {len(s['catalog'])} displayed advancements, {len(s['categories'])} tabs; "
              f"{sum(len(p['achievement_ids']) for p in s['players'])} completions; "
              f"{len(s['unknown_nonrecipe_completed'])} unknown non-recipe IDs")


if __name__ == '__main__':
    main()
