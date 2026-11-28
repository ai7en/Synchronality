import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "romsync"))
from testftp import FTPServer
from rsapp import config, cloud
for mlsd in (True, False):
    T = tempfile.mkdtemp(); R = os.path.join(T, "srv"); os.makedirs(R + "/GameROMs/gba"); os.makedirs(R + "/GameROMs/scummvm/Monkey")
    open(R + "/GameROMs/gba/A b.gba", "wb").write(os.urandom(500000))
    open(R + "/GameROMs/scummvm/Monkey/x.dat", "wb").write(b"1" * 77)
    s = FTPServer(R, mlsd=mlsd)
    app = os.path.join(T, "app"); os.makedirs(app); c = config.Config(app)
    vals = {"type": "ftp", "url": "ftp://127.0.0.1:%d/" % s.port, "user": "u", "password": "p w"}
    be, name = c.make_backend(vals); be.check()
    print("mlsd", mlsd, name, sorted(be.listdir("GameROMs")), be.listdir("GameROMs/gba"))
    assert [e[0] for e in be.listdir("GameROMs/gba")] == ["A b.gba"] and be.listdir("GameROMs/gba")[0][2] == 500000 if len(be.listdir("GameROMs/gba")[0]) > 2 else True
    files = list(be.walk_files("GameROMs", max_depth=4)); print(files)
    seen = []; be.download("GameROMs/gba/A b.gba", T + "/dl.gba", progress=lambda n: seen.append(n))
    assert open(T + "/dl.gba", "rb").read() == open(R + "/GameROMs/gba/A b.gba", "rb").read()
    open(T + "/up.bin", "wb").write(os.urandom(123456)); be.upload(T + "/up.bin", "GameROMs/new/deep/up.bin")
    assert open(R + "/GameROMs/new/deep/up.bin", "rb").read() == open(T + "/up.bin", "rb").read()
    be.delete("GameROMs/scummvm/Monkey"); assert not os.path.exists(R + "/GameROMs/scummvm/Monkey")
    be.delete("GameROMs/new"); assert not os.path.exists(R + "/GameROMs/new")
    try:
        c.make_backend(dict(vals, password="bad"))[0].check(); raise SystemExit("bad password accepted")
    except cloud.CloudError as e: print("wrong pw ->", e.text)
    s.stop()
print("FTP OK")
