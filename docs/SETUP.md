<!-- This file has been created with the assistance of an AI tool. -->
# Настройка с нуля

Части независимы: читалка работает и без бота, а книги можно готовить только на компьютере.

| Часть | Где работает | Что нужно |
|---|---|---|
| Читалка (`reader`) | телефон, раздаёт GitHub Pages | репозиторий на GitHub |
| Подготовка (`prepare.py`) | компьютер | Python 3.14, Claude Code, личная подписка |
| Бот (`ltbook.bot`) | Raspberry Pi | 64-битная система, Claude Code, личная подписка, токен Telegram |

Путь текста: ссылка, пост или книга → разбор по словарю и ответ модели → файл `.ltbook` (бот присылает его как `.json`) → читалка.

Сторонних пакетов Python и Node нет, `pip install` и `npm install` не нужны. Для PDF нужны две программы: Tesseract и Poppler. Без них всё остальное работает.

## 1. Читалка на GitHub Pages

1. В своём репозитории откройте Settings → Pages и в поле Source выберите **GitHub Actions**.
2. Откройте Actions → Publish reader → Run workflow. Дальше публикация идёт сама при изменениях в `reader`.
3. Откройте `https://<имя>.github.io/skaitykle/` в Chrome на телефоне и выберите в меню «Добавить на главный экран».

## 2. Подготовка на компьютере (Windows)

1. Установите Python 3.14 и Git, затем Claude Code:

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

2. Откройте новое окно PowerShell и скачайте код:

   ```powershell
   git clone https://github.com/stivo32/skaitykle
   cd skaitykle
   ```

3. Войдите в личный аккаунт. Если на компьютере уже есть рабочий вход, сначала сделайте шаг из README про отдельную папку настроек.

   ```powershell
   claude auth login
   claude auth status
   ```

4. Подготовьте короткий текст и откройте файл из папки `books` в читалке:

   ```powershell
   py -3.14 prepare.py texts/post.txt
   ```

### Распознавание PDF (по желанию)

1. Установите [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) версии 5 и при установке отметьте литовский язык (Lithuanian) в дополнительных языках. Затем поставьте Poppler:

   ```powershell
   winget install oschwartz10612.Poppler
   ```

2. Добавьте папку Tesseract, обычно `C:\Program Files\Tesseract-OCR`, в переменную PATH и откройте новое окно PowerShell.
3. Проверьте, что обе программы находятся и в списке языков есть `lit` и `osd`:

   ```powershell
   pdfinfo -v
   tesseract --list-langs
   ```

## 3. Бот на Raspberry Pi

Тесты проходят на Python 3.11, 3.13 и 3.14, поэтому хватает системного `python3`.

1. **Проверить систему.** Нужны `aarch64` и Python не старше 3.11:

   ```bash
   uname -m; python3 --version
   sudo apt install git curl
   ```

   Чтобы бот читал PDF со сканами, поставьте ещё распознавание. Нужен Tesseract 5, он есть в Raspberry Pi OS 12 и новее:

   ```bash
   sudo apt install poppler-utils tesseract-ocr tesseract-ocr-lit
   tesseract --version; tesseract --list-langs
   ```

2. **Создать бота.** В Telegram напишите @BotFather команду `/newbot` и сохраните токен.

3. **Создать пользователя и скачать код:**

   ```bash
   sudo useradd --system --create-home --home-dir /var/lib/skaitykle --shell /usr/sbin/nologin skaitykle
   sudo git clone https://github.com/stivo32/skaitykle /opt/skaitykle
   ```

4. **Поставить Claude Code и войти** от имени этого пользователя. Команда входа покажет ссылку: откройте её на любом устройстве и вставьте код обратно в терминал.

   ```bash
   cd /tmp
   sudo -u skaitykle -H bash -c 'curl -fsSL https://claude.ai/install.sh | bash'
   sudo -u skaitykle -H /var/lib/skaitykle/.local/bin/claude auth login
   sudo -u skaitykle -H /var/lib/skaitykle/.local/bin/claude auth status
   ```

   В ответе должны быть `"loggedIn": true` и подписка `pro` или `max`.

