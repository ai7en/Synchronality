# -*- coding: utf-8 -*-
"""Игры: разбор списка файлов системы на игры и сравнение устройства с облаком."""
import os

MEDIA_DIRS = {"images", "media", "videos", "manuals", "bezels", "covers", "backcovers", "3dboxes", "fanart",
              "marquees", "miximages", "miximages_v2", "physicalmedia", "screenshots", "thumbnails",
              "titlescreens", "wheel", "boxart", "snaps", "downloaded_images", "downloaded_videos",
              "downloaded_media", "__macosx", "@eadir", "#recycle", "$recycle.bin", "system volume information"}
NOT_GAME_EXT = (".xml", ".txt", ".dat", ".log", ".cache", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp",
                ".mp4", ".avi", ".mkv", ".webm", ".pdf", ".nfo", ".db", ".tmp", ".bak", ".crdownload",
                ".partial", ".part", ".cfg", ".ini", ".disabled", ".srm", ".sav", ".state")
NOT_GAME_NAMES = {".ds_store", "thumbs.db", "desktop.ini", ".keep", ".gitkeep", ".localized", "gamelist.xml",
                  "_info.txt", "metadata.txt"}
BIOS_SETS = {"neogeo", "neocdz", "naomi", "naomi2", "naomigd", "awbios", "hod2bios", "f355bios", "f355dlx",
             "airlbios", "pgm", "skns", "isgsm", "hng64", "cpzn1", "cpzn2", "decocass", "nmk004", "ym2608",
             "qsound", "stvbios", "coleco", "msx", "spectrum", "channelf", "konamigx", "taitofx1", "tps",
             "atarisy1", "megaplay", "megatech", "playch10", "sys573", "bubsys", "acpsx", "cchip", "galaxian",
             "segasp", "triforce", "chihiro"}
SHEETS = (".m3u", ".cue", ".gdi", ".ccd", ".toc")
TRACK_EXT = (".bin", ".img", ".sub", ".raw", ".wav", ".iso", ".ccd", ".mp3", ".ogg", ".flac")
STATUSES = ("synced", "cloud", "device", "diff")


def is_junk(rel):
    name = rel.rsplit("/", 1)[-1].lower()
    if name in NOT_GAME_NAMES or name.startswith("._") or name.endswith((".part", ".crdownload")):
        return True
    return any(seg.startswith(".") for seg in rel.split("/"))


def scan_device(path, include_media, max_depth=5):
    """{rel: size} файлов папки системы на устройстве; None, если папки нет."""
    if not os.path.isdir(path):
        return None
    out = {}
    top = path.rstrip(os.sep)
    for dp, dns, fns in os.walk(top):
        rel_dir = dp[len(top):].strip(os.sep).replace(os.sep, "/")
        depth = 0 if not rel_dir else rel_dir.count("/") + 1
        dns[:] = [d for d in dns if not d.startswith(".") and (include_media or d.lower() not in MEDIA_DIRS)
                  and depth < max_depth]
        for fn in fns:
            full = os.path.join(dp, fn)
            if os.path.islink(full) or fn.startswith("."):
                continue
            rel = (rel_dir + "/" + fn) if rel_dir else fn
            try:
                out[rel] = os.path.getsize(full)
            except OSError:
                pass
    return out


class Game(object):
    def __init__(self, key):
        self.key = key              # имя файла или папки верхнего уровня
        self.name = os.path.splitext(key)[0] if "." in key else key
        self.files = {}             # rel -> size (ядро игры)
        self.media = {}             # rel -> size (картинки, видео)

    @property
    def size(self):
        return sum(self.files.values())


def group_games(files, pico8=False):
    """{rel: size} -> {ключ игры: Game}. Игра - файл верхнего уровня (вместе с треками .cue/.m3u)
    или целая подпапка (многодисковые игры, ScummVM). Медиа привязываются отдельно."""
    games = {}
    media = []
    top_files = {}
    for rel, size in files.items():
        if is_junk(rel):
            continue
        parts = rel.split("/")
        if any(p.lower() in MEDIA_DIRS for p in parts[:-1]):
            media.append((rel, size))
            continue
        if len(parts) > 1:
            g = games.setdefault(parts[0], Game(parts[0]))
            g.name = parts[0]
            g.files[rel] = size
        else:
            top_files[rel] = size
    sheet_names = [f for f in top_files if f.lower().endswith(SHEETS)]

    def owner_of(fn):
        """Лист-описание (.m3u/.cue/...), которому принадлежит файл, либо None."""
        stem, ext = os.path.splitext(fn.lower())
        best = None
        for sh in sheet_names:
            if sh == fn:
                continue
            sstem, sext = os.path.splitext(sh.lower())
            if not stem.startswith(sstem):
                continue
            if ext in TRACK_EXT:
                pass                                   # трек диска
            elif ext in SHEETS and sext == ".m3u":
                pass                                   # .cue внутри плейлиста
            else:
                continue
            if best is None or (sext == ".m3u", len(sstem)) > (os.path.splitext(best.lower())[1] == ".m3u",
                                                               len(os.path.splitext(best)[0])):
                best = sh
        return best

    for fn, size in top_files.items():
        low = fn.lower()
        stem, ext = os.path.splitext(low)
        if ext in NOT_GAME_EXT and not (pico8 and ext == ".png"):
            continue
        if ext in (".zip", ".7z") and stem in BIOS_SETS:
            continue
        own = owner_of(fn)
        key = own if own else fn
        # владелец сам может принадлежать .m3u
        seen = 0
        while own and seen < 3:
            up = owner_of(own)
            if not up:
                break
            key, own, seen = up, up, seen + 1
        g = games.setdefault(key, Game(key))
        g.files[fn] = size
    # медиа
    if media and games:
        stems = sorted(((os.path.splitext(k)[0] if "." in k and not os.path.isdir(k) else k, k)
                        for k in games), key=lambda x: -len(x[0]))
        for rel, size in media:
            base = os.path.splitext(rel.rsplit("/", 1)[-1])[0]
            for stem, key in stems:
                if stem and (base == stem or base.startswith(stem + "-") or base.startswith(stem + ".")):
                    games[key].media[rel] = size
                    break
    return games


class Row(object):
    """Игра в списке: состояние на устройстве и в облаке."""

    def __init__(self, key, dev, cl):
        self.key = key
        self.dev = dev
        self.cloud = cl
        g = dev or cl
        self.name = g.name
        if dev and cl:
            self.status = "synced" if dev.files == cl.files else "diff"
        elif cl:
            self.status = "cloud"
        else:
            self.status = "device"
        self.marked = False

    @property
    def size(self):
        return (self.dev or self.cloud).size


def merge(dev_games, cloud_games):
    rows = []
    for key in set(dev_games) | set(cloud_games):
        rows.append(Row(key, dev_games.get(key), cloud_games.get(key)))
    rows.sort(key=lambda r: r.name.lower())
    return rows


def counts(rows):
    c = {"synced": 0, "cloud": 0, "device": 0, "diff": 0}
    for r in rows:
        c[r.status] += 1
    return c


def fmt_size(n):
    n = float(n)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024 or unit == "ГБ":
            return ("%d %s" % (n, unit)) if unit == "Б" else ("%.1f %s" % (n, unit) if n < 100 else "%d %s" % (n, unit))
        n /= 1024.0
