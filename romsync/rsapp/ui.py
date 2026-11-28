# -*- coding: utf-8 -*-
"""Экраны приложения Rom Sync (640x480, управление кнопками консоли)."""
import threading
import time

from . import games as G
from . import ops
from .cloud import CloudError

BG = (18, 24, 38)
HEAD = (28, 38, 62)
FOOT = (24, 31, 50)
TEXT = (232, 237, 247)
DIM = (140, 150, 172)
SEL = (46, 78, 135)
GREEN = (96, 214, 124)
BLUE = (104, 174, 255)
ORANGE = (255, 174, 72)
RED = (242, 104, 104)
PANEL = (34, 44, 72)

STATUS_COLOR = {"synced": GREEN, "cloud": BLUE, "device": ORANGE, "diff": RED}

TR = {
    "ru": {
        "title": "Rom Sync", "loading": "Подключение к облаку...", "scan_dev": "Чтение списка систем...",
        "synced": "Синхр.", "cloud": "Облако", "device": "Устр.", "diff": "Разл.",
        "st_synced": "ОК", "st_cloud": "ОБЛАКО", "st_device": "УСТР.", "st_diff": "РАЗЛ.",
        "f_all": "Все", "f_synced": "Синхронизир.", "f_cloud": "Только облако", "f_device": "Только устройство",
        "f_diff": "Различаются",
        "h_sys": "A Открыть   X Настройки   Y Обновить   B Выход",
        "h_games": "A Действия  Y Отметить  X Все  L/R Фильтр  B Назад",
        "h_menu": "A Выбрать   B Отмена", "h_confirm": "A Подтвердить   B Отмена",
        "h_prog": "B Отменить", "h_done": "A Продолжить", "h_err": "A Повторить  X Облако  B Без облака  START Выход",
        "h_set": "A/Влево/Вправо Изменить   B Назад",
        "no_games": "Нет игр в этом фильтре", "no_sys": "Системы не найдены",
        "offline": "Без облака", "online": "Облако", "cloud_err": "Ошибка облака",
        "scanning": "...", "menu_title": "Действия", "marked": "Отмечено",
        "a_down": "Скачать на устройство", "a_up": "Выгрузить в облако",
        "a_del_dev": "Удалить с устройства", "a_del_cloud": "Удалить из облака",
        "a_del_both": "Удалить везде", "cancel": "Отмена",
        "c_title": "Подтвердите удаление", "c_no": "Нет, отмена", "c_yes": "Да, удалить",
        "c_dev": "Будет удалено с устройства", "c_cloud": "Будет удалено из облака",
        "c_both": "Будет удалено с устройства и из облака", "c_undo": "Отменить это действие нельзя.",
        "games_n": "игр", "of": "из", "speed": "Скорость", "left": "Осталось",
        "p_down": "Загрузка", "p_up": "Выгрузка", "p_del": "Удаление",
        "r_title": "Готово", "r_ok": "Выполнено", "r_err": "Ошибки", "r_cancel": "Операция отменена",
        "free": "Своб.", "set_title": "Настройки", "s_roms": "Папка ромов", "s_media": "Картинки и видео",
        "s_swap": "Поменять кнопки A и B", "s_lang": "Язык", "s_font": "Размер шрифта", "font_0": "Мелкий", "font_1": "Средний", "font_2": "Крупный", "s_rescan": "Перечитать всё", "s_exit": "Выйти из приложения",
        "on": "Вкл", "off": "Выкл", "log": "Журнал: log.txt в папке приложения",
        "e_cfg": "Заполните файл cloud.ini в папке приложения\n(на компьютере) и запустите снова.",
        "retry": "Повторить", "unk_fw": "Прошивка не определена", "exit_q": "Выйти из приложения?",
        "folder_missing": "Папка не создана", "sys_err": "Ошибка", "wait": "Подождите...",
        "no_roms_dir": "Не найдена папка с ромами. Укажите roms_dir в config.ini.",
        "setup_title": "Настройка облака", "f_type": "Сервис", "f_user": "Логин", "f_pass": "Пароль приложения",
        "f_url": "Адрес (url)", "f_path": "Папка", "f_save": "Проверить и сохранить", "f_cancel": "Назад",
        "web_hint": "Настроить с телефона:", "pin": "PIN", "checking": "Проверка подключения...",
        "h_setup": "A Изменить   B Назад   Влево/Вправо - сервис", "h_osk": "A Ввод  B Стереть  Y Заглавные  X Символы  START Готово",
        "s_cloud": "Настройка облака", "saved_pw": "(сохранён)", "unconf": "Облако не настроено",
        "unconf2": "Введите данные здесь или откройте адрес на телефоне.", "osk_title": "Ввод",
        "web_off": "Веб-интерфейс не запущен",
    },
    "en": {
        "title": "Rom Sync", "loading": "Connecting to the cloud...", "scan_dev": "Reading systems...",
        "synced": "Synced", "cloud": "Cloud", "device": "Device", "diff": "Diff",
        "st_synced": "OK", "st_cloud": "CLOUD", "st_device": "DEVICE", "st_diff": "DIFF",
        "f_all": "All", "f_synced": "Synced", "f_cloud": "Cloud only", "f_device": "Device only",
        "f_diff": "Different",
        "h_sys": "A Open   X Settings   Y Refresh   B Exit",
        "h_games": "A Actions  Y Mark  X All  L/R Filter  B Back",
        "h_menu": "A Select   B Cancel", "h_confirm": "A Confirm   B Cancel",
        "h_prog": "B Cancel", "h_done": "A Continue", "h_err": "A Retry  X Cloud  B Offline  START Quit",
        "h_set": "A/Left/Right Change   B Back",
        "no_games": "No games in this filter", "no_sys": "No systems found",
        "offline": "Offline", "online": "Cloud connected", "cloud_err": "Cloud error",
        "scanning": "...", "menu_title": "Actions", "marked": "Marked",
        "a_down": "Download to device", "a_up": "Upload to cloud",
        "a_del_dev": "Delete from device", "a_del_cloud": "Delete from cloud",
        "a_del_both": "Delete everywhere", "cancel": "Cancel",
        "c_title": "Confirm deletion", "c_no": "No, cancel", "c_yes": "Yes, delete",
        "c_dev": "Will be deleted from the device", "c_cloud": "Will be deleted from the cloud",
        "c_both": "Will be deleted from device and cloud", "c_undo": "This cannot be undone.",
        "games_n": "games", "of": "of", "speed": "Speed", "left": "Left",
        "p_down": "Downloading", "p_up": "Uploading", "p_del": "Deleting",
        "r_title": "Done", "r_ok": "Completed", "r_err": "Errors", "r_cancel": "Operation cancelled",
        "free": "Free", "set_title": "Settings", "s_roms": "ROMs folder", "s_media": "Images and videos",
        "s_swap": "Swap A and B buttons", "s_lang": "Language", "s_font": "Font size", "font_0": "Small", "font_1": "Medium", "font_2": "Large", "s_rescan": "Rescan everything", "s_exit": "Quit",
        "on": "On", "off": "Off", "log": "Log: log.txt in the app folder",
        "e_cfg": "Fill in cloud.ini in the app folder\n(on a computer) and start again.",
        "retry": "Retry", "unk_fw": "Firmware not detected", "exit_q": "Quit the app?",
        "folder_missing": "Folder not created", "sys_err": "Error", "wait": "Please wait...",
        "no_roms_dir": "ROMs folder not found. Set roms_dir in config.ini.",
        "setup_title": "Cloud setup", "f_type": "Service", "f_user": "Login", "f_pass": "App password",
        "f_url": "Address (url)", "f_path": "Folder", "f_save": "Test and save", "f_cancel": "Back",
        "web_hint": "Set up from your phone:", "pin": "PIN", "checking": "Testing connection...",
        "h_setup": "A Edit   B Back   Left/Right - service", "h_osk": "A Type  B Delete  Y Caps  X Symbols  START Done",
        "s_cloud": "Cloud setup", "saved_pw": "(saved)", "unconf": "Cloud is not configured",
        "unconf2": "Enter details here or open the address on your phone.", "osk_title": "Input",
        "web_off": "Web interface is off",
    },
}


