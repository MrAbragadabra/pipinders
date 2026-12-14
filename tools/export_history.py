"""Create a minimal, static website data export for explicit review before publication."""
import argparse
import json
from pathlib import Path

VERSIONS = {1: '1.16.2', 2: '1.18.1'}
METRICS = ('ticks', 'walkCm', 'jumps', 'deaths', 'mobs', 'kills')


def export(data, output):
    if data.get('format') != 2 or {s['season'] for s in data['seasons']} != {1, 2}:
        raise ValueError('Expected verified history format 2, seasons I and II')
    results = []
    for season in sorted(data['seasons'], key=lambda s: s['season']):
        num = season['season']
        if season['unknown_nonrecipe_completed']:
            raise ValueError(f'Season {num}: unmatched achievements')
        earned = {key for p in season['players'] for key in p['achievement_ids']}
        catalog = {key: {k: a[k] for k in ('title', 'root', 'hidden')}
                   for key, a in season['catalog'].items() if not a['hidden'] or key in earned}
        players = []
        names = set()
        for p in season['players']:
            name = p['nickname']
            if name in names:
                raise ValueError('Duplicate historical nickname')
            names.add(name)
            ids = sorted(set(p['achievement_ids']))
            if len(ids) != len(p['achievement_ids']) or not set(ids) <= catalog.keys():
                raise ValueError('Invalid earned IDs')
            stats = {k: p['stats'][k] for k in METRICS} | {'mined': p['mined']}
            if any(type(v) is not int or v < 0 or v >= 2**53 for v in stats.values()):
                raise ValueError('Invalid statistics')
            players.append({'nickname': name, 'stats': stats, 'earned': ids})
        cats = {k: {'title': v['title'], 'total': v['total']} for k, v in season['categories'].items()}
        if any(a['root'] not in cats for a in catalog.values()):
            raise ValueError('Unresolved category')
        doc = {'schema': 1, 'season': num, 'pack': VERSIONS[num], 'players': players,
               'categories': cats, 'catalog': catalog}
        results.append((output / f'season-{num}.json', doc))
    output.mkdir(parents=True, exist_ok=True)
    if any(path.exists() for path, _ in results):
        raise FileExistsError('Refusing to overwrite an existing export')
    for path, doc in results:
        with path.open('x', encoding='utf-8') as file:
            json.dump(doc, file, ensure_ascii=False, separators=(',', ':'))
        print(path.name, len(doc['players']), 'players;', sum(len(p['earned']) for p in doc['players']), 'completions;', len(doc['catalog']), 'catalog entries')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('verified', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    export(json.loads(a.verified.read_text(encoding='utf-8')), a.output)
