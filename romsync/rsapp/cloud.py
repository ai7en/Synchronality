# -*- coding: utf-8 -*-
"""Облачные бэкенды: встроенный WebDAV, локальная папка и (по желанию) rclone.

Только стандартная библиотека Python 3.7+. Облако устроено как в Save Sync:
<корень>/<система>/<файлы игр>, корень по умолчанию GameROMs.
"""
import base64
import http.client
import json
import os
import shutil
import ssl
import subprocess
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET

CHUNK = 256 * 1024


class CloudError(Exception):
    """Ошибка облака; text - понятное пользователю описание."""

    def __init__(self, text, code=None):
        Exception.__init__(self, text)
        self.text = text
        self.code = code


class Cancelled(Exception):
    pass


def _clean(path):
    return "/".join(p for p in path.replace("\\", "/").split("/") if p and p != ".")


def find_ca_bundle(extra_dirs=()):
    cands = []
    for d in extra_dirs:
        cands.append(os.path.join(d, "certifi", "cacert.pem"))
    cands += ["/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt",
              "/etc/ssl/cert.pem", "/system/etc/security/cacerts.pem"]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


class Backend(object):
    name = "base"
    supports_resume = False

    def check(self):
        """Проверить подключение; бросает CloudError."""
        raise NotImplementedError

    def listdir(self, path):
        """[(имя, is_dir, размер)] или None, если папки нет."""
        raise NotImplementedError

    def walk_files(self, path, skip_dirs=(), max_depth=5, cancel=None):
        """{относительный путь: размер} всех файлов под path; None, если папки нет."""
        raise NotImplementedError

    def download(self, remote, local, progress=None, cancel=None):
        raise NotImplementedError

    def upload(self, local, remote, progress=None, cancel=None):
        raise NotImplementedError

    def delete(self, remote):
        raise NotImplementedError

    def mkdirs(self, path):
        raise NotImplementedError


# ---------------------------------------------------------------- локальная папка
class LocalBackend(Backend):
    """«Облако» - обычная папка (флешка, смонтированный SMB/NFS). Нужна и для проверки."""
    name = "local"

    def __init__(self, root):
        self.root = root

    def _p(self, path):
        return os.path.join(self.root, *_clean(path).split("/")) if _clean(path) else self.root

    def check(self):
        # корень не создаём: если сетевой диск не смонтирован, не надо плодить пустую папку на карте
        if not os.path.isdir(self.root):
            raise CloudError("папка %s недоступна: если это сетевой диск, он не смонтирован" % self.root)
        if not os.access(self.root, os.W_OK):
            raise CloudError("в папку %s нельзя писать" % self.root)

    def listdir(self, path):
        p = self._p(path)
        if not os.path.isdir(p):
            return None
        out = []
        for n in sorted(os.listdir(p)):
            full = os.path.join(p, n)
            isd = os.path.isdir(full)
            out.append((n, isd, 0 if isd else os.path.getsize(full)))
        return out

    def walk_files(self, path, skip_dirs=(), max_depth=5, cancel=None):
        base = self._p(path)
        if not os.path.isdir(base):
            return None
        out = {}
        skip = set(s.lower() for s in skip_dirs)
        for dp, dns, fns in os.walk(base):
            rel_dir = os.path.relpath(dp, base).replace(os.sep, "/")
            depth = 0 if rel_dir == "." else rel_dir.count("/") + 1
            dns[:] = [d for d in dns if d.lower() not in skip and depth < max_depth]
            for fn in fns:
                rel = fn if rel_dir == "." else rel_dir + "/" + fn
                out[rel] = os.path.getsize(os.path.join(dp, fn))
        return out

    def _copy(self, src, dst, progress, cancel):
        part = dst + ".part"
        d = os.path.dirname(dst)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        done = 0
        with open(src, "rb") as fi, open(part, "wb") as fo:
            while True:
                if cancel and cancel():
                    fo.close()
                    os.remove(part)
                    raise Cancelled()
                buf = fi.read(CHUNK)
                if not buf:
                    break
                fo.write(buf)
                done += len(buf)
                if progress:
                    progress(done)
        os.replace(part, dst)

    def download(self, remote, local, progress=None, cancel=None):
        self._copy(self._p(remote), local, progress, cancel)

    def upload(self, local, remote, progress=None, cancel=None):
        self._copy(local, self._p(remote), progress, cancel)

    def delete(self, remote):
        p = self._p(remote)
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):
            os.remove(p)

    def mkdirs(self, path):
        os.makedirs(self._p(path), exist_ok=True)


