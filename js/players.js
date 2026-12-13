import { head } from './heads.js';

const $ = id => document.getElementById(id);
const local = ['127.0.0.1', 'localhost'].includes(location.hostname);
const api = local ? '' : 'https://api.pipinders.ru';
const mobile = matchMedia('(max-width: 800px)');
const world = { overworld: 'Верхний мир', nether: 'Незер', end: 'Энд', other: 'Другой мир' };
const titles = {
  'story/root': 'Minecraft', 'story/mine_stone': 'Каменный век',
  'story/upgrade_tools': 'Обновка!', 'story/smelt_iron': 'Куй железо…',
  'story/iron_tools': 'И кирка без дела ржавеет', 'story/mine_diamond': 'Алмазы!',
  'story/obtain_armor': 'Дресс-код', 'story/lava_bucket': 'Горячая штучка',
  'story/enter_the_nether': 'Огненные недра', 'story/enter_the_end': 'Конец?',
  'adventure/root': 'Приключения', 'nether/root': 'Незер', 'end/root': 'Энд',
  'end/kill_dragon': 'Освободите Энд', 'husbandry/root': 'Сельское хозяйство',
  'adventure/kill_a_mob': 'Охотник на монстров', 'adventure/sleep_in_bed': 'Спи, моя радость, усни',
};
let players = [], me, fresh, selected, details, onlineOnly = false, index = 0;
let version = 0, listing = 0, uploading = false;
const number = n => n.toLocaleString('ru-RU');
const mb = n => (n / 1048576).toLocaleString('ru-RU', { maximumFractionDigits: 2 });
const current = () => players.find(p => p.id === selected);
const element = (tag, text, cls = '') => {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  return node;
};

async function request(path, method = 'GET', body) {
  const file = body instanceof File;
  const response = await fetch(api + path, {
    method, credentials: 'include', cache: 'no-store',
    headers: body && !file ? { 'Content-Type': 'application/json' } : {},
    body: file ? body : JSON.stringify(body),
    signal: AbortSignal.timeout(file ? 180000 : 10000),
  }).catch(() => { throw Error('Нет связи с сервером. Попробуй позже.'); });
  const result = await response.json().catch(() => null);
  if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
    if (response.status === 401 && path !== '/v1/login') refresh();
    throw Error(typeof result?.detail === 'string' ? result.detail : 'Не удалось выполнить запрос.');
  }
  return result;
}

