'use strict';

(() => {
  const config = window.PipindersTheme;
  if (!config) return;
  const { theme, preference, storageKey } = config;
  const winter = theme === 'winter';
  if (winter) {
    document.querySelectorAll('template[data-winter]').forEach(template => template.replaceWith(template.content.cloneNode(true)));
    const word = document.getElementById('snowy-word');
    if (word) {
      word.classList.add('snowy-word');
      word.setAttribute('role', 'button');
      word.tabIndex = 0;
      word.setAttribute('aria-label', 'Стряхнуть снег с надписи ТРЕТИЙ');
      word.title = 'Нажми, чтобы стряхнуть снег';
    }
  } else {
    document.querySelectorAll('template[data-winter]').forEach(template => template.remove());
  }
  const world = document.querySelector('[data-world-art]');
  function load(file) {
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = `./js/themes/winter/${file}?v=3`;
      script.onload = resolve;
      script.onerror = reject;
      document.head.append(script);
    });
  }
  if (winter && world) load('effects.js').then(() => load('title-snow.js')).catch(() => {});
  if (winter && document.getElementById('gallery-snow')) load('gallery-snow.js').catch(() => {});
  const form = document.getElementById('application-form');
  const hasDraft = () => form && ['nickname', 'contact', 'about'].some(key => Boolean(form.elements.namedItem(key)?.value.trim()));
  document.querySelectorAll('[data-theme-picker]').forEach(picker => {
    picker.value = preference;
    picker.closest('.theme-picker').hidden = false;
    picker.addEventListener('change', async () => {
      const choice = picker.value;
      if (hasDraft() && !await PipindersUI.ask('Сменить тему?', 'Страница перезагрузится. Несохранённые данные заявки могут пропасть.', 'Сменить тему', { danger: true })) {
        picker.value = preference;
        return;
      }
      try {
        localStorage.setItem(storageKey, choice);
      } catch {
        picker.value = preference;
        await PipindersUI.ask('Тема не сохранена', 'Браузер не разрешает сохранить настройку оформления.');
        return;
      }
      window.location.reload();
    });
  });
})();
