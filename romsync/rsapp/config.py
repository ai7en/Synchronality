# -*- coding: utf-8 -*-
"""Настройки, определение прошивки и каталога ромов, выбор облачного бэкенда."""
import configparser
import glob
import os
import urllib.parse

from . import cloud

CLOUD_TEMPLATE = u"""# Настройки облака для Rom Sync
# Скопируйте этот файл на компьютере, заполните и положите обратно в папку приложения.
#
# type:
#   yandex     - Яндекс.Диск (пароль приложения)
#   mailru     - Облако Mail.ru (пароль приложения)
#   pcloud     - pCloud (регион США; для Европы type = pcloud_eu)
#   koofr      - Koofr
#   nextcloud  - Nextcloud / ownCloud: укажите url вида https://хост/remote.php/dav/files/ЛОГИН/
#   webdav     - любой WebDAV: укажите url
#   ftp, ftps  - FTP-сервер: url вида ftp://192.168.1.10:21/папка (ftps - с шифрованием)
#   smb        - сетевая папка Windows/NAS/роутера: url вида smb://192.168.1.10/ресурс/подпапка,
#                user можно писать как ДОМЕН\\имя; пустой user - гостевой вход
#   local      - обычная папка (флешка, смонтированный диск): укажите path
#   rclone     - через rclone (Mega и др.), нужен rclone.conf с remote [cloud]
[cloud]
type =
user =
password =
url =
path =
# Папка с ромами в облаке (как в Save Sync)
root = GameROMs
verify_tls = true
"""

DEFAULT_INI = u"""[app]
lang = ru
swap_ab = false
# размер шрифта списков: 0 - мелкий, 1 - средний, 2 - крупный
font_size = 0
media = false
roms_dir =
# Веб-интерфейс (открывается с телефона, пока приложение запущено)
web = true
web_port = 8765

# Свои имена папок систем, если автоопределение ошиблось:
# gba = Nintendo Game Boy Advance
[systems]
"""

PRESETS = {
    "yandex": "https://webdav.yandex.ru",
    "mailru": "https://webdav.cloud.mail.ru",
    "pcloud": "https://webdav.pcloud.com",
    "pcloud_eu": "https://ewebdav.pcloud.com",
    "koofr": "https://app.koofr.net/dav/Koofr",
}


def _read(path):
    cp = configparser.ConfigParser(interpolation=None)
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            cp.read_file(f)
    except (OSError, configparser.Error):
        pass
    return cp


def _bool(v, default=False):
    if v is None or v == "":
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on", "да")


def detect_firmware():
    cfw = (os.environ.get("CFW_NAME") or "").lower()
    for key, name in (("muos", "muos"), ("rocknix", "rocknix"), ("knulli", "knulli")):
        if key in cfw:
            return name
    try:
        with open("/etc/os-release", "r") as f:
            txt = f.read().lower()
        if "rocknix" in txt:
            return "rocknix"
        if "knulli" in txt:
            return "knulli"
        if "muos" in txt:
            return "muos"
    except OSError:
        pass
    if os.path.isdir("/opt/muos") or os.path.isdir("/mnt/mmc/MUOS"):
        return "muos"
    if os.path.exists("/boot/knulli") or os.path.isdir("/userdata/roms"):
        return "knulli"
    if os.path.isdir("/storage/roms"):
        return "rocknix"
    return "unknown"


FIRMWARE_TITLE = {"muos": "muOS", "rocknix": "ROCKNIX", "knulli": "KNULLI", "unknown": "?"}


