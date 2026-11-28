# Synchronality - Rom Sync

Ручная синхронизация ромов с облаком для карманных консолей Anbernic (RG35XX Plus и другие H700) на **muOS, ROCKNIX и KNULLI**.
Устанавливается как порт PortMaster. Ничего не работает в фоне: приложение сравнивает устройство и облако только пока открыто.

* Для каждой системы показывает игры: **синхронизировано**, **только в облаке**, **только на устройстве**, **различаются**.
* Скачать, выгрузить, удалить с устройства, удалить из облака, удалить везде (удаление - только с подтверждением).
* **Веб-интерфейс** на телефоне (по Wi-Fi, доступ по PIN с экрана консоли): статистика, прогресс, управление играми, настройка облака, журнал.
* **Настройка без компьютера**: экранная клавиатура на консоли или форма на телефоне.
* Облако в формате Save Sync: `GameROMs/<система>/...` с именами систем как в Batocera - ромы, выгруженные Save Sync, видны здесь.
* Облака: Яндекс.Диск, Mail.ru, pCloud, Koofr, Nextcloud, любой WebDAV, FTP/FTPS и SMB-шары (встроенные клиенты, без внешних программ); через rclone - остальные (например Mega).

Стек: Python 3.7+ (только стандартная библиотека) и SDL2 через ctypes - зависит лишь от того, что уже есть у PortMaster.

## Установка

Скачайте `RomSync.zip` из [Releases](../../releases) (или артефакт сборки из Actions) и распакуйте:

| Прошивка | Куда |
|---|---|
| KNULLI | `Rom Sync.sh` и папка `romsync` в `/userdata/roms/ports` |
| ROCKNIX | то же в `/storage/roms/ports` (или `/roms/ports`) |
| muOS | папка `romsync` в `<SD>/ports/`, `Rom Sync.sh` в `<SD>/ROMS/Ports` (`<SD>` = `/mnt/mmc` или `/mnt/sdcard`) |

Нужен установленный PortMaster. Запуск: система **Ports -> Rom Sync**. На первом запуске откроется настройка облака.
Подробная инструкция для пользователя: [`romsync/README.txt`](romsync/README.txt).

## Разработка

```
python3 tests/check_ftp.py && python3 tests/check_smb.py   # FTP и SMB против тестовых серверов
python3 tests/e2e.py out        # устройство + WebDAV-сервер + интерфейс (безэкранный SDL)
python3 tests/e2e_web.py out    # веб-API, PIN, настройка через экранную клавиатуру
python3 tests/web_shot.py out   # страница в Chromium (нужен playwright)
./dev/build.sh                  # dist/RomSync.zip
python3 dev/make_font.py romsync/assets   # пересобрать растровый шрифт (DejaVu Sans, нужен Pillow)
```

Структура: `romsync/main.py` - вход; `rsapp/cloud.py` - WebDAV / rclone / локальная папка; `rsapp/smb.py`, `rsapp/ftp.py` - SMB2 и FTP; `rsapp/games.py` - разбор игр и сравнение;
`rsapp/ops.py` - операции и фоновые задачи; `rsapp/ui.py` + `rsapp/sdl.py` - интерфейс консоли; `rsapp/web.py` + `romsync/web/index.html` - веб.

Состояние проверки: логика, WebDAV, FTP (тестовый сервер), SMB (тестовый сервер + эталонные векторы MS-NLMP; на реальных Samba/Windows не проверялся), интерфейс и веб проверены автоматическими тестами на ПК. Запуск на реальных RG35XX Plus под
muOS / ROCKNIX / KNULLI (раскладка кнопок, имена папок систем muOS, наличие python3) нужно подтвердить на устройстве.

Шрифт интерфейса: DejaVu Sans (лицензия Bitstream Vera / DejaVu).
