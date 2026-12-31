import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "waydroid-settings"))
import backend as b

A = "/dev/dri/renderD128"
B = "/dev/dri/renderD129"
SLOT = "0000:01:00.0"
LEGACY = f"[waydroid]\ndrm_device = {B}\nwaydroid_settings_egpu = {SLOT} 1002:1111\n"
GPU = ("amdgpu", SLOT, "1002:1111")
APU = ("amdgpu", "0000:02:00.0", "1002:2222")


class GpuTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.devices = {A: GPU, B: APU}
        self.ids = {A: "external 0000:01:00.0 1002:1111 1002:1111 abc",
                    B: "internal 0000:02:00.0 1002:2222 1234:3333 -"}
        self.enterContext(patch.multiple(b, CONFIG=base/"cfg", BASE_PROPS=base/"props",
                                         NODES=base/"nodes", gpu_devices=lambda: self.devices,
                                         gpu_identity=lambda node, devices: self.ids[node],
                                         android_active=lambda: False))
        self.enterContext(patch.object(b, "run")).return_value.returncode = 1
        self.enterContext(patch.object(b.os, "fchown"))
        # Simulate root ownership.
        lstat = Path.lstat
        def owned(path):
            st = list(lstat(path))
            st[4] = 0
            return os.stat_result(st)
        self.enterContext(patch.object(Path, "lstat", owned))
        b.CONFIG.write_text(LEGACY + "\n[properties]\nkeep = true\n")
        b.BASE_PROPS.write_text(f"ro.hardware.egl=mesa\nro.hardware.gralloc=gbm\ngralloc.gbm.device={B}\n")
        b.NODES.write_text(f"lxc.mount.entry = {B} {B[1:]} none bind,create=file,optional 0 0\n")

    def snapshot(self):
        return [p.read_bytes() for p in (b.CONFIG, b.BASE_PROPS, b.NODES)]

    def test_move_and_idempotence(self):
        self.assertEqual(b.sync_gpu(), A)
        self.assertEqual(b.check_gpu_start(), A)
        self.assertIn("keep = true", b.CONFIG.read_text())
        self.assertIn(self.ids[A], b.CONFIG.read_text())
        with patch.object(b, "atomic_write") as write:
            b.sync_gpu()
            write.assert_not_called()
        self.devices = {B: ("amdgpu", "0000:03:00.0", GPU[2])}
        self.ids[B] = "external 0000:03:00.0 1002:1111 1234:4444 abc"
        self.assertEqual(b.sync_gpu(), B)
        self.assertIn(self.ids[B], b.CONFIG.read_text())

    def test_absent_or_replaced(self):
        b.sync_gpu()
        saved = self.snapshot()
        self.ids[A] = self.ids[A].replace("abc", "def")
        with self.assertRaises(ValueError):
            b.sync_gpu()
        del self.devices[A]
        with self.assertRaises(ValueError):
            b.sync_gpu()
        self.assertEqual(saved, self.snapshot())

    def test_ambiguous(self):
        self.devices[B] = GPU
        self.ids[B] = self.ids[A]
        with self.assertRaisesRegex(ValueError, "Several"):
            b.resolve_gpu(f"[waydroid]\ndrm_device = {A}\nwaydroid_settings_gpu = {self.ids[A]}\n", self.devices)

    def test_integrated(self):
        b.CONFIG.write_text(f"[waydroid]\ndrm_device = {A}\nwaydroid_settings_gpu = {self.ids[B]}\n")
        self.assertEqual(b.sync_gpu(), B)

    def test_auto(self):
        b.CONFIG.write_text("[waydroid]\n")
        self.assertEqual(b.sync_gpu(), A)
        self.assertEqual(b.CONFIG.read_text(), "[waydroid]\n")

    def test_busy_or_unidentified(self):
        with patch.object(b, "android_active", return_value=True), self.assertRaises(RuntimeError):
            b.sync_gpu()
        b.CONFIG.write_text(f"[waydroid]\ndrm_device = {B}\n")
        with self.assertRaises(ValueError):
            b.sync_gpu()

    def test_rollback(self):
        before = self.snapshot()
        write = b.atomic_write
        def fail(path, data):
            if path == b.NODES:
                raise OSError("test")
            write(path, data)
        with patch.object(b, "atomic_write", fail), self.assertRaises(OSError):
            b.sync_gpu()
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    unittest.main()
