'use strict';

// Start the entrance once the whole rig is ready. Keep the original render as a fallback.
const party = document.querySelector('.party');
if (party) {
  const parts = [...party.querySelectorAll('img')];
  party.classList.add('waiting');
  Promise.all(parts.map(part => part.decode())).catch(() => {
    const still = new Image();
    still.alt = '';
    still.src = '/assets/images/players.webp?v=2';
    party.querySelector('.hovering').replaceChildren(still);
  }).finally(() => party.classList.remove('waiting'));
}

const shareButton = document.getElementById('shareButton');
const toast = document.getElementById('toast');
let toastTimer;
function showToast(message) {
  if (!toast) return;
  toast.textContent = message;
  toast.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('show'), 3000);
}

shareButton?.addEventListener('click', async () => {
  const url = 'https://pipinders.ru/';
  try {
    if (navigator.share) {
      await navigator.share({ title: 'PIPINDERS — 19 декабря 2026', text: 'Открытие Minecraft-мира 19 декабря в 14:00 МСК.', url });
    } else if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(url);
      showToast('Ссылка скопирована!');
    } else {
      const field = document.createElement('textarea');
      field.value = url;
      field.style.position = 'fixed'; field.style.opacity = '0';
      document.body.appendChild(field);
      field.select();
      const success = document.execCommand('copy');
      field.remove();
      showToast(success ? 'Ссылка скопирована!' : 'Адрес сайта: pipinders.ru');
    }
  } catch (err) {
    if (err.name !== 'AbortError') showToast('Адрес сайта: pipinders.ru');
  }
});

// Keep the homepage preview in sync with the season folders.
async function loadReel() {
  const reel = document.querySelector('.reel');
  const frames = reel.querySelector('.frames');
  const data = await fetch('/gallery/manifest.json', { redirect: 'error' }).then(response => response.json());
  if (data?.version !== 1) return;
  const shots = [1, 2].flatMap(number => {
    const season = 'season-' + number;
    return data.seasons[season].map((item, index) => ({
      number, season, index, url: galleryImage(item?.thumb, 'assets/images/gallery-thumbs/' + season + '/')
    }));
  }).filter(item => item.url);
  if (shots.length < 3) return;
  let active = Math.max(0, shots.findIndex(shot => shot.number === 2 && shot.index === 4));
  function step(delta) {
    active = (active + delta + shots.length) % shots.length;
    const items = [-1, 0, 1].map(offset => {
      const shot = shots[(active + offset + shots.length) % shots.length];
      const link = document.createElement('a');
      link.href = `/gallery.html#${shot.season}-photo-${shot.index + 1}`;
      const img = new Image();
      img.src = shot.url;
      img.alt = `Открыть снимок ${shot.index + 1}`;
      img.loading = 'lazy';
      const caption = document.createElement('span');
      caption.textContent = 'Сезон ' + shot.number;
      link.append(img, caption);
      return link;
    });
    frames.replaceChildren(...items);
  }
  step(0);
  bindGallerySwipe(frames, step);
  reel.querySelectorAll('button').forEach((button, i) => button.addEventListener('click', () => step(i ? 1 : -1)));
  reel.hidden = false;
}

// The link to the full gallery remains available if the manifest fails.
loadReel().catch(() => {});