# ---------------------------------------------------------------- WebDAV
_DAV = "{DAV:}"
PROPFIND_BODY = (b'<?xml version="1.0" encoding="utf-8"?>'
                 b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:getcontentlength/></d:prop></d:propfind>')


class WebDAVBackend(Backend):
    name = "webdav"
    supports_resume = True

    def __init__(self, url, user, password, ca_file=None, verify=True, timeout=40, log=None):
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise CloudError("неверный адрес WebDAV: %s" % url)
        self.scheme = u.scheme
        self.host = u.hostname
        self.port = u.port or (443 if u.scheme == "https" else 80)
        self.base = "/" + _clean(urllib.parse.unquote(u.path))
        self.auth = "Basic " + base64.b64encode(("%s:%s" % (user, password)).encode("utf-8")).decode("ascii")
        self.timeout = timeout
        self.log = log or (lambda *a: None)
        self._ctx = None
        if self.scheme == "https":
            ctx = ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()
            if not verify:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            self._ctx = ctx
        self._tl = threading.local()

    # --- низкий уровень
    def _path(self, path):
        p = _clean(path)
        full = self.base.rstrip("/") + ("/" + p if p else "/")
        if not p and not full.endswith("/"):
            full += "/"
        return urllib.parse.quote(full, safe="/~!$&'()*+,;=:@")

    def _new_conn(self):
        if self.scheme == "https":
            return http.client.HTTPSConnection(self.host, self.port, timeout=self.timeout, context=self._ctx)
        return http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)

    def _conn(self, fresh=False):
        c = getattr(self._tl, "conn", None)
        if fresh or c is None:
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass
            c = self._new_conn()
            self._tl.conn = c
        return c

    def _drop(self):
        c = getattr(self._tl, "conn", None)
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
        self._tl.conn = None

    def _headers(self, extra=None):
        h = {"Authorization": self.auth, "User-Agent": "RomSync/1.0", "Accept": "*/*"}
        if extra:
            h.update(extra)
        return h

    def _explain(self, status, reason=""):
        if status == 401:
            return "неверный логин или пароль (для Яндекса и Mail.ru нужен пароль приложения)"
        if status == 403:
            return "доступ запрещён (403)"
        if status == 429:
            return "облако временно ограничило число запросов, повторите позже"
        if status in (500, 502, 503, 504):
            return "сервис облака временно не работает (%d)" % status
        return "облако ответило ошибкой %d %s" % (status, reason)

    def _request(self, method, path, headers=None, body=None, retries=2):
        """Запрос с повторами; возвращает (status, headers, data)."""
        target = self._path(path)
        last = None
        for attempt in range(retries + 1):
            try:
                c = self._conn(fresh=attempt > 0)
                c.request(method, target, body=body, headers=self._headers(headers))
                r = c.getresponse()
                data = r.read()
                if r.status in (301, 302, 307, 308) and r.getheader("Location"):
                    loc = urllib.parse.urlsplit(r.getheader("Location"))
                    if loc.path and loc.path != target and attempt < retries:
                        target = loc.path + (("?" + loc.query) if loc.query else "")
                        continue
                if r.status in (500, 502, 503, 504, 429) and attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return r.status, r, data
            except (http.client.HTTPException, OSError, ssl.SSLError) as e:
                last = e
                self._drop()
                time.sleep(0.5 * (attempt + 1))
        raise CloudError(self._net_text(last))

    @staticmethod
    def _net_text(e):
        s = str(e)
        if isinstance(e, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in s:
            return ("не удалось проверить сертификат сервера (проверьте дату и время на устройстве; "
                    "в cloud.ini можно задать verify_tls = false)")
        if "Name or service not known" in s or "Temporary failure in name resolution" in s or "gaierror" in s:
            return "нет связи с сервером: проверьте Wi-Fi и адрес"
        if "timed out" in s:
            return "сервер не ответил вовремя"
        return "ошибка сети: %s" % s[:120]

    # --- API
    def check(self):
        st, r, _d = self._request("PROPFIND", "", {"Depth": "0", "Content-Type": "application/xml"}, PROPFIND_BODY)
        if st not in (200, 207):
            raise CloudError(self._explain(st, r.reason), st)

    def _propfind(self, path):
        st, r, data = self._request("PROPFIND", path, {"Depth": "1", "Content-Type": "application/xml"}, PROPFIND_BODY)
        if st == 404:
            return None
        if st not in (200, 207):
            raise CloudError(self._explain(st, r.reason), st)
        try:
            root = ET.fromstring(data)
        except ET.ParseError:
            raise CloudError("облако вернуло непонятный ответ на список файлов")
        me = urllib.parse.unquote(self._path(path)).rstrip("/")
        out = []
        for resp in root.findall(_DAV + "response"):
            href = resp.findtext(_DAV + "href") or ""
            hp = urllib.parse.unquote(urllib.parse.urlsplit(href).path).rstrip("/")
            if hp == me or (not out and hp.lstrip("/") == me.lstrip("/")):
                continue
            name = hp.rsplit("/", 1)[-1]
            if not name:
                continue
            is_dir, size = False, 0
            for ps in resp.findall(_DAV + "propstat"):
                stat = ps.findtext(_DAV + "status") or "200"
                if " 200" not in stat and "200" not in stat.split():
                    continue
                prop = ps.find(_DAV + "prop")
                if prop is None:
                    continue
                rt = prop.find(_DAV + "resourcetype")
                if rt is not None and rt.find(_DAV + "collection") is not None:
                    is_dir = True
                ln = prop.findtext(_DAV + "getcontentlength")
                if ln and ln.strip().isdigit():
                    size = int(ln.strip())
            out.append((name, is_dir, size))
        return out

    def listdir(self, path):
        return self._propfind(path)

    def walk_files(self, path, skip_dirs=(), max_depth=5, cancel=None):
        from concurrent.futures import ThreadPoolExecutor
        top = self._propfind(path)
        if top is None:
            return None
        skip = set(s.lower() for s in skip_dirs)
        files = {}
        level = []
        for n, isd, sz in top:
            if isd:
                if n.lower() not in skip and not n.startswith("."):
                    level.append(n)
            else:
                files[n] = sz
        depth = 1
        with ThreadPoolExecutor(max_workers=4) as pool:
            while level and depth < max_depth:
                if cancel and cancel():
                    raise Cancelled()
                nxt = []
                res = list(pool.map(lambda rel: (rel, self._propfind(_clean(path) + "/" + rel)), level))
                for rel, ents in res:
                    for n, isd, sz in (ents or []):
                        r2 = rel + "/" + n
                        if isd:
                            if n.lower() not in skip and not n.startswith("."):
                                nxt.append(r2)
                        else:
                            files[r2] = sz
                level = nxt
                depth += 1
        return files

    def mkdirs(self, path):
        parts = _clean(path).split("/")
        cur = ""
        for p in parts:
            cur = (cur + "/" + p) if cur else p
            st, r, _d = self._request("MKCOL", cur)
            if st not in (201, 405, 200, 301, 302, 409) and st != 207:
                # 405 - уже есть; 409 - нет родителя (не должно быть)
                raise CloudError(self._explain(st, r.reason), st)

    def download(self, remote, local, progress=None, cancel=None):
        d = os.path.dirname(local)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        part = local + ".part"
        have = os.path.getsize(part) if os.path.exists(part) else 0
        target = self._path(remote)
        last = None
        for attempt in range(3):
            try:
                have = os.path.getsize(part) if os.path.exists(part) else 0
                c = self._conn(fresh=True)
                hdr = self._headers({"Range": "bytes=%d-" % have} if have else None)
                c.request("GET", target, headers=hdr)
                r = c.getresponse()
                if r.status in (301, 302, 307, 308) and r.getheader("Location"):
                    r.read()
                    loc = urllib.parse.urlsplit(r.getheader("Location"))
                    target = loc.path + (("?" + loc.query) if loc.query else "")
                    continue
                if r.status == 416:      # .part уже полный или битый
                    r.read()
                    os.remove(part)
                    continue
                if r.status not in (200, 206):
                    r.read()
                    raise CloudError(self._explain(r.status, r.reason), r.status)
                mode = "ab" if (r.status == 206 and have) else "wb"
                done = have if mode == "ab" else 0
                with open(part, mode) as f:
                    while True:
                        if cancel and cancel():
                            self._drop()
                            raise Cancelled()
                        buf = r.read(CHUNK)
                        if not buf:
                            break
                        f.write(buf)
                        done += len(buf)
                        if progress:
                            progress(done)
                self._drop()
                os.replace(part, local)
                return
            except (http.client.HTTPException, OSError, ssl.SSLError) as e:
                if isinstance(e, OSError) and not isinstance(e, (ConnectionError, TimeoutError, ssl.SSLError)) \
                        and getattr(e, "errno", None) in (28, 30, 122):
                    raise CloudError("на устройстве не хватает места")
                last = e
                self._drop()
                time.sleep(1.0 * (attempt + 1))
        raise CloudError(self._net_text(last))

    def upload(self, local, remote, progress=None, cancel=None):
        parent = _clean(remote).rsplit("/", 1)[0] if "/" in _clean(remote) else ""
        if parent:
            self.mkdirs(parent)
        size = os.path.getsize(local)
        target = self._path(remote)
        last = None
        for attempt in range(2):
            try:
                c = self._conn(fresh=True)
                c.putrequest("PUT", target)
                for k, v in self._headers({"Content-Length": str(size),
                                           "Content-Type": "application/octet-stream"}).items():
                    c.putheader(k, v)
                c.endheaders()
                done = 0
                with open(local, "rb") as f:
                    while True:
                        if cancel and cancel():
                            self._drop()
                            raise Cancelled()
                        buf = f.read(CHUNK)
                        if not buf:
                            break
                        c.send(buf)
                        done += len(buf)
                        if progress:
                            progress(done)
                r = c.getresponse()
                r.read()
                if r.status not in (200, 201, 204):
                    self._drop()
                    raise CloudError(self._explain(r.status, r.reason) if r.status != 507
                                     else "в облаке не хватает места", r.status)
                return
            except (http.client.HTTPException, OSError, ssl.SSLError) as e:
                last = e
                self._drop()
                time.sleep(1.0)
        raise CloudError(self._net_text(last))

    def delete(self, remote):
        st, r, _d = self._request("DELETE", remote)
        if st not in (200, 202, 204, 404):
            raise CloudError(self._explain(st, r.reason), st)


# ---------------------------------------------------------------- rclone (если он есть)
class RcloneBackend(Backend):
    """Через rclone: нужен, когда облако не WebDAV (Mega и т.п.) или уже настроен Save Sync."""
    name = "rclone"

    def __init__(self, rclone_bin, conf, remote="cloud", log=None):
        self.bin = rclone_bin
        self.conf = conf
        self.remote = remote
        self.log = log or (lambda *a: None)

    def _base(self):
        return [self.bin, "--config", self.conf]

    def _r(self, path):
        p = _clean(path)
        return "%s:%s" % (self.remote, p)

    def _run(self, args, timeout=300):
        try:
            r = subprocess.run(self._base() + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as e:
            raise CloudError("не удалось запустить rclone: %s" % e)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def check(self):
        rc, _o, err = self._run(["lsd", "%s:" % self.remote], 60)
        if rc != 0:
            low = err.lower()
            if "401" in low or "unauthorized" in low or "credentials" in low:
                raise CloudError("неверный логин или пароль")
            raise CloudError("rclone: " + (err.strip().splitlines() or ["ошибка"])[-1][:160])

    def listdir(self, path):
        rc, out, err = self._run(["lsjson", "--no-mimetype", "--no-modtime", self._r(path)])
        if rc == 3:
            return None
        if rc != 0:
            raise CloudError("rclone: " + (err.strip().splitlines() or ["ошибка"])[-1][:160])
        return [(e["Name"], bool(e.get("IsDir")), int(e.get("Size") or 0)) for e in json.loads(out or "[]")]

    def walk_files(self, path, skip_dirs=(), max_depth=5, cancel=None):
        args = ["lsjson", "-R", "--files-only", "--no-mimetype", "--no-modtime", "--max-depth", str(max_depth)]
        for d in skip_dirs:
            args += ["--exclude", "**/%s/**" % d, "--exclude", "/%s/**" % d]
        rc, out, err = self._run(args + [self._r(path)], 600)
        if rc == 3:
            return None
        if rc != 0:
            raise CloudError("rclone: " + (err.strip().splitlines() or ["ошибка"])[-1][:160])
        res = {}
        for e in json.loads(out or "[]"):
            rel = e.get("Path") or ""
            if any(seg.startswith(".") for seg in rel.split("/")[:-1]):
                continue
            res[rel] = int(e.get("Size") or 0)
        return res

    def _transfer(self, src, dst, poll_path, progress, cancel):
        cmd = self._base() + ["copyto", src, dst, "--stats", "1s", "--stats-log-level", "NOTICE", "--use-json-log"]
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except OSError as e:
            raise CloudError("не удалось запустить rclone: %s" % e)
        err_lines = []

        def reader():
            for line in iter(p.stderr.readline, b""):
                try:
                    j = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                st = j.get("stats")
                if st and progress:
                    progress(int(st.get("bytes") or 0))
                elif j.get("level") in ("error", "critical"):
                    err_lines.append(j.get("msg", ""))
        t = threading.Thread(target=reader)
        t.daemon = True
        t.start()
        while p.poll() is None:
            if cancel and cancel():
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.SubprocessError:
                    p.kill()
                raise Cancelled()
            if poll_path and progress and os.path.exists(poll_path):
                try:
                    progress(os.path.getsize(poll_path))
                except OSError:
                    pass
            time.sleep(0.5)
        t.join(2)
        if p.returncode != 0:
            raise CloudError("rclone: " + (err_lines[-1] if err_lines else "код %d" % p.returncode)[:160])

    def download(self, remote, local, progress=None, cancel=None):
        d = os.path.dirname(local)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        part = local + ".part"
        self._transfer(self._r(remote), part, part, progress, cancel)
        os.replace(part, local)

    def upload(self, local, remote, progress=None, cancel=None):
        self._transfer(local, self._r(remote), None, progress, cancel)

    def delete(self, remote):
        rc, _o, err = self._run(["deletefile", self._r(remote)], 120)
        if rc != 0:     # возможно, это папка
            rc2, _o2, err2 = self._run(["purge", self._r(remote)], 600)
            if rc2 not in (0, 3):
                raise CloudError("rclone: " + (err2.strip().splitlines() or ["ошибка"])[-1][:160])

    def mkdirs(self, path):
        self._run(["mkdir", self._r(path)], 60)
