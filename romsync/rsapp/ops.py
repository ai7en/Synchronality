# -*- coding: utf-8 -*-
"""Библиотека (устройство + облако) и фоновые операции: загрузка, выгрузка, удаление."""
import json
import os
import shutil
import threading
import time

from . import games as G
from .cloud import Cancelled, CloudError
from .systems import SKIP_FOLDERS, Mapper

SYSTEM_RESERVE = 20 * 1024 * 1024


def safe_rel(rel):
    parts = rel.split("/")
    return bool(rel) and not rel.startswith("/") and ".." not in parts and "" not in parts


class SystemInfo(object):
    def __init__(self, sid, label):
        self.id = sid
        self.label = label
        self.folder = None          # имя папки на устройстве
        self.in_cloud = False
        self.dev_games = None       # {key: Game}
        self.cloud_games = None
        self.rows = []
        self.state = "idle"         # idle | scanning | done | error
        self.error = ""
        self.counts = None

    def rebuild(self):
        self.rows = G.merge(self.dev_games or {}, self.cloud_games or {})
        self.counts = G.counts(self.rows)


class Library(object):
    def __init__(self, cfg, backend, log):
        self.cfg = cfg
        self.be = backend              # может быть None (офлайн)
        self.log = log
        self.systems = {}
        self.order = []
        self.cloud_ok = False
        self.cloud_error = ""
        self.mapper = Mapper(cfg.firmware, cfg.overrides)
        self.lock = threading.RLock()
        self.cancel_scan = False
        self.root = cfg.cloud_root()
        self.job = None
        self.job_origin = ""
        self.hist_path = os.path.join(cfg.app_dir, "history.json")
        try:
            with open(self.hist_path, "r", encoding="utf-8") as f:
                self.history = json.load(f)[-100:]
        except (OSError, ValueError):
            self.history = []

    def start_job(self, op_list, origin="device"):
        """Запускает операции; None, если уже что-то выполняется."""
        with self.lock:
            if self.job is not None and self.job.state == "running":
                return None
            self.job = Job(self, op_list)
            self.job_origin = origin
            self.job.start()
            return self.job

    def add_history(self, entry):
        self.history.append(entry)
        self.history = self.history[-100:]
        try:
            with open(self.hist_path, "w", encoding="utf-8") as f:
                json.dump(self.history, f, ensure_ascii=False)
        except OSError:
            pass

    # ---- устройство
    def device_folders(self):
        d = self.cfg.roms_dir
        try:
            return sorted(x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x)) and not x.startswith("."))
        except OSError:
            return []

    def refresh_systems(self):
        """Список систем: папки на устройстве + папки в облаке."""
        with self.lock:
            folders = self.device_folders()
            self.mapper.set_folders(folders)
            found = {}
            for f in folders:
                if f.lower() in SKIP_FOLDERS:
                    continue
                sid = self.mapper.id_for(f)
                found[sid] = f
            cloud_ids = set()
            if self.be is not None:
                ents = self.be.listdir(self.root)
                for n, isd, _s in (ents or []):
                    if isd and not n.startswith(".") and n.lower() not in SKIP_FOLDERS:
                        cloud_ids.add(n)
                self.cloud_ok = True
            for sid in set(found) | cloud_ids:
                si = self.systems.get(sid)
                if si is None:
                    si = SystemInfo(sid, self.mapper.label(sid))
                    self.systems[sid] = si
                si.folder = found.get(sid) or self.mapper.folder_for(sid)
                si.in_cloud = sid in cloud_ids
            for sid in list(self.systems):
                if sid not in found and sid not in cloud_ids:
                    del self.systems[sid]
            self.order = sorted(self.systems, key=lambda s: self.systems[s].label.lower())

    def dev_path(self, si, rel=""):
        base = os.path.join(self.cfg.roms_dir, si.folder)
        return os.path.join(base, *rel.split("/")) if rel else base

    def cloud_path(self, si, rel=""):
        return self.root + "/" + si.id + ("/" + rel if rel else "")

    def scan_device(self, si):
        files = G.scan_device(self.dev_path(si), self.cfg.media)
        si.dev_games = G.group_games(files, si.id == "pico8") if files is not None else {}

    def scan_cloud(self, si, cancel=None):
        if self.be is None:
            si.cloud_games = {}
            return
        skip = () if self.cfg.media else tuple(G.MEDIA_DIRS)
        files = self.be.walk_files(self.cloud_path(si), skip, 5, cancel)
        si.in_cloud = files is not None
        si.cloud_games = G.group_games(files or {}, si.id == "pico8")

    def scan(self, si, device=True, cloud=True, cancel=None):
        si.state = "scanning"
        try:
            if device:
                self.scan_device(si)
            if cloud:
                self.scan_cloud(si, cancel)
            si.rebuild()
            si.state = "done"
            si.error = ""
        except Cancelled:
            si.state = "idle"
        except CloudError as e:
            si.state = "error"
            si.error = e.text
            if si.dev_games is not None and si.cloud_games is None:
                si.cloud_games = {}
            si.rebuild()
        except Exception as e:      # noqa
            self.log("scan %s: %r" % (si.id, e))
            si.state = "error"
            si.error = str(e)[:100]

    def scan_all_background(self):
        def run():
            for sid in list(self.order):
                if self.cancel_scan:
                    return
                si = self.systems.get(sid)
                if si and si.state in ("idle", "error"):
                    self.scan(si, cancel=lambda: self.cancel_scan)
        t = threading.Thread(target=run)
        t.daemon = True
        t.start()
        return t


