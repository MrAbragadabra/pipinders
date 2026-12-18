import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createLocalizer } from '../../site/js/achievement-localization.js';

test('BACAP archive covers every historical catalog entry and category', () => {
  const temp = mkdtempSync(join(tmpdir(), 'pipinders-translations-'));
  try {
    const file = join(temp, 'ru.json');
    execFileSync('python', ['tools/achievement_translations.py', file]);
    const dictionary = JSON.parse(readFileSync(file, 'utf8'));
    const localize = createLocalizer(dictionary);
    for (const season of [1, 2]) {
      const history = JSON.parse(readFileSync('site/assets/history/season-' + season + '.json', 'utf8'));
      for (const [id, award] of Object.entries(history.catalog)) {
        const expected = dictionary.titles[award.title];
        assert.ok(expected, id + ' is missing from BACAP');
        assert.equal(localize.title(id, award.title), expected);
        assert.ok(localize.matches(id, award.title, expected), id);
        assert.ok(localize.matches(id, award.title, id), id);
      }
      for (const [id, tab] of Object.entries(history.categories)) {
        assert.ok(dictionary.titles[tab.title], id);
        assert.ok(/[А-Яа-яЁё]/.test(localize.category(id, tab.title)), id);
      }
    }
    assert.equal(localize.title('minecraft:adventure/adventuring_time', 'advancements.adventure.adventuring_time.title'), 'Время приключений');
    assert.equal(localize.title('minecraft:story/mine_diamond', 'Diamonds!'), dictionary.titles['Diamonds!']);
    assert.equal(localize.title('custom:task/test', 'Время приключений'), 'Время приключений');
    assert.equal(localize.title('custom:task/test', 'New achievement'), 'New achievement');
    assert.equal(localize.title('custom:task/test', '§aADVENTURING TIME'), 'Время приключений');
    assert.equal(localize.title('custom:task/test', 'O’Connor'), 'O’Connor');
    assert.equal(localize.category('custom:task/root', 'Custom tab'), 'Custom tab');
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});
test('dictionary unavailable: keep readable titles and existing vanilla fallbacks', () => {
  const localize = createLocalizer();
  assert.equal(localize.title('minecraft:story/mine_stone', 'advancements.story.mine_stone.title'), 'Каменный век');
  assert.equal(localize.title('other:some/new_award', 'New award'), 'New award');
  assert.equal(localize.category('minecraft:nether/root', 'Nether'), 'Незер');
  assert.ok(localize.matches('other:some/new_award', 'New award', 'new_award'));
});
