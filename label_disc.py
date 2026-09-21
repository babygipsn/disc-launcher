"""
Write a disc.id marker onto the disc that is currently in the drive.

    python label_disc.py            # just show what is in the drive
    python label_disc.py PVP18      # label it PVP18
    python label_disc.py PVP18 G:   # ...in a specific drive

On write-once media (DVD+R/-R) this is PERMANENT: the file cannot be removed
and the space it uses is never reclaimed, so the ID is checked against
discs.json first and you get a confirmation prompt before anything is written.
"""
import ctypes
import json
import sys
from pathlib import Path

BASE = Path(sys.argv[0]).resolve().parent
CONFIG = BASE / "discs.json"

kernel32 = ctypes.windll.kernel32
kernel32.SetErrorMode(0x0001 | 0x8000)
DRIVE_TYPES = {2: "removable", 5: "cdrom"}


def candidates():
    mask = kernel32.GetLogicalDrives()
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            t = kernel32.GetDriveTypeW(root)
            if t in DRIVE_TYPES:
                yield root, DRIVE_TYPES[t]


def volume_info(root):
    """(label, serial) or None if there is no readable media."""
    label = ctypes.create_unicode_buffer(261)
    serial = ctypes.c_ulong(0)
    if not kernel32.GetVolumeInformationW(root, label, 261, ctypes.byref(serial),
                                          None, None, None, 0):
        return None
    return label.value, f"{serial.value:08X}"


def known_ids():
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        return {k.upper(): v.get("name", k) for k, v in cfg["discs"].items()
                if not k.startswith("_") and not k.upper().startswith("SERIAL:")}
    except (OSError, ValueError) as e:
        print(f"  (could not read {CONFIG.name}: {e})")
        return {}


def main():
    ids = known_ids()
    found = []
    print("Drives with media:")
    for root, kind in candidates():
        info = volume_info(root)
        if info is None:
            print(f"  {root:<5} {kind:<10} (empty / not ready)")
            continue
        label, serial = info
        marker = Path(root) / "disc.id"
        current = None
        try:
            if marker.is_file():
                current = marker.read_text(encoding="utf-8", errors="ignore").strip().upper()
        except OSError:
            pass
        eff = current or label.strip().upper()
        print(f"  {root:<5} {kind:<10} label={label!r} serial={serial} "
              f"disc.id={current or '-'}  -> {ids.get(eff, 'NO MATCH')}")
        found.append(root)

    if not found:
        print("\nNothing readable in any drive.")
        return 1

    if len(sys.argv) < 2:
        print("\nPass an ID to write one, e.g.:  python label_disc.py PVP18")
        print("Known IDs: " + (", ".join(sorted(ids)) or "(none)"))
        return 0

    disc_id = sys.argv[1].strip().upper()
    target = sys.argv[2].rstrip("\\") + "\\" if len(sys.argv) > 2 else None
    if target is None:
        if len(found) > 1:
            print(f"\nMore than one drive has media ({', '.join(found)}); "
                  f"name the one you mean, e.g.: python label_disc.py {disc_id} {found[0][:2]}")
            return 1
        target = found[0]

    if disc_id not in ids:
        print(f"\n'{disc_id}' is not in {CONFIG.name}. Known IDs: "
              + (", ".join(sorted(ids)) or "(none)"))
        print("Add it to discs.json first, or you will burn an ID that launches nothing.")
        return 1

    marker = Path(target) / "disc.id"
    if marker.exists():
        print(f"\n{target} already has a disc.id — on write-once media it cannot be replaced.")
        return 1

    print(f"\nAbout to write disc.id = {disc_id} ({ids[disc_id]}) to {target}")
    print("On DVD+R/-R this is permanent and cannot be undone.")
    if input("Type yes to continue: ").strip().lower() != "yes":
        print("Nothing written.")
        return 1

    try:
        marker.write_text(disc_id, encoding="utf-8")
    except OSError as e:
        print(f"Write failed: {e}")
        return 1

    back = marker.read_text(encoding="utf-8").strip().upper()
    ok = back == disc_id
    print(f"Wrote and read back: {back!r} — {'OK' if ok else 'MISMATCH!'}")
    if ok:
        print("Eject and re-insert the disc to trigger it.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
