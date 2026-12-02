'use strict';

(() => {
  const keys = ['play_seconds', 'mined', 'placed', 'mobs', 'deaths'];
  const number = new Intl.NumberFormat('ru-RU');
  const get = id => document.getElementById(id);
  const state = get('stats-state');
  const updated = get('stats-updated');
  const table = get('stats-table-wrap');
  const rows = get('stats-rows');
  const sort = get('stats-sort');
  const search = get('stats-search');
  const controls = get('stats-controls');
  const summary = get('stats-summary');
  let players = [];

  function duration(seconds) {
    return number.format(Math.floor(seconds / 3600)) + ' ч. ' + Math.floor(seconds % 3600 / 60) + ' мин.';
  }

  function validate(data) {
    if (!data || data.version !== 1 || data.season !== 3 || !Array.isArray(data.players) || data.players.length > 1000) throw new Error('schema');
    const seen = new Set();
    for (const player of data.players) {
      if (!player || typeof player.name !== 'string' || !/^[A-Za-z0-9_]{3,16}$/.test(player.name) ||
          keys.some(key => !Number.isSafeInteger(player[key]) || player[key] < 0 || player[key] > 999999999999999)) throw new Error('player');
      const name = player.name.toLowerCase();
      if (seen.has(name)) throw new Error('duplicate');
      seen.add(name);
    }
    if (data.updated_at === null && data.players.length === 0) return data;
    if (typeof data.updated_at !== 'string' || !Number.isFinite(Date.parse(data.updated_at))) throw new Error('timestamp');
    return data;
  }

  function render() {
    const key = keys.includes(sort.value) ? sort.value : keys[0];
    const query = search.value.trim().toLowerCase();
    const ranked = [...players].sort((a, b) => b[key] - a[key] || a.name.localeCompare(b.name, 'en'));
    const fragment = document.createDocumentFragment();
    let shown = 0;
    for (const [index, player] of ranked.entries()) {
      if (!player.name.toLowerCase().includes(query)) continue;
      const tr = document.createElement('tr');
      for (const [column, value] of [String(index + 1), player.name, ...keys.map(k => k === 'play_seconds' ? duration(player[k]) : number.format(player[k]))].entries()) {
        const cell = document.createElement(column === 1 ? 'th' : 'td');
        if (column === 1) cell.scope = 'row';
        cell.textContent = value;
        if (column >= 2 && keys[column - 2] === key) cell.classList.add('stats-active-metric');
        tr.append(cell);
      }
      fragment.append(tr);
      shown++;
    }
    rows.replaceChildren(fragment);
    document.querySelectorAll('th[data-metric]').forEach(th => {
      const active = th.dataset.metric === key;
      th.classList.toggle('stats-active-metric', active);
      if (active) th.setAttribute('aria-sort', 'descending');
      else th.removeAttribute('aria-sort');
    });
    table.hidden = shown === 0;
    state.hidden = shown > 0;
    state.textContent = 'По этому запросу ничего не найдено.';
  }

  function show(data) {
    players = data.players;
    if (data.updated_at) {
      updated.textContent = 'Последнее обновление: ' + new Intl.DateTimeFormat('ru-RU', {
        dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Moscow'
      }).format(new Date(data.updated_at)) + ' МСК';
    } else {
      updated.textContent = 'Первый снимок статистики ещё не опубликован.';
    }
    if (players.length === 0) {
      state.textContent = 'Пока нет опубликованных данных. Загляни позже.';
      return;
    }
    const total = key => players.reduce((sum, player) => sum + player[key], 0);
    get('summary-players').textContent = number.format(players.length);
    get('summary-time').textContent = duration(total('play_seconds'));
    get('summary-mined').textContent = number.format(total('mined'));
    get('summary-mobs').textContent = number.format(total('mobs'));
    summary.hidden = false;
    controls.hidden = false;
    sort.addEventListener('change', render);
    search.addEventListener('input', render);
    render();
  }

  fetch('./assets/data/player-statistics.json', { cache: 'no-cache', credentials: 'same-origin' })
    .then(response => {
      if (!response.ok) throw new Error('response');
      return response.json();
    })
    .then(validate)
    .then(show)
    .catch(() => {
      updated.textContent = 'Статистика временно недоступна.';
      state.textContent = 'Не удалось загрузить данные. Попробуй обновить страницу позже.';
    });
})();
