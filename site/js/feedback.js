'use strict';

window.PipindersUI = (() => {
  const panel = document.createElement('dialog');
  panel.id = 'decision';
  panel.setAttribute('aria-labelledby', 'decisionTitle');
  panel.setAttribute('aria-describedby', 'decisionBody');
  panel.innerHTML = `
    <div class="decision-heading">
      <span class="decision-mark" aria-hidden="true"></span>
      <h2 id="decisionTitle"></h2>
    </div>
    <p id="decisionBody"></p>
    <input readonly aria-label="Ссылка на профиль" hidden>
    <div class="decision-actions">
      <button type="button" data-cancel autofocus>Отмена</button>
      <button type="button" data-accept></button>
    </div>`;
  document.body.append(panel);
  const cancel = panel.querySelector('[data-cancel]');
  const accept = panel.querySelector('[data-accept]');
  const field = panel.querySelector('input');
  cancel.onclick = () => panel.close('cancel');
  accept.onclick = () => panel.close('accept');
  field.onclick = () => field.select();
  panel.addEventListener('click', event => {
    if (event.target !== panel) return;
    const rect = panel.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) panel.close('cancel');
  });

  function ask(title, body, label = '', { danger = false, link = '' } = {}) {
    if (panel.open) return Promise.resolve(false);
    panel.querySelector('h2').textContent = title;
    panel.querySelector('p').textContent = body;
    panel.querySelector('.decision-mark').textContent = danger ? '!' : 'i';
    panel.classList.toggle('danger', danger);
    field.hidden = !link;
    field.value = link;
    cancel.hidden = !label;
    accept.textContent = label || 'Понятно';
    panel.returnValue = '';
    panel.showModal();
    if (link) { field.focus(); field.select(); }
    else (label ? cancel : accept).focus();
    return new Promise(resolve => panel.addEventListener('close', () => {
      field.value = '';
      resolve(panel.returnValue === 'accept');
    }, { once: true }));
  }

  const pending = new Map();
  const indicator = document.createElement('div');
  indicator.id = 'activity';
  indicator.setAttribute('role', 'status');
  indicator.setAttribute('aria-atomic', 'true');
  function render() {
    const current = [...pending.values()].at(-1);
    if (!current) { indicator.remove(); return; }
    const host = [...document.querySelectorAll('dialog[open]')].at(-1) || document.body;
    if (host !== indicator.parentElement) host.append(indicator);
    indicator.textContent = current;
  }
  document.addEventListener('toggle', e => {
    if (e.target instanceof HTMLDialogElement && pending.size) render();
  }, true);
  async function during(label, work, delay = 150) {
    const id = Symbol();
    const timer = setTimeout(() => { pending.set(id, label); render(); }, delay);
    try { return await work(); }
    finally {
      clearTimeout(timer);
      if (pending.delete(id)) render();
    }
  }
  return { ask, during };
})();
