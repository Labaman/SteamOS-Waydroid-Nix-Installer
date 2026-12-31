import fcntl
import json
import os
import pwd
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path


HERE = Path(__file__).resolve().parent
PROFILES = json.loads((HERE / "profiles.json").read_text())
KEYS = tuple(PROFILES[0]["properties"])
WORK = Path("/var/lib/waydroid")
CONFIG = WORK / "waydroid.cfg"
BASE_PROPS = WORK / "waydroid_base.prop"
NODES = WORK / "lxc/waydroid/config_nodes"
LSPCI = "@lspci@"
WAYDROID = "@waydroid@"
SYSTEMCTL = "/usr/bin/systemctl"
UNIT = "waydroid-container.service"
PROPERTIES = re.compile(r"(?m)^\[properties\][ \t]*\n([\s\S]*?)(?=^\[|\Z)")
GSF_QUERY = """select value from main where name = 'android_id';"""
PLAY_PACKAGES = {
    "com.google.android.gms": "Google Play services",
    "com.android.vending": "Play Store",
}


_translator = None


def set_language(language):
    global _translator
    _translator = None
    if language == "ru":
        from PySide6.QtCore import QTranslator
        _translator = QTranslator()
        _translator.load(str(HERE / "ru.qm"))


def tr(source):
    if _translator is not None:
        return _translator.translate("WaydroidSettings", source) or source
    return source


def run(*arguments, timeout=20):
    return subprocess.run(arguments, capture_output=True, text=True, timeout=timeout)


def checked(*arguments):
    result = run(*arguments)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or tr("Command exited with code {0}.").format(result.returncode))
    return result.stdout


def send(**message):
    print(json.dumps(message, ensure_ascii=False), flush=True)


def session_status():
    return dict(line.split(":\t", 1) for line in checked(WAYDROID, "status").splitlines()
                if ":\t" in line)


def read_profile():
    section = PROPERTIES.search(CONFIG.read_text())
    values = {}
    if section:
        for line in section[1].splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() in KEYS:
                values[key.strip()] = value.strip()
    return {key: values.get(key, "") for key in KEYS}


def profile_values(values):
    if not isinstance(values, dict) or set(values) != set(KEYS):
        raise ValueError(tr("Invalid profile properties."))
    if any(not isinstance(value, str) or not re.fullmatch(r"[ -~]{0,255}", value)
           or value != value.strip() for value in values.values()):
        raise ValueError(tr("Fields must contain up to 255 printable ASCII characters."))
    return {key: values[key] for key in KEYS}


def replace_properties(text, values, separator):
    lines = [line for line in text.splitlines() if line.partition("=")[0].strip() not in values]
    lines.extend(f"{key}{separator}{value}" for key, value in values.items() if value)
    return "\n".join(lines).rstrip("\n") + "\n" if lines else ""


def changed_config(text, values):
    section = PROPERTIES.search(text)
    if section is None:
        return text.rstrip("\n") + "\n\n[properties]\n" + replace_properties("", values, " = ")
    start, end = section.span(1)
    updated = replace_properties(section[1], values, " = ")
    return text[:start] + updated + text[end:]


def atomic_write(path, data):
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode):
        raise RuntimeError(tr("Expected a regular file: {0}").format(path))
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".waydroid-settings-", delete=False) as file:
        temporary = Path(file.name)
        try:
            os.fchown(file.fileno(), metadata.st_uid, metadata.st_gid)
            os.fchmod(file.fileno(), stat.S_IMODE(metadata.st_mode))
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def require_running_android():
    if not CONFIG.is_file():
        raise RuntimeError(tr("Run waydroid-setup first."))
    if session_status().get("Session") != "RUNNING":
        raise RuntimeError(tr("Start Waydroid and open the Play Store first."))


def get_gsf_id():
    require_running_android()
    output = checked(WAYDROID, "shell", "--", "sqlite3",
                     "/data/data/com.google.android.gsf/databases/gservices.db", GSF_QUERY)
    candidates = [line.strip() for line in output.splitlines() if re.fullmatch(r"[0-9]+", line.strip())]
    if len(candidates) != 1:
        raise RuntimeError(tr("GSF ID not found. Open the Play Store in Waydroid and try again."))
    send(result="gsf", identifier=candidates[0])


