'use strict';
(() => {
  const N = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2});
  const metrics = {
    ticks: ['В игре', v => N.format(Math.floor(v / 72000)) + ' ч ' + Math.floor(v / 1200) % 60 + ' мин'],
    walkCm: ['Пешком', v => N.format(v / 100000) + ' км'],
    mined: ['Добыто блоков', v => N.format(v)],
    mobs: ['Убито мобов', v => N.format(v)],
    kills: ['Убито игроков', v => N.format(v)],
    jumps: ['Прыжки', v => N.format(v)],
    deaths: ['Смерти', v => N.format(v)],
    awards: ['Достижения', v => N.format(v)]
  };
  const labels = {
    'bacap':'BlazeandCave’s Advancements', 'biomes':'Биомы', 'building':'Строительство',
    'challenges':'Супериспытания', 'enchanting':'Зачарование', 'farming':'Фермерство',
    'mining':'Шахтёрское ремесло', 'monsters':'Монстры', 'potion':'Зелья',
    'redstone':'Редстоун', 'statistics':'Статистика', 'weaponry':'Оружие',
    'adventure':'Приключения', 'end':'Энд', 'husbandry':'Животные', 'nether':'Незер'
  };
  const categoryName = (key, c) => labels[key.split(':').pop().split('/')[0]] || c.title;
  const el = (tag, text = '', cls = '') => {
    const node = document.createElement(tag);
    node.textContent = text; node.className = cls; return node;
  };
  const fmt = (k, v) => metrics[k][1](v);
  const score = (p, k) => k === 'awards' ? p.earned.length : p.stats[k];
  function field(text, control) {
    const label = el('label', '', 'history-field');
    control.setAttribute('aria-label', text);
    label.append(el('span', text), control); return label;
  }
  function select(options) {
    const node = el('select');
    for (const [value, title] of options) node.add(new Option(title, value));
    return node;
  }
  function card(label, value, note = '') {
    const node = el('div', '', 'history-card');
    node.append(el('small', label), el('strong', value));
    if (note) node.append(el('span', note));
    return node;
  }
  function rarity(count, total) {
    if (!count) return ['Никто не получил', 'none'];
    const p = count / total * 100;
    return p >= 50 ? ['Обычное', 'common'] : p >= 25 ? ['Необычное', 'uncommon'] :
      p >= 10 ? ['Редкое', 'rare'] : p >= 5 ? ['Эпическое', 'epic'] : ['Легендарное', 'legendary'];
  }
  function validate(d, season) {
    if (d.schema !== 1 || d.season !== season || !Array.isArray(d.players) || !d.players.length ||
        !d.catalog || !d.categories || typeof d.pack !== 'string') throw Error('schema');
    const names = new Set();
    for (const p of d.players) {
      if (typeof p.nickname !== 'string' || names.has(p.nickname) || !Array.isArray(p.earned) ||
          new Set(p.earned).size !== p.earned.length || p.earned.some(id => !Object.hasOwn(d.catalog,id)) ||
          Object.keys(metrics).filter(k=>k !== 'awards').some(k => !Number.isSafeInteger(p.stats?.[k]) || p.stats[k]<0))
        throw Error('player');
      names.add(p.nickname);
    }
    for (const a of Object.values(d.catalog)) {
      if (typeof a.title !== 'string' || typeof a.hidden !== 'boolean' || !Object.hasOwn(d.categories,a.root)) throw Error('catalog');
    }
    for (const c of Object.values(d.categories)) {
      if (typeof c.title !== 'string' || !Number.isSafeInteger(c.total) || c.total <= 0) throw Error('category');
    }
    return d;
  }
  function render(host, d) {
    const players = d.players;
    const holders = new Map();
    for (const p of players) for (const id of p.earned) holders.set(id, (holders.get(id)||0)+1);
    const totalAwards = Object.values(d.categories).reduce((sum,c)=>sum+c.total,0);
    const totals = k => players.reduce((sum,p)=>sum+score(p,k),0);
    const header = el('div', '', 'history-heading');
    header.append(el('span','ЗАВЕРШЁННЫЙ СЕЗОН','history-badge'), el('span','BACAP '+d.pack));
    const summary = el('div','','history-grid');
    summary.append(card('Участники',N.format(players.length)),card('Общее время',fmt('ticks',totals('ticks'))),
      card('Пройдено пешком',fmt('walkCm',totals('walkCm'))),card('Достижения',fmt('awards',totals('awards'))),
      card('Убито мобов',fmt('mobs',totals('mobs'))),card('Добыто блоков',fmt('mined',totals('mined'))));
    const records = el('div','','history-grid');
    for (const k of ['ticks','awards','mobs','mined']) {
      const highest = Math.max(...players.map(p=>score(p,k)));
      records.append(card(metrics[k][0],players.filter(p=>score(p,k)===highest).map(p=>p.nickname).join(', '),fmt(k,highest)));
    }
    const metric = select(Object.entries(metrics).map(([k,v])=>[k,v[0]]));
    const playerPicker = select(players.slice().sort((a,b)=>a.nickname.localeCompare(b.nickname)).map(p=>[p.nickname,p.nickname]));
    const rank = el('ol','','history-ranking');
    const profile = el('div','','history-grid');
    const category = select([['','Все категории'],...Object.entries(d.categories).map(([k,v])=>[k,categoryName(k,v)])]);
    const search = el('input'); search.type='search'; search.placeholder='Название или ID'; search.maxLength=100;
    const unearned = el('input'); unearned.type='checkbox';
    const rareFirst = el('input'); rareFirst.type='checkbox';
    const progress = el('div','','history-category-grid');
    const result = el('p','','history-muted'); result.setAttribute('aria-live','polite');
    const awards = el('div','','history-awards');
    const more = el('button','Показать ещё','history-button'); more.type='button';
    const archiveNotice = el('p','Ники из прошлых сезонов не привязаны к подтверждённым аккаунтам третьего сезона. Редкость рассчитывается только по участникам этого сезона.','history-muted');
    const rankingPanel = el('section','','history-panel');
    rankingPanel.append(el('h3','РЕЙТИНГ ИГРОКОВ'),field('Показатель',metric),rank);
    const playerPanel = el('section','','history-panel');
    const filters = el('div','','history-filters');
    filters.append(field('Категория',category),field('Поиск',search),field('Показать неполученные открытые',unearned),field('Сначала редкие',rareFirst));
    playerPanel.append(el('h3','ПРОФИЛЬ УЧАСТНИКА'),field('Игрок',playerPicker),profile,
      el('h3','ПРОГРЕСС BACAP'),progress,filters,result,awards,more);
    host.replaceChildren(header,summary,el('h3','ЗАЛ СЛАВЫ'),records,rankingPanel,playerPanel,archiveNotice);
    let shown=36;
    const selected = () => players.find(p=>p.nickname===playerPicker.value);
    function showRank() {
      const k=metric.value; const rows=players.slice().sort((a,b)=>score(b,k)-score(a,k)||a.nickname.localeCompare(b.nickname));
      let place=0, prev=null;
      rank.replaceChildren(...rows.map((p,i)=>{
        const value=score(p,k); if(value!==prev) place=i+1; prev=value;
        const li=el('li'); const button=el('button','','history-rank-button'); button.type='button';
        button.append(el('span','#'+place),el('strong',p.nickname),el('span',fmt(k,value)));
        button.addEventListener('click',()=>{playerPicker.value=p.nickname;showPlayer();playerPicker.focus();});
        li.append(button); return li;
      }));
    }
    function showPlayer() {
      const p=selected(), counts=new Map();
      for(const id of p.earned){const root=d.catalog[id].root;counts.set(root,(counts.get(root)||0)+1);}
      profile.replaceChildren(...Object.keys(metrics).map(k=>card(metrics[k][0],fmt(k,score(p,k)),
        k==='awards' ? N.format(p.earned.length/totalAwards*100)+'% из '+totalAwards : '')));
      progress.replaceChildren(...Object.entries(d.categories).map(([key,c])=>{
        const count=counts.get(key)||0; const box=el('button','','history-category');box.type='button';
        const bar=el('progress');bar.max=c.total;bar.value=count;bar.setAttribute('aria-label',categoryName(key,c));
        box.append(el('strong',categoryName(key,c)),el('span',count+' / '+c.total),bar);
        box.addEventListener('click',()=>{category.value=key;resetAwards();});
        return box;
      }));
      resetAwards();
    }
    function drawAwards(){
      const earned=new Set(selected().earned), query=search.value.trim().toLowerCase();
      const list=Object.entries(d.catalog).filter(([id,a])=>(earned.has(id)||(unearned.checked&&!a.hidden))&&
        (!category.value||category.value===a.root)&&(!query||a.title.toLowerCase().includes(query)||id.toLowerCase().includes(query)));
      list.sort(([id,a],[other,b])=>(rareFirst.checked?(holders.get(id)||0)-(holders.get(other)||0):0)||
        a.title.localeCompare(b.title)||id.localeCompare(other));
      result.textContent='Показано '+Math.min(shown,list.length)+' из '+list.length+' · '+selected().earned.length+' / '+totalAwards+' получено';
      awards.replaceChildren(...list.slice(0,shown).map(([id,a])=>{
        const count=holders.get(id)||0, [tier,cls]=rarity(count,players.length);
        const box=el('article','','history-award '+(!earned.has(id)?'history-unearned':''));box.title=id;
        box.append(el('small',categoryName(a.root,d.categories[a.root])),el('strong',a.title),
          el('span',tier+' · '+count+' из '+players.length+' ('+N.format(count/players.length*100)+'%)','history-rarity '+cls),
          el('small',earned.has(id)?'Получено':'Не получено'));
        return box;
      }));
      if(!list.length)awards.append(el('p','Нет подходящих достижений.'));
      more.hidden=shown>=list.length;
    }
    function resetAwards(){shown=36;drawAwards();}
    metric.addEventListener('change',showRank);playerPicker.addEventListener('change',showPlayer);
    category.addEventListener('change',resetAwards);search.addEventListener('input',resetAwards);
    unearned.addEventListener('change',resetAwards);rareFirst.addEventListener('change',resetAwards);
    more.addEventListener('click',()=>{shown+=36;drawAwards();});
    showRank();showPlayer();
  }
  for(const host of document.querySelectorAll('[data-history-season]')){
    const season=Number(host.dataset.historySeason);
    if(![1,2].includes(season))continue;
    fetch('/assets/history/season-'+season+'.json',{credentials:'omit'})
      .then(r=>{if(!r.ok)throw Error('unavailable');return r.json();})
      .then(d=>render(host,validate(d,season)))
      .catch(()=>host.replaceChildren(el('p','Архив статистики пока недоступен. Скриншоты сезона доступны ниже.','history-status')));
  }
})();
