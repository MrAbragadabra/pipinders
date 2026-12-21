import { awardsView, community } from './social.js?v=4';
import { localizationReady } from './achievement-localization.js?v=1';
import { head } from './heads.js';

const $ = id => document.getElementById(id);
const local = ['127.0.0.1', 'localhost'].includes(location.hostname);
const api = local ? '' : 'https://api.pipinders.ru';
const pages = community({ request, api, refresh, selectProfileSeason });
let enabled = true, administrator = false, directUploads = false;
let lastDetails = 0, lastRating = 0, seasonCache = null, seasonCacheAt = 0;
const mobile = matchMedia('(max-width: 800px)');
const world = { overworld: 'Верхний мир', nether: 'Незер', end: 'Энд', other: 'Другой мир' };
let players = [], me, fresh, selected, details, onlineOnly = false, index = 0;
let version = 0, listing = 0, uploading = false;
let profileSeason = null;
function selectProfileSeason(value) { profileSeason = value || null; }
$('profileSeason').onchange = () => { selectProfileSeason($('profileSeason').value); if (selected) loadDetails(); };
const number = n => n.toLocaleString('ru-RU');
const mb = n => (n / 1048576).toLocaleString('ru-RU', { maximumFractionDigits: 2 });
const current = () => players.find(p => p.id === selected);
const element = (tag, text, cls = '') => {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  return node;
};

function operation(path, method, body) {
  if (path.startsWith('/v1/videos')) return method === 'DELETE' ? 'Убираем видео…' : 'Добавляем видео…';
  if (method === 'DELETE') return 'Удаляем снимок…';
  if (path === '/v1/login') return 'Проверяем код…';
  if (path === '/v1/logout') return 'Выходим из профиля…';
  if (path === '/v1/me') return 'title' in body ? 'Сохраняем титул…' : 'Обновляем обложку…';
  if (path.startsWith('/demo/code')) return 'Получаем код…';
  if (path.endsWith('/finish')) return 'Обрабатываем снимок…';
  if (path.endsWith('/start')) return 'Готовим загрузку…';
  if (path === '/v1/photos') return 'Загружаем снимок…';
  if (method !== 'GET') return 'Сохраняем изменения…';
  if (path.startsWith('/v1/admin/photos')) return 'Загружаем галерею…';
  if (path === '/v1/admin') return 'Загружаем настройки…';
  if (path === '/v1/seasons') return 'Загружаем сезоны…';
  if (path.startsWith('/v1/ranking')) return 'Загружаем рейтинг…';
  return path === '/v1/players' ? 'Загружаем игроков…' : 'Загружаем профиль…';
}

function request(path, method = 'GET', body) {
  return PipindersUI.during(operation(path, method, body), () => send(path, method, body),
    method === 'GET' ? 200 : 0);
}

async function send(path, method, body) {
  const file = body instanceof File;
  const response = await fetch(api + path, {
    method, credentials: 'include', cache: 'no-store',
    headers: body && !file ? { 'Content-Type': 'application/json' } : {},
    body: file ? body : JSON.stringify(body),
    signal: AbortSignal.timeout(file ? 180000 : path.endsWith('/finish') ? 55000 : 30000),
  }).catch(() => { throw Error('Нет связи с сервером. Попробуй позже.'); });
  const result = await response.json().catch(() => null);
  if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
    if (response.status === 401 && path !== '/v1/login') refresh();
    if (response.status === 422 && Array.isArray(result?.detail)) throw Error('Проверь введённые данные.');
    if (response.status === 413) throw Error(result?.detail || 'Слишком большой файл или запрос.');
    throw Error(typeof result?.detail === 'string' ? result.detail : 'Не удалось выполнить запрос.');
  }
  return result;
}

const statusPaths = {
  offline: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M6 6l12 12',
  unknown: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  overworld: 'M12 2 5 11h3l-5 6h18l-5-6h3ZM12 17v5',
  nether: 'M11 2c1 6-7 7-7 13a8 8 0 0 0 16 0c0-3-1-5-3-7l-2 4c1-5-1-8-4-10ZM9 20l3-6 3 6',
  end: 'M2 12Q12-2 22 12Q12 26 2 12ZM12 8l3 4-3 4-3-4Z',
  other: 'M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10',
  online: 'M3 20v-3m6 3v-8m6 8V8m6 12V4',
  closed: 'M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
};