def clear_play_data():
    require_running_android()
    cleared, failed = [], []
    for package, label in PLAY_PACKAGES.items():
        label = tr(label)
        try:
            result = run(WAYDROID, "shell", "--", "pm", "clear", package)
        except (OSError, subprocess.SubprocessError) as error:
            failed.append(f"{label}: {error}")
            continue
        # Android exit codes may be lost.
        if result.returncode == 0 and result.stdout.strip() == "Success":
            cleared.append(label)
        else:
            detail = result.stderr.strip() or result.stdout.strip() or tr("no response from Android")
            failed.append(f"{label}: {detail}")
    send(result="play-data", cleared=cleared, failed=failed)


def verify_profile(values):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if session_status().get("Session") == "RUNNING":
            try:
                output = run(WAYDROID, "shell", "--", "getprop", timeout=5).stdout
            except subprocess.TimeoutExpired:
                continue
            current = dict(re.findall(r"^\[([^\]]+)\]: \[(.*)\]$", output, re.MULTILINE))
            if current.get("sys.boot_completed") == "1":
                mismatched = [key for key, value in values.items() if value and current.get(key) != value]
                return current.get("ro.product.model", ""), mismatched
        time.sleep(1)
    raise RuntimeError(tr("Android did not finish starting in time. Check the Waydroid window."))


def check_environment(payload, paths):
    if any(not path.is_file() for path in paths):
        raise RuntimeError(tr("Run waydroid-setup first."))
    if any(path.is_symlink() for path in paths):
        raise RuntimeError(tr("Waydroid configuration files must be regular files."))
    account = pwd.getpwuid(int(os.environ["PKEXEC_UID"])).pw_name
    session = session_status()
    if session.get("Session") == "RUNNING":
        if (session.get("Session user", "").split("(", 1)[0] != account
                or session.get("Wayland display") != payload.get("display")):
            raise RuntimeError(tr("Waydroid is open in another session. Close it before changing settings."))
    if run("/usr/bin/findmnt", "-rn", "-M", "/tmp/waydroid").returncode == 0:
        raise RuntimeError(tr("The Android image is mounted at /tmp/waydroid. Close waydroid_script first."))


def install_settings(originals, updated, *, validate=None):
    if any(path.read_bytes() != data for path, data in originals.items()):
        raise RuntimeError(tr("Configuration changed. Click Reload and try again."))
    checked(SYSTEMCTL, "stop", UNIT)
    written = []
    try:
        if validate:
            validate()
        for path, data in updated.items():
            if originals[path] == data:
                continue
            atomic_write(path, data)
            written.append(path)
        if validate:
            validate()
            if any(path.read_bytes() != data for path, data in updated.items()):
                raise RuntimeError(tr("Configuration changed. Click Reload and try again."))
        checked(SYSTEMCTL, "start", UNIT)
    except Exception as error:
        try:
            for path in written:
                atomic_write(path, originals[path])
            checked(SYSTEMCTL, "start", UNIT)
        except Exception as restore_error:
            raise RuntimeError(tr("{0}\nRollback failed: {1}").format(error, restore_error)) from error
        raise RuntimeError(tr("{0}\nPrevious settings restored.").format(error)) from error


def apply_profile(payload):
    values = profile_values(payload["properties"])
    expected = profile_values(payload["expected"])
    check_environment(payload, (CONFIG, BASE_PROPS))
    sync_gpu()
    if read_profile() != expected:
        raise RuntimeError(tr("Profile changed since the window opened. Click Reload and try again."))

    originals = {path: path.read_bytes() for path in (CONFIG, BASE_PROPS)}
    updated = {
        CONFIG: changed_config(originals[CONFIG].decode(), values).encode(),
        BASE_PROPS: replace_properties(originals[BASE_PROPS].decode(), values, "=").encode(),
    }
    install_settings(originals, updated)
    send(phase="start")
    try:
        model, mismatched = verify_profile(values)
    except (RuntimeError, subprocess.SubprocessError) as error:
        send(result="applied", warning=str(error))
        return
    send(result="applied", model=model, mismatched=mismatched)


