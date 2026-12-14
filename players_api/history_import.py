"""Read historical Minecraft ZIPs without extracting playerdata or publishing anything.
Run: python history_import.py input.zip output.json
The output is private review material, not a production database migration.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile


def offline_uuid(name):
    return str(UUID(bytes=hashlib.md5(('OfflinePlayer:' + name).encode('utf-8')).digest(), version=3))


def review(source):
    seasons = []
    identities = {}
    with ZipFile(source) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError('Duplicate ZIP entries')
        def load(name):
            if archive.getinfo(name).file_size > 32 * 1024 * 1024:
                raise ValueError('Unexpected JSON size: ' + name)
            return json.loads(archive.read(name))
        for season in (1, 2):
            prefix = str(season) + '/'
            known = {}
            for path in ('usercache.json', 'whitelist.json'):
                for item in load(prefix + path):
                    uid = str(UUID(item['uuid']))
                    known.setdefault(uid, set()).add(item['name'])
            records = []
            stat_files = {Path(p).stem: p for p in names if p.startswith(prefix + 'stats/') and p.endswith('.json')}
            award_files = {Path(p).stem: p for p in names if p.startswith(prefix + 'advancements/') and p.endswith('.json')}
            if set(stat_files) != set(award_files):
                raise ValueError('Stats and advancements differ in season ' + str(season))
            for uid, path in sorted(stat_files.items()):
                if len(known.get(uid, set())) != 1:
                    raise ValueError('Missing or ambiguous nickname: ' + uid)
                name = next(iter(known[uid]))
                if offline_uuid(name) != uid:
                    raise ValueError('Offline UUID mismatch: ' + uid)
                identity = identities.setdefault(uid, {'archive_id': uid, 'nickname': name, 'seasons': [], 'licensed_uuid': None})
                if identity['nickname'] != name:
                    raise ValueError('Conflicting nickname for archive identity')
                identity['seasons'].append(season)
                stat, adv = load(path), load(award_files[uid])
                custom = stat['stats'].get('minecraft:custom', {})
                raw_done = [key for key, value in adv.items() if isinstance(value, dict) and value.get('done') is True]
                # Heuristic: display/root metadata is unavailable without exact historical packs.
                candidates = sorted(key for key in raw_done if not key.startswith(('minecraft:recipes/', 'blazeandcave:technical/')))
                timestamps = [t for val in adv.values() if isinstance(val, dict) for t in val.get('criteria', {}).values() if isinstance(t, str)]
                records.append({'archive_id': uid, 'nickname': name,
                    'stats_data_version': stat.get('DataVersion'), 'advancements_data_version': adv.get('DataVersion'),
                    'stats': {key: custom.get('minecraft:' + source_key, 0) for key, source_key in {
                        'ticks': 'play_time', 'walkCm': 'walk_one_cm', 'jumps': 'jump', 'deaths': 'deaths', 'mobs': 'mob_kills', 'kills': 'player_kills'}.items()},
                    'mined': sum(stat['stats'].get('minecraft:mined', {}).values()),
                    'first_criterion': min(timestamps, default=None), 'last_criterion': max(timestamps, default=None),
                    'completed_raw': len(raw_done), 'recipes_excluded': sum(k.startswith('minecraft:recipes/') for k in raw_done),
                    'technical_excluded': sum(k.startswith('blazeandcave:technical/') for k in raw_done),
                    'achievement_candidates': candidates})
            records.sort(key=lambda r: (-r['stats']['ticks'], r['nickname']))
            seasons.append({'season': season, 'players': records})
    return {'format': 1, 'status': 'private_review_not_for_publication', 'identities': list(identities.values()), 'seasons': seasons,
            'note': 'Achievement IDs are candidates after prefix filtering; categories are inferred, not verified historical tabs. Offline identities are never credentials.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('Output already exists; choose a different path')
    result = review(args.source)
    with args.output.open('x', encoding='utf-8') as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print('Private review:', len(result['identities']), 'identities;', sum(len(s['players']) for s in result['seasons']), 'season records')

if __name__ == '__main__':
    main()
