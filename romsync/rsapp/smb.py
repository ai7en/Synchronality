# -*- coding: utf-8 -*-
"""SMB2 (диалекты 2.0.2 / 2.1) на чистом Python: NTLMv2, подпись HMAC-SHA256, чтение/запись/каталоги.

Нужен потому, что на консолях нет smbclient/pysmb. Не поддерживает SMB1 и SMB3-шифрование: если сервер разрешает
только SMB3+, приложение сообщит об этом. Сетевой путь: smb://хост[:порт]/ресурс[/подпапка].
"""
import hashlib
import hmac
import os
import socket
import struct
import threading
import time

from .cloud import Backend, Cancelled, CloudError, _clean

CHUNK = 65536
ST_OK = 0
ST_PENDING = 0x00000103
ST_MORE = 0xC0000016
ST_NO_MORE = 0x80000006
ST_EOF = 0xC0000011
NOT_FOUND = (0xC0000034, 0xC000003A, 0xC0000033)
ERRORS = {
    0xC000006D: "неверный логин или пароль",
    0xC000006A: "неверный пароль",
    0xC0000064: "такого пользователя нет на сервере",
    0xC0000072: "учётная запись отключена",
    0xC0000234: "учётная запись заблокирована",
    0xC0000071: "срок действия пароля истёк",
    0xC000015B: "вход этому пользователю запрещён",
    0xC00000CC: "сетевой ресурс (share) с таким именем не найден",
    0xC0000022: "доступ запрещён",
    0xC000007F: "на сетевом диске не хватает места",
    0xC0000101: "папка не пуста",
    0xC00000BA: "это папка",
    0xC0000103: "это не папка",
    0xC0000043: "файл занят другим приложением",
    0xC00000D0: "запрос не поддерживается сервером",
    0xC00000BB: "сервер не поддерживает операцию (SMB)",
    0xC000009A: "у сервера не хватает ресурсов",
}


# ---------------------------------------------------------------- MD4 (в OpenSSL 3 его нет)
def md4(data):
    try:
        return hashlib.new("md4", data).digest()
    except ValueError:
        pass
    mask = 0xFFFFFFFF

    def lrot(x, n):
        x &= mask
        return ((x << n) | (x >> (32 - n))) & mask
    msg = bytearray(data)
    bitlen = len(msg) * 8
    msg.append(0x80)
    while len(msg) % 64 != 56:
        msg.append(0)
    msg += struct.pack("<Q", bitlen)
    a, b, c, d = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476
    for off in range(0, len(msg), 64):
        X = struct.unpack("<16I", bytes(msg[off:off + 64]))
        aa, bb, cc, dd = a, b, c, d
        for i in range(16):
            a = lrot(a + ((b & c) | (~b & d)) + X[i], (3, 7, 11, 19)[i % 4])
            a, b, c, d = d, a, b, c
        for i, k in enumerate((0, 4, 8, 12, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15)):
            a = lrot(a + ((b & c) | (b & d) | (c & d)) + X[k] + 0x5A827999, (3, 5, 9, 13)[i % 4])
            a, b, c, d = d, a, b, c
        for i, k in enumerate((0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15)):
            a = lrot(a + (b ^ c ^ d) + X[k] + 0x6ED9EBA1, (3, 9, 11, 15)[i % 4])
            a, b, c, d = d, a, b, c
        a, b, c, d = (a + aa) & mask, (b + bb) & mask, (c + cc) & mask, (d + dd) & mask
    return struct.pack("<4I", a, b, c, d)


def hmac_md5(key, data):
    return hmac.new(key, data, hashlib.md5).digest()


# ---------------------------------------------------------------- NTLMv2 + SPNEGO
def ntowf_v2(password, user, domain):
    v1 = md4(password.encode("utf-16-le"))
    return hmac_md5(v1, (user.upper() + domain).encode("utf-16-le"))


def ntlm_negotiate():
    flags = 0x00000001 | 0x00000004 | 0x00000010 | 0x00000200 | 0x00008000 | 0x00080000 | 0x00800000 \
        | 0x20000000 | 0x80000000
    return b"NTLMSSP\x00" + struct.pack("<II HHI HHI", 1, flags, 0, 0, 32, 0, 0, 32)