def fmt_eta(s):
    if s is None:
        return "--"
    return "%d:%02d" % (s // 60, s % 60) if s < 3600 else "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)


class App(object):
    ROW0 = 24
    LIST_TOP = 64            # верх области списка
    LIST_BOT = 422           # низ области списка (ниже - строка веб-адреса и подсказки)

    @property
    def lv(self):
        return getattr(self.cfg, "font_size", 0)

    @property
    def ROW(self):
        return (24, 28, 32)[self.lv]

    def fl(self, f):
        """Шрифт списка с учётом настройки размера."""
        return f if self.lv == 0 else f + str(self.lv)

    def list_rows(self, top=None):
        return (self.LIST_BOT - (top or self.LIST_TOP)) // self.ROW

    def __init__(self, sdl, font, cfg, lib_factory, log):
        self.s = sdl
        self.f = font
        self.cfg = cfg
        self.log = log
        self.lib_factory = lib_factory
        self.lib = None
        self.mode = "loading"
        self.msg = ""
        self.err = ""
        self.quit = False
        self.sys_sel = self.sys_top = 0
        self.si = None
        self.rows = []
        self.filter = 0
        self.g_sel = self.g_top = 0
        self.menu = []
        self.menu_sel = 0
        self.pending = None
        self.job = None
        self.confirm_sel = 0
        self.res_scroll = 0
        self.set_sel = 0
        self.popup = ""
        self.t0 = time.time()
        self.web = None
        self.request_reload = False
        self.request_rescan = None
        self.form = {}
        self.form_sel = 0
        self.form_msg = ""
        self.form_busy = False
        self.osk = None
        self.back_mode = "systems"
        self.start_loading()

    # ------------------------------------------------------------ вспомогательное
    def t(self, k):
        return TR.get(self.cfg.lang, TR["ru"]).get(k) or TR["ru"].get(k, k)

    @property
    def busy(self):
        return self.mode in ("loading", "progress") or self.popup == "scan" or (
            self.lib is not None and any(si.state == "scanning" for si in self.lib.systems.values()))

    # ------------------------------------------------------------ загрузка
    def start_loading(self, offline=False):
        self.mode = "loading"
        self.msg = self.t("loading")
        threading.Thread(target=self._load, args=(offline,), daemon=True).start()

    def _load(self, offline):
        try:
            be, self.backend_name = (None, "") if offline else self.cfg.make_backend()
            if be is not None:
                self.msg = self.t("loading")
                be.check()
            self.lib = self.lib_factory(be)
            self.lib.cloud_ok = be is not None
            self.msg = self.t("scan_dev")
            if not self.lib.cfg.roms_dir:
                self.err = self.t("no_roms_dir")
                self.mode = "error"
                return
            self.lib.refresh_systems()
            for sid in self.lib.order:       # устройство читается быстро
                si = self.lib.systems[sid]
                self.lib.scan(si, cloud=False)
                si.state = "idle"
            self.sys_sel = self.sys_top = 0
            self.mode = "systems"
            if be is not None:
                self.lib.scan_all_background()
            else:
                for sid in self.lib.order:
                    self.lib.systems[sid].cloud_games = {}
                    self.lib.systems[sid].rebuild()
                    self.lib.systems[sid].state = "done"
        except CloudError as e:
            self.err = e.text
            self.log("облако: %s" % e.text)
            if e.code == "unconfigured":
                self.open_setup("error")
            else:
                self.mode = "error"
        except Exception as e:      # noqa
            self.log("загрузка: %r" % (e,))
            self.err = str(e)[:150]
            self.mode = "error"

    # ------------------------------------------------------------ списки
    def sys_list(self):
        return [self.lib.systems[s] for s in self.lib.order] if self.lib else []

    def visible_rows(self):
        key = ("all", "synced", "cloud", "device", "diff")[self.filter]
        return [r for r in self.rows if key == "all" or r.status == key]

    def open_system(self, si):
        self.si = si
        self.filter = 0
        self.g_sel = self.g_top = 0
        for r in si.rows:
            r.marked = False
        if si.state in ("idle", "error") or si.cloud_games is None:
            self.popup = "scan"

            def run():
                self.lib.scan(si)
                self.popup = ""
            threading.Thread(target=run, daemon=True).start()
        self.rows = si.rows
        self.mode = "games"

    def targets(self):
        vr = self.visible_rows()
        m = [r for r in self.rows if r.marked]
        if m:
            return m
        return [vr[self.g_sel]] if vr and 0 <= self.g_sel < len(vr) else []

    def build_menu(self):
        tg = self.targets()
        if not tg:
            return
        has = lambda f: any(f(r) for r in tg)
        opts = []
        if self.lib.be is not None:
            if has(lambda r: r.cloud and r.status != "synced"):
                opts.append("down")
            if has(lambda r: r.dev and r.status != "synced"):
                opts.append("up")
        if has(lambda r: r.dev):
            opts.append("del_dev")
        if self.lib.be is not None and has(lambda r: r.cloud):
            opts.append("del_cloud")
        if self.lib.be is not None and has(lambda r: r.cloud and r.dev):
            opts.append("del_both")
        opts.append("cancel")
        self.menu = opts
        self.menu_sel = 0
        self.mode = "menu"

    def menu_label(self, act, tg):
        if act == "cancel":
            return self.t("cancel")
        ops_ = ops.build_ops(self.lib, self.si, tg, act)
        n = len(set(id(o.row) for o in ops_))
        size = sum(o.size for o in ops_ if o.kind in ("down", "up"))
        extra = " (%d, %s)" % (n, G.fmt_size(size)) if act in ("down", "up") else " (%d)" % n
        return self.t("a_" + act) + extra

    def start_action(self, act):
        tg = self.targets()
        lst = ops.build_ops(self.lib, self.si, tg, act)
        if not lst:
            self.mode = "games"
            return
        self.pending = (act, lst)
        if act.startswith("del"):
            self.confirm_sel = 0
            self.mode = "confirm"
        else:
            self.run_job()

    def run_job(self):
        act, lst = self.pending
        self.job = self.lib.start_job(lst, "device")
        if self.job is None:
            self.popup = ""
            self.mode = "games"
            return
        self.res_scroll = 0
        self.mode = "progress"

    # ------------------------------------------------------------ ввод
    def handle(self, act):
        if act == "quit":
            self.quit = True
            return
        m = getattr(self, "on_" + self.mode, None)
        if m:
            m(act)

    def on_loading(self, act):
        pass

    def on_error(self, act):
        if act == "ok":
            self.start_loading()
        elif act == "back":
            self.start_loading(offline=True)
        elif act == "x":
            self.open_setup("error")
        elif act == "start":
            self.quit = True

    def on_systems(self, act):
        lst = self.sys_list()
        n = len(lst)
        if act == "up" and n:
            self.sys_sel = (self.sys_sel - 1) % n
        elif act == "down" and n:
            self.sys_sel = (self.sys_sel + 1) % n
        elif act == "ok" and n:
            self.open_system(lst[self.sys_sel])
        elif act in ("x", "start"):
            self.mode = "settings"
            self.set_sel = 0
        elif act == "y":
            self.rescan_all()
        elif act == "back":
            self.confirm_sel = 0
            self.mode = "exit_q"

    def rescan_all(self):
        if not self.lib:
            return
        for si in self.sys_list():
            if si.state != "scanning":
                si.state = "idle"
        self.lib.cancel_scan = False
        for si in self.sys_list():
            self.lib.scan(si, cloud=False)
            si.state = "idle"
        if self.lib.be is not None:
            self.lib.scan_all_background()

    def on_exit_q(self, act):
        if act in ("up", "down", "left", "right"):
            self.confirm_sel = 1 - self.confirm_sel
        elif act == "ok" and self.confirm_sel == 1:
            if self.lib:
                self.lib.cancel_scan = True
            self.quit = True
        elif act in ("ok", "back"):
            self.mode = "systems"

    def on_games(self, act):
        vr = self.visible_rows()
        n = len(vr)
        if act == "up" and n:
            self.g_sel = (self.g_sel - 1) % n
        elif act == "down" and n:
            self.g_sel = (self.g_sel + 1) % n
        elif act == "left" and n:
            self.g_sel = max(0, self.g_sel - 10)
        elif act == "right" and n:
            self.g_sel = min(n - 1, self.g_sel + 10)
        elif act in ("l", "r"):
            self.filter = (self.filter + (1 if act == "r" else -1)) % 5
            self.g_sel = self.g_top = 0
        elif act == "y" and n:
            vr[self.g_sel].marked = not vr[self.g_sel].marked
            self.g_sel = min(n - 1, self.g_sel + 1)
        elif act == "x" and n:
            allm = all(r.marked for r in vr)
            for r in vr:
                r.marked = not allm
        elif act in ("ok", "start") and not self.popup:
            self.build_menu()
        elif act == "back":
            self.mode = "systems"

    def on_menu(self, act):
        if act == "up":
            self.menu_sel = (self.menu_sel - 1) % len(self.menu)
        elif act == "down":
            self.menu_sel = (self.menu_sel + 1) % len(self.menu)
        elif act == "back":
            self.mode = "games"
        elif act == "ok":
            a = self.menu[self.menu_sel]
            if a == "cancel":
                self.mode = "games"
            else:
                self.start_action(a)

    def on_confirm(self, act):
        if act in ("up", "down", "left", "right"):
            self.confirm_sel = 1 - self.confirm_sel
        elif act == "back":
            self.mode = "games"
        elif act == "ok":
            if self.confirm_sel == 1:
                self.run_job()
            else:
                self.mode = "games"

    def on_progress(self, act):
        j = self.job
        if act == "back" and j and j.state == "running":
            j.cancel()

    def on_result(self, act):
        j = self.job
        if act == "up":
            self.res_scroll = max(0, self.res_scroll - 1)
        elif act == "down":
            self.res_scroll = min(max(0, len(j.errors) - 5), self.res_scroll + 1)
        elif act in ("ok", "back"):
            if self.si is not None and self.job is not None and self.job.ops and self.job.ops[0].si is self.si:
                self.rows = self.si.rows
                self.g_sel = min(self.g_sel, max(0, len(self.visible_rows()) - 1))
                self.mode = "games"
            else:
                self.mode = "systems"

    def on_settings(self, act):
        items = ["roms", "media", "swap", "font", "lang", "cloud", "rescan", "exit"]
        if act == "up":
            self.set_sel = (self.set_sel - 1) % len(items)
        elif act == "down":
            self.set_sel = (self.set_sel + 1) % len(items)
        elif act == "back":
            self.cfg.save()
            self.mode = "systems"
        elif act in ("ok", "left", "right"):
            it = items[self.set_sel]
            if it == "roms":
                roots = self.cfg.roots
                if roots:
                    i = roots.index(self.cfg.roms_dir) if self.cfg.roms_dir in roots else -1
                    self.cfg.roms_dir = roots[(i + 1) % len(roots)]
                    self.cfg.save()
                    self.lib.refresh_systems()
                    self.rescan_all()
            elif it == "media":
                self.cfg.media = not self.cfg.media
                self.cfg.save()
                self.rescan_all()
            elif it == "swap":
                self.cfg.swap_ab = not self.cfg.swap_ab
                self.cfg.save()
            elif it == "font":
                step = -1 if act == "left" else 1
                self.cfg.font_size = (self.cfg.font_size + step) % 3
                self.cfg.save()
                self.g_top = self.sys_top = 0
            elif it == "lang":
                self.cfg.lang = "en" if self.cfg.lang == "ru" else "ru"
                self.cfg.save()
            elif it == "cloud" and act == "ok":
                self.open_setup("settings")
            elif it == "rescan" and act == "ok":
                self.rescan_all()
                self.mode = "systems"
            elif it == "exit" and act == "ok":
                self.quit = True

    # ------------------------------------------------------------ отрисовка
    def rect(self, x, y, w, h, c, a=255):
        from .sdl import Rect
        import ctypes as C
        self.s.SetColor(self.s.ren, c[0], c[1], c[2], a)
        r = Rect(x, y, w, h)
        self.s.Fill(self.s.ren, C.byref(r))

    def text(self, x, y, s, f="M", c=TEXT, align="l", maxw=None):
        if maxw:
            s = self.f.fit(s, f, maxw)
        if align == "r":
            x = x - self.f.width(s, f)
        elif align == "c":
            x = x - self.f.width(s, f) // 2
        self.f.draw(x, y, s, f, c)

    def header(self, title, right=""):
        self.rect(0, 0, 640, 36, HEAD)
        self.text(12, 6, title, "L", TEXT, maxw=360)
        if right:
            self.text(628, 11, right, "S", DIM, "r", maxw=250)

    def footer(self, hint):
        self.rect(0, 452, 640, 28, FOOT)
        self.text(320, 458, hint, "S", DIM, "c", maxw=624)

    def spinner(self):
        return "|/-\\"[int((time.time() - self.t0) * 8) % 4]

    def render(self):
        s = self.s
        self.rect(0, 0, 640, 480, BG)
        getattr(self, "draw_" + self.mode)()
        if self.mode in ("menu", "confirm", "exit_q"):
            pass
        s.Present(s.ren)

    def draw_loading(self):
        self.header(self.t("title"))
        self.text(320, 210, self.spinner() + "  " + self.msg, "M", TEXT, "c")
        self.text(320, 250, self.cfg.roms_dir or "", "S", DIM, "c", maxw=600)

    def draw_error(self):
        self.header(self.t("title"), self.t("cloud_err"))
        self.rect(30, 90, 580, 250, PANEL)
        self.text(50, 105, self.t("cloud_err"), "MB", RED)
        y = 145
        for line in self.wrap(self.err, "M", 540):
            self.text(50, y, line, "M", TEXT)
            y += 24
        if "cloud.ini" in self.err or "не настроено" in self.err:
            for line in self.t("e_cfg").split("\n"):
                self.text(50, y + 8, line, "S", DIM)
                y += 18
        self.draw_web_strip()
        self.footer(self.t("h_err"))

    def wrap(self, text, f, w):
        out = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split(" "):
                t = (cur + " " + word).strip()
                if self.f.width(t, f) <= w:
                    cur = t
                else:
                    out.append(cur)
                    cur = word
            out.append(cur)
        return out

    def free_text(self):
        import os
        try:
            st = os.statvfs(self.cfg.roms_dir)
            return "%s %s" % (self.t("free"), G.fmt_size(st.f_bavail * st.f_frsize))
        except (OSError, TypeError):
            return ""

    def top_right(self):
        online = self.lib is not None and self.lib.be is not None
        return ("%s | %s" % (self.t("online") if online else self.t("offline"), self.free_text())).strip(" |")

    def draw_systems(self):
        from .config import FIRMWARE_TITLE
        self.header("%s  %s" % (self.t("title"), FIRMWARE_TITLE.get(self.cfg.firmware, "")), self.top_right())
        lst = self.sys_list()
        y0 = 44
        self.text(12, y0, "", "S")
        for x, k, c in ((390, "synced", GREEN), (460, "cloud", BLUE), (540, "device", ORANGE), (620, "diff", RED)):
            self.text(x, y0, self.t(k), "S", c, "r")
        rows = self.list_rows(y0 + 20)
        if self.sys_sel < self.sys_top:
            self.sys_top = self.sys_sel
        if self.sys_sel >= self.sys_top + rows:
            self.sys_top = self.sys_sel - rows + 1
        if not lst:
            self.text(320, 220, self.t("no_sys"), "M", DIM, "c")
        for i in range(self.sys_top, min(len(lst), self.sys_top + rows)):
            si = lst[i]
            y = y0 + 20 + (i - self.sys_top) * self.ROW
            if i == self.sys_sel:
                self.rect(6, y - 2, 628, self.ROW, SEL)
            self.text(14, y + (self.ROW - self.f.height(self.fl("M"))) // 2, si.label, self.fl("M"), TEXT, maxw=300)
            if si.counts:
                c = si.counts
                for x, k, col in ((390, "synced", GREEN), (460, "cloud", BLUE), (540, "device", ORANGE), (620, "diff", RED)):
                    self.text(x, y + (self.ROW - self.f.height(self.fl("M"))) // 2, str(c[k]) if c[k] else "-", self.fl("M"), col if c[k] else DIM, "r")
            else:
                self.text(620, y + 1, self.spinner() if si.state == "scanning" else "...", "M", DIM, "r")
            if si.state == "error":
                self.text(330, y + 1, "!", "MB", RED, "r")
        self.draw_web_strip()
        self.footer(self.t("h_sys"))

    def draw_exit_q(self):
        self.draw_systems()
        self.dialog(self.t("exit_q"), [], [self.t("c_no"), self.t("c_yes")], self.confirm_sel)
        self.footer(self.t("h_confirm"))

    def draw_games(self):
        si = self.si
        key = ("f_all", "f_synced", "f_cloud", "f_device", "f_diff")[self.filter]
        self.header(si.label, "%s: %s" % (self.t("games_n"), len(self.visible_rows())))
        # вкладки фильтра
        self.text(12, 42, "< " + self.t(key) + " >", "MB", ORANGE if self.filter else TEXT)
        c = si.counts or {"synced": 0, "cloud": 0, "device": 0, "diff": 0}
        self.text(628, 44, "%s %d  %s %d  %s %d  %s %d" % (self.t("synced"), c["synced"], self.t("cloud"), c["cloud"],
                                                          self.t("device"), c["device"], self.t("diff"), c["diff"]),
                  "S", DIM, "r")
        vr = self.visible_rows()
        rows = self.list_rows(66)
        if self.g_sel < self.g_top:
            self.g_top = self.g_sel
        if self.g_sel >= self.g_top + rows:
            self.g_top = self.g_sel - rows + 1
        if self.popup == "scan" or si.state == "scanning":
            self.text(320, 220, self.spinner() + "  " + self.t("wait"), "M", TEXT, "c")
        elif si.state == "error" and not vr:
            self.text(320, 200, si.error or self.t("sys_err"), "M", RED, "c", maxw=600)
        elif not vr:
            self.text(320, 220, self.t("no_games"), "M", DIM, "c")
        for i in range(self.g_top, min(len(vr), self.g_top + rows)):
            r = vr[i]
            y = 66 + (i - self.g_top) * self.ROW
            if i == self.g_sel:
                self.rect(6, y - 2, 628, self.ROW, SEL)
            col = STATUS_COLOR[r.status]
            R = self.ROW
            cy = y + (R - 2) // 2                   # центр строки
            if r.marked:
                self.rect(12, cy - 7, 14, 14, GREEN)
                self.text(19, cy - 8, "✓", "S", BG, "c")
            else:
                self.rect(12, cy - 7, 14, 14, DIM)
                self.rect(14, cy - 5, 10, 10, SEL if i == self.g_sel else BG)
            self.rect(34, cy - 9, 64, 18, col)
            self.text(66, cy - 8, self.t("st_" + r.status), "S", BG, "c")
            fm = self.fl("M")
            self.text(106, cy - self.f.height(fm) // 2, r.name, fm, TEXT, maxw=420)
            fs = self.fl("S")
            self.text(626, cy - self.f.height(fs) // 2, G.fmt_size(r.size), fs, DIM, "r")
        if len(vr) > rows:       # полоса прокрутки
            h = rows * self.ROW
            bh = max(16, h * rows // len(vr))
            self.rect(634, 64 + (h - bh) * self.g_top // max(1, len(vr) - rows), 4, bh, DIM)
        m = sum(1 for r in self.rows if r.marked)
        self.footer((("%s: %d   " % (self.t("marked"), m)) if m else "") + self.t("h_games"))

    def dialog(self, title, lines, buttons, sel, color=TEXT):
        self.rect(0, 0, 640, 480, (0, 0, 0), 150)
        h = 70 + 20 * len(lines) + 34 * len(buttons)
        y = (480 - h) // 2
        self.rect(70, y, 500, h, PANEL)
        self.text(320, y + 12, title, "MB", color, "c", maxw=480)
        ty = y + 46
        for ln in lines:
            self.text(320, ty, ln, "S", TEXT, "c", maxw=480)
            ty += 20
        by = ty + 6
        for i, b in enumerate(buttons):
            if i == sel:
                self.rect(110, by - 2, 420, 28, SEL)
            self.text(320, by + 2, b, "M", TEXT, "c", maxw=400)
            by += 34

    def draw_menu(self):
        self.draw_games()
        tg = self.targets()
        names = tg[0].name if len(tg) == 1 else "%s: %d" % (self.t("marked"), len(tg))
        labels = [self.menu_label(a, tg) for a in self.menu]
        self.dialog(names, [], labels, self.menu_sel)
        self.footer(self.t("h_menu"))

    def draw_confirm(self):
        self.draw_games()
        act, lst = self.pending
        n = len(set(id(o.row) for o in lst))
        k = {"del_dev": "c_dev", "del_cloud": "c_cloud", "del_both": "c_both"}[act] if act in (
            "del_dev", "del_cloud", "del_both") else "c_dev"
        names = [o.row.name for o in lst][:3]
        lines = [self.t(k) + ": %d" % n] + names + (["..."] if len(lst) > 3 else []) + [self.t("c_undo")]
        self.dialog(self.t("c_title"), lines, [self.t("c_no"), self.t("c_yes")], self.confirm_sel, RED)
        self.footer(self.t("h_confirm"))

    def draw_progress(self):
        j = self.job
        if j.state in ("done", "cancelled"):
            self.mode = "result"
            return self.draw_result()
        kinds = set(o.kind for o in j.ops)
        title = self.t("p_down") if kinds == {"down"} else self.t("p_up") if kinds == {"up"} else self.t("p_del")
        self.header(title, "%d %s %d" % (j.item, self.t("of"), j.total_items))
        self.text(320, 150, j.cur_name, "MB", TEXT, "c", maxw=600)
        self.text(320, 182, j.cur_file, "S", DIM, "c", maxw=600)
        if j.total_bytes:
            frac = min(1.0, j.bytes / float(j.total_bytes))
            self.rect(40, 230, 560, 26, PANEL)
            self.rect(42, 232, int(556 * frac), 22, GREEN)
            self.text(320, 234, "%d%%" % int(frac * 100), "M", BG if frac > 0.5 else TEXT, "c")
            self.text(40, 270, "%s / %s" % (G.fmt_size(j.bytes), G.fmt_size(j.total_bytes)), "S", TEXT)
            self.text(600, 270, "%s %s/с   %s %s" % (self.t("speed"), G.fmt_size(j.speed()), self.t("left"),
                                                    fmt_eta(j.eta())), "S", DIM, "r")
        else:
            self.text(320, 240, self.spinner(), "L", TEXT, "c")
        self.footer(self.t("h_prog") if j.state == "running" else "")

    def draw_result(self):
        j = self.job
        self.header(self.t("r_title"))
        y = 70
        if j.state == "cancelled":
            self.text(320, y, self.t("r_cancel"), "MB", ORANGE, "c")
            y += 34
        self.text(40, y, "%s: %d %s %d" % (self.t("r_ok"), j.ok, self.t("of"), j.total_items), "M", GREEN)
        y += 34
        if j.errors:
            self.text(40, y, "%s: %d" % (self.t("r_err"), len(j.errors)), "M", RED)
            y += 28
            for name, msg in j.errors[self.res_scroll:self.res_scroll + 5]:
                self.text(50, y, name, "S", TEXT, maxw=540)
                self.text(50, y + 15, msg, "S", RED, maxw=540)
                y += 38
        self.footer(self.t("h_done"))

    def draw_settings(self):
        self.header(self.t("set_title"))
        on = lambda v: self.t("on") if v else self.t("off")
        items = [(self.t("s_roms"), self.cfg.roms_dir or "-"), (self.t("s_media"), on(self.cfg.media)),
                 (self.t("s_swap"), on(self.cfg.swap_ab)),
                 (self.t("s_font"), self.t("font_%d" % self.cfg.font_size)), (self.t("s_lang"), self.cfg.lang.upper()),
                 (self.t("s_cloud"), self.cfg.cloud_values().get("type") or "-"), (self.t("s_rescan"), ""), (self.t("s_exit"), "")]
        for i, (a, b) in enumerate(items):
            y = 50 + i * 36
            if i == self.set_sel:
                self.rect(6, y - 4, 628, 32, SEL)
            self.text(16, y + 4, a, "M", TEXT, maxw=300)
            self.text(626, y + 4, b, "M", ORANGE, "r", maxw=300)
        self.text(16, 350, self.t("log"), "S", DIM)
        self.text(16, 372, "%s %s" % (self.cfg.firmware, self.cfg.app_dir), "S", DIM, maxw=610)
        self.footer(self.t("h_set"))

    # ------------------------------------------------------------ фоновые запросы (веб)
    def tick(self):
        """Вызывается из главного цикла: запросы из веб-интерфейса и чужие задачи."""
        if self.request_reload:
            self.request_reload = False
            self.cfg.load()
            if self.mode in ("error", "setup", "systems", "games", "settings", "menu", "confirm", "exit_q"):
                if self.lib:
                    self.lib.cancel_scan = True
                self.start_loading()
        if self.request_rescan and self.lib:
            rid, self.request_rescan = self.request_rescan, None
            targets = self.sys_list() if rid == "*" else [x for x in self.sys_list() if x.id == rid]
            if rid == "*":
                self.lib.cancel_scan = False
                try:
                    self.lib.refresh_systems()
                except Exception as e:      # noqa
                    self.log("refresh: %r" % (e,))
                for si in self.sys_list():
                    self.lib.scan(si, cloud=False)
                    si.state = "idle"
                if self.lib.be is not None:
                    self.lib.scan_all_background()
            else:
                for si in targets:
                    threading.Thread(target=self.lib.scan, args=(si,), daemon=True).start()
        j = self.lib.job if self.lib else None
        if j is not None and j.state == "running" and self.mode not in ("progress", "result", "loading", "error", "setup", "osk"):
            self.job = j
            self.pending = ("web", [])
            self.mode = "progress"
            self.popup = ""

    # ------------------------------------------------------------ настройка облака
    TYPES = ["yandex", "mailru", "pcloud", "pcloud_eu", "koofr", "nextcloud", "webdav", "ftp", "ftps", "smb", "local"]

    def open_setup(self, back):
        cv = self.cfg.cloud_values()
        self.form = {"type": cv.get("type") if cv.get("type") in self.TYPES else "yandex", "user": cv.get("user", ""),
                     "password": "", "pw_saved": bool(cv.get("password")), "url": cv.get("url", ""),
                     "path": cv.get("path", "")}
        self.form_sel = 0
        self.form_msg = ""
        self.back_mode = back if back != "error" else ("systems" if self.lib else "error")
        self.mode = "setup"

    def form_items(self):
        t = self.form["type"]
        items = ["type", "user", "password"]
        if t in ("nextcloud", "webdav", "ftp", "ftps", "smb"):
            items.append("url")
        if t == "local":
            items = ["type", "path"]
        return items + ["save", "cancel"]

    def on_setup(self, act):
        items = self.form_items()
        if self.form_busy:
            return
        self.form_sel = min(self.form_sel, len(items) - 1)
        it = items[self.form_sel]
        if act == "up":
            self.form_sel = (self.form_sel - 1) % len(items)
        elif act == "down":
            self.form_sel = (self.form_sel + 1) % len(items)
        elif act in ("left", "right") and it == "type":
            i = self.TYPES.index(self.form["type"])
            self.form["type"] = self.TYPES[(i + (1 if act == "right" else -1)) % len(self.TYPES)]
            self.form_sel = 0
        elif act == "ok":
            if it == "type":
                self.on_setup("right")
            elif it in ("user", "password", "url", "path"):
                self.osk = {"field": it, "text": self.form.get(it, ""), "shift": False, "sym": False, "cx": 0, "cy": 0}
                self.mode = "osk"
            elif it == "save":
                self.save_form()
            else:
                self.on_setup("back")
        elif act == "back":
            self.mode = "systems" if (self.lib and self.back_mode != "error") else "error"
            if self.back_mode == "settings":
                self.mode = "settings"
            if self.mode == "error" and not self.err:
                self.err = self.t("unconf")

    def save_form(self):
        f = self.form
        vals = {"type": f["type"], "user": f["user"], "password": f["password"], "url": f["url"], "path": f["path"]}
        self.form_busy = True
        self.form_msg = self.t("checking")

        def run():
            try:
                be, _n = self.cfg.make_backend(vals)
                be.check()
                self.cfg.write_cloud(vals)
                self.form_msg = ""
                self.form_busy = False
                if self.lib:
                    self.lib.cancel_scan = True
                self.start_loading()
            except CloudError as e:
                self.form_msg = e.text
                self.form_busy = False
            except Exception as e:      # noqa
                self.form_msg = str(e)[:120]
                self.form_busy = False
        threading.Thread(target=run, daemon=True).start()

    OSK_LOWER = ["1234567890", "qwertyuiop", "asdfghjkl-", "zxcvbnm._@"]
    OSK_UPPER = ["1234567890", "QWERTYUIOP", "ASDFGHJKL-", "ZXCVBNM._@"]
    OSK_SYM = ["!@#$%^&*()", "~`+=/:;?\\|", "[]{}<>\"'_-", ",.%#-_ ()+"]

    def osk_rows(self):
        o = self.osk
        return self.OSK_SYM if o["sym"] else (self.OSK_UPPER if o["shift"] else self.OSK_LOWER)

    def on_osk(self, act):
        o = self.osk
        rows = self.osk_rows()
        if act == "up":
            o["cy"] = (o["cy"] - 1) % 5
        elif act == "down":
            o["cy"] = (o["cy"] + 1) % 5
        elif act == "left":
            o["cx"] = (o["cx"] - 1) % (10 if o["cy"] < 4 else 3)
        elif act == "right":
            o["cx"] = (o["cx"] + 1) % (10 if o["cy"] < 4 else 3)
        if o["cy"] == 4:
            o["cx"] = min(o["cx"], 2)
        if act == "ok":
            if o["cy"] < 4:
                ch = rows[o["cy"]][o["cx"]]
                o["text"] += " " if ch == " " else ch
            else:
                (self.osk.__setitem__("text", o["text"] + " ") if o["cx"] == 0 else
                 self.osk.__setitem__("text", o["text"][:-1]) if o["cx"] == 1 else self.osk_done())
        elif act == "back":
            o["text"] = o["text"][:-1]
        elif act == "y":
            o["shift"] = not o["shift"]
            o["sym"] = False
        elif act == "x":
            o["sym"] = not o["sym"]
        elif act == "start":
            self.osk_done()
        elif act == "l":
            o["text"] = ""

    def osk_done(self):
        o = self.osk
        self.form[o["field"]] = o["text"].strip()
        if o["field"] == "password" and o["text"]:
            self.form["pw_saved"] = True
        self.mode = "setup"

    def draw_web_strip(self, y=424):
        w = self.web
        if w is None or not w.httpd:
            return
        self.rect(0, y, 640, 26, PANEL)
        self.text(12, y + 5, "%s %s" % (self.t("web_hint"), w.url), "S", TEXT, maxw=470)
        self.text(628, y + 3, "%s %s" % (self.t("pin"), w.pin), "MB", ORANGE, "r")

    def draw_setup(self):
        self.header(self.t("setup_title"))
        items = self.form_items()
        f = self.form
        labels = {"type": (self.t("f_type"), f["type"]), "user": (self.t("f_user"), f["user"] or "-"),
                  "password": (self.t("f_pass"), ("*" * min(len(f["password"]), 12)) if f["password"] else
                               (self.t("saved_pw") if f.get("pw_saved") else "-")),
                  "url": (self.t("f_url"), f["url"] or "-"), "path": (self.t("f_path"), f["path"] or "-")}
        if not self.lib and not self.cfg.cloud_values().get("type"):
            self.text(12, 44, self.t("unconf2"), "S", DIM, maxw=620)
        y = 66
        for i, it in enumerate(items):
            if i == self.form_sel:
                self.rect(6, y - 3, 628, 32, SEL)
            if it in labels:
                a, b = labels[it]
                self.text(16, y + 3, a, "M", TEXT, maxw=260)
                self.text(626, y + 3, ("< %s >" % b) if it == "type" else b, "M", ORANGE, "r", maxw=330)
            else:
                self.text(320, y + 3, self.t("f_save") if it == "save" else self.t("f_cancel"), "MB",
                          GREEN if it == "save" else TEXT, "c")
            y += 36
        if self.form_msg:
            self.text(320, y + 8, self.form_msg, "M", RED if not self.form_busy else TEXT, "c", maxw=610)
        self.draw_web_strip()
        self.footer(self.t("h_setup"))

    def draw_osk(self):
        o = self.osk
        self.header(self.t("osk_title"))
        self.rect(20, 50, 600, 44, PANEL)
        self.text(30, 62, o["text"][-34:] + "_", "M", TEXT, maxw=580)
        rows = self.osk_rows()
        for r in range(4):
            for c in range(10):
                x, y = 20 + c * 60, 112 + r * 52
                self.rect(x, y, 56, 46, SEL if (o["cy"] == r and o["cx"] == c) else PANEL)
                ch = rows[r][c]
                self.text(x + 28, y + 12, ch if ch != " " else "", "L", TEXT, "c")
        for c, name in enumerate((u"пробел", u"стереть", u"готово")):
            x, y = 20 + c * 200, 112 + 4 * 52
            self.rect(x, y, 196, 46, SEL if (o["cy"] == 4 and o["cx"] == c) else PANEL)
            self.text(x + 98, y + 12, name, "M", TEXT, "c")
        self.footer(self.t("h_osk"))

    # ------------------------------------------------------------ главный цикл
    def run(self):
        from .sdl import Event
        import ctypes as C
        ev = Event()
        dirty = True
        while not self.quit:
            self.tick()
            wait = 60 if self.busy else 400
            got = self.s.WaitEvent(C.byref(ev), wait)
            while got:
                tr = self.s.translate(ev, self.cfg.swap_ab)
                if tr:
                    self.handle(tr[0])
                got = self.s.Poll(C.byref(ev))
            self.render()
