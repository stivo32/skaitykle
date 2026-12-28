<!-- This file has been created with the assistance of an AI tool. -->
# Литовская читалка

Команда на компьютере готовит литовский текст, веб-читалка на телефоне показывает по нажатию перевод слова в контексте и его грамматику.

Установка с нуля, обновление и устранение неполадок: [docs/SETUP.md](docs/SETUP.md).

## Подготовить текст

Нужны Python 3.14 и Claude Code с входом в личную подписку Pro или Max.

```powershell
py -3.14 prepare.py https://www.delfi.lt/...
py -3.14 prepare.py texts/post.txt
py -3.14 prepare.py texts/book.epub
py -3.14 prepare.py texts/book.epub --chapters 1-3
```

- Первая команда для книги только показывает список глав.
- Готовый файл появляется в папке `books`. Новые главы дополняют тот же файл.
- Если кончился лимит, повторите ту же команду позже: готовое не запрашивается заново. Повтор также переспрашивает предложения, на которые модель ответила с ошибкой.
- Посты и статьи с других сайтов сохраните в файл `.txt`. У каждого текста должно быть своё имя файла: по нему читалка узнаёт текст.

### Личный вход на компьютере, где уже есть рабочий

Команда откажется работать, если вход выполнен по плану Team. Чтобы не смешивать аккаунты, задайте для личного входа отдельную папку настроек в этом окне PowerShell:

```powershell
$env:CLAUDE_CONFIG_DIR = "$HOME\.claude-personal"
```

```powershell
claude auth login
```

Затем в том же окне запускайте `prepare.py`.

## Бот для постов

Бот на Raspberry Pi принимает пересланный пост, текст или ссылку на Delfi и присылает книгу файлом `.json`: для `.ltbook` Telegram не указывает тип, и «Поделиться» не работает. На телефоне нажмите на файле «Поделиться» и выберите читалку.

Служба описана в `deploy/skaitykle.service`, код лежит в `/opt/skaitykle`, данные — в `/var/lib/skaitykle`. Токен хранится в `/etc/skaitykle/token`, ваш Telegram ID — в `/etc/skaitykle/bot.env`.

```bash
journalctl -u skaitykle -f                                                   # журнал
sudo git -C /opt/skaitykle pull && sudo systemctl restart skaitykle          # обновление
cd /tmp && sudo -u skaitykle -H /var/lib/skaitykle/.local/bin/claude auth status   # вход в Claude
```

## Поставить читалку на телефон

1. Каждый `git push` с изменениями в папке `reader` публикует её на GitHub Pages. Тексты туда не попадают.
2. Откройте https://stivo32.github.io/skaitykle/ в Chrome на телефоне, в меню выберите «Добавить на главный экран».
3. Перенесите файл `.ltbook` на телефон и нажмите «Добавить».

После изменения файлов читалки увеличьте номер в `CACHE` в `reader/sw.js`, иначе телефон покажет старую версию.

## Проверки

```powershell
py -3.14 -m unittest discover -t . tests
```

```powershell
node --test "reader/tests/*.test.js"
```

Сверка подготовленной статьи с контрольным списком трудных мест:

```powershell
py -3.14 check_reference.py "books/<файл>.ltbook" tests/reference/delfi_120352437.json
```

## Ограничения

- Если модель выбрала правдоподобный, но неверный разбор, это не ловится автоматически.
- Редкие формы с приставками *te-* и *tesi-* словарь не разбирает.

Словарь форм: Virginijus Dadurkevičius, лицензия MPL 1.1 / GPLv3+ / LGPLv3+, см. `dictionary/LICENSE`.