def rom_roots(firmware):
    """Возможные каталоги ромов (существующие), по убыванию приоритета."""
    cands = {
        "knulli": ["/userdata/roms"],
        "rocknix": ["/storage/roms", "/roms", "/storage/games-external/roms"],
        "muos": ["/mnt/sdcard/ROMS", "/mnt/mmc/ROMS", "/mnt/union/ROMS", "/mnt/sdcard2/ROMS"],
    }.get(firmware, ["/userdata/roms", "/storage/roms", "/roms", "/mnt/sdcard/ROMS", "/mnt/mmc/ROMS"])
    out, seen = [], set()
    for c in cands:
        if os.path.isdir(c):
            rp = os.path.realpath(c)
            if rp not in seen:
                seen.add(rp)
                out.append(c)
    # предпочитаем тот, где уже есть папки систем
    def n_sub(p):
        try:
            return sum(1 for x in os.listdir(p) if os.path.isdir(os.path.join(p, x)))
        except OSError:
            return 0
    out.sort(key=lambda p: 0 if n_sub(p) > 1 else 1)
    return out


def find_rclone(app_dir):
    cands = [os.path.join(app_dir, "bin", "rclone"),
             "/userdata/system/save_sync/bin/rclone", "/recalbox/share/system/save_sync/bin/rclone"]
    for d in os.environ.get("PATH", "").split(":"):
        cands.append(os.path.join(d, "rclone"))
    for c in cands:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def find_savesync_conf():
    for c in ("/userdata/system/save_sync/rclone.conf", "/userdata/system/.config/rclone/rclone.conf"):
        if os.path.isfile(c):
            return c
    return None