VULKAN = {"amdgpu": "radeon", "xe": "intel", "i915": "intel", "nouveau": "nouveau"}
WAYDROID_SECTION = re.compile(r"(?m)^\[waydroid\][ \t]*\n([\s\S]*?)(?=^\[|\Z)")
DRM_SETTING = re.compile(r"(?im)^[ \t]*drm_device[ \t]*[=:](.*)$")
EGPU_SETTING = re.compile(r"(?im)^[ \t]*waydroid_settings_egpu[ \t]*[=:](.*)$")
GPU_SETTING = re.compile(r"(?im)^[ \t]*waydroid_settings_gpu[ \t]*[=:](.*)$")
DRM_MOUNT = re.compile(
    r"(?m)^lxc\.mount\.entry = /dev/dri/(renderD[0-9]+) dev/dri/\1 none bind,create=file,optional 0 0$"
)


def gpu_devices():
    devices = {}
    for node in sorted(Path("/dev/dri").glob("renderD*")):
        if not re.fullmatch(r"renderD[0-9]+", node.name):
            continue
        drm = Path("/sys/class/drm") / node.name
        try:
            info = node.lstat()
            if not stat.S_ISCHR(info.st_mode) or info.st_rdev != os.makedev(
                    *map(int, (drm / "dev").read_text().split(":"))):
                continue
            fields = dict(line.split("=", 1) for line in (drm / "device/uevent").read_text().splitlines()
                          if "=" in line)
        except (OSError, ValueError):
            continue
        driver = fields.get("DRIVER")
        if driver and driver != "nvidia":
            devices[str(node)] = (driver, fields.get("PCI_SLOT_NAME", ""), fields.get("PCI_ID", ""))
    return devices


def external_gpu(node):
    try:
        return (Path("/sys/class/drm") / Path(node).name / "device/removable").read_text().strip() == "removable"
    except OSError:
        return False


def gpu_outputs(node):
    drm = Path("/sys/class/drm")
    outputs = []
    for card in (drm / Path(node).name / "device/drm").glob("card[0-9]*"):
        for enabled in drm.glob(f"{card.name}-*/enabled"):
            try:
                if enabled.read_text().strip() == "enabled":
                    outputs.append(enabled.parent.name.removeprefix(card.name + "-"))
            except OSError:
                continue
    return sorted(outputs)


def gpu_label(node, device):
    driver, slot, pci_id = device
    name = pci_id
    if slot:
        try:
            fields = shlex.split(run(LSPCI, "-mm", "-s", slot, timeout=2).stdout)
            if len(fields) >= 4:
                name = fields[3]
        except (ValueError, OSError, subprocess.TimeoutExpired):
            pass
    prefix = "eGPU · " if external_gpu(node) else ""
    return f"{prefix}{name} · {driver} · {node}"


def gpu_settings(text):
    section = WAYDROID_SECTION.search(text)
    if not section:
        raise ValueError(tr("Missing [waydroid] section in waydroid.cfg."))
    matches = DRM_SETTING.findall(section[1])
    if len(matches) > 1:
        raise ValueError(tr("Multiple drm_device entries in waydroid.cfg."))
    return matches[0].strip() if matches else ""


def gpu_identity(node, devices):
    _, slot, pci_id = devices[node]
    if not slot or not pci_id:
        raise ValueError(tr("GPU unavailable. Reload the device list."))
    path = Path("/sys/class/drm") / Path(node).name / "device"
    info = dict(line.split("=", 1) for line in (path / "uevent").read_text().splitlines() if "=" in line)
    if (slot, pci_id) != (info.get("PCI_SLOT_NAME"), info.get("PCI_ID")):
        raise ValueError(tr("GPU list changed. Click Reload and try again."))
    try:
        uid = (path / "unique_id").read_text().strip().lower()
    except FileNotFoundError:
        uid = ""
    if not re.fullmatch(r"[0-9a-f]+", uid) or not uid.strip("0") or not uid.strip("f"):
        uid = "-"
    kind = "external" if external_gpu(node) else "internal"
    return " ".join((kind, slot, pci_id, info.get("PCI_SUBSYS_ID", "-"), uid))


