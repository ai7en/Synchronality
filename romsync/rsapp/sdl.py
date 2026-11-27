# -*- coding: utf-8 -*-
"""Минимальная обвязка SDL2 через ctypes (без PySDL2/pygame) и отрисовка текста растровым шрифтом."""
import ctypes as C
import glob
import json
import os
import zlib

INIT_VIDEO, INIT_JOYSTICK, INIT_GC = 0x20, 0x200, 0x2000
WIN_FULLSCREEN_DESKTOP, WIN_SHOWN = 0x1001, 0x4
R_SOFTWARE, R_ACCEL, R_VSYNC = 1, 2, 4
BLEND_NONE, BLEND_BLEND = 0, 1
PF_RGBA32 = 0x16762004          # SDL_PIXELFORMAT_ABGR8888: байты R,G,B,A
EV_QUIT, EV_KEYDOWN, EV_CBTN, EV_CAXIS, EV_CADDED = 0x100, 0x300, 0x650, 0x600, 0x653

K = {13: "ok", 27: "back", 8: "back", 0x40000052: "up", 0x40000051: "down", 0x40000050: "left",
     0x4000004F: "right", 0x4000004B: "l", 0x4000004E: "r", ord("x"): "x", ord("y"): "y", 9: "start",
     0x4000003A: "start", 32: "ok", ord("a"): "ok", ord("b"): "back", 0x4000004A: "l", 0x4000004D: "r",
     0x40000058: "ok", ord("s"): "select", ord("q"): "l", ord("e"): "r"}
B = {0: "ok", 1: "back", 2: "x", 3: "y", 4: "select", 6: "start", 9: "l", 10: "r",
     11: "up", 12: "down", 13: "left", 14: "right"}


class Rect(C.Structure):
    _fields_ = [("x", C.c_int), ("y", C.c_int), ("w", C.c_int), ("h", C.c_int)]


class KeySym(C.Structure):
    _fields_ = [("scancode", C.c_int), ("sym", C.c_int32), ("mod", C.c_uint16), ("unused", C.c_uint32)]


class KeyEv(C.Structure):
    _fields_ = [("type", C.c_uint32), ("ts", C.c_uint32), ("win", C.c_uint32), ("state", C.c_uint8),
                ("repeat", C.c_uint8), ("p2", C.c_uint8), ("p3", C.c_uint8), ("keysym", KeySym)]


class CBtnEv(C.Structure):
    _fields_ = [("type", C.c_uint32), ("ts", C.c_uint32), ("which", C.c_int32), ("button", C.c_uint8),
                ("state", C.c_uint8)]


class CAxisEv(C.Structure):
    _fields_ = [("type", C.c_uint32), ("ts", C.c_uint32), ("which", C.c_int32), ("axis", C.c_uint8),
                ("p1", C.c_uint8), ("p2", C.c_uint8), ("p3", C.c_uint8), ("value", C.c_int16)]


class Event(C.Union):
    _fields_ = [("type", C.c_uint32), ("key", KeyEv), ("cbutton", CBtnEv), ("caxis", CAxisEv),
                ("pad", C.c_uint8 * 64)]


def _find_lib():
    names = [os.environ.get("ROMSYNC_SDL2")]
    dirs = [d for d in os.environ.get("LD_LIBRARY_PATH", "").split(":") if d]
    dirs += ["/usr/lib", "/usr/lib64", "/usr/lib32", "/usr/lib/aarch64-linux-gnu", "/usr/lib/arm-linux-gnueabihf",
             "/usr/local/lib", "/lib", "/usr/lib/x86_64-linux-gnu", "/opt/lib"]
    for d in dirs:
        for pat in ("libSDL2-2.0.so*", "libSDL2.so*"):
            names += sorted(glob.glob(os.path.join(d, pat)))
    names += ["libSDL2-2.0.so.0", "libSDL2.so"]
    err = None
    for n in names:
        if not n:
            continue
        try:
            return C.CDLL(n)
        except OSError as e:
            err = e
    raise RuntimeError("не найдена библиотека SDL2: %s" % err)


