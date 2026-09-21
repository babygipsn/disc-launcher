# Disc Launcher

Insert a disc, the game starts.

A small Windows tray-less watcher that polls your optical and removable drives.
When a disc it recognises appears, it launches whatever you mapped it to - a
Steam game, an Epic title, a Minecraft modpack, any executable or shortcut.

No dependencies beyond Python 3.9+. It is a single `.pyw`, so it runs with no
console window.

## How a disc is recognised

Two ways, checked in this order:

1. **A `disc.id` file** at the root of the disc, containing the ID as plain text.
2. **The volume label**, if there is no `disc.id`.

`disc.id` wins, which is useful because volume labels are awkward: they are
capped at 11 characters on FAT32, and Windows names burned discs after the
current date by default.

You can also match a disc by its **volume serial** with a `SERIAL:XXXXXXXX` key,
which is handy for a write-once disc you cannot add a file to.

## Setup

1. Drop the files somewhere permanent, e.g. `%USERPROFILE%\DiscLauncher`.
2. Copy `discs.example.json` to `discs.json` and edit it.
3. Run it once to check: `python disc_launcher.pyw` (with a console, so you see the log).
4. For autostart, put a shortcut in your Startup folder
   (`Win+R` -> `shell:startup`) targeting `pythonw.exe` with the `.pyw` as its
   argument.

`discs.json` is re-read automatically within `poll_seconds` when you edit it -
no restart needed. Changes to the script itself do need one.

## Configuration

```json
{
  "poll_seconds": 2,
  "launch_disc_already_inserted": false,
  "watch_drive_types": ["cdrom", "removable"],
  "discs": {
    "GDASH": { "name": "Geometry Dash", "open": "steam://rungameid/322170" }
  }
}
```

| key | meaning |
| --- | --- |
| `poll_seconds` | how often to check the drives |
| `launch_disc_already_inserted` | if `false`, a disc already in the drive at startup is ignored, so logging in does not fire a game |
| `watch_drive_types` | any of `cdrom`, `removable`, `fixed`, `remote`, `ramdisk` |
| `discs` | ID -> entry. Keys starting with `_` are ignored |

An entry's `open` can be:

- a URI - `steam://rungameid/...`, `com.epicgames.launcher://...`
- an absolute path to an `.exe`, `.lnk` or `.url`
- a bare filename, looked up in a `shortcuts/` folder next to the script

Add `"args": [...]` to pass arguments, which runs the target directly rather
than handing it to the shell.

## Helper scripts

**`label_disc.py`** - writes a `disc.id` onto the disc currently in the drive.

```
python label_disc.py              # show what is in each drive and what it resolves to
python label_disc.py GDASH        # label it
```

It refuses if the ID is not in `discs.json` (so a typo cannot be burned in
permanently), if the disc already has a `disc.id`, or if several drives have
media and you did not say which.

**`burn_disc.ps1`** - burns a blank disc as a finalized Mastered disc whose only
payload is its `disc.id`, with the volume label set to match.

```
powershell -ExecutionPolicy Bypass -File burn_disc.ps1 GDASH
```

It expects the payload staged at `to-burn/<ID>/disc.id`, burns at the slowest
speed the drive offers, pauses the watcher so the fresh disc does not
immediately launch itself, and ejects when done.

## Things worth knowing

**A blank disc is invisible.** With no filesystem there is no volume
information to read, so the watcher cannot see it at all - not even as an
unknown disc. It has to be formatted or burned first.

**Mastered beats Live File System.** A Live File System (UDF packet-writing)
disc keeps an open write session, and Windows has to close it before releasing
the tray - ejecting can take ten seconds or more. A finalized Mastered disc is
read-only and ejects immediately. Since these discs only ever need to be
identified, Mastered is the better choice.

**Removable drive letters vanish.** When a USB stick is unplugged its letter
disappears entirely, so a naive watcher never observes the removal and will
skip the disc when it comes back, thinking nothing changed. State for absent
drives is discarded each pass.

**The media is only read once per insertion.** Opening a file on a disc every
couple of seconds keeps the drive permanently busy and blocks eject, so
`disc.id` is read when the volume identity changes, not on every poll. The
trade-off is that editing `disc.id` in place is not noticed until the media is
removed and reinserted.

## Licence

MIT
