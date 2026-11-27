# -*- coding: utf-8 -*-
"""Системы: id в облаке (как в Save Sync / Batocera) <-> папка на устройстве."""
import re

# id, название, варианты папок muOS (первая - имя для создания)
SYSTEMS = [
    ("nes", "Nintendo NES / Famicom", ["Nintendo NES - Famicom", "Nintendo Entertainment System"]),
    ("snes", "Nintendo SNES / SFC", ["Nintendo SNES - SFC", "Super Nintendo"]),
    ("n64", "Nintendo 64", ["Nintendo N64", "Nintendo 64"]),
    ("gb", "Nintendo Game Boy", ["Nintendo Game Boy"]),
    ("gbc", "Nintendo Game Boy Color", ["Nintendo Game Boy Color"]),
    ("gba", "Nintendo Game Boy Advance", ["Nintendo Game Boy Advance"]),
    ("nds", "Nintendo DS", ["Nintendo DS"]),
    ("fds", "Famicom Disk System", ["Nintendo Famicom Disk System"]),
    ("virtualboy", "Nintendo Virtual Boy", ["Nintendo Virtual Boy"]),
    ("megadrive", "Sega Mega Drive / Genesis", ["Sega Mega Drive - Genesis", "Sega Genesis"]),
    ("mastersystem", "Sega Master System", ["Sega Master System"]),
    ("gamegear", "Sega Game Gear", ["Sega Game Gear"]),
    ("sega32x", "Sega 32X", ["Sega 32X"]),
    ("segacd", "Sega CD / Mega CD", ["Sega Mega CD - Sega CD", "Sega CD - Mega CD"]),
    ("saturn", "Sega Saturn", ["Sega Saturn"]),
    ("dreamcast", "Sega Dreamcast", ["Sega Dreamcast"]),
    ("sg1000", "Sega SG-1000", ["Sega SG-1000"]),
    ("psx", "Sony PlayStation", ["Sony PlayStation"]),
    ("psp", "Sony PSP", ["Sony PlayStation Portable"]),
    ("pcengine", "NEC PC Engine", ["NEC PC Engine", "NEC PC Engine - TurboGrafx-16"]),
    ("pcenginecd", "NEC PC Engine CD", ["NEC PC Engine CD"]),
    ("supergrafx", "NEC SuperGrafx", ["NEC PC Engine SuperGrafx"]),
    ("neogeo", "SNK Neo Geo", ["SNK Neo Geo", "Neo Geo"]),
    ("ngp", "SNK Neo Geo Pocket", ["SNK Neo Geo Pocket"]),
    ("ngpc", "SNK Neo Geo Pocket Color", ["SNK Neo Geo Pocket Color"]),
    ("atari2600", "Atari 2600", ["Atari 2600"]),
    ("atari5200", "Atari 5200", ["Atari 5200"]),
    ("atari7800", "Atari 7800", ["Atari 7800"]),
    ("lynx", "Atari Lynx", ["Atari Lynx"]),
    ("jaguar", "Atari Jaguar", ["Atari Jaguar"]),
    ("wswan", "Bandai WonderSwan", ["Bandai WonderSwan"]),
    ("wswanc", "Bandai WonderSwan Color", ["Bandai WonderSwan Color"]),
    ("arcade", "Arcade", ["Arcade"]),
    ("fbneo", "FinalBurn Neo", ["FinalBurn Neo"]),
    ("mame", "MAME", ["MAME"]),
    ("scummvm", "ScummVM", ["ScummVM"]),
    ("c64", "Commodore 64", ["Commodore 64"]),
    ("amiga", "Commodore Amiga", ["Commodore Amiga"]),
    ("zxspectrum", "ZX Spectrum", ["Sinclair ZX Spectrum"]),
    ("msx", "MSX", ["Microsoft MSX", "MSX"]),
    ("pico8", "PICO-8", ["PICO-8", "Pico-8"]),
]

# папки, которые не системы с играми
SKIP_FOLDERS = {"ports", "ports - scripts", "bios", "tools", "applications", "shortcuts", "imageviewer",
                "steam", "moonlight", "wine", "windows", "themes", "mixed", "music", "mediaplayer", "pc",
                "lost+found", "system volume information", "$recycle.bin", "@eadir", "#recycle", "__macosx"}


def norm(s):
    return re.sub(r"[^a-z0-9]+", "", s.lower())


_BY_ID = {s[0]: s for s in SYSTEMS}
_BY_NORM = {}
for _id, _label, _names in SYSTEMS:
    for _n in _names:
        _BY_NORM[norm(_n)] = _id


def label_for(sid):
    return _BY_ID[sid][1] if sid in _BY_ID else sid


class Mapper(object):
    """Соответствие id облака и папки устройства для прошивки."""

    def __init__(self, firmware, overrides=None):
        self.es = firmware != "muos"
        self.over = dict((k.lower(), v) for k, v in (overrides or {}).items())
        self.folders = []          # реальные папки в каталоге ромов

    def set_folders(self, folders):
        self.folders = list(folders)

    def folder_for(self, sid):
        """Папка на устройстве для системы (существующая или та, что будет создана)."""
        if sid.lower() in self.over:
            return self.over[sid.lower()]
        if self.es:
            for f in self.folders:
                if f.lower() == sid.lower():
                    return f
            return sid
        names = _BY_ID[sid][2] if sid in _BY_ID else [sid]
        nn = [norm(n) for n in names]
        for f in self.folders:
            if norm(f) in nn:
                return f
        return names[0]

    def id_for(self, folder):
        for k, v in self.over.items():
            if v.lower() == folder.lower():
                return k
        if self.es:
            return folder.lower()
        return _BY_NORM.get(norm(folder), folder)

    def label(self, sid):
        return label_for(sid)