class SDL(object):
    def __init__(self):
        self.l = l = _find_lib()
        P = C.c_void_p
        def f(name, res, *args):
            fn = getattr(l, name)
            fn.restype = res
            fn.argtypes = list(args)
            return fn
        self.Init = f("SDL_Init", C.c_int, C.c_uint32)
        self.Quit = f("SDL_Quit", None)
        self.GetError = f("SDL_GetError", C.c_char_p)
        self.SetHint = f("SDL_SetHint", C.c_int, C.c_char_p, C.c_char_p)
        self.CreateWindow = f("SDL_CreateWindow", P, C.c_char_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_uint32)
        self.CreateRenderer = f("SDL_CreateRenderer", P, P, C.c_int, C.c_uint32)
        self.SetLogical = f("SDL_RenderSetLogicalSize", C.c_int, P, C.c_int, C.c_int)
        self.SetColor = f("SDL_SetRenderDrawColor", C.c_int, P, C.c_uint8, C.c_uint8, C.c_uint8, C.c_uint8)
        self.SetBlend = f("SDL_SetRenderDrawBlendMode", C.c_int, P, C.c_int)
        self.Clear = f("SDL_RenderClear", C.c_int, P)
        self.Fill = f("SDL_RenderFillRect", C.c_int, P, C.POINTER(Rect))
        self.Copy = f("SDL_RenderCopy", C.c_int, P, P, C.POINTER(Rect), C.POINTER(Rect))
        self.Present = f("SDL_RenderPresent", None, P)
        self.SetClip = f("SDL_RenderSetClipRect", C.c_int, P, C.POINTER(Rect))
        self.ReadPixels = f("SDL_RenderReadPixels", C.c_int, P, C.POINTER(Rect), C.c_uint32, P, C.c_int)
        self.SurfFrom = f("SDL_CreateRGBSurfaceWithFormatFrom", P, P, C.c_int, C.c_int, C.c_int, C.c_int, C.c_uint32)
        self.TexFromSurf = f("SDL_CreateTextureFromSurface", P, P, P)
        self.FreeSurf = f("SDL_FreeSurface", None, P)
        self.TexColor = f("SDL_SetTextureColorMod", C.c_int, P, C.c_uint8, C.c_uint8, C.c_uint8)
        self.TexAlpha = f("SDL_SetTextureAlphaMod", C.c_int, P, C.c_uint8)
        self.TexBlend = f("SDL_SetTextureBlendMode", C.c_int, P, C.c_int)
        self.WaitEvent = f("SDL_WaitEventTimeout", C.c_int, C.POINTER(Event), C.c_int)
        self.Poll = f("SDL_PollEvent", C.c_int, C.POINTER(Event))
        self.Push = f("SDL_PushEvent", C.c_int, C.POINTER(Event))
        self.ShowCursor = f("SDL_ShowCursor", C.c_int, C.c_int)
        self.NumJoy = f("SDL_NumJoysticks", C.c_int)
        self.IsGC = f("SDL_IsGameController", C.c_int, C.c_int)
        self.GCOpen = f("SDL_GameControllerOpen", P, C.c_int)
        self.DestroyWin = f("SDL_DestroyWindow", None, P)
        self.DestroyRen = f("SDL_DestroyRenderer", None, P)
        self.Delay = f("SDL_Delay", None, C.c_uint32)
        self.win = self.ren = None
        self.W, self.H = 640, 480
        self.pads = []

    def open(self, use_pads, w=640, h=480):
        flags = INIT_VIDEO | (INIT_JOYSTICK | INIT_GC if use_pads else 0)
        if self.Init(flags) != 0:
            raise RuntimeError("SDL_Init: %s" % self.GetError().decode())
        self.SetHint(b"SDL_RENDER_SCALE_QUALITY", b"0")
        fs = 0 if os.environ.get("ROMSYNC_WINDOWED") else WIN_FULLSCREEN_DESKTOP
        self.win = self.CreateWindow(b"Rom Sync", 0x1FFF0000, 0x1FFF0000, w, h, WIN_SHOWN | fs)
        if not self.win:
            raise RuntimeError("SDL_CreateWindow: %s" % self.GetError().decode())
        self.ren = None
        for fl in ((R_ACCEL | R_VSYNC, R_ACCEL, R_SOFTWARE) if not os.environ.get("ROMSYNC_SOFTWARE") else (R_SOFTWARE,)):
            self.ren = self.CreateRenderer(self.win, -1, fl)
            if self.ren:
                break
        if not self.ren:
            raise RuntimeError("SDL_CreateRenderer: %s" % self.GetError().decode())
        self.SetLogical(self.ren, w, h)
        self.W, self.H = w, h
        self.ShowCursor(0)
        self.SetBlend(self.ren, BLEND_BLEND)
        if use_pads:
            for i in range(self.NumJoy()):
                if self.IsGC(i):
                    p = self.GCOpen(i)
                    if p:
                        self.pads.append(p)

    def close(self):
        try:
            if self.ren:
                self.DestroyRen(self.ren)
            if self.win:
                self.DestroyWin(self.win)
        finally:
            self.Quit()

    # ---- события -> действия
    def translate(self, ev, swap_ab=False):
        """-> (действие, повтор) или None."""
        t = ev.type
        act = None
        rep = False
        if t == EV_QUIT:
            return ("quit", False)
        if t == EV_KEYDOWN:
            act = K.get(ev.key.keysym.sym)
            rep = bool(ev.key.repeat)
        elif t == EV_CBTN and ev.cbutton.state:
            act = B.get(ev.cbutton.button)
        elif t == EV_CAXIS:
            a, v = ev.caxis.axis, ev.caxis.value
            if a in (0, 1) and abs(v) > 20000:
                act = ("left" if v < 0 else "right") if a == 0 else ("up" if v < 0 else "down")
        if swap_ab and act in ("ok", "back"):
            act = "back" if act == "ok" else "ok"
        if act is None:
            return None
        if rep and act not in ("up", "down", "left", "right", "l", "r"):
            return None
        return (act, rep)

    def screenshot(self, path):
        buf = (C.c_uint8 * (self.W * self.H * 4))()
        self.ReadPixels(self.ren, None, PF_RGBA32, buf, self.W * 4)
        return bytes(buf)