class Config(object):
    def __init__(self, app_dir, log=None):
        self.app_dir = app_dir
        self.log = log or (lambda *a: None)
        self.ini_path = os.path.join(app_dir, "config.ini")
        self.cloud_path = os.path.join(app_dir, "cloud.ini")
        self.firmware = os.environ.get("ROMSYNC_FIRMWARE") or detect_firmware()
        if not os.path.exists(self.ini_path):
            self._write(self.ini_path, DEFAULT_INI)
        if not os.path.exists(self.cloud_path):
            self._write(self.cloud_path, CLOUD_TEMPLATE)
        self.load()

    @staticmethod
    def _write(path, text):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        except OSError:
            pass

    def load(self):
        cp = _read(self.ini_path)
        g = lambda k, d="": cp.get("app", k, fallback=d)
        self.lang = g("lang", "ru") or "ru"
        self.swap_ab = _bool(g("swap_ab"))
        self.media = _bool(g("media"))
        try:
            self.font_size = max(0, min(2, int(g("font_size", "0") or 0)))
        except ValueError:
            self.font_size = 0
        self.roms_dir = g("roms_dir").strip()
        self.web = _bool(g("web"), True)
        try:
            self.web_port = int(g("web_port", "8765") or 8765)
        except ValueError:
            self.web_port = 8765
        self.overrides = dict(cp.items("systems")) if cp.has_section("systems") else {}
        self.roots = rom_roots(self.firmware)
        if not self.roms_dir and self.roots:
            self.roms_dir = self.roots[0]

    def save(self):
        cp = _read(self.ini_path)
        if not cp.has_section("app"):
            cp.add_section("app")
        if not cp.has_section("systems"):
            cp.add_section("systems")
        cp.set("app", "lang", self.lang)
        cp.set("app", "swap_ab", "true" if self.swap_ab else "false")
        cp.set("app", "media", "true" if self.media else "false")
        cp.set("app", "font_size", str(self.font_size))
        cp.set("app", "roms_dir", self.roms_dir)
        cp.set("app", "web", "true" if self.web else "false")
        cp.set("app", "web_port", str(self.web_port))
        try:
            with open(self.ini_path, "w", encoding="utf-8") as f:
                cp.write(f)
        except OSError as e:
            self.log("не удалось сохранить config.ini: %s" % e)

    # ---------- облако
    def cloud_root(self):
        cp = _read(self.cloud_path)
        return (cp.get("cloud", "root", fallback="GameROMs") or "GameROMs").strip().strip("/")

    def _net_backend(self, typ, url, user, password, ca, verify):
        if not url:
            raise cloud.CloudError("в cloud.ini для этого типа нужен url")
        if "://" not in url:
            url = typ + "://" + url
        u = urllib.parse.urlsplit(url)
        if not u.hostname:
            raise cloud.CloudError("не удалось разобрать адрес: %s" % url)
        path = urllib.parse.unquote(u.path)
        if typ == "smb":
            from . import smb
            parts = [x for x in path.split("/") if x]
            if not parts:
                raise cloud.CloudError("в адресе SMB нужно имя ресурса: smb://хост/ресурс")
            domain = ""
            if "\\" in user:
                domain, user = user.split("\\", 1)
            elif "@" in user:
                user, domain = user.split("@", 1)
            return (smb.SMBBackend(u.hostname, parts[0], user, password, "/".join(parts[1:]), u.port or 445, domain,
                                   log=self.log), "smb")
        from . import ftp
        return (ftp.FTPBackend(u.hostname, u.port or 21, user, password, path, typ == "ftps", ca, verify,
                               log=self.log), typ)

    CLOUD_KEYS = ("type", "user", "password", "url", "path", "root", "verify_tls")

    def cloud_values(self):
        cp = _read(self.cloud_path)
        return dict((k, (cp.get("cloud", k, fallback="") or "").strip()) for k in self.CLOUD_KEYS)

    def write_cloud(self, values):
        """Записывает cloud.ini; пустой password = оставить прежний."""
        cur = self.cloud_values()
        for k in self.CLOUD_KEYS:
            if k in values and values[k] is not None:
                v = str(values[k]).strip().replace("\n", " ").replace("\r", " ")
                if k == "password" and v == "":
                    continue
                cur[k] = v
        if not cur.get("root"):
            cur["root"] = "GameROMs"
        text = CLOUD_TEMPLATE.split("\n[cloud]\n")[0] + "\n[cloud]\n" + "".join("%s = %s\n" % (k, cur[k]) for k in self.CLOUD_KEYS)
        self._write(self.cloud_path, text)

    def make_backend(self, values=None):
        """-> (backend, описание). Бросает cloud.CloudError с понятным текстом."""
        vals = self.cloud_values()
        if values:
            for k, v in values.items():
                if k in vals and v is not None and not (k == "password" and str(v) == ""):
                    vals[k] = str(v).strip()
        g = lambda k: vals.get(k, "")
        cp = None
        typ = g("type").lower()
        ca = cloud.find_ca_bundle([os.path.join(os.environ.get("ROMSYNC_PM_DIR", ""), "pylibs")]
                                  if os.environ.get("ROMSYNC_PM_DIR") else [])
        verify = _bool(g("verify_tls"), True)
        if not typ:
            conf = os.path.join(self.app_dir, "rclone.conf")
            sync_conf = None if os.path.exists(conf) else find_savesync_conf()
            rc = find_rclone(self.app_dir)
            if (os.path.exists(conf) or sync_conf) and rc:
                typ = "rclone"
            else:
                raise cloud.CloudError("облако не настроено", "unconfigured")
        if typ in ("ftp", "ftps", "smb"):
            return self._net_backend(typ, g("url"), g("user"), vals.get("password", ""), ca, verify)
        if typ == "local":
            if not g("path"):
                raise cloud.CloudError("в cloud.ini для type = local нужен path")
            return cloud.LocalBackend(g("path")), "папка " + g("path")
        if typ == "rclone":
            rc = find_rclone(self.app_dir)
            conf = os.path.join(self.app_dir, "rclone.conf")
            if not os.path.exists(conf):
                conf = find_savesync_conf()
            if not rc or not conf:
                raise cloud.CloudError("для type = rclone нужны программа rclone и файл rclone.conf")
            return cloud.RcloneBackend(rc, conf, "cloud", self.log), "rclone"
        url = g("url") or PRESETS.get(typ, "")
        if typ in ("nextcloud", "owncloud", "webdav") and not url:
            raise cloud.CloudError("в cloud.ini для этого типа нужен url")
        if not url:
            raise cloud.CloudError("неизвестный type в cloud.ini: %s" % typ)
        if not g("user"):
            raise cloud.CloudError("в cloud.ini не указан user")
        be = cloud.WebDAVBackend(url, g("user"), vals.get("password", ""), ca, verify, log=self.log)
        return be, typ