function statusIcon(state) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', 'status-icon');
  svg.dataset.state = state;
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', statusPaths[state]);
  svg.append(path);
  return svg;
}

function presence(p) {
  const state = !fresh ? 'unknown' : p.dimension || 'offline';
  const label = element('span', fresh ? world[p.dimension] || 'Не в сети' : 'Статус неизвестен',
    'presence ' + state);
  label.prepend(statusIcon(state));
  return label;
}

function roster() {
  const query = $('search').value.toLowerCase().trim();
  const matches = players.filter(p => p.name.toLowerCase().includes(query) && (!onlineOnly || fresh && p.dimension));
  const lastFocus = document.activeElement.closest('.row')?.hash;
  const links = matches.map(p => {
    const link = element('a', '', 'row');
    link.href = '#' + p.id;
    if (p.id === selected) link.setAttribute('aria-current', 'true');
    const label = element('span', '');
    label.append(element('b', p.name, p.admin ? 'rgb' : ''), presence(p));
    link.append(head(p), label);
    return link;
  });
  $('roster').replaceChildren(...links.length ? links : [element('p', query ? 'Ник не найден' :
    (onlineOnly ? 'Сейчас никого нет' : 'Пока нет игроков'))]);
  if (lastFocus) links.find(link => link.hash === lastFocus)?.focus({ preventScroll: true });
}

function identity() {
  const p = current();
  if (!p) return;
  $('nick').textContent = p.name;
  $('nick').className = p.admin ? 'rgb' : '';
  $('role').textContent = (p.admin ? 'Администратор' : 'Игрок') + (me === p.id ? ' · Это ты' : '');
  $('portrait').replaceChildren(head(p));
  $('presence').replaceChildren(presence(p));
  document.title = p.name + ' · Игроки | PIPINDERS';
}

const tabs = {gallery: 'gallery', videos: 'videos', awards: 'achievements'};
function selectTab(name) {
  for (const [tab, panel] of Object.entries(tabs)) {
    $(tab + 'Tab').setAttribute('aria-pressed', tab === name);
    $(panel).hidden = tab !== name;
  }
}
for (const tab of Object.keys(tabs)) $(tab + 'Tab').onclick = () => selectTab(tab);

async function changeVideo(id) {
  const uid = selected;
  const url = $('videoUrl').value.trim();
  if (id && !await PipindersUI.ask('Убрать видео из профиля?',
    'Ссылка исчезнет из профиля. Ролик останется на YouTube.', 'Убрать', { danger: true })) return;
  if (selected !== uid || $('videos').inert) return;
  $('videos').inert = true;
  $('videoStatus').textContent = '';
  try {
    if (id) await request('/v1/videos/' + uid + '/' + id, 'DELETE');
    else await request('/v1/videos', 'POST', {url});
    if (selected === uid) {
      if (!id) $('videoUrl').value = '';
      await loadDetails();
    }
  } catch (error) {
    if (selected === uid) $('videoStatus').textContent = error.message;
  } finally { $('videos').inert = false; }
}
$('addVideo').onclick = () => changeVideo();
$('videoUrl').onkeydown = event => { if (event.key === 'Enter') changeVideo(); };

function renderVideos() {
  const ids = details.videos || [];
  $('videosTab').querySelector('span').textContent = ids.length;
  $('videoEditor').hidden = !(details.canEdit && details.canUpload);
  const cards = ids.map((id, i) => {
    const card = element('div', '', 'videoCard');
    const link = element('a', '');
    link.href = 'https://www.youtube.com/watch?v=' + id;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    const preview = new Image();
    preview.alt = 'Смотреть видео ' + (i + 1) + ' на YouTube';
    preview.loading = 'lazy';
    preview.referrerPolicy = 'no-referrer';
    preview.src = 'https://i.ytimg.com/vi/' + id + '/mqdefault.jpg';
    link.append(preview);
    card.append(link);
    if (me === selected || administrator) {
      const remove = element('button', 'Убрать');
      remove.onclick = () => changeVideo(id);
      card.append(remove);
    }
    return card;
  });
  $('videoGrid').replaceChildren(...cards.length ? cards : [element('p', 'Видео пока нет.')]);
}

