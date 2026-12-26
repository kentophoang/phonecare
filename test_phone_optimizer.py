#!/usr/bin/env python3
"""Unit tests cho phone_optimizer.py (debloater an toàn, backup/restore & tối ưu máy)."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import phone_optimizer as po


SAMPLE_PM_ALL = """\
package:/system/app/Bixby/Bixby.apk=com.samsung.android.bixby.agent
package:/product/app/Facebook/FB.apk=com.facebook.services
package:/system_ext/priv-app/SystemUI/SystemUI.apk=com.android.systemui
package:/data/app/~~abc/com.example.game/base.apk=com.example.game
package:/system/app/SamsungFree/Free.apk=com.samsung.android.app.spage
package:/system/app/OneDrive/OneDrive.apk=com.microsoft.skydrive
package:/system/app/OldBloat/Old.apk=com.ironsource.appcloud.oobe.vn
"""

SAMPLE_PM_SYS = """\
package:com.samsung.android.bixby.agent
package:com.facebook.services
package:com.android.systemui
package:com.samsung.android.app.spage
package:com.microsoft.skydrive
package:com.ironsource.appcloud.oobe.vn
"""

SAMPLE_PM_3P = """\
package:com.example.game
"""

SAMPLE_PM_CUR = """\
package:com.samsung.android.bixby.agent
package:com.facebook.services
package:com.android.systemui
package:com.example.game
package:com.ironsource.appcloud.oobe.vn
"""

SAMPLE_PM_DIS = """\
package:com.microsoft.skydrive
"""

SAMPLE_PS = """\
PID   RSS   %CPU NAME
100   12000 0.1  [kworker/0:1]
1420  245760 2.5 system_server
2100  512000 4.2 com.android.chrome
3300  184320 1.1 com.facebook.katana:mqtt
3301  120000 0.2 com.facebook.katana
4400  300000 0.5 com.android.systemui
"""


class TestPhoneOptimizer(unittest.TestCase):
    def test_protected_guard_blocks_dangerous_actions(self) -> None:
        self.assertTrue(po.is_protected_package("com.android.systemui"))
        self.assertTrue(po.is_protected_package("com.samsung.android.knox.analytics.uploader"))
        self.assertTrue(po.is_protected_package("com.android.providers.telephony"))
        self.assertFalse(po.is_protected_package("com.samsung.android.bixby.agent"))

        with patch.object(po, "run_adb") as mock_adb:
            rec = po._run_package_action("adb", "S1", "com.android.systemui", "uninstall", is_system=True)
            self.assertFalse(rec.ok)
            self.assertIn("Bị chặn", rec.message)
            mock_adb.assert_not_called()

            rec2 = po._run_package_action("adb", "S1", "com.android.systemui", "force_stop", is_system=True)
            self.assertFalse(rec2.ok)
            mock_adb.assert_not_called()

    def test_list_device_packages_classification(self) -> None:
        def fake_run(_adb: str, args: list[str], serial: str | None = None, timeout: float = 12.0):
            cmd = " ".join(args)
            if cmd == "shell pm list packages -f -u":
                return 0, SAMPLE_PM_ALL, ""
            if cmd == "shell pm list packages -s -u":
                return 0, SAMPLE_PM_SYS, ""
            if cmd == "shell pm list packages -3 -u":
                return 0, SAMPLE_PM_3P, ""
            if cmd == "shell pm list packages":
                return 0, SAMPLE_PM_CUR, ""
            if cmd == "shell pm list packages -d":
                return 0, SAMPLE_PM_DIS, ""
            raise AssertionError(args)

        with patch.object(po, "run_adb", side_effect=fake_run):
            pkgs, err = po.list_device_packages("adb", "S10E")

        self.assertIsNone(err)
        by_name = {p.package: p for p in pkgs}
        self.assertEqual(by_name["com.samsung.android.bixby.agent"].risk, "safe")
        self.assertEqual(by_name["com.ironsource.appcloud.oobe.vn"].risk, "safe")
        self.assertEqual(by_name["com.android.systemui"].risk, "protected")
        self.assertEqual(by_name["com.example.game"].risk, "user")
        self.assertFalse(by_name["com.samsung.android.app.spage"].installed)
        self.assertTrue(by_name["com.samsung.android.app.spage"].is_system)
        self.assertTrue(by_name["com.microsoft.skydrive"].disabled)
        self.assertEqual(by_name["com.microsoft.skydrive"].risk, "caution")

    def test_uninstall_disable_restore_commands(self) -> None:
        calls: list[list[str]] = []

        def fake_run(_adb: str, args: list[str], serial: str | None = None, timeout: float = 15.0):
            calls.append(args)
            cmd = " ".join(args)
            if "pm uninstall" in cmd:
                return 0, "Success\n", ""
            if "pm disable-user" in cmd:
                return 0, "Package com.facebook.services new state: disabled-user\n", ""
            if "install-existing" in cmd:
                return 0, "Package com.samsung.android.bixby.agent installed for user: 0\n", ""
            if "pm enable" in cmd:
                return 0, "Package com.samsung.android.bixby.agent new state: enabled\n", ""
            raise AssertionError(args)

        with patch.object(po, "run_adb", side_effect=fake_run):
            r1 = po._run_package_action("adb", "S1", "com.samsung.android.bixby.agent", "uninstall", is_system=True, keep_data=True)
            r2 = po._run_package_action("adb", "S1", "com.facebook.services", "disable", is_system=True)
            r3 = po._run_package_action("adb", "S1", "com.samsung.android.bixby.agent", "restore", is_system=True)

        self.assertTrue(r1.ok and r2.ok and r3.ok)
        self.assertEqual(calls[0], ["shell", "pm", "uninstall", "-k", "--user", "0", "com.samsung.android.bixby.agent"])
        self.assertEqual(calls[1], ["shell", "pm", "disable-user", "--user", "0", "com.facebook.services"])
        self.assertEqual(calls[2], ["shell", "cmd", "package", "install-existing", "com.samsung.android.bixby.agent"])
        self.assertEqual(calls[3], ["shell", "pm", "enable", "com.samsung.android.bixby.agent"])

    def test_history_persistence_and_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            with patch.object(po, "BACKUP_DIR", tmp_dir):
                rec = po.ActionRecord("2026-12-26 08:50:00", "R58M", "com.facebook.services", "uninstall", True, "OK", True)
                po.append_action_history("R58M", [rec])
                loaded = po.load_action_history("R58M")
                self.assertEqual(len(loaded), 1)
                self.assertEqual(loaded[0].package, "com.facebook.services")

                out_json = tmp_dir / "export.json"
                po.export_package_list(out_json, [po.AppPackage("com.facebook.services", is_system=True, risk="safe", label="Meta")], "R58M")
                self.assertTrue(out_json.is_file())
                self.assertIn("com.facebook.services", out_json.read_text(encoding="utf-8"))

    def test_trim_caches_kill_all_and_anim_scales(self) -> None:
        df_vals = iter([
            "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/dm-1 100000000 50000000 50000000 50% /data\n",
            "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/dm-1 100000000 49488000 50512000 49% /data\n",
        ])
        mem_vals = iter([
            "MemTotal: 8000000 kB\nMemAvailable: 2000000 kB\n",
            "MemTotal: 8000000 kB\nMemAvailable: 2512000 kB\n",
        ])

        def fake_run(_adb: str, args: list[str], serial: str | None = None, timeout: float = 10.0):
            cmd = " ".join(args)
            if cmd.startswith("shell df -k"):
                return 0, next(df_vals), ""
            if cmd == "shell pm trim-caches 999G":
                return 0, "", ""
            if cmd == "shell cat /proc/meminfo":
                return 0, next(mem_vals), ""
            if cmd == "shell am kill-all":
                return 0, "", ""
            if cmd.startswith("shell settings put global "):
                return 0, "", ""
            if cmd.startswith("shell settings get global "):
                return 0, "0.5\n", ""
            raise AssertionError(args)

        with patch.object(po, "run_adb", side_effect=fake_run):
            t_res = po.trim_app_caches("adb", "S1")
            k_res = po.kill_background_processes("adb", "S1")
            a_res = po.set_animation_scales("adb", "S1", 0.5)
            scales = po.get_animation_scales("adb", "S1")

        self.assertTrue(t_res.ok)
        self.assertAlmostEqual(t_res.freed_storage_mb, 500.0, places=1)
        self.assertTrue(k_res.ok)
        self.assertAlmostEqual(k_res.freed_ram_mb, 500.0, places=1)
        self.assertTrue(a_res.ok)
        self.assertEqual(scales["window_animation_scale"], 0.5)

    def test_parse_running_processes_dedups_and_filters(self) -> None:
        procs = po.parse_running_processes(SAMPLE_PS)
        names = [p.name for p in procs]
        self.assertIn("com.android.chrome", names)
        self.assertIn("com.facebook.katana", names)
        self.assertEqual(names.count("com.facebook.katana"), 1)
        self.assertNotIn("system_server", names)
        self.assertEqual(procs[0].name, "com.android.chrome")
        self.assertAlmostEqual(procs[0].ram_mb, 500.0, places=1)

    def test_resolve_backup_dir_frozen_platforms(self) -> None:
        dev_dir = po.resolve_backup_dir(frozen=False)
        self.assertEqual(dev_dir.name, "backups")

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            exe = home / "app" / "PhoneCare.exe"
            exe.parent.mkdir(parents=True, exist_ok=True)
            win_dir = po.resolve_backup_dir(frozen=True, executable=exe, platform_name="win32", home_dir=home)
            self.assertEqual(win_dir, exe.parent / "backups")

            mac_dir = po.resolve_backup_dir(frozen=True, executable=exe, platform_name="darwin", home_dir=home)
            self.assertEqual(mac_dir, home / "Library" / "Application Support" / "PhoneCare" / "backups")

            with patch.dict("os.environ", {"XDG_DATA_HOME": str(home / "xdg")}, clear=False):
                lin_dir = po.resolve_backup_dir(frozen=True, executable=exe, platform_name="linux", home_dir=home)
            self.assertEqual(lin_dir, home / "xdg" / "phonecare" / "backups")


if __name__ == "__main__":
    unittest.main()