def resolve_gpu(cfg, devices):
    selection = gpu_settings(cfg)
    section = WAYDROID_SECTION.search(cfg)[1]
    saved = [x.strip().split() for x in GPU_SETTING.findall(section)]
    legacy = [x.strip().split() for x in EGPU_SETTING.findall(section)]
    invalid = tr("Select the GPU again to confirm its identity.")
    if not selection and not saved and not legacy:
        if not devices:
            raise ValueError(tr("GPU unavailable. Reload the device list."))
        return next(iter(devices))
    if not selection or len(saved) + len(legacy) != 1:
        raise ValueError(invalid)
    if legacy and len(legacy[0]) == 2:
        # Legacy selections lack serial numbers.
        slot, pci_id = legacy[0]
        kind, subsystem, uid = "external", "-", "-"
    elif saved and len(saved[0]) == 5:
        kind, slot, pci_id, subsystem, uid = saved[0]
    else:
        raise ValueError(invalid)
    matches = []
    for node, device in devices.items():
        if device[2] != pci_id:
            continue
        role, address, _, board, serial = gpu_identity(node, devices).split()
        if role != kind:
            continue
        if uid != "-":
            if serial != uid:
                continue
        elif legacy:
            if address != slot:
                continue
        elif board != subsystem:
            continue
        matches.append((node, address))
    if len(matches) > 1:
        exact = [node for node, address in matches if address == slot]
        if len(exact) == 1 and uid == "-":
            return exact[0]
        raise ValueError(tr("Several GPUs match. Select a GPU in Settings."))
    if not matches:
        raise ValueError(tr("Selected GPU {0} is unavailable. Connect it or choose another GPU.").format(pci_id))
    return matches[0][0]


def android_active():
    try:
        return "populated 1" in Path("/sys/fs/cgroup/lxc.payload.waydroid/cgroup.events").read_text().splitlines()
    except FileNotFoundError:
        return False


def gpu_plan():
    paths = (CONFIG, BASE_PROPS, NODES)
    for path in paths:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise RuntimeError(tr("Waydroid configuration files must be regular files."))
    originals = {path: path.read_bytes() for path in paths}
    cfg = originals[CONFIG].decode()
    devices = gpu_devices()
    node = resolve_gpu(cfg, devices)
    if os.geteuid() and os.environ.get("WAYDROID_CAGE_GPU", node) != node:
        raise ValueError(tr("GPU list changed. Click Reload and try again."))
    selection = node if gpu_settings(cfg) else ""
    updated = gpu_files(originals, selection, devices)
    if updated != originals and android_active():
        raise RuntimeError(tr("Stop Android before updating the GPU binding."))
    return node, originals, updated


def check_gpu_start():
    node, originals, updated = gpu_plan()
    if updated != originals:
        raise ValueError(tr("GPU configuration is inconsistent. Reapply the selection on the GPU tab."))
    return node


def sync_gpu():
    # The caller is the container service. Avoid recursive restarts.
    node, originals, updated = gpu_plan()
    if originals == updated:
        return node
    if run("/usr/bin/findmnt", "-rn", "-M", "/tmp/waydroid").returncode == 0:
        raise RuntimeError(tr("The Android image is mounted at /tmp/waydroid. Close waydroid_script first."))
    written = []
    try:
        if (node, originals, updated) != gpu_plan():
            raise RuntimeError(tr("GPU list changed. Click Reload and try again."))
        for path, data in updated.items():
            if data != originals[path]:
                atomic_write(path, data)
                written.append(path)
        if android_active() or check_gpu_start() != node:
            raise RuntimeError(tr("GPU list changed. Click Reload and try again."))
    except Exception:
        for path in reversed(written):
            atomic_write(path, originals[path])
        raise
    print(f"Waydroid GPU synchronized: {node}", file=sys.stderr)
    return node


def inspect_renderer():
    if session_status().get("Container") != "RUNNING":
        raise RuntimeError(tr("Open Android first. This check does not start or resume it."))
    output = checked(WAYDROID, "shell", "--", "dumpsys", "SurfaceFlinger")
    match = re.search(r"(?m)^[ \t]*GLES:[ \t]*(.+)$", output)
    if not match:
        raise RuntimeError(tr("SurfaceFlinger did not report an OpenGL renderer."))
    send(result="renderer", renderer=match[1].strip())