5. **Записать настройки.** Токен вводится в редакторе, чтобы он не остался в истории команд:

   ```bash
   sudo install -d -m 755 /etc/skaitykle
   sudo install -m 600 /dev/null /etc/skaitykle/token
   sudo nano /etc/skaitykle/token
   echo 'TELEGRAM_OWNER=' | sudo tee /etc/skaitykle/bot.env
   ```

6. **Запустить службу:**

   ```bash
   sudo cp /opt/skaitykle/deploy/skaitykle.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now skaitykle
   journalctl -u skaitykle -f
   ```

7. **Указать владельца.** Напишите боту любое сообщение. В журнале появится «Владелец не задан. Telegram ID отправителя: …». Впишите свой номер в `/etc/skaitykle/bot.env` после `TELEGRAM_OWNER=` и перезапустите:

   ```bash
   sudo systemctl restart skaitykle
   ```

8. **Проверить.** Отправьте `/start`, затем короткий литовский текст. Бот ответит «Готовлю.» и пришлёт файл. Нажмите на нём «Поделиться» и выберите читалку.

Не запускайте второго бота с тем же токеном: они будут отбирать сообщения друг у друга.

## 4. Обновление и откат

Запомните текущую версию, затем обновите код:

```bash
sudo git -C /opt/skaitykle rev-parse --short HEAD
sudo git -C /opt/skaitykle pull --ff-only
sudo systemctl restart skaitykle
journalctl -u skaitykle -n 20
```

Если менялся `deploy/skaitykle.service`, перед перезапуском скопируйте его снова и выполните `daemon-reload` (шаг 3.6).

Откат на прежнюю версию, а затем возврат на `main`:

```bash
sudo git -C /opt/skaitykle checkout <версия> && sudo systemctl restart skaitykle
sudo git -C /opt/skaitykle checkout main
```

## 5. Обслуживание

- **Вход в Claude истекает.** Строка `Sign-in ends` показывает, когда. Войдите заново до этой даты (команда входа из шага 3.4):

  ```bash
  cd /tmp && sudo -u skaitykle -H /var/lib/skaitykle/.local/bin/claude auth status --text
  ```

- **Очередь** хранится в `/var/lib/skaitykle/bot.json` и переживает перезапуск. Готовые тексты бот удаляет через 30 дней.
- **Книги и место чтения** лежат в браузере телефона. Очистка данных Chrome их удалит, поэтому храните файлы `.ltbook`.

| Что видно | Что делать |
|---|---|
| Бот молчит | `systemctl status skaitykle`, проверить номер в `bot.env` |
| «Нет связи с Telegram: HTTP Error 401» | неверный токен в `/etc/skaitykle/token` |
| «Нет связи с Telegram: HTTP Error 409» | с этим токеном запущен второй бот |
| «Вход не выполнен» | повторить вход из шага 3.4 |
| «Пока не получилось» | часто кончился лимит, бот сам повторит через 30 минут |
| «Для PDF нужна программа …» | поставить распознавание: команда `apt install` из шага 3.1 |
| Телефон показывает старую читалку | увеличить номер `CACHE` в `reader/sw.js` и отправить изменение |

## 6. Как вносить изменения

1. Сделайте ветку от `main` и внесите правку.
2. Запустите проверки из README. На GitHub они запускаются сами для каждого pull request.
3. Слейте в `main`. Читалка опубликуется сама, бота обновите по разделу 4.

Где что менять:

| Задача | Файл |
|---|---|
| Новый источник текста | `ltbook/extract.py`, функция `load` |
| Распознавание PDF | `ltbook/scan.py` |
| Другая модель или вход через API | `ltbook/claude_cli.py`, функция `run` |
| Указания модели и схема ответа | `ltbook/ask.py`, `SYSTEM` и `SCHEMA` |
| Разбор форм | `ltbook/morph.py` |
| Карточка слова | `reader/card.js` |

- **Формат книги.** Сейчас это `"format": 1`, другие номера читалка не откроет. Необязательное поле можно добавить без смены номера. Если меняется смысл старых полей, увеличьте номер в `ltbook/book.py` и сначала выпустите читалку, которая понимает оба.
- **Указания, схема и модель** входят в ключ сохранённых ответов. После их правки повторная подготовка заново потратит лимит.
- **Не добавляйте в репозиторий** токены, книги и готовые `.ltbook`: он публичный. Папки `texts`, `work` и `books` уже в `.gitignore`.
