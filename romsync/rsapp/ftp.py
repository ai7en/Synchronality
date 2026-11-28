# -*- coding: utf-8 -*-
"""FTP / FTPS (явный TLS) бэкенд на стандартной библиотеке ftplib."""
import ftplib
import os
import re
import socket
import ssl
import threading
import time

from .cloud import Backend, Cancelled, CloudError, _clean

CHUNK = 64 * 1024
_UNIX = re.compile(r"^([\-dlcbps])[rwxsStT\-]{9}[+@.]?\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\w{3}\s+\d{1,2}\s+[\d:]{4,5}\s+(.+)$")
_UNIX2 = re.compile(r"^([\-dlcbps])[rwxsStT\-]{9}[+@.]?\s+\d+\s+\S+\s+(\d+)\s+\w{3}\s+\d{1,2}\s+[\d:]{4,5}\s+(.+)$")
_DOS = re.compile(r"^\d{2}-\d{2}-\d{2,4}\s+\d{2}:\d{2}(?:AM|PM)?\s+(<DIR>|\d+)\s+(.+)$", re.I)


def parse_list_line(line):
    """Строка LIST -> (имя, is_dir, размер) или None."""
    line = line.rstrip("\r\n")
    for rx in (_UNIX, _UNIX2):
        m = rx.match(line)
        if m:
            name = m.group(3)
            if m.group(1) == "l" and " -> " in name:
                name = name.split(" -> ")[0]
            return name, m.group(1) == "d", int(m.group(2))
    m = _DOS.match(line)
    if m:
        isd = m.group(1).upper() == "<DIR>"
        return m.group(2), isd, 0 if isd else int(m.group(1))
    return None


