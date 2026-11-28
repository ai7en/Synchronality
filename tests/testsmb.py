# -*- coding: utf-8 -*-
"""Мини SMB2-сервер для проверок: NTLMv2 (проверка пароля), подпись, create/close/read/write/query_dir, delete-on-close.
Написан независимо от клиента по MS-SMB2 (разбор запросов по смещениям из спецификации)."""
import hashlib, hmac, os, socket, struct, threading, time, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "romsync"))
from rsapp.smb import md4


def _hdr(cmd, status, mid, tid, sid, flags=1, credit=1):
    return struct.pack("<4sHHIHHIIQIIQ16s", b"\xfeSMB", 64, 0, status, cmd, credit, flags, 0, mid, 0, tid, sid, b"\0" * 16)


class SMBServer(object):
    def __init__(self, root, share="roms", users=None, sign=True, domain="WG"):
        self.root, self.share, self.sign, self.domain = root, share, sign, domain
        self.users = users or {"bob": "pa ss"}
        self.log = []
        self.sock = socket.socket(); self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0)); self.sock.listen(8); self.port = self.sock.getsockname()[1]
        self.bad_sigs = 0
        threading.Thread(target=self._accept, daemon=True).start()

    def stop(self):
        self.sock.close()

    def _accept(self):
        while True:
            try: c, _ = self.sock.accept()
            except OSError: return
            threading.Thread(target=self._conn, args=(c,), daemon=True).start()

    def _path(self, name):
        parts = [p for p in name.split("\\") if p]
        assert ".." not in parts
        return os.path.join(self.root, *parts)

    def _conn(self, c):
        def rx(n):
            b = b""
            while len(b) < n:
                x = c.recv(n - len(b))
                if not x: raise EOFError
                b += x
            return b
        st = {"key": None, "sid": 0, "tid": 0, "chal": None, "tinfo": None, "files": {}, "next": 1, "signed": False, "dirpos": {}}
        try:
            while True:
                h = rx(4); n = struct.unpack(">I", b"\0" + h[1:])[0]; m = rx(n)
                (proto, ss, cc, status, cmd, credit, flags, nxt, mid, pid, tid, sid, sig) = struct.unpack("<4sHHIHHIIQIIQ16s", m[:64])
                if flags & 8 and st["key"]:
                    z = m[:48] + b"\0" * 16 + m[64:]
                    if hmac.new(st["key"], z, hashlib.sha256).digest()[:16] != sig:
                        self.bad_sigs += 1
                        self._send(c, st, _hdr(cmd, 0xC0000022, mid, tid, sid) + b"\0" * 9, False); continue
                elif st["signed"] and cmd not in (0, 1):
                    self.bad_sigs += 1
                    self._send(c, st, _hdr(cmd, 0xC0000022, mid, tid, sid) + b"\0" * 9, False); continue
                body = m[64:]
                try:
                    status_out, resp = self._handle(cmd, m, body, st)
                except Exception as e:
                    self.log.append("ERR %r" % (e,)); status_out, resp = 0xC00000BB, b"\x09\0\0\0\0\0\0\0\0"
                signed = st["signed"] and cmd != 1 or (cmd == 1 and False)
                if cmd == 1 and status_out == 0 and st["signed"]:
                    signed = False          # ответ на последний session setup не подписан
                self._send(c, st, _hdr(cmd, status_out, mid, st["tid"] if cmd == 3 and status_out == 0 else tid,
                                       st["sid"] or sid, 1 | (8 if signed else 0)) + resp, signed)
        except (EOFError, OSError):
            pass
        finally:
            c.close()

    def _send(self, c, st, msg, signed):
        if signed:
            sig = hmac.new(st["key"], msg, hashlib.sha256).digest()[:16]
            msg = msg[:48] + sig + msg[64:]
        c.sendall(b"\0" + struct.pack(">I", len(msg))[1:] + msg)

    def _handle(self, cmd, m, b, st):
        if cmd == 0:        # NEGOTIATE
            sec = 3 if self.sign else 1
            body = struct.pack("<HHHH16sIIIIQQHHI", 65, sec, 0x0210, 0, b"S" * 16, 0, 65536, 8388608, 65536, 0, 0, 128, 0, 0)
            return 0, body
        if cmd == 1:        # SESSION_SETUP
            off, ln = struct.unpack("<HH", b[12:16]); sec = m[off:off + ln]
            i = sec.find(b"NTLMSSP\0")
            msgt = struct.unpack("<I", sec[i + 8:i + 12])[0]
            if msgt == 1:
                ts = struct.pack("<Q", (int(time.time()) + 11644473600) * 10000000)
                tinfo = struct.pack("<HH", 2, 12) + "TESTWG".encode("utf-16-le") + struct.pack("<HH", 7, 8) + ts + struct.pack("<HH", 0, 0)
                st["chal"] = os.urandom(8); st["tinfo"] = tinfo
                tm = b"NTLMSSP\0" + struct.pack("<IHHIIHHIHHI", 2, 0, 0, 48, 0xE2898215 & ~0x40000000, 0, 0, 0, 0, 0, 0)
                tm = b"NTLMSSP\0" + struct.pack("<I", 2) + struct.pack("<HHI", 0, 0, 56) + struct.pack("<I", 0xE2888215 & ~0x40000000) + st["chal"] + b"\0" * 8 + struct.pack("<HHI", len(tinfo), len(tinfo), 56) + b"\0" * 0
                tm = tm[:48] + b"\0" * 8 + tinfo if len(tm) < 56 else tm
                # собираем честно по MS-NLMP: 8 sig, 4 type, 8 target name, 4 flags, 8 chal, 8 reserved, 8 target info, [8 version]
                tm = b"NTLMSSP\0" + struct.pack("<I", 2) + struct.pack("<HHI", 0, 0, 56) + struct.pack("<I", 0xE2888215 & ~0x40000000) \
                    + st["chal"] + b"\0" * 8 + struct.pack("<HHI", len(tinfo), len(tinfo), 56) + b"\0" * 8 + tinfo
                tm = tm  # offset 56 = после 8-байтной версии
                token = self._neg_resp(tm)
                st["sid"] = 0x1122334455
                return 0xC0000016, struct.pack("<HHHH", 9, 0, 72, len(token)) + token
            nt_len, _, nt_off = struct.unpack("<HHI", sec[i + 20:i + 28])
            dl, _, do = struct.unpack("<HHI", sec[i + 28:i + 36])
            ul, _, uo = struct.unpack("<HHI", sec[i + 36:i + 44])
            nt = sec[i + nt_off:i + nt_off + nt_len]
            dom = sec[i + do:i + do + dl].decode("utf-16-le"); usr = sec[i + uo:i + uo + ul].decode("utf-16-le")
            if usr == "guest" and "guest" in self.users and self.users["guest"] == "":
                st["key"] = None; self.log.append("guest")
                return 0, struct.pack("<HHHH", 9, 1, 0, 0)
            pw = self.users.get(usr)
            if pw is None:
                return 0xC0000064, b"\x09\0\0\0\0\0\0\0\0"
            key = hmac.new(md4(pw.encode("utf-16-le")), (usr.upper() + dom).encode("utf-16-le"), hashlib.md5).digest()
            proof, temp = nt[:16], nt[16:]
            if hmac.new(key, st["chal"] + temp, hashlib.md5).digest() != proof:
                return 0xC000006D, b"\x09\0\0\0\0\0\0\0\0"
            st["key"] = hmac.new(key, proof, hashlib.md5).digest()
            st["signed"] = self.sign
            self.log.append("auth %s/%s" % (dom, usr))
            return 0, struct.pack("<HHHH", 9, 0, 0, 0)
        if cmd == 3:        # TREE_CONNECT
            po, pl = struct.unpack("<HH", b[4:8]); path = m[po:po + pl].decode("utf-16-le")
            if path.split("\\")[-1].lower() != self.share.lower():
                return 0xC00000CC, b"\x09\0\0\0\0\0\0\0\0"
            st["tid"] = 7
            return 0, struct.pack("<HBBIII", 16, 1, 0, 0, 0, 0x1F01FF)
        if cmd == 5:        # CREATE
            access, attrs, share, disp, opts = struct.unpack("<IIIII", b[24:44])
            no, nl = struct.unpack("<HH", b[44:48]); name = m[no:no + nl].decode("utf-16-le")
            p = self._path(name)
            isdir_req, nondir = bool(opts & 1), bool(opts & 0x40)
            exists = os.path.exists(p)
            if disp == 1 and not exists: return 0xC0000034, b"\x09\0\0\0\0\0\0\0\0"
            if disp == 2 and exists: return 0xC0000035, b"\x09\0\0\0\0\0\0\0\0"
            if exists and os.path.isdir(p) and nondir: return 0xC00000BA, b"\x09\0\0\0\0\0\0\0\0"
            if exists and os.path.isfile(p) and isdir_req: return 0xC0000103, b"\x09\0\0\0\0\0\0\0\0"
            if not exists:
                if not os.path.isdir(os.path.dirname(p)): return 0xC000003A, b"\x09\0\0\0\0\0\0\0\0"
                if isdir_req: os.mkdir(p)
                else: open(p, "wb").close()
            elif disp in (4, 5) and os.path.isfile(p):
                open(p, "wb").close()
            fid = st["next"]; st["next"] += 1
            st["files"][fid] = {"path": p, "del": bool(opts & 0x1000), "dir": os.path.isdir(p)}
            isd = os.path.isdir(p); size = 0 if isd else os.path.getsize(p)
            fidb = struct.pack("<QQ", fid, fid)
            body = struct.pack("<HBBIQQQQQQIIs", 89, 0, 0, 1, 0, 0, 0, 0, size, size, 0x10 if isd else 0x80, 0, b"") [:-1]
            body = struct.pack("<HBBI", 89, 0, 0, 1) + struct.pack("<QQQQQQ", 0, 0, 0, 0, size, size) + struct.pack("<II", 0x10 if isd else 0x80, 0) + fidb + struct.pack("<II", 0, 0)
            return 0, body
        fidb = None
        if cmd in (6, 8, 9, 14):
            fo = {6: 8, 8: 16, 9: 16, 14: 8}[cmd]
            fidb = struct.unpack("<Q", b[fo:fo + 8])[0]
            f = st["files"].get(fidb)
            if f is None: return 0xC0000008, b"\x09\0\0\0\0\0\0\0\0"
        if cmd == 6:        # CLOSE
            f = st["files"].pop(fidb)
            if f["del"]:
                try:
                    if f["dir"]: os.rmdir(f["path"])
                    else: os.remove(f["path"])
                except OSError:
                    return 0xC0000101, b"\x09\0\0\0\0\0\0\0\0"
            return 0, struct.pack("<HHIQQQQQQI", 60, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        if cmd == 8:        # READ
            length, offset = struct.unpack("<IQ", b[4:16])
            assert length <= 65536
            with open(f["path"], "rb") as fh:
                fh.seek(offset); data = fh.read(length)
            if not data: return 0xC0000011, b"\x09\0\0\0\0\0\0\0\0"
            return 0, struct.pack("<HBBIII", 17, 0x50, 0, len(data), 0, 0) + data
        if cmd == 9:        # WRITE
            doff, length, offset = struct.unpack("<HIQ", b[2:16])
            with open(f["path"], "r+b") as fh:
                fh.seek(offset); fh.write(m[doff:doff + length])
            return 0, struct.pack("<HHIIHH", 17, 0, length, 0, 0, 0)
        if cmd == 14:       # QUERY_DIRECTORY
            cls, qflags = b[2], b[3]
            if qflags & 1: f["pos"] = 0
            names = [".", ".."] + sorted(os.listdir(f["path"]))
            if f.get("pos", 0) >= len(names): return 0x80000006, b"\x09\0\0\0\0\0\0\0\0"
            assert cls == 1
            ents = []
            for n in names[f["pos"]:f["pos"] + 3]:    # маленькими порциями, чтобы проверить продолжение
                p = os.path.join(f["path"], n); isd = os.path.isdir(p)
                nm = n.encode("utf-16-le"); size = 0 if isd else os.path.getsize(p)
                e = struct.pack("<IIQQQQQQII", 0, 0, 0, 0, 0, 0, size, size, 0x10 if isd else 0x80, len(nm)) + nm
                e += b"\0" * ((8 - len(e) % 8) % 8)
                ents.append(e)
            f["pos"] += len(ents)
            out = b""
            for k, e in enumerate(ents):
                if k < len(ents) - 1: e = struct.pack("<I", len(e)) + e[4:]
                out += e
            return 0, struct.pack("<HHI", 9, 72, len(out)) + out
        return 0xC00000BB, b"\x09\0\0\0\0\0\0\0\0"

    @staticmethod
    def _neg_resp(tok):
        def der(tag, c):
            n = len(c)
            lb = bytes([n]) if n < 128 else (b"\x81" + bytes([n]) if n < 256 else b"\x82" + struct.pack(">H", n))
            return bytes([tag]) + lb + c
        return der(0xA1, der(0x30, der(0xA0, der(0x0A, b"\x01")) + der(0xA2, der(0x04, tok))))
