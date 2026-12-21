const vanilla = {
  'story/root': 'Minecraft', 'story/mine_stone': 'Каменный век',
  'story/upgrade_tools': 'Обновка!', 'story/smelt_iron': 'Куй железо…',
  'story/iron_tools': 'И кирка без дела ржавеет', 'story/mine_diamond': 'Алмазы!',
  'story/obtain_armor': 'Дресс-код', 'story/lava_bucket': 'Горячая штучка',
  'story/enter_the_nether': 'Огненные недра', 'story/enter_the_end': 'Конец?',
  'adventure/root': 'Приключения', 'nether/root': 'Незер', 'end/root': 'Энд',
  'end/kill_dragon': 'Освободите Энд', 'husbandry/root': 'Сельское хозяйство',
  'adventure/kill_a_mob': 'Охотник на монстров', 'adventure/sleep_in_bed': 'Спи, моя радость, усни',
};
const categories = {
  bacap: 'Достижения BlazeandCave', biomes: 'Биомы', building: 'Строительство',
  challenges: 'Супериспытания', enchanting: 'Зачарование', farming: 'Фермерство',
  mining: 'Шахтёрское ремесло', monsters: 'Монстры', potion: 'Зелья',
  redstone: 'Редстоун', statistics: 'Статистика', weaponry: 'Оружие',
  adventure: 'Приключения', end: 'Энд', husbandry: 'Животные', nether: 'Незер',
  story: 'Minecraft',
};
const normalize = (text = '') => text.replace(/§[0-9a-fk-or]/gi, '').replace(/[‘’]/g, "'")
  .replace(/…/g, '...').replace(/\s+/g, ' ').trim().toLowerCase();
const get = (obj, key) => Object.hasOwn(obj, key) ? obj[key] : undefined;

export function createLocalizer({ titles = {}, ids = {} } = {}) {
  const aliases = new Map();
  for (const [source, value] of Object.entries(titles)) {
    const key = normalize(source);
    if (!aliases.has(key)) aliases.set(key, value);
    else if (aliases.get(key) !== value) aliases.set(key, null);
  }
  function title(id, original = '') {
    const path = id.replace(/^minecraft:/, '');
    const exact = get(titles, original) || aliases.get(normalize(original));
    if (exact) return exact;
    // Keep an already localized title (and any literal unknown title) intact.
    if (original && original !== id && original !== path && !original.startsWith('advancements.') && !original.startsWith('advancement.')) {
      return original;
    }
    return get(ids, id) || (!id.includes(':') || id.startsWith('minecraft:') ? get(vanilla, path) : undefined)
      || path.split('/').pop().replaceAll('_', ' ');
  }
  function category(id, original = '') {
    // Preserve the established Russian names across both sections.
    const namespace = id.split(':')[0];
    const path = id.split(':').pop().split('/')[0];
    return (['minecraft', 'blazeandcave', 'bacap'].includes(namespace) ? get(categories, path) : undefined)
      || title(id, original);
  }
  function matches(id, original, query, tab = '') {
    const needle = normalize(query);
    return !needle || [id, original, title(id, original), tab].some(value => normalize(value).includes(needle));
  }
  return { title, category, matches };
}

let localization;
export function loadLocalization(priority = 'auto') {
  localization ??= fetch('/assets/achievement-translations.json', {
    credentials: 'omit', priority, signal: AbortSignal.timeout(8000)
  }).then(response => {
    if (!response.ok) throw Error('Translation dictionary unavailable');
    return response.json();
  }).then(createLocalizer).catch(() => {
    localization = null;
    return createLocalizer();
  });
  return localization;
}
