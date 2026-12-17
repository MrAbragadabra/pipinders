"""No external calls or live applicant data are used in these tests."""
import base64
import io
import json
import os
import unittest
from contextlib import redirect_stdout
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

import index


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(nickname="TestPlayer", contact="@test_player",
                         about="Тестовая анкета.\nЛюблю строить.", website="",
                         captchaToken="test-token", rules=True, privacy=True)
        env = patch.dict(os.environ, {"SMTP_PASSWORD": "fake", "SMARTCAPTCHA_SERVER_KEY": "fake"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.captcha = patch.object(index, "verify_captcha", return_value=True).start()
        self.mail = patch.object(index, "send_mail").start()
        self.addCleanup(patch.stopall)

    def event(self, **overrides):
        return {"headers": {"Origin": "https://pipinders.ru", "Content-Type": "application/json"},
                "httpMethod": "POST", "body": json.dumps(self.data),
                "requestContext": {"identity": {"sourceIp": "192.0.2.1"}}, **overrides}

    def call(self, status, **overrides):
        response = index.handler(self.event(**overrides), None)
        self.assertEqual(response["statusCode"], status)
        self.assertEqual(response["headers"]["Cache-Control"], "no-store")
        return response

    def test_valid(self):
        reply = json.loads(self.call(200)["body"])
        self.assertRegex(reply["id"], r"^[A-F0-9]{12}$")
        self.captcha.assert_called_once_with("test-token", "192.0.2.1")
        self.mail.assert_called_once_with({k:self.data[k] for k in ("nickname","contact","about")}, reply["id"])

    def test_base64(self):
        body = base64.b64encode(json.dumps(self.data).encode()).decode()
        self.call(200, body=body, isBase64Encoded=True)

    def test_origins_and_methods(self):
        self.assertEqual(self.call(204, httpMethod="OPTIONS")["body"], "")
        self.call(405, httpMethod="GET")
        response = self.call(403, headers={"Origin":"https://evil.invalid"})
        self.assertNotIn("Access-Control-Allow-Origin", response["headers"])
        self.call(415, headers={"Origin":"https://pipinders.ru","Content-Type":"text/plain"})
        self.mail.assert_not_called()

    def test_validation(self):
        original = dict(self.data)
        for key, value in [("nickname","a\nb"),("contact","hello\nBcc: other"),("about","short"),
                           ("website","bot"),("rules",False),("privacy",False),("captchaToken",None)]:
            self.data = dict(original, **{key:value})
            with self.subTest(key=key):
                self.call(400)
        self.call(413, body="x"*(index.MAX_BODY+1))
        self.call(400, body="bad base64", isBase64Encoded=True)
        self.captcha.assert_not_called()
        self.mail.assert_not_called()

    def test_captcha_fail_closed(self):
        self.captcha.return_value = False
        self.call(403)
        self.captcha.side_effect = TimeoutError("do not log token")
        with redirect_stdout(io.StringIO()) as log:
            self.call(503)
        self.assertNotIn("do not log token", log.getvalue())
        self.mail.assert_not_called()

    def test_missing_secret(self):
        del os.environ["SMTP_PASSWORD"]
        self.call(503)
        self.captcha.assert_not_called()
        self.mail.assert_not_called()

    def test_mail_failure(self):
        self.mail.side_effect = RuntimeError("private SMTP response")
        with redirect_stdout(io.StringIO()) as log:
            self.call(503)
        self.assertNotIn("private SMTP response", log.getvalue())


class MailTests(unittest.TestCase):
    def test_multipart_escape_and_palette(self):
        data = {"nickname":"TestPlayer","contact":"<img src=x onerror=alert(1)>",
                "about":"Первая строка\r\n<script>alert(1)</script>\n& < >"}
        message = BytesParser(policy=policy.default).parsebytes(index.build_message(data,"ABC123ABC123").as_bytes())
        self.assertEqual(message.get_content_type(),"multipart/alternative")
        plain = message.get_body(("plain",)).get_content()
        html = message.get_body(("html",)).get_content()
        self.assertIn(data["contact"],plain)
        self.assertIn("&lt;img",html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertNotIn("<img",html)
        self.assertIn("Первая строка<br>",html)
        self.assertIn("#ffc446",html)
        self.assertIn("#11121b",html)
        self.assertIn("24.11.2026",plain)
        self.assertIn("24.11.2026",html)
        self.assertEqual(str(message["To"]),index.MAILBOX)

    def test_smtp_tls_and_recipient(self):
        with patch.dict(os.environ, {"SMTP_PASSWORD":"fake"}), patch.object(index.smtplib,"SMTP_SSL") as smtp:
            conn = smtp.return_value.__enter__.return_value
            conn.send_message.return_value = {}
            index.send_mail({"nickname":"TestPlayer","contact":"@demo","about":"Тестовый текст."},"TEST")
            smtp.assert_called_once()
            self.assertEqual(smtp.call_args.args,("smtp.timeweb.ru",465))
            self.assertIsNotNone(smtp.call_args.kwargs["context"])
            conn.login.assert_called_once_with(index.MAILBOX,"fake")
            conn.send_message.assert_called_once()
            conn.send_message.return_value = {index.MAILBOX:(550,b"rejected")}
            with self.assertRaises(RuntimeError):
                index.send_mail({"nickname":"TestPlayer","contact":"@demo","about":"Тестовый текст."},"TEST")

    def test_captcha_host_check(self):
        for result, expected in [({"status":"ok","host":"pipinders.ru"},True),
                                 ({"status":"ok","host":"https://www.pipinders.ru/"},True),
                                 ({"status":"ok","host":"pipinders.ru.evil.invalid"},False),
                                 ({"status":"failed","host":"pipinders.ru"},False)]:
            with self.subTest(result=result), patch.dict(os.environ,{"SMARTCAPTCHA_SERVER_KEY":"fake"}), patch.object(index,"urlopen") as url:
                url.return_value.__enter__.return_value.read.return_value = json.dumps(result).encode()
                self.assertEqual(index.verify_captcha("test","192.0.2.1"),expected)


if __name__ == "__main__":
    unittest.main()