function renderDetails(previous, localization) {
  renderVideos();
  const { stats: s, photos, achievements, used, limit } = details;
  $('seasonStatus').textContent = details.participated ? '' : 'Нет прогресса в этом сезоне';
  const min = Math.floor(s.ticks / 1200);
  const metrics = [
    ['В игре', number(Math.floor(min / 60)) + ' ч ' + min % 60 + ' мин'],
    ['Пешком', number(Math.round(s.walkCm / 1000) / 100) + ' км'],
    ['Прыжки', number(s.jumps)], ['Убито мобов', number(s.mobs)],
    ['Победы в PvP', number(s.kills)], ['Смерти', number(s.deaths)],
  ];
  $('stats').replaceChildren(...metrics.map(([label, value]) => {
    const item = element('div', '');
    item.append(element('small', label), element('strong', value));
    return item;
  }));
  $('galleryTab').querySelector('span').textContent = photos.length;
  $('awardsTab').querySelector('span').textContent = achievements.length;
  $('titleText').textContent = details.title;
  $('titleText').hidden = !details.title;
  $('cover').hidden = !details.cover;
  if (details.cover) {
    const src = api + '/v1/photos/' + details.cover + '?thumb=true';
    if ($('cover').getAttribute('src') !== src) $('cover').src = src;
  } else $('cover').removeAttribute('src');
  $('customize').hidden = !details.canEdit;
  $('clearCover').hidden = !details.cover;
  $('manage').hidden = me !== selected || used === undefined;
  if (!$('manage').hidden) {
    $('usage').textContent = mb(used) + (limit === null ? ' МБ · без лимита' : ' из ' + mb(limit) + ' МБ');
    $('quota').hidden = limit === null;
    $('quota').max = limit || 1;
    $('quota').value = used;
    $('add').disabled = uploading || !details.canUpload;
    $('uploadHint').textContent = details.canUpload ?
      'Снимки видны всем. До ' + details.fileMiB + ' МиБ на файл. Открой снимок, чтобы сделать его обложкой.' :
      'Загрузка скриншотов отключена.';
  }
  if (JSON.stringify(previous?.photos) !== JSON.stringify(photos)) {
    $('photos').replaceChildren(...photos.map(({ id }, i) => {
      const button = element('button', '');
      const image = new Image();
      image.loading = 'lazy';
      image.alt = 'Скриншот ' + (i + 1);
      image.src = api + '/v1/photos/' + id + '?thumb=true';
      button.append(image);
      button.onclick = () => {
        if ($('remove').disabled || $('pin').disabled) return;
        index = i;
        showPhoto();
        $('viewer').showModal();
      };
      return button;
    }));
    if (!photos.length) $('photos').append(element('p', 'Скриншотов пока нет.'));
  }
  awardsView(details, localization);
  $('content').hidden = false;
}

async function loadDetails() {
  const seq = ++version;
  const uid = selected;
  try {
    if (!seasonCache || Date.now()-seasonCacheAt >= 300000) {
      seasonCache = await request('/v1/seasons'); seasonCacheAt = Date.now();
    }
    const seasonData = seasonCache; lastDetails = Date.now();
    if (seq !== version || uid !== selected) return;
    const chosen = seasonData.seasons.some(s => String(s.id) === String(profileSeason)) ? profileSeason : String(seasonData.active);
    $('profileSeason').replaceChildren(...seasonData.seasons.map(s => new Option('Сезон ' + s.id + (s.id === seasonData.active ? ' · текущий' : ''), s.id)));
    $('profileSeason').value = chosen;
    const data = await request('/v1/players/' + uid + '?season=' + encodeURIComponent(chosen));
    const localization = await localizationReady;
    if (seq !== version || uid !== selected) return;
    if ($('viewer').open) return;
    if (JSON.stringify(data) === JSON.stringify(details)) {
      $('status').textContent = '';
      return;
    }
    const previous = details;
    details = data;
    $('status').textContent = '';
    renderDetails(previous, localization);
  } catch (error) {
    if (seq === version) {
      details = null;
      $('viewer').close();
      $('content').hidden = $('customize').hidden = $('cover').hidden = $('titleText').hidden = true;
      $('videoGrid').replaceChildren(); $('photos').replaceChildren(); $('awards').replaceChildren(); $('cover').removeAttribute('src');
      $('status').textContent = error.message;
    }
  }
}

