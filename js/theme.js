'use strict';

(() => {
  const storageKey = 'pipinders-theme';
  const choices = ['auto', 'overworld', 'winter'];
  let preference = 'auto';
  try {
    const stored = localStorage.getItem(storageKey);
    if (choices.includes(stored)) preference = stored;
  } catch { }
  const fallback = new Date(Date.now() + 3 * 3600000).getUTCMonth() + 1;
  let month = fallback;
  try {
    month = Number(new Intl.DateTimeFormat('en-US', { timeZone: 'Europe/Moscow', month: 'numeric' }).format(new Date()));
  } catch { }
  const theme = preference === 'auto' ? ([12, 1, 2].includes(month) ? 'winter' : 'overworld') : preference;
  const root = document.documentElement;
  root.dataset.theme = theme;
  window.PipindersTheme = Object.freeze({ theme, preference, storageKey });
})();
