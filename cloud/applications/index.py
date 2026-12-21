"""PIPINDERS — Yandex Cloud Functions HTTPS handler (Python 3.12)."""
import base64
import json
import os
import re
import smtplib
import ssl
import time
from collections import OrderedDict, deque
from datetime import datetime, timezone
from email.message import EmailMessage
from email.headerregistry import Address
from html import escape
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

ORIGINS = {'https://pipinders.ru', 'https://www.pipinders.ru'}
HOSTS = {'pipinders.ru', 'www.pipinders.ru'}
MAILBOX = 'apply@pipinders.ru'
MAX_BODY = 16000
CONSENT_REVISION = '24.11.2026'
USERNAME = re.compile(r'[A-Za-z0-9_]{3,16}')
EMAIL_LOCAL = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
EMAIL_LABEL = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?')
PROFILE_URL = 'https://api.minecraftservices.com/minecraft/profile/lookup/name/'
lookup_lock = Lock()
lookup_cache = OrderedDict()
lookup_requests = deque()

def valid_email(value):
    if not 3 <= len(value) <= 254 or value.count('@') != 1:
        return False
    local, domain = value.split('@')
    labels = domain.split('.')
    return len(local) <= 64 and EMAIL_LOCAL.fullmatch(local) and len(labels) >= 2 and all(
        EMAIL_LABEL.fullmatch(label) for label in labels)


def minecraft_profile(nick, ip):
    """Only accept definitive Minecraft responses, with a bounded per-instance budget."""
    key = nick.lower()
    now = time.monotonic()
    with lookup_lock:
        cached = lookup_cache.get(key)
        if cached and cached[0] > now:
            lookup_cache.move_to_end(key)
            return cached[1]
        while lookup_requests and lookup_requests[0][0] <= now - 60:
            lookup_requests.popleft()
        if len(lookup_requests) >= 30 or sum(source == ip for _, source in lookup_requests) >= 6:
            return 'unavailable'
        lookup_requests.append((now, ip))
    try:
        with urlopen(PROFILE_URL + key, timeout=3) as reply:
            profile = json.loads(reply.read(4096))
        if (not isinstance(profile, dict) or str(profile.get('name', '')).lower() != key
                or not re.fullmatch(r'[0-9a-f]{32}', str(profile.get('id', '')))):
            return 'unavailable'
        status = 'found'
    except HTTPError as exc:
        if exc.code != 404:
            return 'unavailable'
        status = 'missing'
    except (OSError, URLError, ValueError):
        return 'unavailable'
    with lookup_lock:
        lookup_cache[key] = (time.monotonic() + (900 if status == 'found' else 120), status)
        lookup_cache.move_to_end(key)
        if len(lookup_cache) > 256:
            lookup_cache.popitem(last=False)
    return status