function route(force = false) {
  const id = location.hash.slice(1);
  const unavailable = !enabled && !administrator;
  const panel = id === 'admin' && administrator;
  const rating = id === 'rating' && !unavailable;
  $('panel').hidden = !panel;
  $('rating').hidden = !rating;
  $('profiles').hidden = panel || rating || unavailable;
  $('paused').hidden = enabled;
  $('panelLink').hidden = !administrator;
  $('ratingLink').hidden = $('profilesLink').hidden = unavailable;
  for (const [link, active] of [['panelLink', panel], ['ratingLink',rating], ['profilesLink',!panel && !rating]]) {
    if (active) $(link).setAttribute('aria-current','page');
    else $(link).removeAttribute('aria-current');
  }
  if (panel || rating || unavailable) {
    selected = null;
    details = null;
    version++;
    $('viewer').close();
    $('titleDialog').close();
    $('content').hidden = true;
    if (panel && !$('panel').inert) pages.admin();
    if (rating) pages.rating();
    if (unavailable) {
      $('roster').replaceChildren();
      $('ranking').replaceChildren();
      $('videoGrid').replaceChildren(); $('photos').replaceChildren();
      $('awards').replaceChildren();
      $('cover').removeAttribute('src');
    }
    document.title = (panel ? 'Управление' : rating ? 'Рейтинг' : 'Игроки') + ' | PIPINDERS';
    return;
  }
  const match = id ? players.find(p => p.id === id) :
    !mobile.matches && (current() || players.find(p => p.id === me) || players.find(p => p.dimension && p.photos) || players.find(p => p.dimension) || players[0]);
  const changed = selected !== match?.id;
  if (changed || force) {
    $('cover').hidden = $('titleText').hidden = $('customize').hidden = true;
    $('cover').removeAttribute('src');
    $('category').value = $('findAward').value = '';
    $('titleDialog').close();
    $('titleText').textContent = '';
    $('videoGrid').replaceChildren(); $('photos').replaceChildren();
    $('awards').replaceChildren();
    $('viewer').close();
    selected = match?.id;
    details = null;
    $('content').hidden = true;
    $('status').textContent = 'Загрузка…';
    $('uploadStatus').textContent = '';
    selectTab('gallery');
    $('videoStatus').textContent = $('videoUrl').value = '';
  }
  $('profile').hidden = !selected;
  $('empty').hidden = !!selected || (!id && mobile.matches);
  $('empty').textContent = id ? 'Игрок не найден. Выбери другой профиль.' : 'Пока никто не заходил на сервер.';
  document.querySelector('.layout').classList.toggle('chosen', !!selected);
  roster();
  if (!selected) {
    document.title = 'Игроки | PIPINDERS';
    return;
  }
  identity();
  if (mobile.matches && changed) $('profile').focus({ preventScroll: true });
  if (!$('viewer').open && (!uploading || !details)) loadDetails();
}