def parse_challenge(buf):
    i = buf.find(b"NTLMSSP\x00\x02\x00\x00\x00")
    if i < 0:
        raise CloudError("сервер прислал непонятный ответ при входе")
    m = buf[i:]
    flags = struct.unpack("<I", m[20:24])[0]
    chal = m[24:32]
    tlen, _tm, toff = struct.unpack("<HHI", m[40:48])
    return flags, chal, m[toff:toff + tlen]


def av_timestamp(target_info):
    p = 0
    while p + 4 <= len(target_info):
        av, ln = struct.unpack("<HH", target_info[p:p + 4])
        if av == 0:
            break
        if av == 7 and ln == 8:
            return target_info[p + 4:p + 12]
        p += 4 + ln
    return None


def ntlm_authenticate(user, password, domain, workstation, srv_flags, challenge, target_info, client_chal=None,
                      now=None):
    """-> (AUTHENTICATE_MESSAGE, session_key)"""
    key = ntowf_v2(password, user, domain)
    ts = av_timestamp(target_info)
    if ts is None:
        ts = struct.pack("<Q", int((now if now is not None else time.time()) + 11644473600) * 10000000)
    cc = client_chal or os.urandom(8)
    temp = b"\x01\x01" + b"\x00" * 6 + ts + cc + b"\x00" * 4 + target_info + b"\x00" * 4
    proof = hmac_md5(key, challenge + temp)
    nt = proof + temp
    session_key = hmac_md5(key, proof)
    lm = b"\x00" * 24
    flags = srv_flags & ~(0x40000000 | 0x02000000 | 0x00000002) | 0x00000001
    parts = [lm, nt, domain.encode("utf-16-le"), user.encode("utf-16-le"), workstation.encode("utf-16-le"), b""]
    off = 64
    hdr = b"NTLMSSP\x00" + struct.pack("<I", 3)
    body = b""
    for p in parts:
        hdr += struct.pack("<HHI", len(p), len(p), off + len(body))
        body += p
    hdr += struct.pack("<I", flags)
    return hdr + body, session_key


def _der(tag, content):
    n = len(content)
    if n < 128:
        lb = bytes([n])
    elif n < 256:
        lb = b"\x81" + bytes([n])
    else:
        lb = b"\x82" + struct.pack(">H", n)
    return bytes([tag]) + lb + content


OID_SPNEGO = bytes.fromhex("06062b0601050502")
OID_NTLM = bytes.fromhex("060a2b06010401823702020a")


def spnego_init(token):
    return _der(0x60, OID_SPNEGO + _der(0xA0, _der(0x30, _der(0xA0, _der(0x30, OID_NTLM)) +
                                                    _der(0xA2, _der(0x04, token)))))


def spnego_resp(token):
    return _der(0xA1, _der(0x30, _der(0xA2, _der(0x04, token))))


# ---------------------------------------------------------------- SMB2
HDR = struct.Struct("<4sHHIHHIIQIIQ16s")
CMD = {"negotiate": 0, "session": 1, "logoff": 2, "tree": 3, "tdisc": 4, "create": 5, "close": 6, "read": 8,
       "write": 9, "query_dir": 14}
SIGNED = 0x8


def err_text(st):
    return ERRORS.get(st, "ошибка SMB 0x%08X" % st)


