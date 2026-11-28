# -*- coding: utf-8 -*-
"""Веб-интерфейс: работает, пока запущено приложение; доступ по PIN, который виден на экране консоли."""
import hmac
import json
import os
import random
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import games as G
from . import ops
from .cloud import CloudError


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("10.255.255.255", 1))        # пакет не отправляется, нужен только выбор интерфейса
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return None


def make_pin():
    return "%04d" % random.SystemRandom().randrange(10000)


class WebServer(object):
    def __init__(self, app, port, pin=None, log=None, html_path=None):
        self.app = app
        self.pin = pin or make_pin()
        self.log = log or (lambda *a: None)
        self.html_path = html_path
        self.fails = {}
        self.httpd = None
        self.port = port
        self.error = ""
        self.thread = None

    @property
    def url(self):
        ip = lan_ip()
        return "http://%s:%d" % (ip or "<IP консоли>", self.port)

    def start(self):
        outer = self
        for p in range(self.port, self.port + 10):
            try:
                self.httpd = ThreadingHTTPServer(("0.0.0.0", p), _make_handler(outer))
                self.port = p
                break
            except OSError as e:
                self.error = str(e)
        if self.httpd is None:
            self.log("веб-сервер не запустился: %s" % self.error)
            return False
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.log("веб-интерфейс: %s PIN %s" % (self.url, self.pin))
        return True

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:       # noqa
                pass

    # ---------------------------------------------------------- данные
    def system_json(self, si):
        c = si.counts or {"synced": 0, "cloud": 0, "device": 0, "diff": 0}
        sizes = {"synced": 0, "cloud": 0, "device": 0, "diff": 0}
        for r in si.rows:
            sizes[r.status] += r.size
        return {"id": si.id, "label": si.label, "folder": si.folder, "state": si.state, "error": si.error,
                "in_cloud": si.in_cloud, "counts": c, "sizes": sizes, "scanned": si.counts is not None}

    def job_json(self, j):
        if j is None:
            return None
        return {"state": j.state, "item": j.item, "total_items": j.total_items, "name": j.cur_name,
                "file": j.cur_file, "bytes": j.bytes, "total_bytes": j.total_bytes, "speed": int(j.speed()),
                "eta": j.eta(), "ok": j.ok, "errors": [{"name": n, "text": t} for n, t in j.errors]}

    def state(self):
        a = self.app
        lib = a.lib
        cfg = a.cfg
        status = {"loading": "loading", "error": "error"}.get(a.mode, "ready")
        out = {"status": status, "error": a.err if status == "error" else "", "firmware": cfg.firmware,
               "roms_dir": cfg.roms_dir, "media": cfg.media, "cloud_type": cfg.cloud_values().get("type", ""),
               "online": bool(lib and lib.be is not None), "systems": [], "job": None, "history": [],
               "totals": None, "free": None}
        try:
            st = os.statvfs(cfg.roms_dir)
            out["free"] = st.f_bavail * st.f_frsize
        except (OSError, TypeError):
            pass
        if lib:
            out["systems"] = [self.system_json(lib.systems[s]) for s in lib.order]
            out["job"] = self.job_json(lib.job)
            out["history"] = lib.history[-15:][::-1]
            tot = {"synced": 0, "cloud": 0, "device": 0, "diff": 0}
            tsz = {"synced": 0, "cloud": 0, "device": 0, "diff": 0}
            for s in out["systems"]:
                for k in tot:
                    tot[k] += s["counts"][k]
                    tsz[k] += s["sizes"][k]
            out["totals"] = {"counts": tot, "sizes": tsz,
                             "scanning": sum(1 for s in out["systems"] if s["state"] == "scanning")}
        return out

    def games(self, sid):
        lib = self.app.lib
        si = lib.systems.get(sid) if lib else None
        if si is None:
            return None
        return {"system": self.system_json(si),
                "games": [{"key": r.key, "name": r.name, "status": r.status, "size": r.size,
                           "dev_size": r.dev.size if r.dev else 0, "cloud_size": r.cloud.size if r.cloud else 0}
                          for r in si.rows]}

    def do_action(self, sid, keys, action):
        lib = self.app.lib
        if lib is None:
            return 409, {"error": "приложение ещё не готово"}
        si = lib.systems.get(sid)
        if si is None or action not in ("down", "up", "del_dev", "del_cloud", "del_both"):
            return 400, {"error": "неверный запрос"}
        if lib.be is None and action != "del_dev":
            return 409, {"error": "облако не подключено"}
        want = set(keys)
        rows = [r for r in si.rows if r.key in want]
        lst = ops.build_ops(lib, si, rows, action)
        if not lst:
            return 400, {"error": "нечего выполнять"}
        job = lib.start_job(lst, "web")
        if job is None:
            return 409, {"error": "уже выполняется другая операция"}
        return 200, {"started": len(lst)}

    def config_json(self):
        cfg = self.app.cfg
        cv = cfg.cloud_values()
        pw = bool(cv.pop("password", ""))
        return {"cloud": cv, "password_set": pw,
                "app": {"media": cfg.media, "swap_ab": cfg.swap_ab, "font_size": cfg.font_size, "lang": cfg.lang, "roms_dir": cfg.roms_dir,
                        "roots": cfg.roots},
                "types": ["yandex", "mailru", "pcloud", "pcloud_eu", "koofr", "nextcloud", "webdav", "ftp", "ftps", "smb", "local", "rclone"]}

    def save_config(self, data):
        cfg = self.app.cfg
        if isinstance(data.get("cloud"), dict):
            cfg.write_cloud(data["cloud"])
        ap = data.get("app")
        if isinstance(ap, dict):
            if "media" in ap:
                cfg.media = bool(ap["media"])
            if ap.get("font_size") in (0, 1, 2):
                cfg.font_size = ap["font_size"]
            if "swap_ab" in ap:
                cfg.swap_ab = bool(ap["swap_ab"])
            if ap.get("lang") in ("ru", "en"):
                cfg.lang = ap["lang"]
            if ap.get("roms_dir") and os.path.isdir(str(ap["roms_dir"])):
                cfg.roms_dir = str(ap["roms_dir"])
            cfg.save()
        self.app.request_reload = True

    def test_cloud(self, data):
        try:
            be, name = self.app.cfg.make_backend(data.get("cloud") or {})
            be.check()
            ents = be.listdir(self.app.cfg.cloud_root()) if hasattr(be, "listdir") else None
            n = len([e for e in (ents or []) if e[1]])
            return {"ok": True, "text": "Подключение работает (%s). Систем в облаке: %d" % (name, n)}
        except CloudError as e:
            return {"ok": False, "text": e.text}
        except Exception as e:      # noqa
            return {"ok": False, "text": str(e)[:150]}

    def log_tail(self, n=80):
        p = os.path.join(self.app.cfg.app_dir, "log.txt")
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except OSError:
            return ""