def drm_snapshot(uid, proc=Path("/proc")):
    """Count each DRM client once."""
    clients = {}
    for process in proc.iterdir():
        if not process.name.isdecimal():
            continue
        try:
            group = (process / "cgroup").read_text()
            android = re.search(r"^0::/lxc\.payload\.waydroid(?:/|$)", group, re.M)
            if not android and process.stat().st_uid != uid:
                continue
            name = (process / "comm").read_text(errors="replace").strip()
            if not android and name not in ("kwin_wayland", "cage", "gamescope"):
                continue
            for fd in (process / "fdinfo").iterdir():
                try:
                    target = os.readlink(process / "fd" / fd.name)
                    if not re.fullmatch(r"/dev/dri/(?:card|renderD)[0-9]+", target):
                        continue
                    fields = dict(line.split(":", 1) for line in fd.read_text().splitlines()
                                  if line.startswith("drm-") and ":" in line)
                    key = (int(process.name), name, bool(android), fields["drm-pdev"].strip(),
                           int(fields["drm-client-id"]))
                    gfx = fields["drm-engine-gfx"].split()
                    if len(gfx) != 2 or gfx[1] != "ns":
                        continue
                    mem = fields.get("drm-memory-vram", "").split()
                    vram = int(mem[0]) if len(mem) == 2 and mem[1] == "KiB" else None
                    clients[key] = (time.monotonic_ns(), int(gfx[0]), vram)
                except (OSError, KeyError, ValueError):
                    continue
        except OSError:
            continue
    return clients


def gpu_usage(before, after):
    rows = {}
    for key, (end, gfx, vram) in after.items():
        if key not in before:
            continue
        start, previous, _ = before[key]
        if end <= start or gfx < previous:
            continue
        pid, name, android, slot, _ = key
        row = rows.setdefault((pid, slot), dict(pid=pid, name=name, android=android,
                                                slot=slot, gfx=0.0, vram=None))
        row["gfx"] += 100 * (gfx - previous) / (end - start)
        if vram is not None:
            row["vram"] = (row["vram"] or 0) + vram
    return sorted(rows.values(), key=lambda row: row["gfx"], reverse=True)


def inspect_gpu_usage():
    uid = int(os.environ["PKEXEC_UID"])
    before = drm_snapshot(uid)
    time.sleep(3)
    rows = gpu_usage(before, drm_snapshot(uid))
    send(result="gpu-usage", rows=rows)


def gpu_files(originals, selection, devices):
    node = selection or next(iter(devices), "")
    if not isinstance(node, str) or node not in devices:
        raise ValueError(tr("GPU unavailable. Reload the device list."))
    driver = devices[node][0]
    if driver not in VULKAN:
        raise ValueError(tr("This SteamOS configuration does not support the {0} driver.").format(driver))
    cfg = originals[CONFIG].decode()
    section = WAYDROID_SECTION.search(cfg)
    body = GPU_SETTING.sub("", EGPU_SETTING.sub("", DRM_SETTING.sub("", section[1]))).rstrip("\n")
    identity = gpu_identity(selection, devices) if selection else ""
    if selection:
        body += f"\ndrm_device = {node}"
    if identity:
        body += f"\nwaydroid_settings_gpu = {identity}"
    saved = [value.strip() for value in GPU_SETTING.findall(section[1])]
    if EGPU_SETTING.search(section[1]) or selection != gpu_settings(cfg) or saved != ([identity] if identity else []):
        cfg = cfg[:section.start(1)] + body + "\n\n" + cfg[section.end(1):]

    nodes = originals[NODES].decode()
    if nodes.count("/dev/dri/") != 1 or not DRM_MOUNT.search(nodes):
        raise ValueError(tr("Unexpected GPU mount in config_nodes. No files were changed."))
    nodes = DRM_MOUNT.sub(f"lxc.mount.entry = {node} {node[1:]} none bind,create=file,optional 0 0", nodes)
    props = originals[BASE_PROPS].decode()
    if "ro.hardware.egl=mesa" not in props.splitlines() or "ro.hardware.gralloc=gbm" not in props.splitlines():
        raise ValueError(tr("Expected a Mesa/GBM configuration for SteamOS."))
    vk = VULKAN[driver]
    if driver == "i915" and "ro.hardware.vulkan=intel_hasvk" in props.splitlines():
        vk = "intel_hasvk"
    values = {"gralloc.gbm.device": node, "ro.hardware.vulkan": vk}
    if re.search(r"(?mi)^\s*(gralloc\.gbm\.device|ro\.hardware\.(egl|gralloc|vulkan))\s*[=:]", cfg):
        raise ValueError(tr("waydroid.cfg already contains manual graphics overrides."))
    for key, value in values.items():
        props, count = re.subn(rf"(?m)^{re.escape(key)}=.*$", f"{key}={value}", props)
        if not count:
            props = props.rstrip("\n") + f"\n{key}={value}\n"
        elif count > 1:
            raise ValueError(tr("Multiple entries for {0} in waydroid_base.prop.").format(key))
    return {CONFIG: cfg.encode(), BASE_PROPS: props.encode(), NODES: nodes.encode()}


