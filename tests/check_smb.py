import os, sys, tempfile, struct, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "romsync"))
from rsapp import smb, config, cloud
from testsmb import SMBServer
# --- известные ответы
for s, h in ((b"", "31d6cfe0d16ae931b73c59d7e0c089c0"), (b"abc", "a448017aaf21d8525fc10ae87aa6729d"),
             (b"message digest", "d9130a8164549fe818874806e1c7014b"),
             (b"12345678901234567890123456789012345678901234567890123456789012345678901234567890", "e33b4ddc9c38f2199c3e7b164fcc0536")):
    assert smb.md4(s).hex() == h, (s, smb.md4(s).hex())
assert smb.ntowf_v2("Password", "User", "Domain").hex() == "0c868a403bfd7a93a3001ef22ef02e3f"
ti = struct.pack("<HH", 2, 12) + "Domain".encode("utf-16-le") + struct.pack("<HH", 1, 12) + "Server".encode("utf-16-le") + b"\0" * 4
auth, sk = smb.ntlm_authenticate("User", "Passwörd" if False else "Password", "Domain", "COMPUTER", 0xe2888215, bytes.fromhex("0123456789abcdef"), ti,
                                 client_chal=b"\xaa" * 8, now=-11644473600)
assert sk.hex() == "8de40ccadbc14a82f15cb0ad0de95ca3", sk.hex()
assert b"\x68\xcd\x0a\xb8\x51\xe5\x1c\x96\xaa\xbc\x92\x7b\xeb\xef\x6a\x1c" in auth
print("vectors OK (MD4, NTOWFv2, MS-NLMP NTLMv2 session key/proof)")

for sign in (True, False):
    T = tempfile.mkdtemp(); R = os.path.join(T, "srv"); os.makedirs(R + "/gba_dir/GameROMs/gba"); os.makedirs(R + "/gba_dir/GameROMs/scummvm/Monkey")
    B = R + "/gba_dir/GameROMs"
    for i in range(7): open(B + "/gba/g%d.gba" % i, "wb").write(os.urandom(1000 + i))
    open(B + "/gba/Big Game.gba", "wb").write(os.urandom(300000))
    open(B + "/scummvm/Monkey/x.dat", "wb").write(b"1" * 77)
    s = SMBServer(R, "roms", sign=sign)
    app = os.path.join(T, "app"); os.makedirs(app); c = config.Config(app)
    vals = {"type": "smb", "url": "smb://127.0.0.1:%d/roms/gba_dir" % s.port, "user": "WG\\bob", "password": "pa ss"}
    be, name = c.make_backend(vals); be.check()
    print("sign", sign, name, be.listdir("GameROMs"))
    files = be.walk_files("GameROMs", max_depth=4)
    assert len(files) == 9 and files["gba/Big Game.gba"] == 300000, files
    assert be.listdir("GameROMs/nope") is None
    be.download("GameROMs/gba/Big Game.gba", T + "/d.gba")
    assert open(T + "/d.gba", "rb").read() == open(B + "/gba/Big Game.gba", "rb").read()
    open(T + "/u.bin", "wb").write(os.urandom(200001)); be.upload(T + "/u.bin", "GameROMs/new/deep/u.bin")
    assert open(B + "/new/deep/u.bin", "rb").read() == open(T + "/u.bin", "rb").read()
    be.upload(T + "/u.bin", "GameROMs/new/deep/u.bin")      # перезапись
    be.delete("GameROMs/scummvm/Monkey"); assert not os.path.exists(B + "/scummvm/Monkey")
    be.delete("GameROMs/new"); assert not os.path.exists(B + "/new")
    be.delete("GameROMs/gba/g0.gba"); assert not os.path.exists(B + "/gba/g0.gba")
    be.delete("GameROMs/gba/g0.gba")        # повтор - не ошибка
    for bad, exp in ((dict(vals, password="wrong"), "пароль"), (dict(vals, user="WG\\nobody"), "пользовател"),
                     (dict(vals, url="smb://127.0.0.1:%d/other" % s.port), "ресурс")):
        try: c.make_backend(bad)[0].check(); raise SystemExit("accepted bad " + str(bad))
        except cloud.CloudError as e:
            print("  ", e.text); assert exp in e.text
    assert s.bad_sigs == 0, s.bad_sigs
    assert not [l for l in s.log if l.startswith("ERR")], s.log
    s.stop()
print("SMB OK")
