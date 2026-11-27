# -*- coding: utf-8 -*-
"""Открывает веб-интерфейс в Chromium (телефонный экран), проверяет работу страницы и снимает скриншоты."""
import os, sys, tempfile, time
os.environ.update(SDL_VIDEODRIVER="dummy", ROMSYNC_WINDOWED="1", ROMSYNC_SOFTWARE="1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "romsync")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1]
from rsapp import config, ops, sdl, ui, web
import testdav
TMP = tempfile.mkdtemp(); DAV = os.path.join(TMP, "dav"); ROMS = os.path.join(TMP, "roms"); APP = os.path.join(TMP, "app")
for d in (APP, ROMS + "/Nintendo Game Boy Advance", ROMS + "/Sony PlayStation", DAV + "/GameROMs/gba", DAV + "/GameROMs/psx"): os.makedirs(d)
for n, sz in (("Zelda - The Minish Cap (Europe).gba", 300000), ("Metroid Fusion.gba", 200000), ("Mario & Luigi Superstar Saga.gba", 150000)):
    open(DAV + "/GameROMs/gba/" + n, "wb").write(os.urandom(sz))
for n in ("Metroid Fusion.gba",): open(ROMS + "/Nintendo Game Boy Advance/" + n, "wb").write(open(DAV + "/GameROMs/gba/" + n, "rb").read())
open(ROMS + "/Nintendo Game Boy Advance/Advance Wars.gba", "wb").write(os.urandom(90000))
open(DAV + "/GameROMs/psx/Crash.cue", "wb").write(b"c"); open(DAV + "/GameROMs/psx/Crash.bin", "wb").write(os.urandom(2000000))
srv = testdav.serve(DAV)
open(APP + "/cloud.ini", "w").write("[cloud]\ntype=webdav\nurl=http://127.0.0.1:%d/\nuser=u\npassword=p w\n" % srv.server_address[1])
os.environ["ROMSYNC_FIRMWARE"] = "muos"
cfg = config.Config(APP, print); cfg.roms_dir = ROMS
s = sdl.SDL(); s.open(False); font = sdl.Font(s, os.path.join(ROOT, "romsync/assets"))
app = ui.App(s, font, cfg, lambda be: ops.Library(cfg, be, print), print)
w = web.WebServer(app, 18800, pin="1234", html_path=os.path.join(ROOT, "romsync/web/index.html")); w.start(); app.web = w
t0 = time.time()
while time.time() - t0 < 15 and not (app.mode == "systems" and all(x.state == "done" for x in app.lib.systems.values())): app.tick(); time.sleep(0.05)
import threading
def pump():
    while True: app.tick(); time.sleep(0.2)
threading.Thread(target=pump, daemon=True).start()
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_context(viewport={"width": 390, "height": 800}, device_scale_factor=2).new_page()
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
    pg.goto("http://127.0.0.1:%d/" % w.port); pg.screenshot(path=OUT + "/p0_login.png")
    pg.fill("#pin", "1234"); pg.click("text=Войти"); pg.wait_for_selector("#totals .stat"); pg.wait_for_timeout(800); pg.screenshot(path=OUT + "/p1_home.png")
    pg.click("nav >> text=Игры"); pg.select_option("#sysSel", "gba"); pg.wait_for_selector("#glist .row"); pg.wait_for_timeout(300)
    pg.check("input[data-k='Zelda - The Minish Cap (Europe).gba']"); pg.check("input[data-k='Mario & Luigi Superstar Saga.gba']"); pg.screenshot(path=OUT + "/p2_games.png")
    pg.click("#gact >> text=Скачать"); pg.wait_for_timeout(2500); pg.screenshot(path=OUT + "/p3_after.png")
    assert os.path.exists(ROMS + "/Nintendo Game Boy Advance/Zelda - The Minish Cap (Europe).gba")
    pg.click("nav >> text=Облако"); pg.wait_for_selector("#c_type option[value=webdav]", state="attached"); pg.wait_for_timeout(300); pg.screenshot(path=OUT + "/p4_cloud.png")
    pg.click("nav >> text=Журнал"); pg.wait_for_timeout(400)
    print("JS errors:", errs); assert not errs
    b.close()
print("PAGE OK")
