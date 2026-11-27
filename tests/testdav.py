# -*- coding: utf-8 -*-
"""Минимальный WebDAV-сервер для тестов (Basic u:'p w')."""
import base64, http.server, os, shutil, threading, urllib.parse


def serve(DAV):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def fs(self):
            p = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            return os.path.join(DAV, *[x for x in p.split("/") if x])
        def auth(self):
            if self.headers.get("Authorization") != "Basic " + base64.b64encode(b"u:p w").decode():
                self.send_response(401); self.send_header("Content-Length", "0"); self.end_headers(); return False
            return True
        def body(self, code, data=b"", ct="application/xml"):
            self.send_response(code); self.send_header("Content-Length", str(len(data)))
            if data: self.send_header("Content-Type", ct)
            self.end_headers(); self.wfile.write(data)
        def do_PROPFIND(self):
            n = int(self.headers.get("Content-Length") or 0); self.rfile.read(n)
            if not self.auth(): return
            p = self.fs()
            if not os.path.exists(p): return self.body(404)
            def ent(href, path):
                isd = os.path.isdir(path)
                rt = "<d:resourcetype><d:collection/></d:resourcetype>" if isd else "<d:resourcetype/>"
                ln = "" if isd else "<d:getcontentlength>%d</d:getcontentlength>" % os.path.getsize(path)
                return "<d:response><d:href>%s</d:href><d:propstat><d:prop>%s%s</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>" % (urllib.parse.quote(href), rt, ln)
            me = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            x = ent(me, p)
            if os.path.isdir(p) and self.headers.get("Depth") != "0":
                for f in sorted(os.listdir(p)): x += ent(me.rstrip("/") + "/" + f, os.path.join(p, f))
            self.body(207, ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">%s</d:multistatus>' % x).encode())
        def do_GET(self):
            if not self.auth(): return
            p = self.fs()
            if not os.path.isfile(p): return self.body(404)
            d = open(p, "rb").read(); rg = self.headers.get("Range"); st = 200
            if rg: s = int(rg.split("=")[1].split("-")[0]); d = d[s:]; st = 206
            self.body(st, d, "application/octet-stream")
        def do_PUT(self):
            n = int(self.headers.get("Content-Length") or 0); data = self.rfile.read(n)
            if not self.auth(): return
            p = self.fs()
            if not os.path.isdir(os.path.dirname(p)): return self.body(409)
            open(p, "wb").write(data); self.body(201)
        def do_MKCOL(self):
            if not self.auth(): return
            p = self.fs()
            if os.path.exists(p): return self.body(405)
            os.makedirs(p); self.body(201)
        def do_DELETE(self):
            if not self.auth(): return
            p = self.fs()
            if os.path.isdir(p): shutil.rmtree(p)
            elif os.path.exists(p): os.remove(p)
            else: return self.body(404)
            self.body(204)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
