# -*- coding: utf-8 -*-
"""Сквозная проверка: тестовый WebDAV-сервер + безэкранный SDL + скриншоты."""
import os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.update(SDL_VIDEODRIVER="dummy", ROMSYNC_WINDOWED="1", ROMSYNC_SOFTWARE="1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "romsync"))
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
from rsapp import config, ops, sdl, ui, cloud, games

TMP = tempfile.mkdtemp(); DAV = os.path.join(TMP, "dav"); ROMS = os.path.join(TMP, "roms"); APP = os.path.join(TMP, "app")
os.makedirs(APP)
def mk(base, rel, size):
    p = os.path.join(base, *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(os.urandom(size))
# облако (Batocera-имена)
for rel, n in [("gba/Zelda Minish Cap.gba", 300000), ("gba/Metroid Fusion.gba", 200000), ("gba/Only Cloud.gba", 150000),
               ("gba/Changed.gba", 1000), ("snes/Super Mario World.sfc", 50000), ("psx/Game (Disc 1).cue", 100),
               ("psx/Game (Disc 1).bin", 400000), ("psx/Game.m3u", 30), ("scummvm/Monkey/a.dat", 5000), ("scummvm/Monkey/b.dat", 7000),
               ("gba/images/Only Cloud-image.png", 900)]:
    mk(os.path.join(DAV, "GameROMs"), rel, n)
# устройство: muOS-имена
M = os.path.join(ROMS, "Nintendo Game Boy Advance")
shutil.copy(os.path.join(DAV, "GameROMs/gba/Zelda Minish Cap.gba"), M + "") if False else None
os.makedirs(M)
shutil.copy(os.path.join(DAV, "GameROMs/gba/Zelda Minish Cap.gba"), M)
shutil.copy(os.path.join(DAV, "GameROMs/gba/Metroid Fusion.gba"), M)
mk(ROMS, "Nintendo Game Boy Advance/Only Device.gba", 120000)
mk(ROMS, "Nintendo Game Boy Advance/Changed.gba", 2222)
mk(ROMS, "Sega Mega Drive - Genesis/Sonic.md", 9000)
os.makedirs(os.path.join(ROMS, "PORTS"))

import testdav
srv = testdav.serve(DAV)
port = srv.server_address[1]
open(os.path.join(APP, "cloud.ini"), "w").write("[cloud]\ntype=webdav\nurl=http://127.0.0.1:%d/\nuser=u\npassword=p w\nroot=GameROMs\n" % port)
os.environ["ROMSYNC_FIRMWARE"] = "muos"
cfg = config.Config(APP, print); cfg.roms_dir = ROMS; cfg.firmware = "muos"
s = sdl.SDL(); s.open(False); font = sdl.Font(s, os.path.join(ROOT, "romsync/assets"))
app = ui.App(s, font, cfg, lambda be: ops.Library(cfg, be, print), print)
from PIL import Image
def shot(name):
    app.render(); Image.frombytes("RGBA", (640, 480), s.screenshot("")).convert("RGB").save(os.path.join(OUT, name + ".png"))
def wait(cond, t=15):
    t0 = time.time()
    while not cond() and time.time() - t0 < t: time.sleep(0.05)
    assert cond(), "timeout, mode=%s err=%s" % (app.mode, app.err)
def settled(): return app.mode == "systems" and all(si.state in ("done", "error") for si in app.lib.systems.values())
wait(settled); shot("1_systems")
print([(si.label, si.counts) for si in app.sys_list()])
ids = {si.id: si for si in app.sys_list()}
assert ids["gba"].counts == {"synced": 2, "cloud": 1, "device": 1, "diff": 1}, ids["gba"].counts
assert ids["gba"].folder == "Nintendo Game Boy Advance" and ids["megadrive"].counts["device"] == 1
assert ids["psx"].counts["cloud"] == 1 and ids["scummvm"].counts["cloud"] == 1 and "ports" not in ids
# открыть GBA
app.sys_sel = [i for i, si in enumerate(app.sys_list()) if si.id == "gba"][0]; app.handle("ok"); wait(lambda: app.popup == ""); shot("2_games")
names = [r.name for r in app.visible_rows()]; print(names)
# фильтр "только облако" -> отметить всё -> скачать
app.handle("r"); app.handle("r"); shot("3_filter_cloud")
app.handle("x"); app.handle("ok"); shot("4_menu")
assert app.menu[0] == "down"
app.handle("ok"); time.sleep(0.05); shot("5_progress")
wait(lambda: app.job.state == "done"); wait(lambda: app.mode in ("progress", "result")); app.render(); shot("6_result")
assert os.path.getsize(os.path.join(ROMS, "Nintendo Game Boy Advance", "Only Cloud.gba")) == 150000
app.handle("ok"); wait(lambda: app.mode == "games")
# выгрузить "только устройство"
app.filter = 3; app.g_sel = 0
for r in app.rows: r.marked = False
app.handle("ok"); assert app.menu[0] == "up", app.menu
app.handle("ok"); wait(lambda: app.job.state == "done"); app.render(); app.handle("ok")
assert os.path.getsize(os.path.join(DAV, "GameROMs/gba/Only Device.gba")) == 120000
# удалить с устройства (подтверждение)
app.filter = 1; app.g_sel = 0
for r in app.rows: r.marked = False
first = app.visible_rows()[0].name
app.handle("ok"); app.menu_sel = app.menu.index("del_dev"); app.handle("ok"); assert app.mode == "confirm"; shot("7_confirm")
app.handle("back"); assert app.mode == "games"
app.handle("ok"); app.menu_sel = app.menu.index("del_dev"); app.handle("ok"); app.handle("down"); app.handle("ok")
wait(lambda: app.job.state == "done"); app.render(); app.handle("ok")
assert not os.path.exists(os.path.join(ROMS, "Nintendo Game Boy Advance", first + ".gba")), first
assert [r for r in app.rows if r.name == first][0].status == "cloud"
# удалить из облака игру-папку и многофайловую
app.handle("back"); app.sys_sel = [i for i, si in enumerate(app.sys_list()) if si.id == "scummvm"][0]; app.handle("ok"); wait(lambda: app.popup == "")
app.handle("ok"); app.menu_sel = app.menu.index("del_cloud"); app.handle("ok"); app.handle("down"); app.handle("ok")
wait(lambda: app.job.state == "done"); app.render()
assert not os.path.exists(os.path.join(DAV, "GameROMs/scummvm/Monkey")), "folder not deleted"
app.handle("ok"); app.handle("back"); shot("8_systems_after")
app.mode = "settings"; shot("9_settings")
app.mode = "systems"; cfg.font_size = 2; shot("9b_systems_big")
app.sys_sel = [i for i, si in enumerate(app.sys_list()) if si.id == "gba"][0]; app.handle("ok"); wait(lambda: app.popup == ""); shot("9c_games_big")
app.handle("back"); cfg.font_size = 0
# неверный пароль
open(os.path.join(APP, "cloud.ini"), "w").write("[cloud]\ntype=webdav\nurl=http://127.0.0.1:%d/\nuser=u\npassword=bad\n" % port)
app.mode = "error"; app.err = ""; app.start_loading(); wait(lambda: app.mode == "error"); shot("10_error"); print("ERR:", app.err)
assert "пароль" in app.err
s.close(); print("ALL OK", OUT)
