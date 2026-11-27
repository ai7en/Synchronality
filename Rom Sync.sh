#!/bin/bash
# Rom Sync - синхронизация ромов с облаком (PortMaster: muOS / ROCKNIX / KNULLI)

XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}

if [ -d "/opt/system/Tools/PortMaster/" ]; then
  controlfolder="/opt/system/Tools/PortMaster"
elif [ -d "/opt/tools/PortMaster/" ]; then
  controlfolder="/opt/tools/PortMaster"
elif [ -d "$XDG_DATA_HOME/PortMaster/" ]; then
  controlfolder="$XDG_DATA_HOME/PortMaster"
elif [ -d "/mnt/mmc/MUOS/PortMaster/" ]; then
  controlfolder="/mnt/mmc/MUOS/PortMaster"
elif [ -d "/mnt/sdcard/MUOS/PortMaster/" ]; then
  controlfolder="/mnt/sdcard/MUOS/PortMaster"
elif [ -d "/userdata/system/.local/share/PortMaster/" ]; then
  controlfolder="/userdata/system/.local/share/PortMaster"
elif [ -d "/storage/roms/ports/PortMaster/" ]; then
  controlfolder="/storage/roms/ports/PortMaster"
else
  controlfolder="/roms/ports/PortMaster"
fi

source $controlfolder/control.txt
[ -f "${controlfolder}/mod_${CFW_NAME}.txt" ] && source "${controlfolder}/mod_${CFW_NAME}.txt"
get_controls

# --- папка приложения: рядом со скриптом или в стандартных каталогах ports
SELF="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
GAMEDIR=""
for d in "$SELF/romsync" "/$directory/ports/romsync" "/mnt/sdcard/ports/romsync" "/mnt/mmc/ports/romsync" \
         "/userdata/roms/ports/romsync" "/storage/roms/ports/romsync" "/roms/ports/romsync"; do
  if [ -f "$d/main.py" ]; then GAMEDIR="$d"; break; fi
done
[ -z "$GAMEDIR" ] && { echo "Rom Sync: папка romsync не найдена" > /dev/tty0 2>/dev/null; sleep 5; exit 1; }
cd "$GAMEDIR"
exec >> "$GAMEDIR/launch.log" 2>&1

# --- Python 3
PY=""
for c in python3 /usr/bin/python3 /usr/local/bin/python3 /opt/python/bin/python3 /usr/bin/python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ] && [ -f "$controlfolder/libs/python_3.11.squashfs" ]; then
  PYDIR=/tmp/romsync_py_rt
  $ESUDO mkdir -p "$PYDIR"
  $ESUDO mount -o ro "$controlfolder/libs/python_3.11.squashfs" "$PYDIR" 2>/dev/null
  [ -x "$PYDIR/bin/python3" ] && PY="$PYDIR/bin/python3"
fi
if [ -z "$PY" ]; then
  printf "\033c" > /dev/tty0 2>/dev/null
  echo "Rom Sync: Python 3 не найден на этой прошивке" | tee /dev/tty0 2>/dev/null
  sleep 6
  command -v pm_finish >/dev/null 2>&1 && pm_finish
  exit 1
fi

# уникальное имя процесса, чтобы Select+Start не трогал чужие python3
ln -sf "$PY" /tmp/romsync_py 2>/dev/null && [ -x /tmp/romsync_py ] && PYRUN=/tmp/romsync_py || PYRUN="$PY"

export ROMSYNC_PM_DIR="$controlfolder"
export SDL_GAMECONTROLLERCONFIG="$sdl_controllerconfig"
export PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 LC_ALL=C.UTF-8

if [ -n "$GPTOKEYB" ]; then
  export ROMSYNC_INPUT=keys
  $GPTOKEYB "romsync_py" -c "$GAMEDIR/romsync.gptk" &
else
  export ROMSYNC_INPUT=pad
fi

"$PYRUN" "$GAMEDIR/main.py"

if command -v pm_finish >/dev/null 2>&1; then
  pm_finish
else
  $ESUDO kill -9 $(pidof gptokeyb) 2>/dev/null
  printf "\033c" > /dev/tty0 2>/dev/null
fi
