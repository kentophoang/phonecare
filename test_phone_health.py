#!/usr/bin/env python3
"""Unit tests cho Bộ Kiểm Tra Sức Khỏe Điện Thoại (phone_health.py)."""

from __future__ import annotations

from datetime import date
import json
import unittest
from unittest.mock import patch

import phone_health as ph


SAMPLE_GETPROP = """\
[ro.product.manufacturer]: [Samsung]
[ro.product.model]: [SM-S928B]
[ro.build.version.release]: [15]
[ro.build.version.sdk]: [35]
[ro.build.display.id]: [AP3A.240905.015]
[ro.build.version.security_patch]: [2026-11-01]
[ro.hardware]: [qcom]
[ro.board.platform]: [pineapple]
[ro.product.cpu.abi]: [arm64-v8a]
[ro.boot.verifiedbootstate]: [green]
[ro.crypto.state]: [encrypted]
[ro.build.tags]: [release-keys]
[gsm.sim.state]: [READY,ABSENT]
[gsm.operator.alpha]: [Viettel,]
[gsm.network.type]: [NR_SA,]
[ro.vendor.nfc.chip]: [SN220]
"""

SAMPLE_BATTERY_GOOD = """\
Current Battery Service state:
  AC powered: true
  USB powered: false
  Wireless powered: false
  Max charging current: 5000000
  Max charging voltage: 9000000
  Charge counter: 4120000
  status: 2
  health: 2
  present: true
  level: 82
  scale: 100
  voltage: 4235
  temperature: 315
  technology: Li-ion
  mSavedBatteryAsoc: 93
  mSavedBatteryUsage: 21540
"""

SAMPLE_BATTERY_BAD = """\
Current Battery Service state:
  AC powered: false
  USB powered: true
  status: 3
  health: 3
  level: 12
  scale: 100
  voltage: 3250
  temperature: 472
  cycle count: 950
"""

SAMPLE_SYSFS_BATTERY = """\
charge_full=4200000
charge_full_design=5000000
cycle_count=320
health=Good
"""

SAMPLE_DF = """\
Filesystem      1K-blocks      Used Available Use% Mounted on
/dev/block/dm-52
                234567890 120000000 114567890  52% /data
/dev/fuse       234567890 120000000 114567890  52% /storage/emulated
"""

SAMPLE_DF_FULL = """\
Filesystem      1K-blocks      Used Available Use% Mounted on
/dev/block/dm-52 120000000 114000000  6000000  95% /data
"""

SAMPLE_DISKSTATS = """\
Latency: 12ms [512B Data Write]
Recent Disk Write Speed (kB/s) = 450000
Data-Free: 114567890K / 234567890K total = 48% free
App Size: 18253611008
App Data Size: 8589934592
App Cache Size: 2147483648
Photos Size: 10737418240
Videos Size: 21474836480
"""

SAMPLE_MEMINFO = """\
MemTotal:       12288000 kB
MemFree:         1024000 kB
MemAvailable:    5120000 kB
SwapTotal:       4096000 kB
SwapFree:        3072000 kB
"""

SAMPLE_CPUINFO = """\
Load: 2.15 / 1.88 / 1.65
CPU usage from 12000ms to 2000ms ago:
  12% 1420/system_server: 7.5% user + 4.5% kernel
  6.4% 3321/com.android.systemui: 4.1% user + 2.3% kernel
24% TOTAL: 14% user + 8.5% kernel + 1.2% iowait + 0.3% irq
"""

SAMPLE_THERMAL = """\
Thermal Status: 0
Current temperatures from HAL:
    Temperature{mValue=34.2, mType=3, mName=SKIN, mStatus=0}
    Temperature{mValue=41.8, mType=0, mName=CPU0, mStatus=0}
    Temperature{mValue=31.5, mType=2, mName=BATTERY, mStatus=0}
Current cooling devices from HAL:
"""

SAMPLE_THERMAL_SEVERE = """\
Thermal Status: 3
Current temperatures from HAL:
    Temperature{mValue=78.5, mType=0, mName=CPU0, mStatus=3}
    Temperature{mValue=48.0, mType=3, mName=SKIN, mStatus=3}
"""