class SMBClient(object):
    def __init__(self, host, port, share, user, password, domain="", timeout=30):
        self.host, self.port, self.share = host, port, share
        self.user, self.password, self.domain = user, password, domain
        self.timeout = timeout
        self.sock = None
        self.mid = 0
        self.sid = 0
        self.tid = 0
        self.signing = False
        self.key = b""
        self.lock = threading.RLock()

    # --- транспорт
    def _recv_exact(self, n):
        buf = b""
        while len(buf) < n:
            c = self.sock.recv(n - len(buf))
            if not c:
                raise ConnectionError("соединение закрыто сервером")
            buf += c
        return buf

    def rpc(self, cmd, body, tid=None, sign=None, ok=(ST_OK,), credit=16):
        """Отправить запрос и получить ответ -> (status, body)."""
        with self.lock:
            sign = self.signing if sign is None else sign
            flags = SIGNED if sign and self.key else 0
            mid = self.mid
            self.mid += 1
            hdr = HDR.pack(b"\xfeSMB", 64, 0, 0, CMD[cmd], credit, flags, 0, mid, 0,
                           self.tid if tid is None else tid, self.sid, b"\x00" * 16)
            msg = hdr + body
            if flags & SIGNED:
                sig = hmac.new(self.key, msg, hashlib.sha256).digest()[:16]
                msg = msg[:48] + sig + msg[64:]
            try:
                self.sock.sendall(b"\x00" + struct.pack(">I", len(msg))[1:] + msg)
                while True:
                    h = self._recv_exact(4)
                    data = self._recv_exact(struct.unpack(">I", b"\x00" + h[1:])[0])
                    f = HDR.unpack(data[:64])
                    if f[3] == ST_PENDING:
                        continue            # промежуточный ответ, ждём настоящий
                    break
            except (OSError, struct.error) as e:
                raise CloudError("потеряна связь с сетевым диском: %s" % (e,))
            status = f[3]
            if cmd == "session" and status == ST_MORE:
                self.sid = f[11]
            if status not in ok:
                raise SMBStatus(status)
            return status, data, f

    # --- установка соединения
    def connect(self):
        try:
            self.sock = socket.create_connection((self.host, self.port), self.timeout)
            self.sock.settimeout(self.timeout)
        except OSError as e:
            raise CloudError("не удалось подключиться к %s:%d (%s)" % (self.host, self.port, e.strerror or e))
        self.mid, self.sid, self.tid, self.signing, self.key = 0, 0, 0, False, b""
        # NEGOTIATE: SMB 2.0.2 и 2.1
        body = struct.pack("<HHHHI16sQ", 36, 2, 1, 0, 0, os.urandom(16), 0) + struct.pack("<HH", 0x0202, 0x0210)
        try:
            _st, data, _f = self.rpc("negotiate", body, tid=0, sign=False)
        except SMBStatus as e:
            raise CloudError("сервер не поддерживает SMB 2.x (включите SMB2 на сервере): " + err_text(e.status))
        sec_mode, dialect = struct.unpack("<HH", data[66:70])
        if dialect not in (0x0202, 0x0210):
            raise CloudError("сервер выбрал неподдерживаемую версию SMB (0x%04X): разрешите SMB 2.1" % dialect)
        need_sign = bool(sec_mode & 0x2)
        # SESSION_SETUP, шаг 1
        tok = spnego_init(ntlm_negotiate())
        try:
            _st, data, f = self.rpc("session", self._ss_body(tok), tid=0, sign=False, ok=(ST_MORE,))
        except SMBStatus as e:
            raise CloudError(err_text(e.status))
        off, ln = struct.unpack("<HH", data[68:72])
        flags, chal, tinfo = parse_challenge(data[off:off + ln])
        user = self.user or "guest"
        pw = self.password if self.user else ""
        auth, skey = ntlm_authenticate(user, pw, self.domain, "ROMSYNC", flags, chal, tinfo)
        try:
            _st, data, f = self.rpc("session", self._ss_body(spnego_resp(auth)), tid=0, sign=False)
        except SMBStatus as e:
            raise CloudError(err_text(e.status))
        sflags = struct.unpack("<H", data[66:68])[0]
        guest = bool(sflags & 0x1) or bool(sflags & 0x2)
        self.key = skey
        self.signing = need_sign and not guest
        # TREE_CONNECT
        path = ("\\\\%s\\%s" % (self.host, self.share)).encode("utf-16-le")
        body = struct.pack("<HHHH", 9, 0, 72, len(path)) + path
        try:
            _st, data, f = self.rpc("tree", body, tid=0)
        except SMBStatus as e:
            raise CloudError(err_text(e.status))
        self.tid = f[10]

    def _ss_body(self, tok):
        return struct.pack("<HBBIIHHQ", 25, 0, 1, 0, 0, 88, len(tok), 0) + tok

    def close_conn(self):
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass
        self.sock = None

    # --- файловые операции
    def create(self, name, access, disp, options, attrs=0x80, share=7):
        nm = name.encode("utf-16-le") or b"\x00"
        body = struct.pack("<HBBIQQIIIIIHHII", 57, 0, 0, 2, 0, 0, access, attrs, share, disp, options,
                           120, len(name.encode("utf-16-le")), 0, 0) + nm
        _st, data, _f = self.rpc("create", body)
        eof = struct.unpack("<Q", data[64 + 48:64 + 56])[0]
        attrs_r = struct.unpack("<I", data[64 + 56:64 + 60])[0]
        return data[64 + 64:64 + 80], eof, attrs_r

    def close(self, fid):
        try:
            self.rpc("close", struct.pack("<HHI16s", 24, 0, 0, fid))
        except (SMBStatus, CloudError):
            pass

    def read(self, fid, offset, length):
        body = struct.pack("<HBBIQ16sIIIHHB", 49, 0x50, 0, length, offset, fid, 0, 0, 0, 0, 0, 0)
        try:
            _st, data, _f = self.rpc("read", body)
        except SMBStatus as e:
            if e.status == ST_EOF:
                return b""
            raise
        doff = data[64 + 2]
        dlen = struct.unpack("<I", data[64 + 4:64 + 8])[0]
        return data[doff:doff + dlen]

    def write(self, fid, offset, buf):
        body = struct.pack("<HHIQ16sIIHHI", 49, 112, len(buf), offset, fid, 0, 0, 0, 0, 0) + buf
        _st, data, _f = self.rpc("write", body)
        return struct.unpack("<I", data[64 + 4:64 + 8])[0]

    def list_dir(self, fid):
        out = []
        first = True
        pat = "*".encode("utf-16-le")
        while True:
            body = struct.pack("<HBBI16sHHI", 33, 1, 1 if first else 0, 0, fid, 96, len(pat), 65536) + pat
            first = False
            try:
                _st, data, _f = self.rpc("query_dir", body)
            except SMBStatus as e:
                if e.status == ST_NO_MORE:
                    break
                raise
            off, ln = struct.unpack("<HI", data[66:72])
            buf = data[off:off + ln]
            p = 0
            while True:
                nxt = struct.unpack("<I", buf[p:p + 4])[0]
                eof = struct.unpack("<Q", buf[p + 40:p + 48])[0]
                attrs = struct.unpack("<I", buf[p + 56:p + 60])[0]
                nl = struct.unpack("<I", buf[p + 60:p + 64])[0]
                name = buf[p + 64:p + 64 + nl].decode("utf-16-le")
                if name not in (".", ".."):
                    out.append((name, bool(attrs & 0x10), eof))
                if not nxt:
                    break
                p += nxt
        return out


