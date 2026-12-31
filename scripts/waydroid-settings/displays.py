import os
from pathlib import Path
import re
import subprocess
import sys

CAGE_FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "Waydroid/cage-resolution"
CAGE_DEFAULT = "1280x800"


def normalize_resolution(text):
    match = re.fullmatch(r"([0-9]{3,4})\s*[xX×хХ]\s*([0-9]{3,4})", text.strip())
    if match:
        width, height = map(int, match.groups())
        if 320 <= width <= 7680 and 240 <= height <= 4320:
            return f"{width}x{height}"
    return None


def saved_resolution():
    try:
        text = CAGE_FILE.read_text().strip()
        return text if text == "auto" else normalize_resolution(text)
    except FileNotFoundError:
        return CAGE_DEFAULT
    except (OSError, UnicodeError):
        return None


def kms_modes(output):
    card = output.name.split("-", 1)[0]
    try:
        connector = (output / "connector_id").read_text().strip()
        query = subprocess.run([Path(__file__).with_name("drm-mode"), "/dev/dri/" + card, connector],
                               capture_output=True, text=True, timeout=1, check=True)
        return dict(line.split() for line in query.stdout.splitlines())
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def displays(root=Path("/sys/class/drm")):
    outputs = []
    for path in sorted(root.glob("card[0-9]*-*/status")):
        output = path.parent
        try:
            if path.read_text().strip() != "connected":
                continue
            enabled = (output / "enabled").read_text().strip() == "enabled"
            modes = (output / "modes").read_text().splitlines()
        except OSError:
            continue
        modes = list(dict.fromkeys(m for m in modes if normalize_resolution(m)))
        kms = kms_modes(output)
        preferred = normalize_resolution(kms.get("preferred", ""))
        current = normalize_resolution(kms.get("current", ""))
        name = output.name.split("-", 1)[1]
        outputs.append(dict(name=name, internal=name.startswith(("eDP-", "LVDS-", "DSI-")),
                            enabled=enabled, modes=modes, preferred=preferred, current=current))
    return outputs


def automatic(outputs):
    for display in sorted(outputs, key=lambda d: d["internal"]):
        if display["enabled"]:
            mode = display["current"] or display["preferred"] or next(iter(display["modes"]), None)
            if mode:
                return mode
    return CAGE_DEFAULT


def choices(outputs):
    modes = {}
    for display in outputs:
        for mode in display["modes"] + [display["preferred"], display["current"]]:
            if mode:
                modes.setdefault(mode, [])
        if display["preferred"]:
            modes[display["preferred"]].append(display["name"])
    return modes


if __name__ == "__main__":
    mode = saved_resolution()
    if not mode:
        print("Invalid Cage resolution, using " + CAGE_DEFAULT, file=sys.stderr)
    print(automatic(displays()) if mode == "auto" else mode or CAGE_DEFAULT)