SAMPLE_WIFI = """\
Wi-Fi is enabled
mWifiInfo SSID: "MyHome5G", BSSID: 00:11:22:33:44:55, RSSI: -54, Link speed: 866Mbps, Tx Link speed: 866Mbps, Frequency: 5180MHz, Wi-Fi standard: 6
"""

SAMPLE_BT = """\
  enabled: true
  state: ON
"""

SAMPLE_FEATURES = """\
feature:android.hardware.wifi
feature:android.hardware.bluetooth
feature:android.hardware.bluetooth_le
feature:android.hardware.location.gps
feature:android.hardware.camera
feature:android.hardware.camera.front
feature:android.hardware.fingerprint
feature:android.hardware.nfc
feature:android.hardware.nfc.hce
feature:android.hardware.usb.host
"""

SAMPLE_DISPLAY = """\
mScreenState=ON
supportedModes=[{id=1, fps=120.0}, {id=2, fps=60.0}]
renderFrameRate=120.0
supportedHdrTypes=[2, 3, 4]
"""

SAMPLE_SENSORS = """\
Total 26 h/w sensors, 26 running
0x00000001) Accelerometer
0x00000002) Gyroscope
0x00000003) Magnetic field
0x00000004) Proximity
0x00000005) Light
"""

SAMPLE_DROPBOX_BAD = """\
2026-12-20 10:00:01 data_app_crash (text, 1234 bytes)
2026-12-21 11:00:01 data_app_anr (text, 5678 bytes)
2026-12-22 12:00:01 system_server_watchdog (text, 9999 bytes)
2026-12-23 13:00:01 kernel_panic (text, 4444 bytes)
"""

SAMPLE_NFC_DUMP = """\
mState=on
mScreenState=ON_UNLOCKED
mIsHceCapable=true
mIsSecureNfcEnabled=true
NFC Controller Firmware version: 12.5.4
"""


