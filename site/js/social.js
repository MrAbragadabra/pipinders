import { head } from './heads.js';

const $ = id => document.getElementById(id);
const number = n => n.toLocaleString('ru-RU', { maximumFractionDigits: 2 });
const mb = n => number(n / 1048576) + ' МБ';
const node = (tag, text, cls = '') => {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
};

export function awardsView(data, vanilla) {
  const tabs = new Map(data.categories.map(t => [t.root, { ...t, count: 0 }]));
  const list = [...data.achievements.map(a => ({...a, locked:false})), ...(data.catalog || []).map(a => ({...a, locked:true}))].map(a => {
    const path = a.id.replace(/^minecraft:/, '');
    const key = a.root || 'unclassified';
    if (!tabs.has(key)) tabs.set(key, { title: 'Без категории', count: 0 });
    const tab = tabs.get(key);
    if (!a.locked) tab.count++;
    const name = a.title && !a.title.startsWith('advancements.') ? a.title :
      vanilla[path] || path.split('/').pop().replaceAll('_', ' ');
    return { ...a, key, name, tab: tab.title };
  });
  const select = $('category');
  const previous = select.value;
  select.replaceChildren(new Option('Все категории · ' + data.achievements.length, ''));
  for (const [id, tab] of tabs) {
    const progress = tab.count + (tab.total ? ' / ' + tab.total : '');
    select.add(new Option(tab.title + ' · ' + progress, id));
  }
  if (tabs.has(previous)) select.value = previous;
  const render = () => {
    const query = $('findAward').value.trim().toLowerCase();
    const rare = $('rare').getAttribute('aria-pressed') === 'true';
    const results = list.filter(a => ($('showLocked').checked || !a.locked) && (!select.value || select.value === a.key) && a.name.toLowerCase().includes(query));
    results.sort((a,b) => (rare ? a.holders - b.holders : a.tab.localeCompare(b.tab, 'ru')) ||
      a.name.localeCompare(b.name, 'ru'));
    $('rarityInfo').textContent = 'Показано ' + results.length +
      '. Процент показывает, какая доля игроков сервера получила достижение.';
    const cards = results.map(a => {
      const percent = data.participants ? a.holders / data.participants * 100 : 0;
      const card = node('article', '', 'award');
      card.title = a.id;
      if (a.locked) card.classList.add('unearned');
      const footer = node('div', '', 'rarity');
      footer.append(node('span', a.holders + ' из ' + data.participants),
        node('strong', data.participants ? number(percent) + '%' : '—'));
      const bar = document.createElement('progress');
      bar.max = data.participants || 1;
      bar.value = a.holders;
      bar.setAttribute('aria-label', 'Доля игроков');
      const tier = !data.participants ? 'Нет данных' : percent >= 50 ? 'Обычное' : percent >= 25 ? 'Необычное' : percent >= 10 ? 'Редкое' : percent >= 5 ? 'Эпическое' : 'Легендарное';
      card.append(node('small', a.tab), node('b', a.name), node('small', (a.locked ? 'Не получено · ' : '') + tier), footer, bar);
      return card;
    });
    $('awards').replaceChildren(...cards.length ? cards : [node('p', 'Подходящих достижений пока нет.')]);
  };
  select.onchange = $('findAward').oninput = $('showLocked').onchange = render;
  $('rare').onclick = () => {
    $('rare').setAttribute('aria-pressed', $('rare').getAttribute('aria-pressed') !== 'true');
    render();
  };
  render();
}