def build_message(data, request_id):
    """Render a multipart message; all applicant fields are plain escaped text."""
    received = datetime.now(timezone.utc).isoformat(timespec='seconds')
    nick, contact, about, identifier = (escape(value) for value in
        (data['nickname'], data['contact'], data['about'], request_id))
    # Preserve paragraphs without relying on white-space: pre-wrap in mail clients.
    about = about.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br>')
    manual = 'Проверка ника недоступна. Проверь аккаунт вручную.' if data.get('review_nickname') else ''
    message = EmailMessage()
    message['From'] = f'PIPINDERS <{MAILBOX}>'
    message['To'] = MAILBOX
    message['Reply-To'] = Address(addr_spec=data['email'])
    message['Subject'] = f'PIPINDERS | заявка {data["nickname"]} | {request_id}'
    message.set_content(f'''Новая заявка на PIPINDERS
Номер: {request_id}
Поступила: {received}

Ник Minecraft: {data['nickname']}
{manual}
Контакт: {data['contact']}
Электронная почта: {data['email']}

О себе:
{data['about']}

Правила: подтверждены
Обработка данных для рассмотрения и связи: подтверждена
Редакция согласия на сайте: {CONSENT_REVISION}

Решение о допуске принимается вручную.
''')
    message.add_alternative(f'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="supported-color-schemes" content="dark">
<title>Новая заявка PIPINDERS</title>
</head>
<body bgcolor="#11121b" style="margin:0;padding:0;background-color:#11121b;color:#fffaf0;font:16px/1.55 Arial,sans-serif;-webkit-text-size-adjust:100%;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#11121b" style="background-color:#11121b;">
<tr><td align="center" style="padding:24px 12px;">
<!--[if mso]><table role="presentation" width="620" align="center" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:620px;border:2px solid #414356;">
<tr><td bgcolor="#101117" align="center" style="background-color:#101117;padding:25px 16px 21px;border-bottom:4px solid #08080d;">
  <p style="margin:0;font:900 34px/1.1 'Arial Black',Arial,sans-serif;letter-spacing:-1px;color:#fffaf0;text-shadow:0 3px #363846;"><span style="color:#ffc446;">PIPI</span>NDERS</p>
  <p style="margin:9px 0 0;color:#c3c4d2;font:12px/1.4 'Courier New',monospace;letter-spacing:1px;">ПРИВАТНЫЙ MINECRAFT-СЕРВЕР</p>
</td></tr>
<tr><td bgcolor="#ffc446" style="background-color:#ffc446;height:5px;font-size:0;line-height:5px;">&nbsp;</td></tr>
<tr><td bgcolor="#1d1f2c" style="background-color:#1d1f2c;padding:24px 20px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
  <tr><td style="padding:0 0 16px;">
    <span style="display:inline-block;background-color:#ffc446;color:#11121b;padding:5px 10px;font:bold 12px/1.4 'Courier New',monospace;">НОВАЯ ЗАЯВКА</span>
    <p style="margin:12px 0 0;color:#c3c4d2;font:13px/1.5 'Courier New',monospace;">НА РАССМОТРЕНИИ</p>
  </td></tr>
  <tr><td bgcolor="#11121b" style="background-color:#11121b;border:2px solid #414356;padding:18px 16px;">
    <p style="margin:0;color:#c3c4d2;font:12px/1.5 'Courier New',monospace;letter-spacing:1px;">НИК MINECRAFT</p>
    <h1 style="margin:6px 0 0;color:#ffc446;font:bold 27px/1.2 'Courier New',monospace;overflow-wrap:anywhere;word-break:break-word;">{nick}</h1>
    <p style="margin:12px 0 0;color:#fffaf0;font:13px/1.5 'Courier New',monospace;">JAVA EDITION</p>
  </td></tr>
  <tr><td style="padding:20px 0 8px;color:#ffc446;font:bold 13px/1.5 'Courier New',monospace;letter-spacing:1px;">01 / КОНТАКТ</td></tr>
  <tr><td bgcolor="#11121b" style="background-color:#11121b;border-left:3px solid #ffc446;padding:14px 15px;color:#fffaf0;overflow-wrap:anywhere;word-break:break-word;">{contact}</td></tr>
  <tr><td style="padding:8px 15px;color:#fffaf0;overflow-wrap:anywhere;">Электронная почта: {escape(data['email'])}</td></tr>
  <tr><td style="padding:20px 0 8px;color:#ffc446;font:bold 13px/1.5 'Courier New',monospace;letter-spacing:1px;">02 / О СЕБЕ</td></tr>
  <tr><td bgcolor="#11121b" style="background-color:#11121b;border-left:3px solid #ffc446;padding:14px 15px;color:#fffaf0;line-height:1.6;overflow-wrap:anywhere;word-break:break-word;">{about}</td></tr>
  {f'<tr><td>{manual}</td></tr>' if manual else ''}
  <tr><td style="padding:20px 0 8px;color:#ffc446;font:bold 13px/1.5 'Courier New',monospace;letter-spacing:1px;">03 / ПОДТВЕРЖДЕНИЯ</td></tr>
  <tr><td bgcolor="#242634" style="background-color:#242634;border:1px solid #414356;padding:13px 15px;font-size:14px;color:#fffaf0;">
    <p style="margin:0 0 8px;"><strong style="color:#9fe0a4;">[ OK ]</strong> Правила сервера приняты</p>
    <p style="margin:0;"><strong style="color:#9fe0a4;">[ OK ]</strong> Обработка данных для рассмотрения и связи подтверждена</p>
    <p style="margin:9px 0 0;color:#c3c4d2;font-size:12px;">Редакция согласия на сайте: {CONSENT_REVISION}</p>
  </td></tr>
  <tr><td style="padding:20px 0 0;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#161824" style="background-color:#161824;">
    <tr><td style="padding:12px 14px;color:#c3c4d2;font:12px/1.7 'Courier New',monospace;overflow-wrap:anywhere;word-break:break-word;">
      НОМЕР: <strong style="color:#fffaf0;">{identifier}</strong><br>
      ПОЛУЧЕНО (UTC): {escape(received)}
    </td></tr></table>
  </td></tr>
  <tr><td style="padding:18px 0 0;color:#c3c4d2;font-size:13px;">Решение о допуске принимается вручную. Не пересылай анкету посторонним.</td></tr>
  </table>
</td></tr>
<tr><td bgcolor="#090a10" align="center" style="background-color:#090a10;padding:17px 14px;color:#c3c4d2;font:12px/1.7 'Courier New',monospace;border-top:2px solid #414356;">
  <a href="https://pipinders.ru/" style="color:#ffc446;text-decoration:underline;">PIPINDERS.RU</a> &nbsp; / &nbsp; СЛУЖЕБНОЕ ПИСЬМО
</td></tr>
</table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table>
</body></html>''', subtype='html')
    return message


def send_mail(data, request_id):
    password = os.environ.get('SMTP_PASSWORD')
    if not password:
        raise RuntimeError('SMTP not configured')
    message = build_message(data, request_id)
    with smtplib.SMTP_SSL('smtp.timeweb.ru', 465, timeout=7, context=ssl.create_default_context()) as smtp:
        smtp.login(MAILBOX, password)
        refused = smtp.send_message(message)
        if refused:
            raise RuntimeError('Recipient rejected')


def verify_captcha(token, ip):
    data = {"secret": os.environ['SMARTCAPTCHA_SERVER_KEY'], "token": token}
    if ip:
        data['ip'] = ip
    req = Request('https://smartcaptcha.cloud.yandex.ru/validate',
                  data=urlencode(data).encode('ascii'), method='POST',
                  headers={'Content-Type': 'application/x-www-form-urlencoded'})
    with urlopen(req, timeout=5) as response:
        result = json.loads(response.read(16384))
    # Fail closed: a bad or unavailable CAPTCHA never permits SMTP delivery.
    host = result.get('host', '')
    if not isinstance(host, str):
        return False
    hostname = urlsplit(host if '://' in host else '//' + host).hostname
    return result.get('status') == 'ok' and hostname in HOSTS


def handler(event, context):
    incoming = {str(k).lower(): str(v) for k, v in (event.get('headers') or {}).items()}
    origin = incoming.get('origin', '')
    headers = {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store',
               'X-Content-Type-Options': 'nosniff', 'Vary': 'Origin'}
    if origin in ORIGINS:
        headers.update({'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
                        'Access-Control-Allow-Headers': 'Content-Type', 'Access-Control-Max-Age': '600'})
    def response(code, payload=None):
        return {'statusCode': code, 'headers': headers, 'isBase64Encoded': False,
                'body': '' if payload is None else json.dumps(payload, ensure_ascii=False)}
    def error(code, reason):
        return response(code, {'ok': False, 'error': reason})
    if origin not in ORIGINS:
        return error(403, 'origin')
    method = event.get('httpMethod')
    if method == 'OPTIONS':
        return response(204)
    ip = ((event.get('requestContext') or {}).get('identity') or {}).get('sourceIp', '')
    if method == 'GET':
        nick = (event.get('queryStringParameters') or {}).get('nickname')
        if not isinstance(nick, str) or not USERNAME.fullmatch(nick):
            return error(400, 'validation')
        return response(200, {'status': minecraft_profile(nick, ip)})
    if method != 'POST':
        return error(405, 'method')
    if incoming.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        return error(415, 'content_type')
    raw = event.get('body')
    if not isinstance(raw, str) or not raw:
        return error(400, 'body')
    if len(raw) > MAX_BODY * 2:
        return error(413, 'size')
    try:
        raw = base64.b64decode(raw, validate=True) if event.get('isBase64Encoded') else raw.encode('utf-8')
        if len(raw) > MAX_BODY:
            return error(413, 'size')
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError()
        address = data.get('email')
        if not isinstance(address, str) or not valid_email(address.strip(' ')):
            return error(400, 'email')
        address = address.strip(' ')
        if any(not isinstance(data.get(k), str) for k in ('nickname', 'contact', 'about', 'website', 'captchaToken')):
            raise ValueError()
        nick, contact, about = (data[k].strip() for k in ('nickname', 'contact', 'about'))
        if not USERNAME.fullmatch(nick) or not 3 <= len(contact) <= 160 or not 10 <= len(about) <= 1000:
            raise ValueError()
        if any(ord(c) < 32 for c in contact) or any(ord(c) < 32 and c not in '\n\r\t' for c in about):
            raise ValueError()
        if data['website'] or data.get('rules') is not True or data.get('privacy') is not True:
            raise ValueError()
        token = data['captchaToken']
        if not 1 <= len(token) <= 8192:
            return error(403, 'captcha')
        # Reject invalid Unicode before constructing SMTP message.
        for value in (nick, contact, about, token):
            value.encode('utf-8')
    except (ValueError, TypeError, UnicodeError, KeyError):
        return error(400, 'validation')
    if not os.getenv('SMTP_PASSWORD') or not os.getenv('SMARTCAPTCHA_SERVER_KEY'):
        return error(503, 'configuration')
    try:
        if not verify_captcha(token, ip):
            return error(403, 'captcha')
    except Exception as exc:
        print('Captcha failure: ' + type(exc).__name__, flush=True)
        return error(503, 'captcha_unavailable')
    request_id = uuid4().hex[:12].upper()
    lookup = minecraft_profile(nick, ip)
    if lookup == 'missing':
        return error(422, 'minecraft_not_found')
    application = {'nickname': nick, 'contact': contact, 'email': address, 'about': about}
    if lookup == 'unavailable':
        application['review_nickname'] = True
    try:
        send_mail(application, request_id)
    except Exception as exc:
        # Do not log credentials, applicant data, CAPTCHA tokens or SMTP response.
        print('SMTP failure: ' + type(exc).__name__, flush=True)
        return error(503, 'mail_unavailable')
    return response(200, {'ok': True, 'id': request_id})