class TestHealthParsers(unittest.TestCase):
    def test_battery_good_and_bad(self) -> None:
        good = ph._build_battery_section(ph.parse_battery_dumpsys(SAMPLE_BATTERY_GOOD), {})
        self.assertEqual(good.status, "good")
        self.assertEqual(good.data["wear_capacity_pct"], 93.0)
        self.assertEqual(good.data["cycle_count"], 215.4)

        bad = ph._build_battery_section(ph.parse_battery_dumpsys(SAMPLE_BATTERY_BAD), {})
        self.assertEqual(bad.status, "critical")
        self.assertLess(bad.score, 50)
        self.assertTrue(any("RẤT NÓNG" in n for n in bad.notes))

    def test_sysfs_battery_wear(self) -> None:
        s = ph.parse_sysfs_battery(SAMPLE_SYSFS_BATTERY)
        self.assertEqual(s["capacity_pct"], 84.0)
        self.assertEqual(s["cycle_count"], 320)

    def test_storage_wrapped_line_and_full(self) -> None:
        entries = ph.parse_storage_df(SAMPLE_DF)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["mount"], "/data")
        sec_ok = ph._build_storage_section(entries, ph.parse_diskstats(SAMPLE_DISKSTATS))
        self.assertEqual(sec_ok.status, "good")
        self.assertEqual(sec_ok.data["diskstats"]["write_latency_ms"], 12)

        sec_full = ph._build_storage_section(ph.parse_storage_df(SAMPLE_DF_FULL), {})
        self.assertEqual(sec_full.status, "critical")

    def test_meminfo_and_cpuinfo(self) -> None:
        mem = ph.parse_meminfo(SAMPLE_MEMINFO)
        self.assertAlmostEqual(mem["use_pct"], 58.3, places=1)
        cpu = ph.parse_cpuinfo_dumpsys(SAMPLE_CPUINFO)
        self.assertEqual(cpu["total_pct"], 24.0)
        self.assertEqual(cpu["iowait_pct"], 1.2)
        self.assertEqual(len(cpu["top_processes"]), 2)
        sec = ph._build_performance_section(mem, cpu, 8)
        self.assertEqual(sec.status, "good")

    def test_thermal_good_and_severe(self) -> None:
        ok = ph._build_thermal_section(ph.parse_thermalservice(SAMPLE_THERMAL))
        self.assertEqual(ok.status, "good")
        self.assertEqual(len(ok.data["temps"]), 3)

        hot = ph._build_thermal_section(ph.parse_thermalservice(SAMPLE_THERMAL_SEVERE))
        self.assertEqual(hot.status, "critical")
        self.assertLessEqual(hot.score, 50)

    def test_wifi_bt_display_sensors_dropbox(self) -> None:
        wifi = ph.parse_wifi_dumpsys(SAMPLE_WIFI)
        self.assertTrue(wifi["enabled"])
        self.assertEqual(wifi["ssid"], "MyHome5G")
        self.assertEqual(wifi["rssi_dbm"], -54)
        self.assertEqual(wifi["link_speed_mbps"], 866)
        self.assertEqual(wifi["wifi_standard"], "Wi-Fi 6 (ax)")

        bt = ph.parse_bluetooth_dumpsys(SAMPLE_BT)
        self.assertTrue(bt["enabled"])

        disp = ph.parse_display_info("Physical size: 1440x3120", "Physical density: 600", SAMPLE_DISPLAY)
        self.assertEqual(disp["physical_size"], "1440x3120")
        self.assertEqual(disp["refresh_rate_hz"], 120.0)

        sens = ph.parse_sensorservice(SAMPLE_SENSORS)
        self.assertEqual(sens["count"], 26)
        self.assertIn("Con quay hồi chuyển", sens["detected"])

        db = ph.parse_dropbox_summary(SAMPLE_DROPBOX_BAD)
        self.assertEqual(db["watchdog"], 1)
        self.assertEqual(db["kernel_panic"], 1)

    def test_device_patch_age(self) -> None:
        props = ph.parse_getprop(SAMPLE_GETPROP)
        sec_fresh = ph._build_device_section(props, 3600, today=date(2026, 12, 25))
        self.assertEqual(sec_fresh.score, 100)
        props_old = dict(props)
        props_old["ro.build.version.security_patch"] = "2024-01-01"
        sec_old = ph._build_device_section(props_old, 25 * 86400, today=date(2026, 12, 25))
        self.assertLess(sec_old.score, 85)

    def test_full_inspect_and_exports(self) -> None:
        def fake_run(_adb: str, args: list[str], serial: str | None = None, timeout: float = 10.0):
            cmd = " ".join(args)
            if cmd == "shell getprop":
                return 0, SAMPLE_GETPROP, ""
            if cmd == "shell cat /proc/uptime":
                return 0, "86400.5 50000.0\n", ""
            if cmd == "shell dumpsys battery":
                return 0, SAMPLE_BATTERY_GOOD, ""
            if "power_supply/battery" in cmd:
                return 0, "", ""
            if cmd.startswith("shell df -k"):
                return 0, SAMPLE_DF, ""
            if cmd == "shell dumpsys diskstats":
                return 0, SAMPLE_DISKSTATS, ""
            if cmd == "shell cat /proc/meminfo":
                return 0, SAMPLE_MEMINFO, ""
            if cmd == "shell dumpsys cpuinfo":
                return 0, SAMPLE_CPUINFO, ""
            if cmd == "shell nproc":
                return 0, "8\n", ""
            if cmd == "shell dumpsys thermalservice":
                return 0, SAMPLE_THERMAL, ""
            if cmd == "shell pm list features":
                return 0, SAMPLE_FEATURES, ""
            if "dumpsys wifi" in cmd:
                return 0, SAMPLE_WIFI, ""
            if "dumpsys bluetooth_manager" in cmd:
                return 0, SAMPLE_BT, ""
            if "airplane_mode_on" in cmd:
                return 0, "0\n", ""
            if "location_mode" in cmd:
                return 0, "3\n", ""
            if cmd == "shell service check nfc":
                return 0, "Service nfc: found\n", ""
            if cmd == "shell dumpsys nfc":
                return 0, SAMPLE_NFC_DUMP, ""
            if cmd == "shell cmd nfc status":
                return 0, "NFC is enabled\n", ""
            if cmd == "shell wm size":
                return 0, "Physical size: 1440x3120\n", ""
            if cmd == "shell wm density":
                return 0, "Physical density: 600\n", ""
            if "dumpsys display" in cmd:
                return 0, SAMPLE_DISPLAY, ""
            if cmd == "shell dumpsys sensorservice":
                return 0, SAMPLE_SENSORS, ""
            if cmd == "shell getenforce":
                return 0, "Enforcing\n", ""
            if cmd == "shell dumpsys dropbox":
                return 0, "", ""
            raise AssertionError(f"Unexpected cmd: {args}")

        dev = ph.AdbDevice(serial="S24ULTRA", state="device", model="SM_S928B")
        with patch.object(ph, "run_adb", side_effect=fake_run):
            rep = ph.inspect_device_health("adb", dev)

        self.assertEqual(set(rep.sections.keys()), set(ph.ALL_MODULES))
        self.assertGreaterEqual(rep.overall_score, 90)
        self.assertEqual(rep.overall_status, "good")

        txt = ph.format_report_text(rep)
        self.assertIn("SỨC KHỎE TỐT", txt)
        self.assertIn("PIN & SẠC", txt)
        self.assertIn("NFC", txt)

        # Kiểm tra HTML escaping
        rep.device_label = "Test <script>alert(1)</script>"
        html_out = ph.format_report_html(rep)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_out)
        self.assertNotIn("<script>alert(1)</script>", html_out)

        # JSON serializable
        parsed = json.loads(json.dumps(rep.to_dict(), ensure_ascii=False))
        self.assertEqual(parsed["serial"], "S24ULTRA")

    def test_stability_bad_and_nfc_toggle(self) -> None:
        props = {"ro.boot.verifiedbootstate": "orange", "ro.crypto.state": "encrypted", "ro.build.tags": "test-keys"}
        sec = ph._build_stability_section(props, "Permissive", ph.parse_dropbox_summary(SAMPLE_DROPBOX_BAD), False)
        self.assertEqual(sec.status, "critical")
        self.assertLess(sec.score, 50)

        calls: list[list[str]] = []

        def fake_run(_adb: str, args: list[str], serial: str | None = None, timeout: float = 10.0):
            calls.append(args)
            if args == ["shell", "svc", "nfc", "disable"]:
                return 1, "", "SecurityException"
            if args == ["shell", "cmd", "nfc", "disable-nfc"]:
                return 0, "", ""
            raise AssertionError(args)

        with patch.object(ph, "run_adb", side_effect=fake_run):
            ok, _ = ph.set_nfc_enabled("adb", "S1", enable=False)
        self.assertTrue(ok)
        self.assertEqual(calls, [["shell", "svc", "nfc", "disable"], ["shell", "cmd", "nfc", "disable-nfc"]])

    def test_unauthorized_device(self) -> None:
        rep = ph.inspect_device_health("adb", ph.AdbDevice(serial="U1", state="unauthorized"))
        self.assertIsNone(rep.overall_score)
        self.assertEqual(rep.overall_status, "critical")
        self.assertIn("Cho phép", rep.overall_summary)

    def test_s10e_dropbox_last_kmsg_not_panic_and_summary_label(self) -> None:
        dropbox_s10e = "\n".join(
            [
                "2026-12-23 01:00:00 data_app_anr (text, 100 bytes)",
                "2026-12-23 02:00:00 data_app_anr (text, 100 bytes)",
                "2026-12-23 03:00:00 system_app_anr (text, 100 bytes)",
                "2026-12-23 04:00:00 system_app_crash (text, 100 bytes)",
            ]
            + [f"2026-12-24 0{i}:00:00 SYSTEM_LAST_KMSG (text, 500 bytes)" for i in range(1, 10)]
        )
        counts = ph.parse_dropbox_summary(dropbox_s10e)
        self.assertEqual(counts["kernel_panic"], 0)
        self.assertEqual(counts["last_kmsg"], 9)
        self.assertEqual(counts["app_anr"], 3)
        self.assertEqual(counts["system_crash"], 1)
        self.assertEqual(len(counts["recent_events"]), 3)
        self.assertIn("system_app_crash", counts["recent_events"][-1])

        sec = ph._build_stability_section(
            {"ro.boot.verifiedbootstate": "green", "ro.crypto.state": "encrypted", "ro.build.tags": "release-keys"},
            "Enforcing",
            counts,
            dropbox_error=False,
            last_kmsg_panic_hits=[],
            last_kmsg_scan_status="checked_clean",
        )
        self.assertNotEqual(sec.status, "critical")
        self.assertIn("Crash/ANR: 3", sec.summary)
        self.assertIn("Lỗi HT: 1", sec.summary)
        self.assertNotIn("Crash/ANR: 13", sec.summary)
        self.assertFalse(any("kernel panic" in n.lower() for n in sec.notes))
        db_item = next(it for it in sec.items if it.key == "dropbox_summary")
        self.assertNotIn("Dữ liệu thô:", db_item.detail)
        self.assertIn("Gần nhất:", db_item.detail)
        kmsg_item = next(it for it in sec.items if it.key == "last_kmsg")
        self.assertIn("Đã quét nội dung SYSTEM_LAST_KMSG", kmsg_item.detail)

        # Kiểm tra câu khuyến nghị dropbox có hướng dẫn theo dõi
        self.assertTrue(any("theo dõi thêm" in n for n in sec.notes))

        # Trạng thái unreadable cũng hiển thị trung thực
        sec_unread = ph._build_stability_section({}, "Enforcing", counts, False, [], "unreadable")
        kmsg_unread = next(it for it in sec_unread.items if it.key == "last_kmsg")
        self.assertIn("Không đọc được nội dung", kmsg_unread.detail)

        # Kiểm tra dấu dòng điện hiện tại ở pin
        bat_cur = ph._build_battery_section(
            ph.parse_battery_dumpsys("level: 91\nscale: 100\nhealth: 2\ncurrent now: -128000\n"), {}
        )
        cur_item = next(it for it in bat_cur.items if it.key == "current")
        self.assertIn("(+) sạc / (−) xả", cur_item.detail)

        # Khi có xác nhận panic trong nội dung SYSTEM_LAST_KMSG -> phải hạ điểm tổng & cấm banner xanh!
        sec_panic = ph._build_stability_section({}, "Enforcing", counts, False, ["Kernel panic - not syncing: Fatal"])
        self.assertEqual(sec_panic.status, "critical")
        rep = ph.HealthReport("2026-12-25", "R58M", "device", "adb")
        rep.sections["battery"] = ph._build_battery_section(ph.parse_battery_dumpsys(SAMPLE_BATTERY_GOOD), {})
        rep.sections["storage"] = ph._build_storage_section(ph.parse_storage_df(SAMPLE_DF), {})
        rep.sections["stability"] = sec_panic
        ph.finalize_report(rep)
        self.assertEqual(rep.overall_status, "critical")
        self.assertLessEqual(rep.overall_score, 59)
        self.assertEqual(rep.overall_label, "CẢNH BÁO NGHIÊM TRỌNG")

    def test_s10e_nfc_state_fw_and_prop_filter(self) -> None:
        samsung_nfc_dump = """\
State: on
FW: Ven: S.LSI, Ver: 4.5.9
mScreenState=ON_UNLOCKED
"""
        samsung_props = {
            "init.svc.resetreason": "stopped",
            "ril.cpreset": "0",
            "service.sf.present_timestamp": "1",
            "vold.has_reserved": "1",
            "nfc.initialized": "true",
            "init.svc.nfc_hal_service": "running",
            "ro.hardware.ese": "eSE",
        }
        sec = ph._build_nfc_section(
            {"android.hardware.nfc": "", "android.hardware.nfc.hce": ""},
            samsung_props,
            True,
            samsung_nfc_dump,
            "",
            {},
        )
        self.assertEqual(sec.status, "good")
        self.assertEqual(sec.score, 100)
        self.assertEqual(sec.data["state"], "on")
        self.assertIn("FW: Ven: S.LSI, Ver: 4.5.9", sec.data["chip_info"])
        kept_props = set(sec.data["nfc_properties"].keys())
        self.assertEqual(kept_props, {"nfc.initialized", "init.svc.nfc_hal_service", "ro.hardware.ese"})
        # Không còn backtick thô trong label
        self.assertTrue(all("`" not in it.label for it in sec.items))

    def test_s10e_battery_health_no_clobber_and_sysfs_fallback(self) -> None:
        samsung_bat = """\
Current Battery Service state:
  level: 91
  scale: 100
  health: 2
  status: 2
  USB powered: true
  temperature: 300
  voltage: 4200
  mSavedBatteryAsoc: 77
  mSavedBatteryUsage: 231680
BatteryInfoBackUp:
  health: 1
"""
        parsed = ph.parse_battery_dumpsys(samsung_bat)
        self.assertEqual(parsed["health"], "2")
        sec = ph._build_battery_section(parsed, {})
        self.assertEqual(sec.data["health_label"], "Tốt (Good)")
        self.assertEqual(sec.data["wear_capacity_pct"], 77.0)
        self.assertTrue(any("~2317 chu kỳ" in it.value for it in sec.items))

        # Fallback sysfs_health khi dumpsys trả unknown
        sec_fb = ph._build_battery_section({"level": 50, "scale": 100, "health": "1"}, {"sysfs_health": "Good"})
        self.assertEqual(sec_fb.data["health_label"], "Tốt (Good)")

    def test_sim_formatting_cpu_per_core_and_warn_verdict(self) -> None:
        conn = ph._build_connectivity_section(
            {},
            {},
            {
                "gsm.sim.state": "READY,ABSENT",
                "gsm.operator.alpha": "VN MobiFone,",
                "gsm.network.type": "IWLAN,Unknown",
                "persist.radio.multisim.config": "dsds",
            },
            {},
            False,
            None,
        )
        sim_item = next(it for it in conn.items if it.key == "sim")
        self.assertEqual(sim_item.value, "SIM 1: Sẵn sàng • SIM 2: Không có SIM")
        self.assertNotIn("IWLAN,Unknown", sim_item.detail)
        self.assertIn("2 SIM (DSDS)", sim_item.detail)

        perf = ph._build_performance_section(
            ph.parse_meminfo(SAMPLE_MEMINFO),
            {"total_pct": 8.1, "user_pct": 5.0, "kernel_pct": 3.0, "iowait_pct": 0.1, "top_processes": [{"pct": 18.0, "pid": "1", "name": "system_server"}]},
            8,
        )
        top1 = next(it for it in perf.items if it.key == "top_1")
        self.assertIn("1 nhân", top1.detail)
        self.assertIn("2.2%", top1.detail)

        # Điểm TB >= 85 nhưng có 1 mục warn -> KHÔNG được báo "SỨC KHỎE TỐT"
        rep = ph.HealthReport("2026-12-25", "S10E", "device", "adb")
        rep.sections["battery"] = ph._build_battery_section(
            ph.parse_battery_dumpsys(
                "level: 91\nscale: 100\nhealth: 2\nmSavedBatteryAsoc: 77\nmSavedBatteryUsage: 231680\n"
            ),
            {},
        )
        rep.sections["storage"] = ph._build_storage_section(ph.parse_storage_df(SAMPLE_DF), {})
        rep.sections["performance"] = perf
        rep.sections["thermal"] = ph._build_thermal_section(ph.parse_thermalservice(SAMPLE_THERMAL))
        ph.finalize_report(rep)
        self.assertEqual(rep.sections["battery"].status, "warn")
        self.assertGreaterEqual(rep.overall_score, 85)
        self.assertEqual(rep.overall_status, "warn")
        self.assertEqual(rep.overall_label, "KHÁ TỐT — CÓ MỤC CẦN LƯU Ý")

        html_out = ph.format_report_html(rep)
        self.assertIn("Trọng số điểm tổng", html_out)
        self.assertNotIn("`", html_out)


if __name__ == "__main__":
    unittest.main()