function presence(p) {
  return element('span', fresh ? world[p.dimension] || 'Не в сети' : 'Статус неизвестен',
    'presence ' + (fresh && p.dimension || 'offline'));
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

function selectTab(awards) {
  $('galleryTab').setAttribute('aria-pressed', !awards);
  $('awardsTab').setAttribute('aria-pressed', awards);
  $('awards').hidden = !awards;
  $('gallery').hidden = awards;
}
$('awardsTab').onclick = () => selectTab(true);
$('galleryTab').onclick = () => selectTab(false);

function renderDetails() {
  const { stats: s, photos, achievements, used, limit } = details;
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
  $('manage').hidden = me !== selected || !limit;
  if (!$('manage').hidden) {
    $('usage').textContent = mb(used) + ' из ' + mb(limit) + ' МБ';
    $('quota').max = limit;
    $('quota').value = used;
  }
  $('photos').replaceChildren(...photos.map(({ id }, i) => {
    const button = element('button', '');
    const image = new Image();
    image.loading = 'lazy';
    image.alt = 'Скриншот ' + (i + 1);
    image.src = api + '/v1/photos/' + id + '?thumb=true';
    button.append(image);
    button.onclick = () => {
      index = i;
      showPhoto();
      $('viewer').showModal();
    };
    return button;
  }));
  if (!photos.length) $('photos').append(element('p', 'Скриншотов пока нет.'));
  $('awards').replaceChildren(...achievements.map(({ id: key, title }) => {
    const path = key.replace(/^minecraft:/, '');
    const item = element('div', '');
    const [branch, name] = [path.split('/')[0], path.split('/').pop()];
    item.append(element('b', titles[path] || (title && !title.startsWith('advancements.') ? title : name.replaceAll('_', ' '))),
      element('small', titles[branch + '/root'] || branch));
    item.title = key;
    return item;
  }));
  if (!achievements.length) $('awards').append(element('p', 'Достижений пока нет.'));
  $('content').hidden = false;
}

async function loadDetails() {
  const seq = ++version;
  const uid = selected;
  try {
    const data = await request('/v1/players/' + uid);
    if (seq !== version || uid !== selected) return;
    if ($('viewer').open) return;
    if (JSON.stringify(data) === JSON.stringify(details)) {
      $('status').textContent = '';
      return;
    }
    details = data;
    $('status').textContent = '';
    renderDetails();
  } catch (error) {
    if (seq === version) $('status').textContent = error.message;
  }
}

function route(force = false) {
  const id = location.hash.slice(1);
  const match = id ? players.find(p => p.id === id) :
    !mobile.matches && (current() || players.find(p => p.id === me) || players.find(p => p.dimension && p.photos) || players.find(p => p.dimension) || players[0]);
  const changed = selected !== match?.id;
  if (changed || force) {
    $('viewer').close();
    selected = match?.id;
    details = null;
    $('content').hidden = true;
    $('status').textContent = 'Загрузка…';
    $('uploadStatus').textContent = '';
    selectTab(false);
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

async function refresh() {
  const seq = ++listing;
  try {
    const data = await request('/v1/players');
    if (seq !== listing) return;
    const changed = me !== data.me;

    const oldList = JSON.stringify(players);
    const oldFresh = fresh;
    ({ players, me, fresh } = data);
    players.sort((a,b) => Number(!!b.dimension) - Number(!!a.dimension) ||
      Number(b.admin) - Number(a.admin) || b.photos - a.photos);
    $('network').hidden = true;
    $('signin').disabled = false;
    $('signin').textContent = me ? 'Мой профиль' : 'Войти в профиль';
    $('signout').hidden = !me;
    $('demo').hidden = $('sample').hidden = !(local && data.demo);
    $('online').textContent = fresh ? 'В сети ' + players.filter(p => p.dimension).length + ' из ' + players.length
      : 'Нет свежих данных об онлайне';
    $('online').classList.toggle('active', fresh);
    $('live').disabled = !fresh;
    if (!fresh) filter(false);
    if (!changed && oldFresh === fresh && oldList === JSON.stringify(players)) {
      if (selected && !$('viewer').open && !uploading) loadDetails();
    } else route(changed);
  } catch (error) {
    if (seq !== listing) return;
    fresh = false;
    $('network').hidden = false;
    $('network').textContent = 'Список игроков временно недоступен. Повторим запрос автоматически.';
    $('online').textContent = 'Нет связи с сервером';
    $('online').classList.remove('active');
    $('live').disabled = true;
    filter(false);
    identity();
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
  } catch { window.prompt('Ссылка на профиль', link); }
};

$('signin').onclick = () => {
  if (me) { location.hash = me; return; }
  $('code').value = $('loginStatus').textContent = '';
  $('auth').showModal();
};
$('sample').onclick = async () => {
  try { $('code').value = (await request('/demo/code', 'POST')).code; }
  catch (error) { $('loginStatus').textContent = error.message; }
};
$('login').onsubmit = async event => {
  event.preventDefault();
  const submit = $('login').querySelector('button');
  submit.disabled = true;
  try {
    const result = await request('/v1/login', 'POST', { code: $('code').value });
    $('auth').close();
    location.hash = result.id;
    await refresh();
  } catch (error) { $('loginStatus').textContent = error.message; }
  finally { submit.disabled = false; }
};
$('signout').onclick = async () => {
  try {
    await request('/v1/logout', 'POST');
    me = null;
    $('manage').hidden = $('signout').hidden = true;
    $('signin').textContent = 'Войти в профиль';
    await refresh();
  } catch (error) { alert(error.message); }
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
    let remaining = details.limit - details.used;
    for (const file of files) {
      if (uid !== me || selected !== uid) break;
      if (file.size > remaining) throw Error('Не хватает места в галерее.');
      $('uploadStatus').textContent = 'Загрузка ' + (count + 1) + ' из ' + files.length + '…';
      await request('/v1/photos', 'POST', file);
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
  const list = details.photos;
  index = (index + delta + list.length) % list.length;
  $('image').src = api + '/v1/photos/' + list[index].id;
  $('counter').textContent = (index + 1) + ' / ' + list.length;
  $('remove').hidden = me !== selected;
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
  if (!confirm('Удалить этот скриншот из галереи?')) return;
  $('remove').disabled = true;
  try {
    await request('/v1/photos/' + details.photos[index].id, 'DELETE');
    $('viewer').close();
    $('uploadStatus').textContent = 'Снимок удалён.';
    loadDetails();
  } catch (error) { $('photoStatus').textContent = error.message; }
  finally { $('remove').disabled = false; }
};
document.querySelectorAll('.close').forEach(button => button.onclick = () => button.closest('dialog').close());
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 15000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
