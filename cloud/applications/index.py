"""PIPINDERS — Yandex Cloud Functions HTTPS handler (Python 3.12)."""
import base64
import json
import os
import re
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from html import escape
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

ORIGINS = {'https://pipinders.ru', 'https://www.pipinders.ru'}
HOSTS = {'pipinders.ru', 'www.pipinders.ru'}
MAILBOX = 'apply@pipinders.ru'
MAX_BODY = 16000
CONSENT_REVISION = '24.11.2026'


def build_message(data, request_id):
    """Render a multipart message; all applicant fields are plain escaped text."""
    received = datetime.now(timezone.utc).isoformat(timespec='seconds')
    nick, contact, about, identifier = (escape(value) for value in
        (data['nickname'], data['contact'], data['about'], request_id))
    # Preserve paragraphs without relying on white-space: pre-wrap in mail clients.
    about = about.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br>')
    message = EmailMessage()
    message['From'] = f'PIPINDERS <{MAILBOX}>'
    message['To'] = MAILBOX
    message['Subject'] = f'PIPINDERS | заявка {data["nickname"]} | {request_id}'
    message.set_content(f'''Новая заявка на PIPINDERS
Номер: {request_id}
Поступила: {received}

Ник Minecraft: {data['nickname']}
Контакт: {data['contact']}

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
  <tr><td style="padding:20px 0 8px;color:#ffc446;font:bold 13px/1.5 'Courier New',monospace;letter-spacing:1px;">02 / О СЕБЕ</td></tr>
  <tr><td bgcolor="#11121b" style="background-color:#11121b;border-left:3px solid #ffc446;padding:14px 15px;color:#fffaf0;line-height:1.6;overflow-wrap:anywhere;word-break:break-word;">{about}</td></tr>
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
        headers.update({'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Methods': 'POST, OPTIONS',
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
        if any(not isinstance(data.get(k), str) for k in ('nickname', 'contact', 'about', 'website', 'captchaToken')):
            raise ValueError()
        nick, contact, about = (data[k].strip() for k in ('nickname', 'contact', 'about'))
        if not re.fullmatch(r'[A-Za-z0-9_]{3,16}', nick) or not 3 <= len(contact) <= 160 or not 10 <= len(about) <= 1000:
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
        ip = ((event.get('requestContext') or {}).get('identity') or {}).get('sourceIp', '')
        if not verify_captcha(token, ip):
            return error(403, 'captcha')
    except Exception as exc:
        print('Captcha failure: ' + type(exc).__name__, flush=True)
        return error(503, 'captcha_unavailable')
    request_id = uuid4().hex[:12].upper()
    try:
        send_mail({'nickname': nick, 'contact': contact, 'about': about}, request_id)
    except Exception as exc:
        # Do not log credentials, applicant data, CAPTCHA tokens or SMTP response.
        print('SMTP failure: ' + type(exc).__name__, flush=True)
        return error(503, 'mail_unavailable')
    return response(200, {'ok': True, 'id': request_id})