def _make_handler(srv):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "RomSync"

        def log_message(self, *a):
            pass

        def _send(self, code, obj, ctype="application/json; charset=utf-8"):
            data = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _auth(self):
            ip = self.client_address[0]
            f = srv.fails.get(ip, (0, 0))
            if f[0] >= 5 and time.time() - f[1] < 30:
                self._send(429, {"error": "слишком много попыток, подождите 30 секунд"})
                return False
            pin = self.headers.get("X-Pin", "")
            if hmac.compare_digest(pin.encode("utf-8"), srv.pin.encode("utf-8")):
                srv.fails.pop(ip, None)
                return True
            srv.fails[ip] = ((f[0] + 1) if time.time() - f[1] < 30 else 1, time.time())
            self._send(401, {"error": "неверный PIN"})
            return False

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100000:
                return {}
            try:
                return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            except ValueError:
                return {}

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            if u.path in ("/", "/index.html"):
                p = srv.html_path
                try:
                    with open(p, "rb") as f:
                        return self._send(200, f.read(), "text/html; charset=utf-8")
                except OSError:
                    return self._send(500, {"error": "нет файла интерфейса"})
            if not u.path.startswith("/api/"):
                return self._send(404, {"error": "not found"})
            if not self._auth():
                return
            q = urllib.parse.parse_qs(u.query)
            try:
                if u.path == "/api/state":
                    return self._send(200, srv.state())
                if u.path == "/api/games":
                    r = srv.games((q.get("system") or [""])[0])
                    return self._send(200, r) if r else self._send(404, {"error": "система не найдена"})
                if u.path == "/api/config":
                    return self._send(200, srv.config_json())
                if u.path == "/api/log":
                    return self._send(200, {"log": srv.log_tail()})
            except Exception as e:      # noqa
                srv.log("web GET %s: %r" % (u.path, e))
                return self._send(500, {"error": str(e)[:100]})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            u = urllib.parse.urlsplit(self.path)
            if not self._auth():
                return
            d = self._body()
            try:
                if u.path == "/api/action":
                    code, r = srv.do_action(str(d.get("system", "")), [str(k) for k in d.get("keys", [])],
                                            str(d.get("action", "")))
                    return self._send(code, r)
                if u.path == "/api/job/cancel":
                    j = srv.app.lib.job if srv.app.lib else None
                    if j and j.state == "running":
                        j.cancel()
                    return self._send(200, {"ok": True})
                if u.path == "/api/rescan":
                    srv.app.request_rescan = str(d.get("system") or "*")
                    return self._send(200, {"ok": True})
                if u.path == "/api/config":
                    srv.save_config(d)
                    return self._send(200, {"ok": True})
                if u.path == "/api/config/test":
                    return self._send(200, srv.test_cloud(d))
                if u.path == "/api/reload":
                    srv.app.request_reload = True
                    return self._send(200, {"ok": True})
            except Exception as e:      # noqa
                srv.log("web POST %s: %r" % (u.path, e))
                return self._send(500, {"error": str(e)[:100]})
            self._send(404, {"error": "not found"})
    return H
