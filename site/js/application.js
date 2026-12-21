'use strict';

(() => {
  const form = document.getElementById('application-form');
  const submit = document.getElementById('apply-submit');
  const label = document.getElementById('apply-submit-label');
  const copy = document.getElementById('copy-application');
  const status = document.getElementById('form-status');
  const about = document.getElementById('about-player');
  const counter = document.getElementById('about-count');
  if (!form || !submit || !label || !copy || !status || !about || !counter) return;
  const config = window.PIPINDERS_FORM || {};
  const email = config.email || 'apply@pipinders.ru';
  const apiUrl = (() => {
    try {
      const url = new URL(config.apiUrl);
      return url.protocol === 'https:' && !url.username && !url.password ? url.href : '';
    } catch { return ''; }
  })();
  const captchaKey = typeof config.captchaSiteKey === 'string' ? config.captchaSiteKey.trim() : '';
  const captchaBox = document.getElementById('application-captcha');
  const nickField = form.nickname;
  const format = /^[A-Za-z0-9_]{3,16}$/;
  const lookupStatus = document.getElementById('nickname-lookup');
  const fields = [nickField, form.contact, form.email, about, form.rules, form.privacy];
  const errors = new Map();
  for (const field of fields) {
    const note = document.createElement('small');
    note.id = field.id + '-error';
    note.className = 'field-error';
    note.hidden = true;
    const group = field.closest('.form-field');
    if (group) group.append(note);
    else field.closest('.form-check').after(note);
    field.setAttribute('aria-describedby', [field.getAttribute('aria-describedby'), note.id].filter(Boolean).join(' '));
    errors.set(field, note);
  }
  const nameCache = new Map();
  let nameRequest, nameTimer, validating = false;
  let widgetId = null;
  let busy = false;
  const setStatus = (message, state='') => { status.textContent = message; status.dataset.state = state; };
  const updateCount = () => { counter.textContent = `${about.value.length} / 1000`; };
  const timeoutSignal = (ms) => {
    if (typeof AbortSignal.timeout === 'function') return { signal: AbortSignal.timeout(ms), dispose() {} };
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), ms);
    return { signal: controller.signal, dispose: () => clearTimeout(timer) };
  };
  const values = () => ({ nickname: form.nickname.value.trim(), contact: form.contact.value.trim(), email: form.email.value.trim(), about: about.value.trim(), rules: form.rules.checked, privacy: form.privacy.checked, website: form.website.value });
  const messageFor = field => {
    if (field.type === 'checkbox') return field.checked ? '' : 'Подтверди этот пункт.';
    const value = field.value.trim();
    if (!value) return 'Заполни это поле.';
    if (field === nickField && !format.test(value)) return 'Введи 3–16 латинских букв, цифр или знаков подчёркивания.';
    if (field === form.contact && (value.length < 3 || value.length > 160 || /[\x00-\x1f]/.test(value))) return 'Укажи контакт длиной 3–160 символов без переносов строк.';
    if (field === form.email) {
      const [local, domain] = value.split('@');
      if (field.validity.typeMismatch || value.length > 254 || local.length > 64 ||
          local.startsWith('.') || local.endsWith('.') || local.includes('..') ||
          !domain?.includes('.')) return 'Введи адрес электронной почты, например player@example.com.';
    }
    if (field === about && (value.length < 10 || value.length > 1000 || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(value))) return 'Расскажи о себе в 10–1000 символах.';
    return '';
  };
  const showError = (field, message) => {
    const note = errors.get(field);
    note.textContent = message;
    note.hidden = !message;
    if (message) field.setAttribute('aria-invalid', 'true');
    else field.removeAttribute('aria-invalid');
  };
  const prepare = () => {
    const data = values();
    let first;
    for (const field of fields) {
      const message = messageFor(field);
      showError(field, message);
      if (message && !first) first = field;
    }
    if (first) { first.focus(); return null; }
    return data;
  };
  const showLookup = state => {
    lookupStatus.dataset.state = state;
    lookupStatus.textContent = ({
      checking: 'Проверяем ник…',
      found: 'Профиль Java Edition найден.',
      missing: 'Профиль с таким ником не найден.',
      unavailable: 'Проверка временно недоступна. Ник можно проверить вручную.'
    })[state] || '';
  };
  function lookupName(nickname) {
    const key = nickname.toLowerCase();
    const cached = nameCache.get(key);
    if (cached?.expires > Date.now()) {
      showLookup(cached.state);
      return Promise.resolve(cached.state);
    }
    if (nameRequest?.key === key) return nameRequest.promise;
    const url = apiUrl && new URL(apiUrl);
    if (!url) { showLookup('unavailable'); return Promise.resolve('unavailable'); }
    url.searchParams.set('nickname', nickname);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 4500);
    const pending = {key, controller};
    showLookup('checking');
    pending.promise = fetch(url, {credentials: 'omit', signal: controller.signal, redirect: 'error'})
      .then(async response => {
        const state = response.ok && (await response.json()).status;
        if (!['found', 'missing'].includes(state)) return 'unavailable';
        nameCache.delete(key);
        nameCache.set(key, {state, expires: Date.now() + (state === 'found' ? 900000 : 120000)});
        if (nameCache.size > 32) nameCache.delete(nameCache.keys().next().value);
        return state;
      }).catch(() => 'unavailable').then(state => {
        if (nameRequest === pending && nickField.value.trim().toLowerCase() === key) showLookup(state);
        return state;
      }).finally(() => {
        clearTimeout(timer);
        if (nameRequest === pending) nameRequest = null;
      });
    nameRequest = pending;
    return pending.promise;
  }
  async function prepareDelivery() {
    if (validating || busy) return null;
    const data = prepare();
    if (!data) return null;
    validating = true;
    clearTimeout(nameTimer);
    try {
      const state = await lookupName(data.nickname);
      if (nickField.value.trim() !== data.nickname) return null;
      if (state === 'missing') {
        showError(nickField, 'Исправь ник перед отправкой.');
        nickField.focus();
        return null;
      }
      const latest = prepare();
      return latest && {...latest, reviewNickname: state === 'unavailable'};
    } finally { validating = false; }
  }
  const body = d => `Заявка на PIPINDERS\n\nНик Minecraft: ${d.nickname}${d.reviewNickname ? '\nТребуется ручная проверка ника.' : ''}\nКонтакт: ${d.contact}\nЭлектронная почта: ${d.email}\n\nО себе:\n${d.about}\n\nС правилами ознакомлен(а): да\nС обработкой данных для заявки согласен(на): да`;
  const subject = d => `PIPINDERS — заявка от ${d.nickname}`;
  submit.disabled = false; copy.disabled = false;
  if (apiUrl) {
    label.textContent = 'ОТПРАВИТЬ ЗАЯВКУ';
    if (!captchaKey) {
      setStatus('Онлайн-отправка ещё настраивается. Можно скопировать заявку и отправить вручную.', 'error');
      submit.disabled = true;
    } else {
      captchaBox.hidden = false;
      submit.disabled = true;
      setStatus('Подтверди, что ты не робот.');
      window.pipindersCaptchaInit = () => {
        try {
          widgetId = window.smartCaptcha.render(captchaBox, {
            sitekey: captchaKey, hl: 'ru',
            callback: token => { if (!busy) submit.disabled = !token; }
          });
          window.smartCaptcha.subscribe(widgetId, 'token-expired', () => { submit.disabled = true; });
          window.smartCaptcha.subscribe(widgetId, 'network-error', () => { if (!busy) setStatus('Не удалось загрузить проверку. Можно отправить заявку вручную.', 'error'); });
        } catch { setStatus('Проверка недоступна. Можно отправить заявку вручную.', 'error'); }
      };
      const script = document.createElement('script');
      script.src = 'https://smartcaptcha.cloud.yandex.ru/captcha.js?render=onload&onload=pipindersCaptchaInit';
      script.async = true;
      script.referrerPolicy = 'strict-origin-when-cross-origin';
      script.onerror = () => setStatus('Не удалось загрузить проверку. Можно отправить заявку вручную.', 'error');
      document.head.appendChild(script);
    }
  }
  about.addEventListener('input', updateCount);
  for (const field of fields) field.addEventListener('input', () => {
    if (field.hasAttribute('aria-invalid')) showError(field, messageFor(field));
  });
  nickField.addEventListener('input', () => {
    clearTimeout(nameTimer);
    nameRequest?.controller.abort();
    nameRequest = null;
    showLookup('');
    const nick = nickField.value.trim();
    if (format.test(nick)) nameTimer = setTimeout(() => lookupName(nick), 500);
  });
  nickField.addEventListener('blur', () => {
    if (nickField.value.trim()) showError(nickField, messageFor(nickField));
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy) return;
    const data = await prepareDelivery(); if (!data) return;
    if (!apiUrl) {
      const href = `mailto:${email}?subject=${encodeURIComponent(subject(data))}&body=${encodeURIComponent(body(data))}`;
      setStatus('Письмо подготовлено. Нажми «Отправить» в почтовом приложении. Если оно не открылось, скопируй заявку и отправь вручную.');
      if (href.length <= 1800) window.location.href = href;
      else setStatus('Заявка длинная. Скопируй её кнопкой ниже и отправь на ' + email + '.');
      return;
    }
    const captchaToken = widgetId !== null && window.smartCaptcha ? window.smartCaptcha.getResponse(widgetId) : '';
    if (!captchaToken) { setStatus('Подтверди, что ты не робот.', 'error'); return; }
    data.captchaToken = captchaToken;
    delete data.reviewNickname;
    busy = true; submit.disabled = true; copy.disabled = true; label.textContent = 'ОТПРАВЛЯЕМ…'; setStatus('Связываемся с сервером…');
    const timeout = timeoutSignal(40000);
    try {
      const response = await fetch(apiUrl, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data), credentials: 'omit', redirect: 'error', signal: timeout.signal });
      const result = await response.json();
      if (result?.error === 'email') {
        showError(form.email, 'Проверь адрес электронной почты.');
        form.email.focus();
      }
      if (result?.error === 'minecraft_not_found' && nickField.value.trim() === data.nickname) {
        nameCache.set(data.nickname.toLowerCase(), {state:'missing', expires:Date.now()+120000});
        showLookup('missing');
        showError(nickField, 'Исправь ник перед отправкой.');
        nickField.focus();
      }
      if (!response.ok || result?.ok !== true || typeof result.id !== 'string') { const messages = {400:'Проверь заполнение полей.',403:'Повтори проверку «Я не робот».',422:'Профиль Minecraft не найден.',429:'Слишком много запросов. Попробуй позже.',503:'Отправка временно недоступна.'}; setStatus((messages[response.status] || 'Не удалось подтвердить отправку.') + ' Данные остались в форме.', 'error'); return; }
      form.reset(); showLookup(''); updateCount(); setStatus('Заявка отправлена! Мы рассмотрим её и свяжемся с тобой. Номер: ' + result.id, 'success');
    } catch (err) { setStatus('Не удалось подтвердить доставку. Данные остались в форме. Попробуй позже или отправь заявку вручную.', 'error'); }
    finally { timeout.dispose(); busy = false; submit.disabled = true; copy.disabled = false; label.textContent = 'ОТПРАВИТЬ ЗАЯВКУ'; if (widgetId !== null) { try { window.smartCaptcha.reset(widgetId); } catch {} } }
  });
  copy.addEventListener('click', async () => {
    const data = await prepareDelivery(); if (!data) return;
    const msg = `Кому: ${email}\nТема: ${subject(data)}\n\n${body(data)}`;
    try {
      if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(msg);
      else {
        const field = document.createElement('textarea'); field.value = msg; field.style.position = 'fixed'; field.style.opacity = '0'; document.body.appendChild(field); field.select(); const ok = document.execCommand('copy'); field.remove(); if (!ok) throw new Error('copy');
      }
      setStatus('Заявка скопирована. Вставь её в письмо на ' + email + '.');
    } catch { setStatus('Не удалось скопировать. Отправь ник, контакт, электронную почту и рассказ о себе вручную на ' + email + '.', 'error'); }
  });
})();