async function refresh(background = false) {
  const seq = ++listing;
  try {
    const data = await (background ? send('/v1/players', 'GET') : request('/v1/players'));
    if (seq !== listing) return;
    const changed = me !== data.me || administrator !== data.admin || enabled !== data.social;
    if (changed) { profileSeason = null; seasonCache = null; }
    if (administrator && !data.admin) pages.reset();
    administrator = data.admin;
    directUploads = !!data.directUploads;
    enabled = data.social;

    const oldList = JSON.stringify(players);
    const oldFresh = fresh;
    ({ players, me, fresh } = data);
    players.sort((a,b) => Number(!!b.dimension) - Number(!!a.dimension) ||
      Number(b.admin) - Number(a.admin) || b.photos - a.photos);
    $('network').hidden = true;
    $('signin').disabled = false;
    $('signin').textContent = me && (enabled || administrator) ? 'Мой профиль' : 'Войти в профиль';
    $('signout').hidden = !me;
    $('demoUser').hidden = $('demo').hidden = $('sample').hidden = !(local && data.demo);
    $('online').textContent = fresh ? 'В сети ' + players.filter(p => p.dimension).length + ' из ' + players.length
      : 'Нет свежих данных об онлайне';
    if (!enabled) $('online').textContent = 'Раздел временно закрыт';
    $('online').prepend(statusIcon(!enabled ? 'closed' : fresh ? 'online' : 'unknown'));
    $('live').disabled = !fresh;
    if (!fresh) filter(false);
    if (!changed && oldFresh === fresh && oldList === JSON.stringify(players)) {
      if (!$('rating').hidden && Date.now()-lastRating > 300000) { lastRating=Date.now(); pages.rating(); }
      if (selected && !$('viewer').open && !uploading && Date.now()-lastDetails>120000) loadDetails();
    } else route(changed);
  } catch (error) {
    if (seq !== listing) return;
    fresh = false;
    $('network').hidden = false;
    $('network').textContent = 'Список игроков временно недоступен. Повторим запрос автоматически.';
    $('online').textContent = 'Нет связи с сервером';
    $('online').prepend(statusIcon('offline'));
    $('live').disabled = true;
    // Do not keep sensitive profile or moderation data visible on an unverified connection.
    players = []; me = null; administrator = false; details = null; selected = null; version++;
    pages.reset();
    $('panel').hidden = $('panelLink').hidden = $('profile').hidden = $('content').hidden = true;
    $('rating').hidden = true; $('ranking').replaceChildren(); $('viewer').close();
    $('videoGrid').replaceChildren(); $('photos').replaceChildren(); $('awards').replaceChildren(); $('cover').removeAttribute('src');
    $('signin').disabled = true; $('signout').hidden = true;
    $('profiles').hidden = false;
    filter(false);
  }
}
function filter(live) {
  onlineOnly = live;
  $('all').setAttribute('aria-pressed', !live);
  $('live').setAttribute('aria-pressed', live);
  roster();
}
$('all').onclick = () => filter(false);
$('live').onclick = () => filter(true);
$('search').oninput = roster;
$('back').onclick = () => { location.hash = ''; };
window.addEventListener('hashchange', () => route());
mobile.addEventListener('change', () => route());
$('share').onclick = async () => {
  const link = location.origin + location.pathname + '#' + selected;
  try {
    await navigator.clipboard.writeText(link);
    $('status').textContent = 'Ссылка скопирована';
    setTimeout(() => { if ($('status').textContent === 'Ссылка скопирована') $('status').textContent = ''; }, 2500);
  } catch { await PipindersUI.ask('Ссылка на профиль', 'Скопируй выделенную ссылку вручную.', '', { link }); }
};

$('signin').onclick = () => {
  if (me && (enabled || administrator)) { location.hash = me; return; }
  $('code').value = $('loginStatus').textContent = '';
  $('auth').showModal();
};
$('sample').onclick = async () => {
  try { $('code').value = (await request('/demo/code?account=' + $('demoUser').value, 'POST')).code; }
  catch (error) { $('loginStatus').textContent = error.message; }
};
$('login').onsubmit = async event => {
  event.preventDefault();
  const submit = $('login').querySelector('button');
  submit.disabled = true;
  try {
    const result = await request('/v1/login', 'POST', { code: $('code').value });
    $('auth').close();
    location.hash = enabled ? result.id : 'admin';
    await refresh();
  } catch (error) { $('loginStatus').textContent = error.message; }
  finally { submit.disabled = false; }
};
$('signout').onclick = async () => {
  $('signout').disabled = true;
  try {
    await request('/v1/logout', 'POST');
    pages.reset();
    administrator = false;
    $('panel').hidden = $('panelLink').hidden = true;
    $('viewer').close();
    $('customize').hidden = true;
    if (location.hash === '#admin') location.hash = '';
    me = null;
    $('manage').hidden = $('signout').hidden = true;
    $('signin').textContent = 'Войти в профиль';
    await refresh();
  } catch (error) { await PipindersUI.ask('Не удалось выйти', error.message); }
  finally { $('signout').disabled = false; }
};

