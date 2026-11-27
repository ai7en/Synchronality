# -*- coding: utf-8 -*-
"""Проверка веб-интерфейса, настройки без ПК (экранная клавиатура) и общей работы с устройством."""
import json, os, shutil, sys, tempfile, time, urllib.request, urllib.error
os.environ.update(SDL_VIDEODRIVER="dummy", ROMSYNC_WINDOWED="1", ROMSYNC_SOFTWARE="1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "romsync")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
from rsapp import config, ops, sdl, ui, web
import testdav
from PIL import Image

TMP = tempfile.mkdtemp(); DAV = os.path.join(TMP, "dav"); ROMS = os.path.join(TMP, "roms"); APP = os.path.join(TMP, "app")
for d in (APP, os.path.join(ROMS, "gba"), os.path.join(DAV, "GameROMs", "gba")): os.makedirs(d)
open(os.path.join(DAV, "GameROMs/gba/Cloud Game.gba"), "wb").write(os.urandom(70000))
open(os.path.join(DAV, "GameROMs/gba/Both.gba"), "wb").write(b"x" * 100); open(ROMS + "/gba/Both.gba", "wb").write(b"x" * 100)
open(ROMS + "/gba/Local.gba", "wb").write(b"y" * 50)
srv = testdav.serve(DAV); dport = srv.server_address[1]
os.environ["ROMSYNC_FIRMWARE"] = "knulli"
cfg = config.Config(APP, print); cfg.roms_dir = ROMS
s = sdl.SDL(); s.open(False); font = sdl.Font(s, os.path.join(ROOT, "romsync/assets"))
app = ui.App(s, font, cfg, lambda be: ops.Library(cfg, be, print), print)
w = web.WebServer(app, 18765, pin="4242", html_path=os.path.join(ROOT, "romsync/web/index.html")); assert w.start(); app.web = w
def shot(n):
    app.render(); Image.frombytes("RGBA", (640, 480), s.screenshot("")).convert("RGB").save(os.path.join(OUT, n + ".png"))
def wait(c, t=15):
    t0 = time.time()
    while not c() and time.time() - t0 < t: app.tick(); time.sleep(0.05)
    assert c(), "timeout mode=%s err=%s" % (app.mode, app.err)
def call(path, body=None, pin="4242"):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (w.port, path), data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-Pin": pin, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read().decode())

wait(lambda: app.mode == "setup"); shot("w1_setup")
# --- экранная клавиатура: тип webdav, логин "u"
app.form["type"] = "webdav"; app.form_sel = 1; app.handle("ok"); assert app.mode == "osk"
o = app.osk; o["cy"], o["cx"] = 1, 6; app.handle("ok"); shot("w2_osk"); app.handle("start")
assert app.mode == "setup" and app.form["user"] == "u", app.form
# --- веб: PIN и тест подключения
assert call("/api/state", pin="0000")[0] == 401
code, st = call("/api/state"); assert code == 200 and st["status"] in ("loading", "ready", "error") and st["firmware"] == "knulli", st
assert urllib.request.urlopen("http://127.0.0.1:%d/" % w.port).read().startswith(b"<!doctype html>")
cl = {"type": "webdav", "user": "u", "password": "p w", "url": "http://127.0.0.1:%d/" % dport}
code, r = call("/api/config/test", {"cloud": dict(cl, password="wrong")}); assert not r["ok"] and "пароль" in r["text"], r
code, r = call("/api/config/test", {"cloud": cl}); assert r["ok"], r; print(r["text"])
code, r = call("/api/config", {"cloud": cl, "app": {"media": False}}); assert code == 200
wait(lambda: app.mode == "systems" and all(x.state == "done" for x in app.lib.systems.values()))
code, st = call("/api/state"); assert st["status"] == "ready" and st["online"], st
gba = [x for x in st["systems"] if x["id"] == "gba"][0]; print(gba["counts"]); assert gba["counts"] == {"synced": 1, "cloud": 1, "device": 1, "diff": 0}
cfgj = call("/api/config")[1]; assert cfgj["password_set"] and "password" not in cfgj["cloud"], cfgj
code, g = call("/api/games?system=gba"); assert [x["name"] for x in g["games"]] == ["Both", "Cloud Game", "Local"]
# --- действие из веба: скачать, девайс показывает прогресс/результат
code, r = call("/api/action", {"system": "gba", "keys": ["Cloud Game.gba"], "action": "down"}); assert code == 200, r
app.tick(); assert app.mode in ("progress", "result"), app.mode
wait(lambda: call("/api/state")[1]["job"]["state"] == "done")
assert os.path.getsize(ROMS + "/gba/Cloud Game.gba") == 70000
st = call("/api/state")[1]; assert st["history"][0]["kind"] == "down" and st["totals"]["counts"]["synced"] == 2, st["totals"]
app.render(); shot("w3_device_after_web_job"); app.handle("ok"); assert app.mode == "systems"; shot("w4_systems_web")
code, r = call("/api/action", {"system": "gba", "keys": ["Local.gba"], "action": "del_cloud"}); assert code == 400   # нет в облаке
code, r = call("/api/action", {"system": "gba", "keys": ["Local.gba"], "action": "del_dev"}); assert code == 200
wait(lambda: call("/api/state")[1]["job"]["state"] == "done"); assert not os.path.exists(ROMS + "/gba/Local.gba")
app.mode = "systems"; assert "log" in call("/api/log")[1]
# --- защита от перебора
for i in range(6): code, _ = call("/api/state", pin="1111")
assert code == 429, code
print("WEB OK", OUT)
