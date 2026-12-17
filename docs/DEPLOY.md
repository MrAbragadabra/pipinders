# Сборка и публикация сайта

## Локальная проверка

Требования: Python 3.12, Node.js 20.10 или новее (поддерживаемая версия), Git.

Из корня репозитория:

```sh
python -m pip install -r tools/requirements.txt
python -m unittest discover -s tests/unit -p "test_*.py"
node --experimental-default-type=module --test tests/unit/flight.test.mjs
python tools/build_site.py --check-reproducible
python -m http.server 8000 --directory _site
```

Откройте http://127.0.0.1:8000/. Для поиска ошибок в путях используйте HTTP, а не file://. Встроенный http.server возвращает стандартную страницу на неизвестный URL; браузерный тест использует обработчик со страницей 404 сайта и HTTP-статусом 404.

Сборка проверяет два независимых результата через SHA-256 с параметром `--check-reproducible`. Это проверка воспроизводимости в одной среде с закреплёнными зависимостями, не гарантия совпадения между ОС. Галерея генерируется из файлов site/gallery/season-1 и season-2.

## Реальные браузерные тесты

```sh
python -m pip install -r tools/requirements-browser.txt
python -m playwright install chromium
python tests/browser/browser_history.py _site
python tests/browser/browser_site.py _site
```

На Linux при необходимости `python -m playwright install --with-deps chromium`.
На Windows для Python-тестов может потребоваться разрешение на создание символических ссылок. Тесты сайта подменяют SmartCaptcha, отправку формы и статус сервера, запрещая остальные внешние запросы. Боевые заявки не отправляются. Ручная проверка внешней интеграции требует отдельного согласования.

## Публикация

1. Создать отдельную ветку и открыть PR в `main`. Дождаться успешной проверки Site and history browser acceptance.
2. Проверить Settings → Pages → Source: GitHub Actions (текущая публикация уже использует Actions). При другом источнике не сливать PR, пока администратор не согласует настройку.
3. После согласования слить PR. deploy-pages.yml собирает только main, запускает тесты, передаёт _site/ в Pages и публикует.
4. Проверить статус workflow и домен. CNAME, HTTPS, DNS и маршруты не изменять.

Не публиковать _site/ в Git. Не публиковать сайт из рабочих веток.

## Откат

Если проблема найдена до слияния — закрыть PR, main не меняется. Если после слияния — создать PR с отменой коммита слияния, проверить его, согласовать и слить. Предыдущий workflow снова опубликует прежнюю структуру. Не изменять историю и не выполнять force-push. Проверить завершение публикации и старые URL.