export function community({ request, api, refresh, selectProfileSeason }) {
  let panel, offset = 0, feedId = 0, ratingId = 0;
  const member = () => panel?.members.find(m => m.id === $('member').value);
  const post = (path, body) => request(path, 'POST', body);
  const score = (metric, n) => {
    if (metric === 'ticks') return number(Math.floor(n / 72000)) + ' ч ' + Math.floor(n / 1200) % 60 + ' мин';
    if (metric === 'walkCm') return number(n / 100000) + ' км';
    return number(n);
  };
  async function rating() {
    const id = ++ratingId;
    const metric = $('metric').value;
    try {
      const seasons = await request('/v1/seasons');
      if (id !== ratingId || $('rating').hidden) return;
      const picker = $('ratingSeason');
      const previous = picker.value;
      picker.replaceChildren(...seasons.seasons.map(s => new Option('Сезон ' + s.id + (s.id === seasons.active ? ' · текущий' : ''), s.id)));
      picker.value = seasons.seasons.some(s => String(s.id) === previous) ? previous : String(seasons.active);
      const chosen = picker.value;
      const rows = await request('/v1/ranking?metric=' + metric + '&season=' + encodeURIComponent(chosen));
      if (id !== ratingId || $('rating').hidden) return;
      const links = rows.map(row => {
        const a = node('a', '', 'rank');
        a.href = '#' + row.id;
        a.onclick = () => selectProfileSeason(chosen);
        a.dataset.place = row.rank;
        const label = node('span', '');
        label.append(node('b', row.name, row.admin ? 'rgb' : ''));
        if (row.title) label.append(node('small', row.title));
        a.append(node('strong', '#' + row.rank), head(row), label, node('span', score(metric, row.score)));
        return a;
      });
      $('ranking').replaceChildren(...links.length ? links : [node('p', 'Пока нет результатов.')]);
      $('rankingUpdated').textContent = rows.length ? 'Обновлено: ' + new Date(rows[0].updatedAt * 1000).toLocaleString('ru-RU') + ' · раз в 5 минут' : '';
    } catch (error) {
      if (id === ratingId) { $('ranking').textContent = error.message; $('rankingUpdated').textContent = ''; }
    }
  }
  $('metric').onchange = $('ratingSeason').onchange = rating;

  function titleDialog(title, name, save) {
    $('titleError').textContent = '';
    $('titleHeading').textContent = 'Титул · ' + name;
    $('titleInput').value = title || '';
    $('suggestions').replaceChildren(...['Гроза криперов', 'Безработный шахтёр', 'Профессиональный труп'].map(t => {
      const choice = node('button', t);
      choice.type = 'button';
      choice.onclick = () => { $('titleInput').value = t; };
      return choice;
    }));
    $('titleForm').onsubmit = async event => {
      event.preventDefault();
      const button = $('titleForm').querySelector('.action');
      button.disabled = true;
      try {
        await save($('titleInput').value.trim());
        $('titleDialog').close();
      } catch (error) { $('titleError').textContent = error.message; }
      finally { button.disabled = false; }
    };
    $('titleDialog').showModal();
  }

  function showMember() {
    const m = member();
    if (!m) return;
    $('memberUsage').textContent = m.photos + ' снимков · ' + mb(m.used) +
      (m.admin ? ' · без лимита' : ' из ' + mb(m.limit)) + (m.title ? ' · «' + m.title + '»' : '');
    $('restrictions').hidden = m.admin;
    if (document.activeElement !== $('memberQuota')) $('memberQuota').value = m.quota_bytes === null ? '' : m.quota_bytes / 1048576;
    $('hiddenProfile').checked = !!m.hidden;
    $('blocked').checked = !!m.blocked;
    $('locked').checked = !!m.locked;
    $('resetCover').disabled = !m.cover;
  }

  async function feed() {
    const seq = ++feedId;
    const uid = $('onlyMember').checked ? $('member').value : '';
    const url = '/v1/admin/photos?offset=' + offset + (uid ? '&player=' + uid : '') + '&quarantined=' + $('quarantine').checked;
    const data = await request(url);
    if (seq !== feedId || $('panel').hidden) return;
    if (!data.photos.length && offset) { offset -= 24; return feed(); }
    const names = new Map(panel.members.map(m => [m.id, m.name]));
    const cells = data.photos.map(photo => {
      const cell = node('article', '');
      const open = node('a', '');
      open.href = api + '/v1/photos/' + photo.id;
      open.target = '_blank';
      open.rel = 'noopener';
      const img = new Image();
      img.alt = 'Снимок ' + names.get(photo.owner);
      img.src = open.href + '?thumb=true';
      img.loading = 'lazy';
      open.append(img);
      const quarantined = photo.state === 'quarantined';
      const remove = node('button', quarantined ? 'Восстановить' : 'В карантин');
      remove.onclick = async () => {
        if (await PipindersUI.ask(quarantined ? 'Вернуть снимок?' : 'Скрыть снимок?',
          'Игрок ' + names.get(photo.owner) + (quarantined ? ' снова увидит снимок в галерее.' : ' больше не увидит снимок в галерее. Он останется в карантине.'),
          quarantined ? 'Восстановить' : 'В карантин', { danger: !quarantined })) {
          action(() => quarantined ? post('/v1/admin/photos/' + photo.id + '/restore', {}) : request('/v1/photos/' + photo.id, 'DELETE'));
        }
      };
      cell.append(open, node('small', names.get(photo.owner) + ' · ' + mb(photo.size)), remove);
      return cell;
    });
    $('moderationPhotos').replaceChildren(...cells.length ? cells : [node('p', 'Нет загруженных снимков.')]);
    $('older').hidden = !data.more;
    $('newer').hidden = !offset;
  }

  async function admin() {
    try {
      const data = await request('/v1/admin');
      if ($('panel').hidden) return;
      panel = data;
      const previous = $('member').value;
      const names = new Map(panel.members.map(m => [m.id, m.name]));
      $('social').checked = panel.settings.social;
      $('uploads').checked = panel.settings.uploads;
      if (document.activeElement !== $('defaultQuota')) $('defaultQuota').value = panel.settings.default_quota_bytes / 1048576;
      $('member').replaceChildren(...panel.members.map(m => new Option(m.name + (m.hidden ? ' · скрыт' : ''), m.id)));
      if (names.has(previous)) $('member').value = previous;
      const s = panel.storage;
      $('storage').textContent = 'В галереях · ' + mb(panel.members.reduce((v,m) => v + m.used, 0)) +
        ' · известный физический объём ' + mb(s.known_bytes) + ' · карантин ' + s.quarantined +
        ' · ожидают ' + s.pending + (s.unknown_objects ? ' · старых объектов без точного размера: ' + s.unknown_objects : '');
      showMember();
      $('audit').replaceChildren(...panel.events.map(e => node('li',
        new Date(e.at * 1000).toLocaleString('ru-RU') + ' · ' + names.get(e.actor) + ' · ' +
        e.action + (e.subject ? ' · ' + names.get(e.subject) : ''))));
      if (!panel.events.length) $('audit').append(node('li', 'Действий пока нет.'));
      await feed();
    } catch (error) { $('adminMessage').textContent = error.message; }
  }

  async function action(run) {
    $('adminMessage').textContent = '';
    $('panel').inert = true;
    try {
      await run();
      $('adminMessage').textContent = 'Изменения сохранены.';
    } catch (error) { $('adminMessage').textContent = error.message; }
    finally {
      await refresh();
      await admin();
      $('panel').inert = false;
    }
  }

  $('member').onchange = () => {
    showMember();
    if ($('onlyMember').checked) changePage(0);
  };
  function changePage(next) {
    offset = next;
    feed().catch(error => { $('adminMessage').textContent = error.message; });
  }
  $('older').onclick = () => changePage(offset + 24);
  $('newer').onclick = () => changePage(Math.max(0, offset - 24));
  $('onlyMember').onchange = $('quarantine').onchange = () => changePage(0);
  function quotaValue(id, nullable) {
    const field = $(id);
    if (nullable && field.value === '') return null;
    const value = Number(field.value);
    if (!field.value || !Number.isInteger(value) || value < 0 || value > 10240) throw new Error('Укажите целое число от 0 до 10240 МиБ.');
    return value * 1048576;
  }
  $('saveDefaultQuota').onclick = () => action(() => post('/v1/admin/settings', {default_quota_bytes: quotaValue('defaultQuota', false)}));
  $('saveMemberQuota').onclick = () => action(() => change({quota_bytes: quotaValue('memberQuota', true)}));
  const change = data => post('/v1/admin/members/' + member().id, data);
  $('manageTitle').onclick = () => titleDialog(member().title, member().name, async title => {
    await change({title});
    await refresh();
    await admin();
  });
  $('resetCover').onclick = () => action(() => change({cover:null}));
  for (const id of ['hiddenProfile','blocked','locked','social','uploads']) {
    $(id).onchange = async () => {
      const value = $(id).checked;
      if ((id === 'social' && !value || id === 'hiddenProfile' && value) &&
          !await (id === 'social'
            ? PipindersUI.ask('Закрыть раздел?', 'Профили останутся доступны только администраторам.', 'Закрыть раздел', { danger: true })
            : PipindersUI.ask('Скрыть профиль?', 'Профиль ' + member().name + ' исчезнет из списка. Все сеансы игрока завершатся.', 'Скрыть', { danger: true }))) {
        $(id).checked = !value;
        return;
      }
      action(() => id === 'social' || id === 'uploads' ? post('/v1/admin/settings', {[id]:value}) :
        change({[id === 'hiddenProfile' ? 'hidden' : id]:value}));
    };
  }
  function reset() {
    panel = null;
    offset = 0;
    feedId++;
    for (const id of ['audit','moderationPhotos','member','memberUsage','storage','adminMessage']) $(id).replaceChildren();
    $('titleDialog').close();
  }
  return { admin, rating, titleDialog, reset };
}