def apply_gpu(payload):
    paths = (CONFIG, BASE_PROPS, NODES)
    check_environment(payload, paths)
    originals = {path: path.read_bytes() for path in paths}
    if gpu_settings(originals[CONFIG].decode()) != payload["expected"]:
        raise RuntimeError(tr("GPU settings changed. Click Reload and try again."))
    selection = payload["device"]
    devices = gpu_devices()
    node = selection or next(iter(devices), "")
    if not isinstance(selection, str) or node not in devices or list(devices[node]) != payload["identity"]:
        raise ValueError(tr("GPU list changed. Click Reload and try again."))
    updated = gpu_files(originals, selection, devices)
    if originals == updated:
        send(result="gpu", changed=False)
        return

    def validate():
        # Android may outlive a stop timeout.
        if android_active():
            raise RuntimeError(tr("The old Android container is still running. GPU settings were not changed."))
        current = gpu_devices()
        if current.get(node) != devices[node] or (not selection and next(iter(current), "") != node):
            raise ValueError(tr("GPU list changed. Click Reload and try again."))

    install_settings(originals, updated, validate=validate)
    send(result="gpu", changed=True)


def user_action(action):
    if action == "gpu-sync":
        raise RuntimeError("The container service performs GPU synchronization. Use waydroid-gpu-resolve for a preview.")
    if action == "gpu-check":
        print(check_gpu_start())
        return
    if action == "status":
        service = run(SYSTEMCTL, "is-active", UNIT).stdout.strip() or "unknown"
        session = session_status().get("Session", "UNKNOWN")
        send(result="status", service=service, session=session)
        return
    if action == "session-start":
        gpu_plan()
        # Detach the session from the helper and its pipes.
        process = subprocess.Popen(
            [WAYDROID, "session", "start"], start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        expected = "RUNNING"
    elif action == "session-stop":
        checked(WAYDROID, "session", "stop")
        expected = "STOPPED"
    else:
        raise ValueError(tr("Unknown Waydroid operation."))
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if session_status().get("Session") == expected:
            send(result=action)
            return
        if expected == "RUNNING" and process.poll() is not None:
            break
        time.sleep(0.5)
    raise RuntimeError(tr("Could not confirm session state. Run waydroid log to check the logs."))


def main():
    if len(sys.argv) == 3 and sys.argv[2] in ("ru", "en"):
        set_language(sys.argv.pop())
    action = sys.argv[1] if len(sys.argv) == 2 else None
    if action == "gpu-resolve":
        print(gpu_plan()[0])
        return
    if os.geteuid() != 0:
        return user_action(action)
    if action not in ("gpu-sync", "gsf", "clear-play-data", "apply", "gpu", "renderer", "gpu-usage", "restart-container"):
        raise ValueError(tr("Unknown privileged Waydroid operation."))
    if action == "gsf":
        get_gsf_id()
        return
    if action == "gpu-usage":
        inspect_gpu_usage()
        return
    if action == "gpu-sync":
        # A settings change may hold the lock during restart.
        node, before, after = gpu_plan()
        if before == after:
            print(node)
            return
    lock_flags = os.O_CREAT | os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW
    with os.fdopen(os.open("/run/lock/waydroid-settings.lock", lock_flags, 0o600), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError(tr("Another window is already managing Waydroid.")) from error
        if action == "gpu-sync":
            print(sync_gpu())
        elif action == "restart-container":
            checked(SYSTEMCTL, "restart", UNIT)
            send(result=action)
        elif action == "gpu":
            apply_gpu(json.loads(sys.stdin.read(10000)))
        elif action == "renderer":
            inspect_renderer()
        elif action == "clear-play-data":
            clear_play_data()
        else:
            apply_profile(json.loads(sys.stdin.read(10000)))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        send(error=str(error))
        sys.exit(1)
