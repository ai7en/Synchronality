# -*- coding: utf-8 -*-
"""Мини FTP-сервер для проверок (один поток на соединение)."""
import os, socket, threading, time


class FTPServer(object):
    def __init__(self, root, user="u", password="p w", mlsd=True):
        self.root, self.user, self.password, self.mlsd = root, user, password, mlsd
        self.sock = socket.socket(); self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0)); self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.fails_auth = 0
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def stop(self):
        self.sock.close()

    def _real(self, cwd, arg):
        p = arg if arg.startswith("/") else cwd.rstrip("/") + "/" + arg
        parts = []
        for x in p.split("/"):
            if x in ("", "."):
                continue
            if x == "..":
                if parts: parts.pop()
            else:
                parts.append(x)
        return "/" + "/".join(parts), os.path.join(self.root, *parts)

    def _serve(self, c):
        f = c.makefile("rwb", buffering=0)
        def send(s): f.write((s + "\r\n").encode("utf-8"))
        send("220 test")
        cwd, user_ok, authed, pasv, rest, uname = "/", False, False, None, 0, ""
        while True:
            line = f.readline()
            if not line: break
            line = line.decode("utf-8").rstrip("\r\n")
            cmd, _, arg = line.partition(" ")
            cmd = cmd.upper()
            if cmd == "USER":
                uname = arg; send("331 pass")
            elif cmd == "PASS":
                if uname == self.user and arg == self.password:
                    authed = True; send("230 ok")
                else:
                    self.fails_auth += 1; send("530 bad login")
            elif not authed:
                send("530 login first")
            elif cmd == "OPTS": send("200 ok")
            elif cmd == "TYPE": send("200 ok")
            elif cmd == "PWD": send('257 "%s"' % cwd)
            elif cmd == "CWD":
                v, r = self._real(cwd, arg)
                if os.path.isdir(r): cwd = v; send("250 ok")
                else: send("550 no dir")
            elif cmd == "PASV":
                if pasv: pasv.close()
                pasv = socket.socket(); pasv.bind(("127.0.0.1", 0)); pasv.listen(1)
                p = pasv.getsockname()[1]
                send("227 Entering Passive Mode (127,0,0,1,%d,%d)" % (p >> 8, p & 255))
            elif cmd == "REST":
                rest = int(arg); send("350 ok")
            elif cmd == "SIZE":
                v, r = self._real(cwd, arg)
                if os.path.isfile(r): send("213 %d" % os.path.getsize(r))
                else: send("550 no file")
            elif cmd in ("LIST", "MLSD", "NLST"):
                if cmd == "MLSD" and not self.mlsd:
                    send("500 unknown"); continue
                v, r = self._real(cwd, arg if arg and not arg.startswith("-") else "")
                if not os.path.isdir(r):
                    send("550 no dir"); continue
                send("150 here"); d, _ = pasv.accept(); pasv.close(); pasv = None
                out = []
                for n in sorted(os.listdir(r)):
                    p = os.path.join(r, n); isd = os.path.isdir(p)
                    if cmd == "MLSD":
                        out.append("type=%s;size=%d;modify=20240101000000; %s" % ("dir" if isd else "file", 0 if isd else os.path.getsize(p), n))
                    else:
                        out.append("%srwxr-xr-x 1 u g %d Jan  1 12:00 %s" % ("d" if isd else "-", 4096 if isd else os.path.getsize(p), n))
                d.sendall(("\r\n".join(out) + "\r\n").encode("utf-8") if out else b""); d.close(); send("226 done")
            elif cmd == "RETR":
                v, r = self._real(cwd, arg)
                if not os.path.isfile(r): send("550 no file"); continue
                send("150 go"); d, _ = pasv.accept(); pasv.close(); pasv = None
                with open(r, "rb") as fh:
                    fh.seek(rest); rest = 0
                    while True:
                        b = fh.read(65536)
                        if not b: break
                        try: d.sendall(b)
                        except OSError: break
                d.close(); send("226 done")
            elif cmd == "STOR":
                v, r = self._real(cwd, arg)
                send("150 go"); d, _ = pasv.accept(); pasv.close(); pasv = None
                with open(r, "wb") as fh:
                    while True:
                        b = d.recv(65536)
                        if not b: break
                        fh.write(b)
                d.close(); send("226 done")
            elif cmd == "DELE":
                v, r = self._real(cwd, arg)
                try: os.remove(r); send("250 ok")
                except OSError: send("550 fail")
            elif cmd == "MKD":
                v, r = self._real(cwd, arg)
                try: os.mkdir(r); send('257 "%s"' % v)
                except OSError: send("550 fail")
            elif cmd == "RMD":
                v, r = self._real(cwd, arg)
                try: os.rmdir(r); send("250 ok")
                except OSError: send("550 fail")
            elif cmd == "QUIT":
                send("221 bye"); break
            else:
                send("502 not implemented")
        c.close()