$('add').onclick = () => $('files').click();
$('files').onchange = async () => {
  const files = [...$('files').files];
  $('files').value = '';
  if (!files.length || uploading || me !== selected) return;
  const uid = me;
  uploading = $('add').disabled = true;
  let count = 0;
  try {
    let remaining = (details.limit ?? Infinity) - details.used;
    for (const file of files) {
      if (uid !== me || selected !== uid) break;
      if (file.size > details.fileMiB * 1048576) throw Error('Один файл должен быть не больше ' + details.fileMiB + ' МиБ.');
      if (file.size > remaining) throw Error('Не хватает места в галерее.');
      $('uploadStatus').textContent = 'Загрузка ' + (count + 1) + ' из ' + files.length + '…';
      if (directUploads) {
        const ticket = await request('/v1/upload/start','POST',{size:file.size});
        const target = new URL(ticket.url);
        if (target.protocol !== 'https:' || !(target.hostname === 'storage.yandexcloud.net' || target.hostname.endsWith('.storage.yandexcloud.net'))) throw Error('Неверный адрес хранилища.');
        const form = new FormData();
        for (const [k,v] of Object.entries(ticket.fields)) form.append(k,v);
        form.append('file',file);
        const uploaded = await PipindersUI.during('Загружаем снимок ' + (count + 1) + ' из ' + files.length + '…',
          () => fetch(target, {method:'POST',body:form,credentials:'omit',signal:AbortSignal.timeout(120000)}), 0);
        if (!uploaded.ok) throw Error('Ошибка передачи снимка в хранилище.');
        await request('/v1/upload/'+ticket.id+'/finish','POST',{});
      } else await request('/v1/photos', 'POST', file);
      remaining -= file.size;
      count++;
    }
    if (selected === uid) $('uploadStatus').textContent = 'Добавлено снимков — ' + count;
  } catch (error) {
    if (selected === uid) $('uploadStatus').textContent = 'Загружено ' + count + ' из ' + files.length + '. ' + error.message;
  } finally {
    uploading = $('add').disabled = false;
    if (selected === uid) loadDetails();
  }
};

function showPhoto(delta = 0) {
  if ($('remove').disabled || $('pin').disabled) return;
  const list = details.photos;
  index = (index + delta + list.length) % list.length;
  PipindersUI.showImage($('image'), api + '/v1/photos/' + list[index].id);
  $('counter').textContent = (index + 1) + ' / ' + list.length;
  $('remove').textContent = 'Удалить снимок';
  $('remove').hidden = me !== selected && !administrator;
  $('pin').hidden = !details.canEdit;
  $('pin').textContent = list[index].id === details.cover ? 'Снять обложку' : 'На обложку';
  $('prev').hidden = $('next').hidden = list.length < 2;
  $('photoStatus').textContent = '';
}
$('prev').onclick = () => showPhoto(-1);
$('next').onclick = () => showPhoto(1);
$('viewer').onkeydown = event => {
  if (event.key === 'ArrowLeft') showPhoto(-1);
  if (event.key === 'ArrowRight') showPhoto(1);
};
bindGallerySwipe($('stage'), showPhoto);
$('remove').onclick = async () => {
  const photo = details.photos[index].id;
  const accepted = await PipindersUI.ask('Удалить снимок?',
    'Снимок удалится навсегда. Восстановить его не получится.', 'Удалить навсегда', { danger: true });
  if (!accepted || !$('viewer').open || details?.photos[index]?.id !== photo) return;
  $('pin').disabled = true;
  $('remove').disabled = true;
  try {
    await request('/v1/photos/' + photo + '?permanent=true', 'DELETE');
    $('viewer').close();
    $('uploadStatus').textContent = 'Снимок удалён.';
    loadDetails();
  } catch (error) { $('photoStatus').textContent = error.message; }
  finally { $('pin').disabled = $('remove').disabled = false; }
};
async function customize(payload) {
  await request('/v1/me', 'POST', payload);
  $('viewer').close();
  await loadDetails();
}
$('editTitle').onclick = () => pages.titleDialog(details.title, current().name, title => customize({title}));
$('clearCover').onclick = () => customize({cover:null}).catch(error => { $('status').textContent = error.message; });
$('pin').onclick = async () => {
  const key = details.photos[index].id;
  $('pin').disabled = $('remove').disabled = true;
  try { await customize({cover:details.cover === key ? null : key}); }
  catch (error) { $('photoStatus').textContent = error.message; }
  finally { $('pin').disabled = $('remove').disabled = false; }
};
document.querySelectorAll('.close').forEach(button => button.onclick = () => button.closest('dialog').close());
refresh();
setInterval(() => { if (!document.hidden) refresh(true); }, 60000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(true); });
