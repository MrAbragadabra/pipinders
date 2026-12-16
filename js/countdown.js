'use strict';

(() => {
  const target = Date.parse('2026-12-19T14:00:00+03:00');
  const countdown = document.getElementById('countdown');
  const passed = document.getElementById('launch-passed');
  const heading = document.getElementById('launch-heading');
  const date = document.getElementById('launch-time');
  const parts = ['days','hours','minutes','seconds'].map(id => document.getElementById(id));
  const seasonDays = document.getElementById('season-days');
  const status = document.getElementById('season-status');
  const players = document.getElementById('season-players');
  const host = document.getElementById('season-host').textContent.trim();
  const copy = document.getElementById('season-copy');
  const note = document.getElementById('season-copy-note');
  const interval = 60000;
  let timer = null;
  let opened = false;
  let pending = false;
  let lastCheck = -Infinity;
  let copyTimer;

  function setStatus(state, label, count = '—') {
    status.dataset.state = state;
    status.textContent = label;
    players.textContent = count;
  }

  async function fetchJson(url) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 9000);
    try {
      const response = await fetch(url, { signal: controller.signal, credentials: 'omit', cache: 'no-store' });
      const json = await response.json();
      return { json, ok: response.ok };
    } finally { clearTimeout(timeout); }
  }

  function playerCount(data) {
    const p = data?.players;
    const online = p?.online ?? data?.players_online ?? data?.online_players;
    const max = p?.max ?? data?.players_max ?? data?.max_players;
    if (!Number.isSafeInteger(online) || online < 0) return null;
    return Number.isSafeInteger(max) && max > 0 ? online + ' / ' + max : String(online);
  }

  async function refreshStatus() {
    if (pending || document.hidden || performance.now() - lastCheck < interval) return;
    pending = true;
    lastCheck = performance.now();
    try {
      const { json, ok } = await fetchJson('https://api.mcstatus.io/v2/status/java/' + encodeURIComponent(host) + '?query=false');
      if (!ok) throw new Error('Status unavailable');
      if (json.online === false) {
        setStatus('offline', 'Сервер офлайн');
      } else if (json.online === true) {
        const count = playerCount(json);
        setStatus('online', 'Сервер онлайн', count ?? '—');
      } else {
        throw new Error('Unexpected status');
      }
    } catch (_) {
      setStatus('unknown', 'Статус недоступен');
    } finally {
      pending = false;
    }
  }

  copy.addEventListener('click', async () => {
    clearTimeout(copyTimer);
    try {
      if (!navigator.clipboard || !window.isSecureContext) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(host);
      note.textContent = 'Адрес скопирован!';
    } catch (_) {
      const field = document.createElement('textarea');
      field.value = host;
      field.readOnly = true;
      field.style.position = 'fixed';
      field.style.opacity = '0';
      document.body.appendChild(field);
      field.select();
      let success = false;
      try { success = document.execCommand('copy'); } catch (_) {}
      field.remove();
      copy.focus();
      note.textContent = success ? 'Адрес скопирован!' : 'Не удалось скопировать';
    }
    copyTimer = setTimeout(() => { note.textContent = 'Нажми, чтобы скопировать'; }, 2500);
  });

  function tick() {
    const now = Date.now();
    if (now >= target || opened) {
      if (!opened) {
        opened = true;
        countdown.hidden = true;
        passed.hidden = false;
        heading.textContent = 'Сезон открыт!';
        date.hidden = true;
        passed.closest('.launch-row').classList.add('season-open');
        const title = 'PIPINDERS — Третий сезон открыт | Minecraft-сервер';
        const description = 'Третий сезон PIPINDERS открыт! Приватный Minecraft-сервер Java Edition 26.3. Почти ванильное выживание, только лицензия. Вход по заявке. Адрес: ' + host + '.';
        document.title = title;
        for (const [selector, value] of [
          ['meta[name="description"]', description],
          ['meta[property="og:title"]', title],
          ['meta[property="og:description"]', description],
          ['meta[name="twitter:title"]', title],
          ['meta[name="twitter:description"]', description]
        ]) {
          document.querySelector(selector)?.setAttribute('content', value);
        }
        passed.closest('.launch')?.setAttribute('aria-label', 'Третий сезон открыт');
      }
      seasonDays.textContent = String(Math.max(0, Math.floor((now - target) / 86400000)));
      refreshStatus();
      return;
    }
    const left = Math.max(0, Math.ceil((target - now) / 1000));
    const values = [Math.floor(left / 86400), Math.floor(left / 3600) % 24, Math.floor(left / 60) % 60, left % 60];
    values.forEach((value, i) => { const text = String(value).padStart(2,'0'); if (parts[i].textContent !== text) parts[i].textContent = text; });
    countdown.hidden = false;
  }

  function stop() { if (timer !== null) clearInterval(timer); timer = null; }
  function start() {
    tick();
    if (!document.hidden && timer === null) timer = setInterval(tick, 1000);
  }
  start();
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); else start(); });
})();
