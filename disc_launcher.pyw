"""
Disc Launcher - insert a disc, start a game.
Windows only, Python 3.9+, no extra packages.

Run with a console for testing:   python disc_launcher.pyw
Run silently (autostart):         double-click / shortcut to the .pyw
"""
import ctypes
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(sys.argv[0]).resolve().parent
CONFIG = BASE / "discs.json"
SHORTCUTS = BASE / "shortcuts"
LOG = BASE / "disc_launcher.log"

kernel32 = ctypes.windll.kernel32
kernel32.SetErrorMode(0x0001 | 0x8000)  # suppress "insert a disk" error popups

# GetDriveTypeW return values we know how to watch
DRIVE_TYPES = {"removable": 2, "fixed": 3, "remote": 4, "cdrom": 5, "ramdisk": 6}
DEFAULT_WATCH = ["cdrom", "removable"]

handlers = [logging.FileHandler(LOG, encoding="utf-8")]
if sys.stderr:
    handlers.append(logging.StreamHandler())
logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", handlers=handlers)


def watched_types(cfg):
    """Drive types to poll, from config. Unknown names are ignored with a warning."""
    wanted = cfg.get("watch_drive_types", DEFAULT_WATCH)
    out = set()
    for name in wanted:
        code = DRIVE_TYPES.get(str(name).strip().lower())
        if code is None:
            logging.warning("Unknown drive type %r in watch_drive_types, ignoring", name)
        else:
            out.add(code)
    return out or {DRIVE_TYPES["cdrom"]}


def drives(types):
    mask = kernel32.GetLogicalDrives()
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            if kernel32.GetDriveTypeW(root) in types:
                yield root


_disc_cache = {}   # root -> ((label, serial), result) - see read_disc


def read_disc(root):
    """Return (disc_id, label, serial) or None if the drive is empty / not ready.

    The disc.id file is read only when the volume identity changes, not on every
    poll. Opening a file on the media every couple of seconds keeps the drive
    permanently busy, which blocks eject - Windows needs exclusive access to
    release the tray, and on a UDF DVD it also has to close the write session.
    The trade-off: editing disc.id in place is not noticed until the media is
    removed and re-inserted, which is when it matters anyway.
    """
    label = ctypes.create_unicode_buffer(261)
    serial = ctypes.c_ulong(0)
    ok = kernel32.GetVolumeInformationW(root, label, 261, ctypes.byref(serial),
                                        None, None, None, 0)
    if not ok:
        _disc_cache.pop(root, None)          # media gone - re-read it next time
        return None

    serial_hex = f"{serial.value:08X}"
    ident = (label.value, serial_hex)
    cached = _disc_cache.get(root)
    if cached is not None and cached[0] == ident:
        return cached[1]

    disc_id = label.value.strip().upper()
    marker = Path(root) / "disc.id"          # optional: file on the disc overrides the label
    try:
        if marker.is_file():
            disc_id = marker.read_text(encoding="utf-8", errors="ignore").strip().upper() or disc_id
    except OSError:
        pass

    result = (disc_id, label.value, serial_hex)
    _disc_cache[root] = (ident, result)
    return result


def load_config():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    cfg["discs"] = {k.upper(): v for k, v in cfg["discs"].items() if not k.startswith("_")}
    return cfg


def launch(entry):
    target = os.path.expandvars(entry["open"])
    # plain names like "PvP.lnk" are looked up in the shortcuts folder
    if "://" not in target and not os.path.isabs(target) and (SHORTCUTS / target).exists():
        target = str(SHORTCUTS / target)
    args = entry.get("args", [])
    if args:
        subprocess.Popen([target, *args], cwd=os.path.dirname(target) or None)
    else:
        os.startfile(target)  # handles steam://, epic URIs, .lnk, .url, .exe


def main():
    cfg = load_config()
    cfg_mtime = CONFIG.stat().st_mtime
    types = watched_types(cfg)
    seen = {}
    first_pass = True
    names = sorted(n for n, c in DRIVE_TYPES.items() if c in types)
    logging.info("Disc Launcher running. Watching %s drives: %s",
                 "/".join(names), ", ".join(drives(types)) or "none present right now")

    while True:
        # hot-reload discs.json when you edit it
        try:
            m = CONFIG.stat().st_mtime
            if m != cfg_mtime:
                cfg, cfg_mtime = load_config(), m
                types = watched_types(cfg)
                logging.info("Config reloaded")
        except (OSError, ValueError) as e:
            logging.error("Config error: %s", e)

        # A removable drive's letter disappears entirely while it is unplugged, so
        # the loop below never visits it and never records the eject. Forget it here,
        # or re-inserting the same stick compares equal to what we last saw and is
        # skipped as "no change".
        present = list(drives(types))
        for gone in [r for r in seen if r not in present]:
            if seen.pop(gone) is not None:
                logging.info("%s removed", gone)

        for root in present:
            disc = read_disc(root)
            if disc == seen.get(root):
                continue
            seen[root] = disc
            if disc is None:
                if not first_pass:
                    logging.info("%s ejected", root)
                continue

            disc_id, label, serial = disc
            discs = cfg["discs"]
            entry = discs.get(disc_id) or discs.get(f"SERIAL:{serial}")
            if entry is None:
                logging.info("%s unknown disc  id=%r  label=%r  serial=%s", root, disc_id, label, serial)
                continue
            if first_pass and not cfg.get("launch_disc_already_inserted", False):
                logging.info("%s %s was already inserted at startup, not launching", root, disc_id)
                continue

            logging.info("%s -> %s", root, entry.get("name", disc_id))
            try:
                launch(entry)
            except Exception as e:
                logging.error("Launch failed for %s: %s", disc_id, e)

        first_pass = False
        time.sleep(cfg.get("poll_seconds", 2))


if __name__ == "__main__":
    main()
