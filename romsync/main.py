# -*- coding: utf-8 -*-
"""Rom Sync: синхронизация ромов с облаком для muOS / ROCKNIX / KNULLI (запуск из PortMaster)."""
import os
import sys
import time
import traceback

APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)

from rsapp import config, ops, sdl, ui, web     # noqa: E402

LOG = os.path.join(APP_DIR, "log.txt")


def log(msg):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 200000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass


def main():
    log("запуск, python %s" % sys.version.split()[0])
    cfg = config.Config(APP_DIR, log)
    log("прошивка=%s roms=%s" % (cfg.firmware, cfg.roms_dir))
    use_pads = os.environ.get("ROMSYNC_INPUT", "keys") == "pad"
    s = sdl.SDL()
    s.open(use_pads)
    try:
        font = sdl.Font(s, os.path.join(APP_DIR, "assets"))
        app = ui.App(s, font, cfg, lambda be: ops.Library(cfg, be, log), log)
        srv = None
        if cfg.web:
            srv = web.WebServer(app, cfg.web_port, log=log, html_path=os.path.join(APP_DIR, "web", "index.html"))
            if srv.start():
                app.web = srv
        try:
            app.run()
        finally:
            if srv:
                srv.stop()
    finally:
        s.close()
    log("выход")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log(traceback.format_exc())
        raise