class SMBStatus(Exception):
    def __init__(self, status):
        Exception.__init__(self, "SMB 0x%08X" % status)
        self.status = status


# ---------------------------------------------------------------- бэкенд
def _win(path):
    return "\\".join(p for p in _clean(path).split("/") if p)


class SMBBackend(Backend):
    name = "smb"

    def __init__(self, host, share, user, password, base="", port=445, domain="", timeout=30, log=None):
        self.c = SMBClient(host, port, share, user, password, domain, timeout)
        self.base = _clean(base)
        self.log = log or (lambda *a: None)
        self._ready = False
        self._glock = threading.RLock()

    def _p(self, path):
        parts = [x for x in (self.base, _clean(path)) if x]
        return "\\".join("/".join(parts).split("/")) if parts else ""

    def _ensure(self):
        with self._glock:
            if not self._ready:
                self.c.connect()
                self._ready = True

    def _run(self, fn):
        """Выполнить операцию; при обрыве связи - переподключиться один раз."""
        for attempt in (0, 1):
            self._ensure()
            try:
                return fn()
            except CloudError as e:
                if attempt == 0 and "потеряна связь" in e.text:
                    self._reset()
                    continue
                raise
            except SMBStatus as e:
                raise CloudError(err_text(e.status), e.status)
        raise CloudError("нет связи с сетевым диском")

    def _reset(self):
        with self._glock:
            self.c.close_conn()
            self._ready = False

    def check(self):
        self._reset()

        def f():
            fid, _e, _a = self.c.create(self._p(""), 0x00100081, 1, 0x1)
            self.c.close(fid)
        try:
            self._run(f)
        except CloudError as e:
            if e.code in NOT_FOUND:
                raise CloudError("папка внутри ресурса не найдена")
            raise

    def listdir(self, path):
        def f():
            try:
                fid, _e, _a = self.c.create(self._p(path), 0x00100081, 1, 0x1)
            except SMBStatus as e:
                if e.status in NOT_FOUND:
                    return None
                raise
            try:
                return sorted(self.c.list_dir(fid))
            finally:
                self.c.close(fid)
        return self._run(f)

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

    def mkdirs(self, path):
        cur = ""
        for part in _clean(path).split("/"):
            if not part:
                continue
            cur = (cur + "/" + part) if cur else part

            def f(cur=cur):
                try:
                    fid, _e, _a = self.c.create(self._p(cur), 0x00100080, 3, 0x1, 0x10)
                    self.c.close(fid)
                except SMBStatus as e:
                    if e.status != 0xC0000035:
                        raise
            self._run(f)

    def download(self, remote, local, progress=None, cancel=None):
        d = os.path.dirname(local)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        part = local + ".part"

        def f():
            fid, size, _a = self.c.create(self._p(remote), 0x00100081, 1, 0x40)
            try:
                have = os.path.getsize(part) if os.path.exists(part) else 0
                if have > size:
                    have = 0
                done = have
                with open(part, "ab" if have else "wb") as fo:
                    while done < size:
                        if cancel and cancel():
                            raise Cancelled()
                        buf = self.c.read(fid, done, min(CHUNK, size - done))
                        if not buf:
                            raise CloudError("сервер прервал передачу файла")
                        fo.write(buf)
                        done += len(buf)
                        if progress:
                            progress(done)
            finally:
                self.c.close(fid)
            os.replace(part, local)
        try:
            self._run(f)
        except OSError as e:
            if getattr(e, "errno", 0) in (28, 30, 122):
                raise CloudError("на устройстве не хватает места")
            raise

    def upload(self, local, remote, progress=None, cancel=None):
        parent = _clean(remote).rsplit("/", 1)[0] if "/" in _clean(remote) else ""
        if parent:
            self.mkdirs(parent)
        size = os.path.getsize(local)

        def f():
            fid, _e, _a = self.c.create(self._p(remote), 0x00120116, 5, 0x40)
            try:
                done = 0
                with open(local, "rb") as fi:
                    while True:
                        if cancel and cancel():
                            raise Cancelled()
                        buf = fi.read(CHUNK)
                        if not buf:
                            break
                        n = self.c.write(fid, done, buf)
                        done += n
                        if n != len(buf):
                            fi.seek(done)
                        if progress:
                            progress(done)
            finally:
                self.c.close(fid)
            return size
        self._run(f)

    def _del_one(self, path, is_dir):
        def f():
            try:
                fid, _e, _a = self.c.create(self._p(path), 0x00110080, 1, (0x1 if is_dir else 0x40) | 0x1000)
            except SMBStatus as e:
                if e.status in NOT_FOUND:
                    return "gone"
                if e.status == 0xC00000BA and not is_dir:
                    return "isdir"
                if e.status == 0xC0000103 and is_dir:
                    return "isfile"
                raise
            self.c.close(fid)
            return "ok"
        return self._run(f)

    def delete(self, remote):
        r = self._del_one(remote, False)
        if r != "isdir":
            return
        for n, isd, _sz in (self.listdir(remote) or []):
            if isd:
                self.delete(_clean(remote) + "/" + n)
            else:
                self._del_one(_clean(remote) + "/" + n, False)
        self._del_one(remote, True)