class FTPBackend(Backend):
    name = "ftp"
    supports_resume = True

    def __init__(self, host, port, user, password, base="", tls=False, ca_file=None, verify=True, timeout=30, log=None):
        self.host, self.port = host, port
        self.user, self.password = user or "anonymous", password if user else "romsync@example.com"
        self.base = "/" + _clean(base) if _clean(base) else ""
        self.tls = tls
        self.timeout = timeout
        self.log = log or (lambda *a: None)
        self.ctx = None
        if tls:
            self.ctx = ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()
            if not verify:
                self.ctx.check_hostname = False
                self.ctx.verify_mode = ssl.CERT_NONE
        self._tl = threading.local()
        self._mlsd = None

    # --- соединение (у каждого потока своё)
    def _connect(self):
        try:
            ftp = ftplib.FTP_TLS(context=self.ctx, timeout=self.timeout) if self.tls else ftplib.FTP(timeout=self.timeout)
            ftp.encoding = "utf-8"
            ftp.connect(self.host, self.port)
            ftp.login(self.user, self.password)
            if self.tls:
                ftp.prot_p()
            ftp.voidcmd("TYPE I")
            try:
                ftp.voidcmd("OPTS UTF8 ON")
            except ftplib.Error:
                pass
            return ftp
        except ftplib.error_perm as e:
            raise CloudError("FTP: %s" % self._txt(e), 530)
        except ssl.SSLCertVerificationError:
            raise CloudError("не удалось проверить сертификат FTPS-сервера (verify_tls = false в cloud.ini отключит проверку)")
        except (OSError, ftplib.Error, EOFError) as e:
            raise CloudError(self._net(e))

    @staticmethod
    def _txt(e):
        s = str(e)
        if s.startswith("530"):
            return "неверный логин или пароль"
        if s.startswith("550"):
            return "нет такого файла или папки, либо нет прав (550)"
        if s.startswith("552") or s.startswith("452"):
            return "на сервере не хватает места"
        return s[:120]

    @staticmethod
    def _net(e):
        s = str(e)
        if "Name or service not known" in s or "gaierror" in s:
            return "нет связи с сервером: проверьте Wi-Fi и адрес"
        if "timed out" in s:
            return "FTP-сервер не ответил вовремя"
        if "refused" in s:
            return "FTP-сервер отклонил подключение (проверьте адрес и порт)"
        return "ошибка FTP: %s" % s[:120]

    def _conn(self, fresh=False):
        c = getattr(self._tl, "c", None)
        if fresh or c is None:
            if c is not None:
                self._drop()
            c = self._connect()
            self._tl.c = c
        return c

    def _drop(self):
        c = getattr(self._tl, "c", None)
        if c is not None:
            try:
                c.close()
            except Exception:       # noqa
                pass
        self._tl.c = None

    def _abs(self, path):
        p = _clean(path)
        return (self.base + "/" + p) if p else (self.base or "/")

    def _do(self, fn):
        """Выполнить fn(ftp) с одним переподключением при обрыве."""
        last = None
        for attempt in (0, 1):
            ftp = self._conn(fresh=attempt > 0)
            try:
                return fn(ftp)
            except (ftplib.error_temp, EOFError, ConnectionError, socket.timeout, ssl.SSLError) as e:
                last = e
                self._drop()
            except ftplib.error_perm:
                raise
            except OSError as e:
                last = e
                self._drop()
        raise CloudError(self._net(last))

    def check(self):
        self._drop()

        def f(ftp):
            ftp.cwd(self.base or "/")
        try:
            self._do(f)
        except ftplib.error_perm as e:
            raise CloudError("папка на FTP недоступна: %s" % self._txt(e))

    # --- списки
    def _list(self, ftp, path):
        full = self._abs(path)
        if self._mlsd is not False:
            try:
                out = []
                for name, facts in ftp.mlsd(full, facts=["type", "size"]):
                    t = facts.get("type", "").lower()
                    if t in ("cdir", "pdir") or name in (".", ".."):
                        continue
                    out.append((name, t == "dir", int(facts.get("size", 0) or 0)))
                self._mlsd = True
                return out
            except ftplib.error_perm as e:
                code = str(e)[:3]
                if code in ("500", "501", "502", "504"):
                    self._mlsd = False          # сервер не умеет MLSD
                elif code == "550":
                    if self._mlsd:
                        return None             # MLSD работает, значит папки нет
                    # неясно: нет папки или нет MLSD - выясним через LIST
                else:
                    raise
        lines = []
        try:
            ftp.retrlines("LIST " + full, lines.append)
        except ftplib.error_perm as e:
            if str(e).startswith("550"):
                return None
            raise
        out = []
        for ln in lines:
            r = parse_list_line(ln)
            if r and r[0] not in (".", ".."):
                out.append(r)
        return out

    def listdir(self, path):
        return self._do(lambda ftp: self._list(ftp, path))

    def walk_files(self, path, skip_dirs=(), max_depth=5, cancel=None):
        top = self.listdir(path)
        if top is None:
            return None
        skip = set(s.lower() for s in skip_dirs)
        files, level = {}, []
        for n, isd, sz in top:
            if isd:
                if n.lower() not in skip and not n.startswith("."):
                    level.append(n)
            else:
                files[n] = sz
        depth = 1
        while level and depth < max_depth:
            nxt = []
            for rel in level:
                if cancel and cancel():
                    raise Cancelled()
                for n, isd, sz in (self.listdir(_clean(path) + "/" + rel) or []):
                    r2 = rel + "/" + n
                    if isd:
                        if n.lower() not in skip and not n.startswith("."):
                            nxt.append(r2)
                    else:
                        files[r2] = sz
            level = nxt
            depth += 1
        return files

    # --- передача
    def mkdirs(self, path):
        def f(ftp):
            cur = ""
            for part in _clean(path).split("/"):
                if not part:
                    continue
                cur = (cur + "/" + part) if cur else part
                try:
                    ftp.mkd(self._abs(cur))
                except ftplib.error_perm:
                    pass            # уже существует
        self._do(f)

    def download(self, remote, local, progress=None, cancel=None):
        d = os.path.dirname(local)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        part = local + ".part"

        def f(ftp):
            size = None
            try:
                size = ftp.size(self._abs(remote))
            except (ftplib.Error, ValueError, TypeError):
                pass
            have = os.path.getsize(part) if os.path.exists(part) else 0
            if size is not None and have > size:
                have = 0
            done = [have]
            if size is not None and have == size and have > 0:
                os.replace(part, local)
                return
            with open(part, "ab" if have else "wb") as fo:
                def cb(buf):
                    if cancel and cancel():
                        raise Cancelled()
                    fo.write(buf)
                    done[0] += len(buf)
                    if progress:
                        progress(done[0])
                try:
                    ftp.retrbinary("RETR " + self._abs(remote), cb, CHUNK, rest=have or None)
                except Cancelled:
                    self._drop()
                    raise
            os.replace(part, local)
        try:
            self._do(f)
        except ftplib.error_perm as e:
            raise CloudError("FTP: %s" % self._txt(e))
        except OSError as e:
            if getattr(e, "errno", 0) in (28, 30, 122):
                raise CloudError("на устройстве не хватает места")
            raise

    def upload(self, local, remote, progress=None, cancel=None):
        parent = _clean(remote).rsplit("/", 1)[0] if "/" in _clean(remote) else ""
        if parent:
            self.mkdirs(parent)

        def f(ftp):
            done = [0]

            def cb(buf):
                if cancel and cancel():
                    raise Cancelled()
                done[0] += len(buf)
                if progress:
                    progress(done[0])
            with open(local, "rb") as fi:
                try:
                    ftp.storbinary("STOR " + self._abs(remote), fi, CHUNK, callback=cb)
                except Cancelled:
                    self._drop()
                    raise
        try:
            self._do(f)
        except ftplib.error_perm as e:
            raise CloudError("FTP: %s" % self._txt(e))

    def delete(self, remote):
        def rm(ftp, path):
            full = self._abs(path)
            try:
                ftp.delete(full)
                return
            except ftplib.error_perm:
                pass
            ents = self._list(ftp, path)
            if ents is None:
                return
            for n, isd, _sz in ents:
                sub = _clean(path) + "/" + n
                if isd:
                    rm(ftp, sub)
                else:
                    ftp.delete(self._abs(sub))
            ftp.rmd(full)
        try:
            self._do(lambda ftp: rm(ftp, remote))
        except ftplib.error_perm as e:
            raise CloudError("FTP: %s" % self._txt(e))