class Font(object):
    """Растровый шрифт: атлас RGBA + метрики (см. dev/make_font.py)."""

    def __init__(self, sdl, assets):
        self.s = sdl
        meta = json.load(open(os.path.join(assets, "font.json")))
        self.size = meta.pop("size")
        self.m = meta
        raw = zlib.decompress(open(os.path.join(assets, "font.z"), "rb").read())
        self._raw = C.create_string_buffer(raw, len(raw))
        W, H = self.size
        surf = sdl.SurfFrom(C.addressof(self._raw), W, H, 32, W * 4, PF_RGBA32)
        self.tex = sdl.TexFromSurf(sdl.ren, surf)
        sdl.FreeSurf(surf)
        sdl.TexBlend(self.tex, BLEND_BLEND)
        self._cache = {}

    def height(self, f):
        return self.m[f]["h"]

    def width(self, text, f):
        g = self.m[f]["g"]
        return sum(g.get(str(ord(c)), g["63"])[6] for c in text)

    def fit(self, text, f, maxw):
        if self.width(text, f) <= maxw:
            return text
        while text and self.width(text + "…", f) > maxw:
            text = text[:-1]
        return text + "…"

    def draw(self, x, y, text, f, color=(255, 255, 255), alpha=255):
        s = self.s
        m = self.m[f]
        g = m["g"]
        s.TexColor(self.tex, color[0], color[1], color[2])
        s.TexAlpha(self.tex, alpha)
        base = y + m["asc"]
        src, dst = Rect(), Rect()
        for ch in text:
            e = g.get(str(ord(ch)))
            if e is None:
                e = g["63"]
            gx, gy, w, h, xo, yo, adv = e
            if ch != " ":
                src.x, src.y, src.w, src.h = gx, gy, w, h
                dst.x, dst.y, dst.w, dst.h = x + xo, base + yo, w, h
                s.Copy(s.ren, self.tex, C.byref(src), C.byref(dst))
            x += adv
        return x