class Op(object):
    def __init__(self, kind, si, game_row, files):
        self.kind = kind             # down | up | del_dev | del_cloud
        self.si = si
        self.row = game_row
        self.files = files           # {rel: size}
        self.size = sum(files.values())


def build_ops(lib, si, rows, action):
    """action: down | up | del_dev | del_cloud | del_both -> [Op]"""
    ops = []
    for r in rows:
        if action == "down" and r.cloud:
            files = dict(r.cloud.files)
            files.update(r.cloud.media if lib.cfg.media else {})
            ops.append(Op("down", si, r, files))
        elif action == "up" and r.dev:
            files = dict(r.dev.files)
            files.update(r.dev.media if lib.cfg.media else {})
            ops.append(Op("up", si, r, files))
        elif action in ("del_dev", "del_both") and r.dev:
            files = dict(r.dev.files)
            files.update(r.dev.media)
            ops.append(Op("del_dev", si, r, files))
        if action in ("del_cloud", "del_both") and r.cloud:
            files = dict(r.cloud.files)
            files.update(r.cloud.media)
            ops.append(Op("del_cloud", si, r, files))
    return ops


class Job(object):
    """Фоновая операция с прогрессом."""

    def __init__(self, lib, ops):
        self.lib = lib
        self.ops = ops
        self.total_bytes = sum(o.size for o in ops if o.kind in ("down", "up"))
        self.total_items = len(ops)
        self.item = 0
        self.cur_name = ""
        self.cur_file = ""
        self.done_bytes = 0
        self._cur_bytes = 0
        self.errors = []
        self.ok = 0
        self.state = "idle"          # idle | running | done | cancelled
        self.t0 = 0.0
        self._cancel = False
        self.thread = None

    def cancel(self):
        self._cancel = True

    def start(self):
        self.state = "running"
        self.t0 = time.time()
        self.thread = threading.Thread(target=self._run)
        self.thread.daemon = True
        self.thread.start()

    @property
    def bytes(self):
        return self.done_bytes + self._cur_bytes

    def speed(self):
        dt = max(0.5, time.time() - self.t0)
        return self.bytes / dt

    def eta(self):
        sp = self.speed()
        if sp < 1 or self.total_bytes <= 0:
            return None
        return max(0, int((self.total_bytes - self.bytes) / sp))

    def _is_cancel(self):
        return self._cancel

    def _free_ok(self, ops):
        need = sum(o.size for o in ops if o.kind == "down")
        if not need:
            return True
        try:
            st = os.statvfs(self.lib.cfg.roms_dir)
            free = st.f_bavail * st.f_frsize
        except OSError:
            return True
        if free < need + SYSTEM_RESERVE:
            self.errors.append(("-", "не хватает места: нужно %s, свободно %s" % (G.fmt_size(need), G.fmt_size(free))))
            return False
        return True

    def _run(self):
        lib = self.lib
        try:
            if not self._free_ok(self.ops):
                self.state = "done"
                return
            for op in self.ops:
                if self._cancel:
                    break
                self.item += 1
                self.cur_name = op.row.name
                try:
                    getattr(self, "_" + op.kind)(op)
                    self.ok += 1
                except Cancelled:
                    self._cancel = True
                    break
                except CloudError as e:
                    self.errors.append((op.row.name, e.text))
                    lib.log("ошибка %s %s: %s" % (op.kind, op.row.name, e.text))
                except OSError as e:
                    msg = "на устройстве не хватает места" if getattr(e, "errno", 0) == 28 else str(e)[:90]
                    self.errors.append((op.row.name, msg))
                    lib.log("ошибка %s %s: %r" % (op.kind, op.row.name, e))
                except Exception as e:      # noqa
                    self.errors.append((op.row.name, str(e)[:90]))
                    lib.log("ошибка %s %s: %r" % (op.kind, op.row.name, e))
        finally:
            touched = set(o.si for o in self.ops)
            kinds = sorted(set(o.kind for o in self.ops))
            lib.add_history({"t": int(time.time()), "kind": ",".join(kinds), "ok": self.ok,
                             "total": self.total_items, "bytes": self.done_bytes,
                             "errors": len(self.errors), "cancelled": self._cancel,
                             "system": ",".join(sorted(set(o.si.id for o in self.ops)))})
            for si in touched:        # актуализируем списки после операции
                try:
                    lib.scan(si)
                except Exception:      # noqa
                    pass
            self.state = "cancelled" if self._cancel else "done"

    # ---- операции
    def _transfer_files(self, op, direction):
        lib, be, si = self.lib, self.lib.be, op.si
        for rel, size in sorted(op.files.items()):
            if not safe_rel(rel):
                raise OSError("небезопасный путь: %s" % rel)
            if self._cancel:
                raise Cancelled()
            self.cur_file = rel.rsplit("/", 1)[-1]
            self._cur_bytes = 0
            dev = lib.dev_path(si, rel)

            def prog(n, self=self):
                self._cur_bytes = n
            if direction == "down":
                if os.path.exists(dev) and os.path.getsize(dev) == size:
                    pass
                else:
                    be.download(lib.cloud_path(si, rel), dev, prog, self._is_cancel)
            else:
                be.upload(dev, lib.cloud_path(si, rel), prog, self._is_cancel)
            self.done_bytes += size
            self._cur_bytes = 0

    def _down(self, op):
        os.makedirs(self.lib.dev_path(op.si), exist_ok=True)
        self._transfer_files(op, "down")

    def _up(self, op):
        self._transfer_files(op, "up")

    def _del_dev(self, op):
        lib, si = self.lib, op.si
        base = lib.dev_path(si)
        top = os.path.realpath(base)
        for rel in sorted(op.files):
            if not safe_rel(rel):
                continue
            p = os.path.realpath(lib.dev_path(si, rel))
            if not p.startswith(top + os.sep):
                continue
            if os.path.isfile(p) or os.path.islink(p):
                os.remove(p)
        # пустые папки игры и медиа убираем снизу вверх
        for rel in sorted(op.files, key=lambda r: -r.count("/")):
            d = os.path.dirname(lib.dev_path(si, rel))
            while os.path.realpath(d).startswith(top + os.sep):
                try:
                    os.rmdir(d)
                except OSError:
                    break
                d = os.path.dirname(d)
        gp = os.path.join(base, op.row.key)
        if os.path.isdir(gp) and os.path.realpath(gp).startswith(top + os.sep):
            shutil.rmtree(gp, ignore_errors=True)

    def _del_cloud(self, op):
        lib, si = self.lib, op.si
        key = op.row.key
        cf = op.row.cloud.files if op.row.cloud else {}
        if cf and all(r.startswith(key + "/") for r in cf):
            lib.be.delete(lib.cloud_path(si, key))          # папка-игра целиком
            rest = [r for r in op.files if not r.startswith(key + "/")]
        else:
            rest = list(op.files)
        for rel in rest:
            if safe_rel(rel):
                lib.be.delete(lib.cloud_path(si, rel))
