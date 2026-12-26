#!/usr/bin/env python3
"""Bộ kiểm tra sức khỏe toàn diện cho điện thoại Android qua ADB.

Chỉ sử dụng thư viện chuẩn Python (không cần cài gói bên thứ ba).
Bao gồm 8 nhóm kiểm tra: Thiết bị & Hệ thống, Pin & Sạc, Bộ nhớ trong,
RAM & CPU, Nhiệt độ, Kết nối, NFC (kèm theo dõi quét thẻ live),
Màn hình & Cảm biến, và Độ ổn định & Bảo mật.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable, Optional


# Ẩn cửa sổ console khi gọi adb từ GUI trên Windows.
SUBPROCESS_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

ALL_MODULES: tuple[str, ...] = (
    "device",
    "battery",
    "storage",
    "performance",
    "thermal",
    "connectivity",
    "nfc",
    "hardware",
    "stability",
)

MODULE_TITLES: dict[str, str] = {
    "device": "Thiết bị & Hệ thống",
    "battery": "Pin & Sạc",
    "storage": "Bộ nhớ trong",
    "performance": "RAM & CPU",
    "thermal": "Nhiệt độ hệ thống",
    "connectivity": "Kết nối & SIM",
    "nfc": "NFC",
    "hardware": "Màn hình & Cảm biến",
    "stability": "Ổn định & Bảo mật",
}

MODULE_WEIGHTS: dict[str, float] = {
    "battery": 25.0,
    "storage": 20.0,
    "performance": 15.0,
    "thermal": 15.0,
    "stability": 10.0,
    "device": 5.0,
    "connectivity": 5.0,
    "nfc": 2.5,
    "hardware": 2.5,
}

STATUS_LABELS: dict[str, str] = {
    "good": "Tốt",
    "warn": "Cần lưu ý",
    "critical": "Cảnh báo",
    "info": "Thông tin",
    "na": "Không có dữ liệu",
}

DEVICE_STATE_LABELS: dict[str, str] = {
    "device": "Sẵn sàng",
    "unauthorized": "Chưa cấp quyền USB Debugging trên điện thoại",
    "offline": "Mất kết nối (offline)",
    "authorizing": "Đang xác thực...",
    "recovery": "Chế độ Recovery",
    "sideload": "Chế độ Sideload",
    "bootloader": "Chế độ Bootloader",
    "no permissions": "Thiếu quyền truy cập USB",
}

BATTERY_STATUS_LABELS: dict[str, str] = {
    "1": "Không rõ",
    "2": "Đang sạc",
    "3": "Đang xả (dùng pin)",
    "4": "Không sạc",
    "5": "Đã đầy",
}

BATTERY_HEALTH_MAP: dict[str, tuple[str, str]] = {
    "1": ("Không rõ", "info"),
    "2": ("Tốt (Good)", "good"),
    "3": ("Quá nhiệt (Overheat)", "critical"),
    "4": ("Hỏng / chai nặng (Dead)", "critical"),
    "5": ("Quá áp (Over voltage)", "critical"),
    "6": ("Lỗi không xác định", "critical"),
    "7": ("Quá lạnh (Cold)", "warn"),
    "unknown": ("Không rõ", "info"),
    "good": ("Tốt (Good)", "good"),
    "overheat": ("Quá nhiệt (Overheat)", "critical"),
    "dead": ("Hỏng / chai nặng (Dead)", "critical"),
    "over voltage": ("Quá áp (Over voltage)", "critical"),
    "over_voltage": ("Quá áp (Over voltage)", "critical"),
    "unspecified failure": ("Lỗi không xác định", "critical"),
    "cold": ("Quá lạnh (Cold)", "warn"),
}

THERMAL_STATUS_MAP: dict[str, tuple[str, str, int]] = {
    "0": ("Bình thường (NONE)", "good", 100),
    "1": ("Hơi ấm (LIGHT)", "good", 88),
    "2": ("Ấm vừa (MODERATE)", "warn", 70),
    "3": ("Nóng / giảm hiệu năng (SEVERE)", "critical", 45),
    "4": ("Rất nóng (CRITICAL)", "critical", 25),
    "5": ("Khẩn cấp (EMERGENCY)", "critical", 10),
    "6": ("Nguy cơ tự tắt máy (SHUTDOWN)", "critical", 0),
}

NFC_FEATURE_LABELS: dict[str, str] = {
    "android.hardware.nfc": "Phần cứng NFC cơ bản",
    "android.hardware.nfc.any": "Hỗ trợ NFC (tổng quát)",
    "android.hardware.nfc.hce": "HCE - Giả lập thẻ (thanh toán / thẻ ảo)",
    "android.hardware.nfc.hcef": "HCE-F - Giả lập thẻ FeliCa",
    "android.hardware.nfc.uicc": "UICC - Secure Element trên SIM",
    "android.hardware.nfc.ese": "eSE - Secure Element nhúng",
    "android.hardware.nfc.beam": "Android Beam (truyền dữ liệu cũ)",
    "android.software.nfc": "Phần mềm NFC",
}

NFC_STATE_LABELS: dict[str, str] = {
    "on": "ĐANG BẬT",
    "off": "ĐANG TẮT",
    "turning_on": "ĐANG BẬT LÊN...",
    "turning_off": "ĐANG TẮT ĐI...",
    "unknown": "KHÔNG RÕ",
}

NUMERIC_NFC_STATES: dict[str, str] = {
    "1": "off",
    "2": "turning_on",
    "3": "on",
    "4": "turning_off",
}

SCREEN_STATE_LABELS: dict[str, str] = {
    "OFF_LOCKED": "Tắt & đang khóa",
    "OFF_UNLOCKED": "Tắt & đã mở khóa",
    "ON_LOCKED": "Sáng & đang khóa",
    "ON_UNLOCKED": "Sáng & đã mở khóa",
    "DOZE": "Chế độ chờ (Doze)",
    "OFF": "Tắt",
    "ON": "Sáng",
}

SIM_STATE_LABELS: dict[str, str] = {
    "READY": "Sẵn sàng",
    "LOADED": "Đã nhận SIM",
    "ABSENT": "Không có SIM",
    "PIN_REQUIRED": "Đang khóa mã PIN",
    "PUK_REQUIRED": "Đang khóa mã PUK",
    "NETWORK_LOCKED": "Khóa mạng",
    "NOT_READY": "Chưa sẵn sàng",
    "PERM_DISABLED": "Bị vô hiệu hóa",
    "UNKNOWN": "Không rõ",
}

KEY_HARDWARE_FEATURES: list[tuple[str, str]] = [
    ("android.hardware.telephony", "Nghe gọi / Mạng di động"),
    ("android.hardware.wifi", "Wi-Fi"),
    ("android.hardware.wifi.direct", "Wi-Fi Direct"),
    ("android.hardware.bluetooth", "Bluetooth"),
    ("android.hardware.bluetooth_le", "Bluetooth Low Energy (BLE)"),
    ("android.hardware.location.gps", "Định vị GPS"),
    ("android.hardware.camera", "Camera sau"),
    ("android.hardware.camera.front", "Camera trước"),
    ("android.hardware.camera.flash", "Đèn flash"),
    ("android.hardware.camera.autofocus", "Tự động lấy nét"),
    ("android.hardware.fingerprint", "Cảm biến vân tay"),
    ("android.hardware.biometrics.face", "Nhận diện khuôn mặt"),
    ("android.hardware.biometrics.iris", "Nhận diện mống mắt"),
    ("android.hardware.nfc", "NFC"),
    ("android.hardware.usb.host", "USB Host / OTG"),
    ("android.hardware.microphone", "Micro"),
    ("android.hardware.vulkan.level", "Đồ họa Vulkan"),
    ("android.hardware.telephony.esim", "eSIM"),
    ("android.hardware.telephony.euicc", "eUICC / eSIM"),
]

NFC_LOG_TAG_RE = re.compile(
    r"(?:nfc|felica|ndef|isodep|mifare|hostemulation|cardemulation|registeredaid|"
    r"nci|libnfc|nqnfc|nxpnfc|nxptml|nxphal|secnfc|stnfc|mtknfc|brcmnfc|"
    r"tagdispatcher|nativetag|rf_intf)",
    re.IGNORECASE,
)

NFC_TAG_EVENT_RE = re.compile(
    r"(?:tag\s*discover|ontagdiscover|notifytagdiscover|dispatchtag|handletag|"
    r"ndef|isodep|mifare|nfca|nfcb|nfcf|nfcv|techlist|rf_intf_activated|"
    r"rf\s*field|select\s*aid|aid\s*routed|hce\s*event|apdu|poll\s*result|"
    r"present\s*tag|tag\s*lost|tag\s*removed|card\s*detected)",
    re.IGNORECASE,
)

NFC_PROP_KEY_RE = re.compile(
    r"(?:^|[._-])(?:nfc|felica|ese|st21nfc|st54\w*|pn54\d*|pn55\d*|nq[234]\d\d|sn1[01]\d|sn2[02]\d|s3nrn\w*|s3fwrn\w*|bcm2079\w*)(?:$|[._-])"
    r"|nfc_hal|nfc_nci|sec_nfc|libnfc|nxpnfc|stnfc|mtknfc",
    re.IGNORECASE,
)

DUMPSYS_CHIP_RE = re.compile(
    r"(?:\bfw\s*:|fw\s*version|firmware|chip\s*(?:name|id|ver|type)|hw\s*version|"
    r"controller|libnfc|nci\s*version|mw\s*version|vendor\s*name|"
    r"s\.lsi|s3fwrn|s3nrn|sec_nfc|pn54\d|pn55\d|nq[234]\d\d|sn1[01]0|sn220|st21nfc|st54|bcm2079|"
    r"nfc\s*hal|nfc\s*chip)",
    re.IGNORECASE,
)

DUMPSYS_BOOL_FIELDS: list[tuple[str, str, str]] = [
    ("mIsHceCapable", "hce_capable", "Hỗ trợ HCE (dumpsys)"),
    ("mIsHceFCapable", "hcef_capable", "Hỗ trợ HCE-F (dumpsys)"),
    ("mIsSecureNfcSupported", "secure_nfc_supported", "Hỗ trợ Secure NFC"),
    ("mIsSecureNfcEnabled", "secure_nfc_enabled", "Đang bật Secure NFC"),
    ("mIsReaderOptionSupported", "reader_option_supported", "Hỗ trợ tùy chọn đầu đọc"),
    ("mIsReaderOptionEnabled", "reader_option_enabled", "Đang bật đầu đọc thẻ"),
    ("mIsNdefPushEnabled", "ndef_push_enabled", "Android Beam / NDEF Push"),
    ("mIsAlwaysOnSupported", "always_on_supported", "Hỗ trợ NFC Always-On"),
    ("mIsWlcCapable", "wlc_capable", "Hỗ trợ sạc không dây NFC (WLC)"),
    ("mIsTagAppPrefSupported", "tag_app_pref_supported", "Hỗ trợ chọn ứng dụng thẻ"),
    ("mPollingPaused", "polling_paused", "Đang tạm dừng dò thẻ"),
    ("mIsObservedModeEnabled", "observed_mode_enabled", "Đang bật Observe Mode"),
    ("mInProvisionMode", "in_provision_mode", "Đang ở chế độ cài đặt ban đầu"),
    ("mIsTagPresent", "tag_present", "Đang có thẻ NFC trước ăng-ten"),
]


@dataclass
class AdbDevice:
    serial: str
    state: str
    model: str = ""
    product: str = ""
    device: str = ""
    transport_id: str = ""
    raw_line: str = ""

    @property
    def state_label(self) -> str:
        if self.state in DEVICE_STATE_LABELS:
            return DEVICE_STATE_LABELS[self.state]
        if self.state.startswith("no permissions"):
            return DEVICE_STATE_LABELS["no permissions"]
        return self.state

    @property
    def display_name(self) -> str:
        name = self.model.replace("_", " ").strip() if self.model else ""
        if name:
            return f"{name} ({self.serial}) — {self.state_label}"
        return f"{self.serial} — {self.state_label}"


@dataclass
class CheckItem:
    key: str
    label: str
    value: str
    status: str = "info"  # good | warn | critical | info | na
    detail: str = ""


@dataclass
class SectionResult:
    key: str
    title: str
    status: str = "na"  # good | warn | critical | info | na
    score: Optional[int] = None  # 0..100 or None when not scored
    summary: str = ""
    items: list[CheckItem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)


@dataclass
class HealthReport:
    checked_at: str
    serial: str
    device_state: str
    adb_path: str
    device_label: str = ""
    manufacturer: str = ""
    model: str = ""
    android_version: str = ""
    sdk_int: str = ""
    platform: str = ""
    overall_score: Optional[int] = None
    overall_status: str = "na"  # good | warn | critical | na
    overall_label: str = ""
    overall_summary: str = ""
    sections: dict[str, SectionResult] = field(default_factory=dict)
    recommendations: list[str] = field(default_factory=list)
    raw_outputs: dict[str, str] = field(default_factory=dict)

    def to_dict(self, include_raw: bool = False) -> dict:
        data = asdict(self)
        if not include_raw:
            data.pop("raw_outputs", None)
        return data


# ==========================
# Helpers & ADB execution
# ==========================

def find_adb(custom_path: Optional[str] = None) -> Optional[str]:
    """Tìm đường dẫn adb khả dụng."""
    if custom_path:
        expanded = os.path.expandvars(os.path.expanduser(custom_path))
        if os.path.isfile(expanded):
            return os.path.abspath(expanded)
        found_custom = shutil.which(custom_path)
        return found_custom if found_custom else None

    in_path = shutil.which("adb")
    if in_path:
        return in_path

    candidates: list[str] = []
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        home = os.environ.get("USERPROFILE", "")
        android_home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT", "")
        candidates.extend(
            [
                os.path.join(pf, "platform-tools", "adb.exe"),
                os.path.join(pf86, "platform-tools", "adb.exe"),
                os.path.join(local_app_data, "Android", "Sdk", "platform-tools", "adb.exe"),
                os.path.join(android_home, "platform-tools", "adb.exe") if android_home else "",
                os.path.join(home, "platform-tools", "adb.exe"),
                r"C:\platform-tools\adb.exe",
                r"C:\adb\adb.exe",
            ]
        )
    else:
        home = os.path.expanduser("~")
        android_home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT", "")
        candidates.extend(
            [
                os.path.join(android_home, "platform-tools", "adb") if android_home else "",
                os.path.join(home, "Android", "Sdk", "platform-tools", "adb"),
                os.path.join(home, "Library", "Android", "sdk", "platform-tools", "adb"),
                "/opt/homebrew/bin/adb",
                "/usr/local/bin/adb",
                "/usr/bin/adb",
            ]
        )
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def run_adb(
    adb_path: str,
    args: list[str],
    serial: Optional[str] = None,
    timeout: float = 10.0,
) -> tuple[int, str, str]:
    """Chạy lệnh adb an toàn không dùng shell=True."""
    cmd = [adb_path]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=SUBPROCESS_FLAGS,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired:
        return -1, "", f"Hết thời gian chờ ({timeout:.0f}s) khi chạy: {' '.join(args)}"
    except OSError as exc:
        return -2, "", f"Không thể thực thi ADB: {exc}"


def parse_adb_devices(output: str) -> list[AdbDevice]:
    devices: list[AdbDevice] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith("*"):
            continue
        low = line.lower()
        if low.startswith("list of devices attached") or low.startswith("adb server version"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial = parts[0]
        if parts[1] == "no" and len(parts) >= 3 and parts[2].startswith("permissions"):
            state = "no permissions"
            meta_tokens = parts[3:]
        else:
            state = parts[1]
            meta_tokens = parts[2:]
        meta: dict[str, str] = {}
        for token in meta_tokens:
            if ":" in token:
                k, v = token.split(":", 1)
                meta[k] = v
        devices.append(
            AdbDevice(
                serial=serial,
                state=state,
                model=meta.get("model", ""),
                product=meta.get("product", ""),
                device=meta.get("device", ""),
                transport_id=meta.get("transport_id", ""),
                raw_line=line,
            )
        )
    return devices


def list_devices(adb_path: str, timeout: float = 10.0) -> tuple[list[AdbDevice], Optional[str]]:
    code, out, err = run_adb(adb_path, ["devices", "-l"], timeout=timeout)
    if code != 0:
        return [], f"Không thể chạy `adb devices -l`: {(err or out).strip() or f'Mã lỗi {code}'}"
    return parse_adb_devices(out), None


def format_bytes_gb(num_bytes: float) -> str:
    gb = num_bytes / (1024**3)
    if gb >= 1.0:
        return f"{gb:.1f} GB"
    mb = num_bytes / (1024**2)
    return f"{mb:.0f} MB"


def format_duration_vn(seconds: float) -> str:
    total = int(max(0, seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days} ngày")
    if hours:
        parts.append(f"{hours} giờ")
    if mins or not parts:
        parts.append(f"{mins} phút")
    return " ".join(parts)


def _clamp_score(val: float) -> int:
    return int(round(max(0.0, min(100.0, val))))


def _score_to_status(score: Optional[int]) -> str:
    if score is None:
        return "na"
    if score >= 85:
        return "good"
    if score >= 60:
        return "warn"
    return "critical"


def _to_int(val: str) -> Optional[int]:
    try:
        return int(val.strip())
    except (ValueError, AttributeError):
        return None


def _to_float(val: str) -> Optional[float]:
    try:
        return float(val.strip())
    except (ValueError, AttributeError):
        return None


# ==========================
# Low-level Parsers
# ==========================

def parse_getprop(output: str) -> dict[str, str]:
    props: dict[str, str] = {}
    pat = re.compile(r"^\[([^\]]+)\]:\s*\[(.*)\]$")
    for line in output.splitlines():
        m = pat.match(line.strip())
        if m:
            props[m.group(1).strip()] = m.group(2).strip()
    return props


def parse_pm_features(output: str) -> dict[str, str]:
    features: dict[str, str] = {}
    for raw in output.splitlines():
        line = raw.strip()
        if not line.startswith("feature:"):
            continue
        item = line[8:].strip()
        if not item:
            continue
        if "=" in item:
            name, ver = item.split("=", 1)
            features[name.strip()] = ver.strip()
        else:
            features[item] = ""
    return features


def parse_uptime_seconds(proc_uptime: str) -> Optional[float]:
    parts = proc_uptime.strip().split()
    if not parts:
        return None
    return _to_float(parts[0])


def parse_battery_dumpsys(output: str) -> dict:
    """Phân tích `dumpsys battery` (ưu tiên giá trị đầu tiên, tránh section phụ ghi đè)."""
    info: dict = {}
    kv_pat = re.compile(r"^\s*([A-Za-z0-9 _.-]+?)\s*:\s*(.*?)\s*$")
    for line in output.splitlines():
        m = kv_pat.match(line)
        if not m:
            continue
        key = m.group(1).strip().lower()
        val = m.group(2).strip()
        if key == "ac powered" and "ac_powered" not in info:
            info["ac_powered"] = val.lower() == "true"
        elif key == "usb powered" and "usb_powered" not in info:
            info["usb_powered"] = val.lower() == "true"
        elif key == "wireless powered" and "wireless_powered" not in info:
            info["wireless_powered"] = val.lower() == "true"
        elif key == "dock powered" and "dock_powered" not in info:
            info["dock_powered"] = val.lower() == "true"
        elif key == "present" and "present" not in info:
            info["present"] = val.lower() == "true"
        elif key == "level" and "level" not in info:
            lvl = _to_int(val)
            if lvl is not None:
                info["level"] = lvl
        elif key == "scale" and "scale" not in info:
            sc = _to_int(val)
            if sc is not None and sc > 0:
                info["scale"] = sc
        elif key == "status" and "status" not in info:
            info["status"] = val
        elif key in ("health", "battery health"):
            norm_h = val.lower()
            if norm_h in BATTERY_HEALTH_MAP:
                # Cho phép ghi đè nếu giá trị cũ là "1" (unknown) và giá trị mới rõ ràng hơn.
                if "health" not in info or (str(info["health"]).lower() in ("1", "unknown") and norm_h not in ("1", "unknown")):
                    info["health"] = val
        elif key == "voltage" and "voltage_mv" not in info:
            v = _to_int(val)
            if v is not None:
                info["voltage_mv"] = v // 1000 if v > 100_000 else v
        elif key == "temperature" and "temperature_c" not in info:
            t = _to_float(val)
            if t is not None:
                info["temperature_c"] = round(t / 10.0, 1) if abs(t) > 100 else round(t, 1)
        elif key == "technology" and "technology" not in info and val:
            info["technology"] = val
        elif key == "charge counter" and "charge_counter_mah" not in info:
            cc = _to_int(val)
            if cc is not None:
                info["charge_counter_mah"] = round(cc / 1000.0, 1) if cc > 20_000 else float(cc)
        elif key in ("cycle count", "mcyclecount") and "cycle_count" not in info:
            c = _to_int(val)
            if c is not None and c >= 0:
                info["cycle_count"] = c
        elif key == "msavedbatteryasoc" and "samsung_asoc_pct" not in info:
            asoc = _to_int(val)
            if asoc is not None and 0 < asoc <= 100:
                info["samsung_asoc_pct"] = asoc
        elif key == "msavedbatteryusage" and "samsung_cycles_est" not in info:
            usage = _to_int(val)
            if usage is not None and usage >= 0:
                info["samsung_cycles_est"] = round(usage / 100.0, 1)
        elif key == "max charging current" and "max_charging_ma" not in info:
            cur = _to_int(val)
            if cur is not None and cur > 0:
                info["max_charging_ma"] = round(cur / 1000.0) if cur > 20_000 else cur
        elif key == "max charging voltage" and "max_charging_mv" not in info:
            mv = _to_int(val)
            if mv is not None and mv > 0:
                info["max_charging_mv"] = round(mv / 1000.0) if mv > 25_000 else mv
        elif key == "current now" and "current_now_ma" not in info:
            cn = _to_int(val)
            if cn is not None:
                info["current_now_ma"] = round(cn / 1000.0, 1) if abs(cn) > 20_000 else float(cn)
    return info


def parse_sysfs_battery(output: str) -> dict:
    """Phân tích output `key=value` đọc từ `/sys/class/power_supply/battery/*`."""
    data: dict = {}
    for raw in output.splitlines():
        line = raw.strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().lower()
        v = v.strip()
        num = _to_int(v)
        if k == "charge_full" and num and num > 0:
            data["charge_full_mah"] = round(num / 1000.0, 1) if num > 25_000 else float(num)
        elif k == "charge_full_design" and num and num > 0:
            data["charge_full_design_mah"] = round(num / 1000.0, 1) if num > 25_000 else float(num)
        elif k == "cycle_count" and num is not None and num >= 0:
            data["cycle_count"] = num
        elif k == "health" and v:
            data["sysfs_health"] = v
    if "charge_full_mah" in data and "charge_full_design_mah" in data:
        design = data["charge_full_design_mah"]
        full = data["charge_full_mah"]
        if 500 <= design <= 30_000 and 100 <= full <= design * 1.25:
            data["capacity_pct"] = round(min(100.0, (full / design) * 100.0), 1)
    return data


def parse_storage_df(output: str) -> list[dict]:
    """Phân tích `df -k` (xử lý cả dòng filesystem dài bị xuống dòng)."""
    tokens_lines = output.splitlines()
    entries: list[dict] = []
    pending_fs = ""
    for raw in tokens_lines:
        line = raw.strip()
        if not line:
            continue
        if line.lower().startswith("filesystem"):
            continue
        parts = line.split()
        if len(parts) == 1:
            pending_fs = parts[0]
            continue
        if pending_fs and len(parts) >= 5 and _to_int(parts[0]) is not None:
            parts = [pending_fs] + parts
            pending_fs = ""
        else:
            pending_fs = ""
        if len(parts) < 6:
            continue
        fs, total_k, used_k, avail_k, pct_s, mount = parts[0], parts[1], parts[2], parts[3], parts[4], parts[5]
        total = _to_int(total_k)
        used = _to_int(used_k)
        avail = _to_int(avail_k)
        pct_match = re.match(r"(\d+)%", pct_s)
        if total is None or used is None or avail is None or total <= 0:
            continue
        pct = float(pct_match.group(1)) if pct_match else round((used / total) * 100.0, 1)
        entries.append(
            {
                "filesystem": fs,
                "mount": mount,
                "total_bytes": total * 1024,
                "used_bytes": used * 1024,
                "avail_bytes": avail * 1024,
                "use_pct": pct,
            }
        )
    return entries


def parse_diskstats(output: str) -> dict:
    """Phân tích thông tin độ trễ và dung lượng phân loại từ `dumpsys diskstats`."""
    data: dict = {}
    lat_m = re.search(r"Latency:\s*(\d+)\s*ms\s*\[512B Data Write\]", output, re.IGNORECASE)
    if lat_m:
        data["write_latency_ms"] = int(lat_m.group(1))

    # Tốc độ / phân loại dung lượng (bytes)
    size_keys = {
        "app size": "app_bytes",
        "app data size": "app_data_bytes",
        "app cache size": "app_cache_bytes",
        "photos size": "photos_bytes",
        "videos size": "videos_bytes",
        "audio size": "audio_bytes",
        "downloads size": "downloads_bytes",
        "other size": "other_bytes",
    }
    for label, out_key in size_keys.items():
        m = re.search(rf"(?im)^\s*{re.escape(label)}\s*:\s*(\d+)", output)
        if m:
            data[out_key] = int(m.group(1))

    free_m = re.search(r"Data-Free:\s*(\d+)K\s*/\s*(\d+)K", output, re.IGNORECASE)
    if free_m:
        data["data_free_bytes"] = int(free_m.group(1)) * 1024
        data["data_total_bytes"] = int(free_m.group(2)) * 1024

    bench_m = re.search(r"Recent Disk Write Speed\s*\(kB/s\)\s*=\s*(\d+)", output, re.IGNORECASE)
    if bench_m:
        data["write_speed_mbs"] = round(int(bench_m.group(1)) / 1024.0, 1)
    return data


def parse_meminfo(output: str) -> dict:
    """Phân tích `/proc/meminfo` (đơn vị kB)."""
    raw: dict[str, int] = {}
    for line in output.splitlines():
        m = re.match(r"^([A-Za-z0-9_()]+):\s*(\d+)", line.strip())
        if m:
            raw[m.group(1)] = int(m.group(2))
    total_kb = raw.get("MemTotal", 0)
    if total_kb <= 0:
        return {}
    avail_kb = raw.get("MemAvailable")
    if avail_kb is None:
        avail_kb = raw.get("MemFree", 0) + raw.get("Buffers", 0) + raw.get("Cached", 0)
    used_kb = max(0, total_kb - avail_kb)
    swap_total_kb = raw.get("SwapTotal", 0)
    swap_free_kb = raw.get("SwapFree", 0)
    return {
        "total_bytes": total_kb * 1024,
        "avail_bytes": avail_kb * 1024,
        "used_bytes": used_kb * 1024,
        "use_pct": round((used_kb / total_kb) * 100.0, 1),
        "swap_total_bytes": swap_total_kb * 1024,
        "swap_used_bytes": max(0, swap_total_kb - swap_free_kb) * 1024,
    }


def parse_cpuinfo_dumpsys(output: str) -> dict:
    """Phân tích `dumpsys cpuinfo` lấy tổng CPU%, iowait và top tiến trình."""
    data: dict = {"top_processes": []}
    total_m = re.search(
        r"(?im)^\s*(\d+(?:\.\d+)?)%\s+TOTAL:\s*(.*?)$",
        output,
    )
    if total_m:
        data["total_pct"] = float(total_m.group(1))
        detail = total_m.group(2)
        for key in ("user", "kernel", "iowait", "irq", "softirq"):
            km = re.search(rf"(\d+(?:\.\d+)?)%\s+{key}\b", detail, re.IGNORECASE)
            if km:
                data[f"{key}_pct"] = float(km.group(1))

    proc_pat = re.compile(r"^\s*(\d+(?:\.\d+)?)%\s+(\d+)/([^:]+):")
    for line in output.splitlines():
        pm = proc_pat.match(line)
        if pm:
            pct = float(pm.group(1))
            if pct > 0.0:
                data["top_processes"].append(
                    {"pct": pct, "pid": pm.group(2), "name": pm.group(3).strip()}
                )
            if len(data["top_processes"]) >= 5:
                break
    return data


def parse_thermalservice(output: str) -> dict:
    """Phân tích `dumpsys thermalservice`."""
    data: dict = {"status_code": None, "temps": []}
    sm = re.search(r"(?im)^\s*Thermal Status:\s*(\d+)", output)
    if sm:
        data["status_code"] = sm.group(1)

    # Ưu tiên mục "Current temperatures from HAL" để tránh lấy trùng ngưỡng cảnh báo.
    section_text = output
    cur_idx = output.lower().find("current temperatures from hal")
    if cur_idx != -1:
        end_idx = output.lower().find("current cooling devices", cur_idx)
        section_text = output[cur_idx:end_idx] if end_idx != -1 else output[cur_idx:]

    temp_pat = re.compile(
        r"Temperature\{mValue=([-\d.]+),\s*mType=(\d+),\s*mName=([^,]+),\s*mStatus=(\d+)\}"
    )
    seen: set[str] = set()
    for m in temp_pat.finditer(section_text):
        val = _to_float(m.group(1))
        name = m.group(3).strip()
        mtype = int(m.group(2))
        mstatus = int(m.group(4))
        if val is None or val < -10.0 or val > 130.0:
            continue
        if name in seen:
            continue
        seen.add(name)
        data["temps"].append({"name": name, "value_c": round(val, 1), "type": mtype, "status": mstatus})
    return data


def parse_wifi_dumpsys(output: str) -> dict:
    data: dict = {}
    if re.search(r"(?im)\bwi-?fi is enabled\b", output):
        data["enabled"] = True
    elif re.search(r"(?im)\bwi-?fi is disabled\b", output):
        data["enabled"] = False

    # Dòng mWifiInfo SSID: ..., RSSI: -52, Link speed: 866Mbps, Tx Link speed: ..., Frequency: 5180MHz
    info_m = re.search(r"mWifiInfo\s+([^\n]+)", output)
    if info_m:
        line = info_m.group(1)
        if "<unknown ssid>" not in line.lower() and "ssid: none" not in line.lower():
            ssid_m = re.search(r'SSID:\s*"?([^",]+)"?', line)
            if ssid_m:
                data["ssid"] = ssid_m.group(1).strip()
        rssi_m = re.search(r"RSSI:\s*(-?\d+)", line)
        if rssi_m:
            rssi = int(rssi_m.group(1))
            if -120 <= rssi < 0 and rssi != -127:
                data["rssi_dbm"] = rssi
        speed_m = re.search(r"(?<!Tx\s)(?<!Rx\s)Link speed:\s*(\d+)\s*Mbps", line, re.IGNORECASE)
        if not speed_m:
            speed_m = re.search(r"Tx Link speed:\s*(\d+)\s*Mbps", line, re.IGNORECASE)
        if speed_m:
            speed = int(speed_m.group(1))
            if speed > 0:
                data["link_speed_mbps"] = speed
        freq_m = re.search(r"Frequency:\s*(\d+)\s*MHz", line, re.IGNORECASE)
        if freq_m:
            data["frequency_mhz"] = int(freq_m.group(1))
        std_m = re.search(r"Wi-Fi standard:\s*(\d+)", line, re.IGNORECASE)
        if std_m:
            std_map = {"4": "Wi-Fi 4 (n)", "5": "Wi-Fi 5 (ac)", "6": "Wi-Fi 6 (ax)", "7": "Wi-Fi 7 (be)"}
            data["wifi_standard"] = std_map.get(std_m.group(1), f"Std {std_m.group(1)}")
    return data


def parse_bluetooth_dumpsys(output: str) -> dict:
    data: dict = {}
    em = re.search(r"(?im)^\s*enabled\s*:\s*(true|false)\b", output)
    if em:
        data["enabled"] = em.group(1).lower() == "true"
    sm = re.search(r"(?im)^\s*state\s*:\s*([A-Z_]+)\b", output)
    if sm:
        data["state"] = sm.group(1).strip()
    return data


def parse_display_info(wm_size: str, wm_density: str, dumpsys_display: str) -> dict:
    data: dict = {}
    ps = re.search(r"Physical size:\s*(\d+x\d+)", wm_size)
    if ps:
        data["physical_size"] = ps.group(1)
    osize = re.search(r"Override size:\s*(\d+x\d+)", wm_size)
    if osize:
        data["override_size"] = osize.group(1)
    pd = re.search(r"Physical density:\s*(\d+)", wm_density)
    if pd:
        data["physical_density"] = int(pd.group(1))
    od = re.search(r"Override density:\s*(\d+)", wm_density)
    if od:
        data["override_density"] = int(od.group(1))

    if dumpsys_display:
        # Tần số quét hiện tại
        fps_m = re.search(r"(?:renderFrameRate|refreshRate|vsyncRate)[=\s:]+(\d+(?:\.\d+)?)", dumpsys_display)
        if not fps_m:
            fps_m = re.search(r"activeMode=.*?fps=(\d+(?:\.\d+)?)", dumpsys_display)
        if fps_m:
            fps = _to_float(fps_m.group(1))
            if fps and 10 <= fps <= 360:
                data["refresh_rate_hz"] = round(fps, 1)
        # Tần số quét hỗ trợ cao nhất
        all_fps = [float(x) for x in re.findall(r"fps=(\d+(?:\.\d+)?)", dumpsys_display) if 10 <= float(x) <= 360]
        if all_fps:
            data["max_refresh_rate_hz"] = round(max(all_fps), 1)
        st_m = re.search(r"mScreenState=([A-Z_]+)", dumpsys_display)
        if st_m:
            data["screen_state"] = st_m.group(1)
        hdr_m = re.search(r"supportedHdrTypes=\[([^\]]*)\]", dumpsys_display)
        if hdr_m and hdr_m.group(1).strip():
            data["hdr_types"] = hdr_m.group(1).strip()
    return data


def parse_sensorservice(output: str) -> dict:
    """Đếm và nhận diện các cảm biến phần cứng chính từ `dumpsys sensorservice`."""
    data: dict = {"count": 0, "detected": []}
    m = re.search(r"Total\s+(\d+)\s+h/w sensors", output, re.IGNORECASE)
    if m:
        data["count"] = int(m.group(1))
    else:
        # Fallback đếm dòng handle dạng `0x00000001)`
        handles = re.findall(r"^\s*0x[0-9a-fA-F]+\)", output, re.MULTILINE)
        data["count"] = len(handles)

    low = output.lower()
    checks = [
        ("accelerometer", "Gia tốc kế"),
        ("gyroscope", "Con quay hồi chuyển"),
        ("magnetic", "La bàn / Từ kế"),
        ("proximity", "Cảm biến tiệm cận"),
        ("light", "Cảm biến ánh sáng"),
        ("pressure|barometer", "Áp kế"),
        ("step_counter|step counter", "Đếm bước chân"),
        ("gravity", "Cảm biến trọng lực"),
        ("rotation", "Vector xoay"),
    ]
    for pattern, label in checks:
        if re.search(pattern, low):
            data["detected"].append(label)
    return data


LAST_KMSG_PANIC_RE = re.compile(
    r"(?:kernel\s+panic|internal\s+error:\s*oops|\boops:|bug:\s+unable\s+to\s+handle|"
    r"watchdog\s+(?:bite|bark|reset)|tzbsp_err)",
    re.IGNORECASE,
)


def scan_last_kmsg_for_panics(
    adb_path: str,
    serial: str,
    timeout: float = 8.0,
    max_bytes: int = 12 * 1024 * 1024,
) -> tuple[str, list[str]]:
    """Quét nội dung SYSTEM_LAST_KMSG theo luồng (không nạp toàn bộ vào biến shell)."""
    cmd = [adb_path, "-s", serial, "shell", "dumpsys", "dropbox", "--print", "SYSTEM_LAST_KMSG"]
    proc: Optional[subprocess.Popen[str]] = None
    hits: list[str] = []
    bytes_read = 0
    saw_content = False
    deadline = time.monotonic() + max(2.0, timeout)
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=SUBPROCESS_FLAGS,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            if time.monotonic() > deadline:
                return "timeout", hits
            bytes_read += len(line)
            stripped = line.strip()
            if stripped:
                low = stripped.lower()
                if (
                    "securityexception" in low
                    or "permission denial" in low
                    or low.startswith(("adb:", "error:", "can't find service"))
                ):
                    return "unreadable", []
                if not low.startswith(("drop box contents:", "(no entries", "max entries:", "low priority", "===")):
                    saw_content = True
                if LAST_KMSG_PANIC_RE.search(stripped) and stripped not in hits:
                    hits.append(stripped[:160])
                    if len(hits) >= 5:
                        return "checked_panic", hits
            if bytes_read >= max_bytes:
                break
        if hits:
            return "checked_panic", hits
        rc = proc.wait(timeout=1.5) if bytes_read < max_bytes else 0
        if rc != 0 or not saw_content:
            return "unreadable", []
        return "checked_clean", []
    except OSError:
        return "unreadable", []
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


def parse_dropbox_summary(output: str) -> dict:
    """Đếm các sự kiện trong `dumpsys dropbox` và lưu vài sự kiện lỗi gần nhất.

    Tách riêng `last_kmsg` khỏi `kernel_panic` vì trên Samsung (One UI),
    `SYSTEM_LAST_KMSG` thường được ghi cả khi khởi động lại bình thường.
    """
    counts: dict = {
        "app_crash": 0,
        "app_anr": 0,
        "system_crash": 0,
        "watchdog": 0,
        "kernel_panic": 0,
        "last_kmsg": 0,
        "system_restart": 0,
        "recent_events": [],
    }
    ts_pat = re.compile(r"^\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+(\S+)")
    error_events: list[str] = []
    for line in output.splitlines():
        low = line.lower()
        is_err = False
        if "data_app_crash" in low:
            counts["app_crash"] += 1
            is_err = True
        elif "data_app_anr" in low or "system_app_anr" in low:
            counts["app_anr"] += 1
            is_err = True
        elif "system_app_crash" in low or "system_server_crash" in low:
            counts["system_crash"] += 1
            is_err = True
        elif "watchdog" in low:
            counts["watchdog"] += 1
            is_err = True
        elif "kernel_panic" in low or "apanic" in low:
            counts["kernel_panic"] += 1
            is_err = True
        elif "last_kmsg" in low:
            counts["last_kmsg"] += 1
        elif "system_restart" in low:
            counts["system_restart"] += 1
        if is_err:
            tm = ts_pat.match(line)
            if tm:
                error_events.append(f"{tm.group(1)} {tm.group(2)}")
    counts["recent_events"] = error_events[-3:]
    return counts


# ==========================
# NFC Parsers (kế thừa & tối ưu)
# ==========================

def parse_service_check_nfc(output: str) -> Optional[bool]:
    lower = output.lower()
    if re.search(r"service\s+nfc\s*:\s*not\s+found", lower):
        return False
    if re.search(r"service\s+nfc\s*:\s*found", lower):
        return True
    return None


def _normalize_nfc_state(value: str) -> Optional[str]:
    v = value.strip().lower().replace("-", "_").replace(" ", "_")
    if v in ("on", "enabled", "state_on", "nfc_on"):
        return "on"
    if v in ("off", "disabled", "state_off", "nfc_off"):
        return "off"
    if v in ("turning_on", "state_turning_on", "enabling"):
        return "turning_on"
    if v in ("turning_off", "state_turning_off", "disabling"):
        return "turning_off"
    return NUMERIC_NFC_STATES.get(v)


def parse_cmd_nfc_status(output: str) -> str:
    if not output:
        return "unknown"
    lower = output.lower()
    if any(
        tok in lower
        for tok in ("unknown command", "can't find service", "no shell command implementation", "service nfc not found")
    ):
        return "unknown"
    if re.search(r"\bnfc\s+(?:is\s+)?turning[\s_]+on\b", lower):
        return "turning_on"
    if re.search(r"\bnfc\s+(?:is\s+)?turning[\s_]+off\b", lower):
        return "turning_off"
    if re.search(r"\bnfc\s+(?:is\s+)?(?:enabled|on)\b", lower):
        return "on"
    if re.search(r"\bnfc\s+(?:is\s+)?(?:disabled|off)\b", lower):
        return "off"
    return "unknown"


def parse_dumpsys_nfc(output: str) -> dict:
    result: dict = {
        "state": "unknown",
        "screen_state": "",
        "flags": {},
        "chip_info": [],
        "default_payment_service": "",
        "registered_hce_services": 0,
        "service_missing": False,
    }
    if not output.strip():
        return result
    low_all = output.lower()
    if "can't find service: nfc" in low_all or "service nfc not found" in low_all:
        result["service_missing"] = True
        return result

    for pat in (
        r"(?im)^\s*mState\s*[=:]\s*([A-Za-z0-9_ ]+?)\s*$",
        r"(?im)^\s*mNfcState\s*[=:]\s*([A-Za-z0-9_]+)\s*$",
        r"(?im)^\s*mNfcAdapterState\s*[=:]\s*([A-Za-z0-9_]+)\s*$",
        r"(?im)^\s*NFC\s+State\s*[=:]\s*([A-Za-z0-9_ ]+?)\s*$",
        r"(?im)^\s*State\s*[=:]\s*(STATE_TURNING_ON|STATE_TURNING_OFF|STATE_ON|STATE_OFF|turning_on|turning_off|on|off|enabled|disabled|[1-4])\s*$",
        r"(?im)\bmState\s*=\s*(STATE_TURNING_ON|STATE_TURNING_OFF|STATE_ON|STATE_OFF|turning_on|turning_off|on|off)\b",
    ):
        m = re.search(pat, output)
        if m:
            norm = _normalize_nfc_state(m.group(1))
            if norm:
                result["state"] = norm
                break

    sm = re.search(r"(?im)^\s*mScreenState\s*[=:]\s*([A-Za-z0-9_]+)", output)
    if sm:
        result["screen_state"] = sm.group(1).strip()

    flags: dict[str, bool] = {}
    for raw_key, out_key, _lbl in DUMPSYS_BOOL_FIELDS:
        fm = re.search(rf"(?im)\b{re.escape(raw_key)}\s*[=:]\s*(true|false)\b", output)
        if fm:
            flags[out_key] = fm.group(1).lower() == "true"
    result["flags"] = flags

    for pat in (
        r"(?im)^\s*(?:Default payment app|Preferred payment service|mPreferredPaymentService|DefaultPaymentApp)\s*[:=]\s*(.+?)\s*$",
        r"(?im)mDefaultPaymentService\s*[:=]\s*(ComponentInfo\{[^}]+\})",
    ):
        pm = re.search(pat, output)
        if pm:
            val = pm.group(1).strip()
            if val.lower() not in ("null", "none", ""):
                result["default_payment_service"] = val
                break

    hce_components: set[str] = set()
    in_hce = False
    for line in output.splitlines():
        s = line.strip()
        low = s.lower()
        if any(mk in low for mk in ("registered aid", "registered services", "apdu services", "card emulation")):
            in_hce = True
        elif in_hce and s.startswith("mState="):
            in_hce = False
        if in_hce:
            for comp in re.findall(r"ComponentInfo\{[^}]+\}", s):
                hce_components.add(comp)
    result["registered_hce_services"] = len(hce_components)

    chips: list[str] = []
    seen: set[str] = set()
    for raw in output.splitlines():
        s = raw.strip()
        if not s or len(s) > 160:
            continue
        if s.startswith(("0:", "1:", "2:", "3:", "AID", "ComponentInfo", "mState", "mScreenState")):
            continue
        if re.search(r"\b[0-9A-Fa-f]{2}(?:\s+[0-9A-Fa-f]{2}){5,}\b", s):
            continue
        if DUMPSYS_CHIP_RE.search(s) and s.lower() not in seen:
            seen.add(s.lower())
            chips.append(s)
            if len(chips) >= 6:
                break
    result["chip_info"] = chips
    return result


# ==========================
# Section Builders
# ==========================

def _build_device_section(props: dict[str, str], uptime_sec: Optional[float], today: Optional[date] = None) -> SectionResult:
    sec = SectionResult(key="device", title=MODULE_TITLES["device"])
    if not props:
        sec.errors.append("Không đọc được thuộc tính thiết bị (getprop).")
        return sec

    mfg = props.get("ro.product.manufacturer", "")
    model = props.get("ro.product.model", "")
    market = (
        props.get("ro.product.marketname")
        or props.get("ro.config.marketing_name")
        or props.get("ro.vendor.oplus.market.name")
        or props.get("ro.product.vendor.marketname")
        or ""
    )
    android_ver = props.get("ro.build.version.release", "")
    sdk = props.get("ro.build.version.sdk", "")
    build_id = props.get("ro.build.display.id") or props.get("ro.build.id", "")
    patch = props.get("ro.build.version.security_patch", "")
    hardware = props.get("ro.hardware", "")
    platform = props.get("ro.board.platform", "")
    abi = props.get("ro.product.cpu.abi", "")
    sku = props.get("ro.boot.hardware.sku", "")

    sec.data = {
        "manufacturer": mfg,
        "model": model,
        "market_name": market,
        "android_version": android_ver,
        "sdk_int": sdk,
        "security_patch": patch,
        "hardware": hardware,
        "platform": platform,
        "uptime_sec": uptime_sec,
    }

    sec.items.append(CheckItem("model", "Model / Tên máy", f"{mfg} {market or model}".strip() or "—", "info"))
    if android_ver:
        sec.items.append(CheckItem("android", "Phiên bản Android", f"Android {android_ver} (API {sdk})" if sdk else android_ver, "info"))
    if build_id:
        sec.items.append(CheckItem("build", "Bản dựng (Build ID)", build_id, "info"))
    if hardware or platform:
        sec.items.append(CheckItem("soc", "Nền tảng / Phần cứng", " / ".join(x for x in (hardware, platform) if x), "info"))
    if abi:
        sec.items.append(CheckItem("abi", "Kiến trúc CPU", abi, "info"))
    if sku:
        sec.items.append(CheckItem("sku", "SKU phần cứng", sku, "info"))

    score = 100
    if patch:
        patch_status = "good"
        patch_detail = ""
        try:
            pdate = datetime.strptime(patch, "%Y-%m-%d").date()
            ref_today = today or date.today()
            age_days = (ref_today - pdate).days
            if age_days > 365:
                patch_status = "warn"
                patch_detail = f"Đã cũ ~{age_days // 30} tháng"
                score -= 20
                sec.notes.append(
                    f"Bản vá bảo mật ({patch}) đã cũ (~{age_days // 30} tháng). "
                    "Nếu máy còn được hỗ trợ hãy kiểm tra cập nhật; nếu máy đã ngừng cập nhật chính thức, "
                    "hãy cẩn trọng khi cài ứng dụng lạ hoặc dùng trình duyệt lỗi thời."
                )
            elif age_days > 180:
                patch_status = "warn"
                patch_detail = f"Đã ~{age_days // 30} tháng"
                score -= 10
            else:
                patch_detail = "Còn mới"
        except ValueError:
            patch_status = "info"
        sec.items.append(CheckItem("patch", "Bản vá bảo mật", patch, patch_status, patch_detail))

    if uptime_sec is not None:
        up_str = format_duration_vn(uptime_sec)
        if uptime_sec > 21 * 86400:
            sec.items.append(CheckItem("uptime", "Thời gian hoạt động (Uptime)", up_str, "warn", "Nên khởi động lại máy"))
            sec.notes.append(f"Máy đã chạy liên tục {up_str} chưa khởi động lại — nên reboot định kỳ để giải phóng bộ nhớ.")
            score -= 10
        else:
            sec.items.append(CheckItem("uptime", "Thời gian hoạt động (Uptime)", up_str, "good"))

    sec.score = _clamp_score(score)
    sec.status = _score_to_status(sec.score)
    sec.summary = f"Android {android_ver or '?'} • Uptime {format_duration_vn(uptime_sec) if uptime_sec is not None else '—'}"
    return sec


def _build_battery_section(bat: dict, sysfs: dict) -> SectionResult:
    sec = SectionResult(key="battery", title=MODULE_TITLES["battery"])
    if not bat:
        sec.errors.append("Không đọc được thông tin pin (`dumpsys battery`).")
        return sec

    level = bat.get("level")
    scale = bat.get("scale") or 100
    pct = round((level / scale) * 100) if level is not None and scale else None
    temp = bat.get("temperature_c")
    voltage = bat.get("voltage_mv")
    status_code = str(bat.get("status", ""))
    health_code = str(bat.get("health", "")).strip()
    health_lookup = health_code.lower()
    if (not health_lookup or health_lookup in ("1", "unknown")) and sysfs.get("sysfs_health"):
        health_lookup = str(sysfs["sysfs_health"]).strip().lower()
    health_lbl, health_status = BATTERY_HEALTH_MAP.get(health_lookup, ("Không rõ", "info"))
    status_lbl = BATTERY_STATUS_LABELS.get(status_code, status_code or "Không rõ")

    sources: list[str] = []
    if bat.get("ac_powered"):
        sources.append("Sạc AC")
    if bat.get("usb_powered"):
        sources.append("USB")
    if bat.get("wireless_powered"):
        sources.append("Không dây")
    if bat.get("dock_powered"):
        sources.append("Dock")
    source_str = ", ".join(sources) if sources else "Không cắm sạc"

    cycle = bat.get("cycle_count")
    if cycle is None:
        cycle = sysfs.get("cycle_count")
    if cycle is None and "samsung_cycles_est" in bat:
        cycle = bat["samsung_cycles_est"]

    wear_pct: Optional[float] = None
    wear_source = ""
    if "samsung_asoc_pct" in bat:
        wear_pct = float(bat["samsung_asoc_pct"])
        wear_source = "Samsung mSavedBatteryAsoc"
    elif "capacity_pct" in sysfs:
        wear_pct = float(sysfs["capacity_pct"])
        wear_source = f"sysfs ({sysfs['charge_full_mah']:.0f}/{sysfs['charge_full_design_mah']:.0f} mAh)"

    sec.data = {
        "level_pct": pct,
        "temperature_c": temp,
        "voltage_mv": voltage,
        "status": status_lbl,
        "power_source": source_str,
        "health_label": health_lbl,
        "health_status": health_status,
        "cycle_count": cycle,
        "wear_capacity_pct": wear_pct,
        "wear_source": wear_source,
        "technology": bat.get("technology", ""),
        "charge_counter_mah": bat.get("charge_counter_mah"),
        "charge_full_mah": sysfs.get("charge_full_mah"),
        "charge_full_design_mah": sysfs.get("charge_full_design_mah"),
    }

    score = 100.0
    if pct is not None:
        lvl_status = "good" if pct >= 20 else "warn" if pct >= 10 else "critical"
        sec.items.append(CheckItem("level", "Mức pin hiện tại", f"{pct}%", lvl_status, f"{status_lbl} • {source_str}"))
    sec.items.append(CheckItem("health", "Tình trạng pin (Android báo)", health_lbl, health_status))
    if health_status == "critical":
        score -= 45
        sec.notes.append(f"Hệ điều hành báo tình trạng pin bất thường ({health_lbl}). Nên kiểm tra/thay pin tại trung tâm uy tín.")
    elif health_status == "warn":
        score -= 15

    if temp is not None:
        if temp > 45:
            t_status = "critical"
            score -= 30
            sec.notes.append(f"Pin đang RẤT NÓNG ({temp:.1f}°C). Ngưng sạc/chơi game và để máy hạ nhiệt ngay.")
        elif temp >= 40:
            t_status = "warn"
            score -= 15
            sec.notes.append(f"Nhiệt độ pin khá cao ({temp:.1f}°C). Hạn chế vừa sạc vừa dùng tác vụ nặng.")
        elif temp < 5:
            t_status = "warn"
            score -= 12
            sec.notes.append(f"Pin đang quá lạnh ({temp:.1f}°C), có thể ảnh hưởng hiệu năng và tốc độ sạc.")
        else:
            t_status = "good"
        sec.items.append(CheckItem("temp", "Nhiệt độ pin", f"{temp:.1f} °C", t_status))

    if voltage is not None:
        if voltage < 3300 or voltage > 4600:
            v_status = "warn"
            score -= 10
            sec.notes.append(f"Điện áp pin ({voltage} mV) nằm ngoài dải thông thường (3.3–4.6 V).")
        else:
            v_status = "good"
        sec.items.append(CheckItem("voltage", "Điện áp pin", f"{voltage} mV ({voltage / 1000:.2f} V)", v_status))

    if wear_pct is not None:
        if wear_pct >= 85:
            w_status = "good"
        elif wear_pct >= 75:
            w_status = "warn"
            score -= 20
            sec.notes.append(
                f"Độ chai pin: dung lượng còn khoảng {wear_pct:.0f}% (nguồn: {wear_source}). "
                "Nếu pin sụt nhanh nên cân nhắc thay pin; nếu đã từng thay pin nhưng chưa reset bộ đếm BMS thì số liệu có thể còn cũ."
            )
        else:
            w_status = "critical"
            score -= 35
            sec.notes.append(
                f"Pin đã chai nhiều (ước tính còn {wear_pct:.0f}% dung lượng gốc). Nên thay pin mới."
            )
        sec.items.append(CheckItem("wear", "Sức khỏe dung lượng pin", f"{wear_pct:.0f}%", w_status, wear_source))
    else:
        sec.items.append(
            CheckItem(
                "wear",
                "Sức khỏe dung lượng pin",
                "Không được máy cung cấp",
                "na",
                "Nhiều máy Android khóa đọc charge_full/design qua ADB không root.",
            )
        )

    if cycle is not None:
        if cycle >= 800:
            c_status = "warn"
            score -= 15
            sec.notes.append(f"Số chu kỳ sạc cao (~{round(cycle)} chu kỳ) — pin có thể đã chai tự nhiên theo thời gian.")
        elif cycle >= 500:
            c_status = "warn"
            score -= 5
        else:
            c_status = "good"
        is_samsung_est = (
            "samsung_cycles_est" in bat
            and bat.get("cycle_count") is None
            and sysfs.get("cycle_count") is None
        )
        note_c = (
            f"Ước tính từ Samsung mSavedBatteryUsage ({cycle:.1f} chu kỳ; lưu ý nếu thay pin chưa reset BMS)"
            if is_samsung_est
            else ""
        )
        cycle_val = f"~{round(cycle)} chu kỳ" if isinstance(cycle, float) else f"{cycle} chu kỳ"
        sec.items.append(CheckItem("cycle", "Số chu kỳ sạc", cycle_val, c_status, note_c))
    else:
        sec.items.append(CheckItem("cycle", "Số chu kỳ sạc", "Không được máy cung cấp", "na"))

    if bat.get("charge_counter_mah") is not None:
        sec.items.append(
            CheckItem(
                "counter",
                "Tích điện tức thời (Charge counter)",
                f"{bat['charge_counter_mah']:.0f} mAh",
                "info",
                "Một số máy (như Samsung) quy đổi theo dung lượng thiết kế nên không phản ánh trực tiếp độ chai pin.",
            )
        )
    if bat.get("current_now_ma") is not None:
        sec.items.append(
            CheckItem(
                "current",
                "Dòng điện hiện tại",
                f"{bat['current_now_ma']:.0f} mA",
                "info",
                "(+) sạc / (−) xả tùy quy ước kernel; qua cổng USB yếu máy có thể tạm ngừng nạp hoặc xả ròng.",
            )
        )
    if bat.get("max_charging_ma") and bat.get("max_charging_mv"):
        watts = (bat["max_charging_ma"] * bat["max_charging_mv"]) / 1_000_000.0
        sec.items.append(
            CheckItem(
                "chg_max",
                "Công suất sạc báo tối đa",
                f"~{watts:.1f} W ({bat['max_charging_mv'] / 1000:.1f}V / {bat['max_charging_ma'] / 1000:.2f}A)",
                "info",
            )
        )
    if bat.get("technology"):
        sec.items.append(CheckItem("tech", "Công nghệ pin", bat["technology"], "info"))

    sec.score = _clamp_score(score)
    sec.status = _score_to_status(sec.score)
    summary_parts = []
    if pct is not None:
        summary_parts.append(f"{pct}%")
    if temp is not None:
        summary_parts.append(f"{temp:.1f}°C")
    summary_parts.append(health_lbl)
    sec.summary = " • ".join(summary_parts)
    return sec


def _build_storage_section(df_entries: list[dict], diskstats: dict) -> SectionResult:
    sec = SectionResult(key="storage", title=MODULE_TITLES["storage"])
    # Ưu tiên /data (bộ nhớ trong người dùng)
    data_entry = next((e for e in df_entries if e["mount"] == "/data"), None)
    if not data_entry:
        data_entry = next((e for e in df_entries if e["mount"] in ("/storage/emulated", "/sdcard")), None)
    if not data_entry and not diskstats:
        sec.errors.append("Không đọc được thông tin dung lượng bộ nhớ (`df -k`).")
        return sec

    score = 100.0
    if data_entry:
        used_pct = data_entry["use_pct"]
        avail_gb = data_entry["avail_bytes"] / (1024**3)
        if used_pct >= 92 or avail_gb < 2.0:
            st = "critical"
            score -= 45
            sec.notes.append(
                f"Bộ nhớ trong gần đầy ({used_pct:.0f}%, chỉ còn {format_bytes_gb(data_entry['avail_bytes'])}). "
                "Nên dọn rác/ảnh/video để tránh giật lag và lỗi cập nhật."
            )
        elif used_pct >= 82 or avail_gb < 5.0:
            st = "warn"
            score -= 20
            sec.notes.append(
                f"Bộ nhớ trong đã dùng {used_pct:.0f}%. Nên giữ trống ít nhất 15–20% để chip nhớ hoạt động bền bỉ."
            )
        else:
            st = "good"

        sec.data["internal"] = data_entry
        sec.items.append(
            CheckItem(
                "data_usage",
                "Bộ nhớ trong (/data)",
                f"{format_bytes_gb(data_entry['used_bytes'])} / {format_bytes_gb(data_entry['total_bytes'])} ({used_pct:.0f}%)",
                st,
                f"Còn trống {format_bytes_gb(data_entry['avail_bytes'])}",
            )
        )

    if diskstats:
        sec.data["diskstats"] = diskstats
        lat = diskstats.get("write_latency_ms")
        if lat is not None:
            if lat > 200:
                l_status = "critical"
                score -= 25
                sec.notes.append(f"Độ trễ ghi bộ nhớ rất cao ({lat} ms) — dấu hiệu bộ nhớ chậm hoặc gần đầy.")
            elif lat > 80:
                l_status = "warn"
                score -= 10
            else:
                l_status = "good"
            sec.items.append(CheckItem("latency", "Độ trễ ghi 512B (diskstats)", f"{lat} ms", l_status))
        if diskstats.get("write_speed_mbs") is not None:
            sec.items.append(CheckItem("wspeed", "Tốc độ ghi gần đây", f"{diskstats['write_speed_mbs']:.1f} MB/s", "info"))
        for key, label in (
            ("app_bytes", "Dung lượng ứng dụng"),
            ("app_data_bytes", "Dữ liệu ứng dụng"),
            ("app_cache_bytes", "Bộ nhớ đệm (Cache)"),
            ("photos_bytes", "Ảnh"),
            ("videos_bytes", "Video"),
            ("audio_bytes", "Âm thanh"),
            ("downloads_bytes", "Tải xuống"),
        ):
            val = diskstats.get(key)
            if val is not None and val > 0:
                sec.items.append(CheckItem(key, label, format_bytes_gb(val), "info"))

    sec.score = _clamp_score(score)
    sec.status = _score_to_status(sec.score)
    if data_entry:
        sec.summary = f"Trống {format_bytes_gb(data_entry['avail_bytes'])} / {format_bytes_gb(data_entry['total_bytes'])} ({data_entry['use_pct']:.0f}% đã dùng)"
    else:
        sec.summary = "Đã đọc diskstats"
    return sec


def _build_performance_section(mem: dict, cpu: dict, core_count: Optional[int]) -> SectionResult:
    sec = SectionResult(key="performance", title=MODULE_TITLES["performance"])
    if not mem and not cpu:
        sec.errors.append("Không đọc được RAM/CPU (`/proc/meminfo`, `dumpsys cpuinfo`).")
        return sec

    score = 100.0
    if mem:
        sec.data["memory"] = mem
        pct = mem["use_pct"]
        if pct >= 92:
            m_st = "critical"
            score -= 35
            sec.notes.append(f"RAM đang dùng rất cao ({pct:.0f}%). Máy có thể bị tải lại app hoặc khựng lag.")
        elif pct >= 82:
            m_st = "warn"
            score -= 15
            sec.notes.append(f"RAM sử dụng khá cao ({pct:.0f}%). Có thể đóng bớt ứng dụng chạy nền.")
        else:
            m_st = "good"
        sec.items.append(
            CheckItem(
                "ram",
                "RAM đang sử dụng",
                f"{format_bytes_gb(mem['used_bytes'])} / {format_bytes_gb(mem['total_bytes'])} ({pct:.0f}%)",
                m_st,
                f"Còn khả dụng {format_bytes_gb(mem['avail_bytes'])}",
            )
        )
        if mem["swap_total_bytes"] > 0:
            swap_pct = (mem["swap_used_bytes"] / mem["swap_total_bytes"]) * 100.0
            sec.items.append(
                CheckItem(
                    "zram",
                    "Swap / zRAM",
                    f"{format_bytes_gb(mem['swap_used_bytes'])} / {format_bytes_gb(mem['swap_total_bytes'])} ({swap_pct:.0f}%)",
                    "info",
                )
            )

    if core_count:
        sec.items.append(CheckItem("cores", "Số nhân CPU", f"{core_count} nhân", "info"))

    if cpu:
        sec.data["cpu"] = cpu
        total = cpu.get("total_pct")
        if total is not None:
            if total >= 85:
                c_st = "critical"
                score -= 30
                sec.notes.append(f"Tải CPU đang rất cao ({total:.1f}%). Kiểm tra các ứng dụng đang chạy nền bên dưới.")
            elif total >= 65:
                c_st = "warn"
                score -= 15
            else:
                c_st = "good"
            detail = ""
            if "user_pct" in cpu and "kernel_pct" in cpu:
                detail = f"user {cpu['user_pct']:.1f}% • kernel {cpu['kernel_pct']:.1f}%"
                if "iowait_pct" in cpu:
                    detail += f" • iowait {cpu['iowait_pct']:.1f}%"
                irq_sum = cpu.get("irq_pct", 0.0) + cpu.get("softirq_pct", 0.0)
                if irq_sum > 0:
                    detail += f" • irq/softirq {irq_sum:.1f}%"
                if core_count and core_count > 1:
                    detail += f" (chuẩn hóa trên {core_count} nhân)"
            sec.items.append(CheckItem("cpu_total", "Tổng tải CPU (snapshot)", f"{total:.1f}%", c_st, detail))
        iowait = cpu.get("iowait_pct")
        if iowait is not None and iowait >= 10:
            score -= 15
            sec.notes.append(f"CPU chờ I/O cao ({iowait:.1f}%) — có thể do bộ nhớ đang ghi/đọc nặng hoặc suy giảm.")
        for idx, proc in enumerate(cpu.get("top_processes", [])[:5], start=1):
            p_detail = (
                f"Tính theo 1 nhân (≈ {proc['pct'] / core_count:.1f}% toàn máy {core_count} nhân)"
                if core_count and core_count > 1
                else ""
            )
            sec.items.append(CheckItem(f"top_{idx}", f"Top CPU #{idx}", f"{proc['name']} ({proc['pct']:.1f}%)", "info", p_detail))

    sec.score = _clamp_score(score)
    sec.status = _score_to_status(sec.score)
    parts = []
    if mem:
        parts.append(f"RAM {mem['use_pct']:.0f}%")
    if cpu and cpu.get("total_pct") is not None:
        parts.append(f"CPU {cpu['total_pct']:.0f}%")
    sec.summary = " • ".join(parts) if parts else "Đã kiểm tra"
    return sec


def _build_thermal_section(thermal: dict) -> SectionResult:
    sec = SectionResult(key="thermal", title=MODULE_TITLES["thermal"])
    code = thermal.get("status_code")
    temps = thermal.get("temps", [])
    if code is None and not temps:
        sec.items.append(CheckItem("thermal", "Dịch vụ nhiệt độ", "Không có dữ liệu từ thermalservice", "na"))
        sec.summary = "Không được máy cung cấp"
        return sec

    sec.data = thermal
    score = 100
    if code is not None:
        label, st, base_score = THERMAL_STATUS_MAP.get(str(code), (f"Mã {code}", "info", 85))
        score = base_score
        sec.items.append(CheckItem("thermal_status", "Trạng thái nhiệt (Android)", label, st))
        if st == "critical":
            sec.notes.append(f"Máy đang quá nhiệt ở mức {label} — hệ thống có thể đang giảm xung (throttling).")
        elif st == "warn":
            sec.notes.append("Máy đang ấm hơn bình thường. Nên tháo ốp dày hoặc nghỉ tải nặng nếu máy nóng lên.")

    # Hiển thị tối đa 12 vùng cảm biến nhiệt nổi bật, sắp xếp giảm dần theo nhiệt độ
    sorted_temps = sorted(temps, key=lambda x: x["value_c"], reverse=True)
    for t in sorted_temps[:12]:
        val = t["value_c"]
        if val >= 75:
            ts = "critical"
        elif val >= 55:
            ts = "warn"
        else:
            ts = "good"
        sec.items.append(CheckItem(f"temp_{t['name']}", f"Cảm biến: {t['name']}", f"{val:.1f} °C", ts))

    sec.score = _clamp_score(score)
    sec.status = _score_to_status(sec.score)
    if code is not None and str(code) in THERMAL_STATUS_MAP:
        sec.summary = THERMAL_STATUS_MAP[str(code)][0]
        if sorted_temps:
            sec.summary += f" • Cao nhất {sorted_temps[0]['value_c']:.1f}°C ({sorted_temps[0]['name']})"
    elif sorted_temps:
        sec.summary = f"Cao nhất {sorted_temps[0]['value_c']:.1f}°C ({sorted_temps[0]['name']})"
    return sec


def _build_connectivity_section(
    wifi: dict,
    bt: dict,
    props: dict[str, str],
    features: dict[str, str],
    airplane_on: Optional[bool],
    location_mode: Optional[str],
) -> SectionResult:
    sec = SectionResult(key="connectivity", title=MODULE_TITLES["connectivity"])
    sec.data = {"wifi": wifi, "bluetooth": bt, "airplane": airplane_on}

    if airplane_on is True:
        sec.items.append(CheckItem("airplane", "Chế độ máy bay", "ĐANG BẬT", "warn"))
        sec.notes.append("Chế độ máy bay đang bật — các kết nối di động/Wi-Fi có thể bị ngắt.")
    elif airplane_on is False:
        sec.items.append(CheckItem("airplane", "Chế độ máy bay", "Tắt", "good"))

    # Wi-Fi
    if "enabled" in wifi:
        if wifi["enabled"]:
            detail = ""
            if "rssi_dbm" in wifi:
                rssi = wifi["rssi_dbm"]
                q = "Tốt" if rssi >= -65 else "Trung bình" if rssi >= -75 else "Yếu"
                detail = f"Tín hiệu {rssi} dBm ({q})"
            if "link_speed_mbps" in wifi:
                detail += f" • {wifi['link_speed_mbps']} Mbps"
            if "frequency_mhz" in wifi:
                freq = wifi["frequency_mhz"]
                band = "6 GHz" if freq >= 5925 else "5 GHz" if freq >= 5000 else "2.4 GHz"
                detail += f" • {band}"
            if "wifi_standard" in wifi:
                detail += f" • {wifi['wifi_standard']}"
            w_val = f"Đang bật ({wifi['ssid']})" if wifi.get("ssid") else "Đang bật"
            w_st = "good" if wifi.get("rssi_dbm", -50) >= -75 else "warn"
            sec.items.append(CheckItem("wifi", "Wi-Fi", w_val, w_st, detail.lstrip(" •")))
        else:
            sec.items.append(CheckItem("wifi", "Wi-Fi", "Đang tắt", "info"))
    elif "android.hardware.wifi" in features:
        sec.items.append(CheckItem("wifi", "Wi-Fi", "Có phần cứng (chưa rõ trạng thái)", "info"))

    # Bluetooth
    if "enabled" in bt:
        st_lbl = "Đang bật" if bt["enabled"] else "Đang tắt"
        sec.items.append(CheckItem("bt", "Bluetooth", st_lbl, "good" if bt["enabled"] else "info", bt.get("state", "")))
    elif "android.hardware.bluetooth" in features:
        sec.items.append(CheckItem("bt", "Bluetooth", "Có phần cứng (chưa rõ trạng thái)", "info"))

    # SIM / Di động
    sim_state = props.get("gsm.sim.state", "")
    operator = props.get("gsm.operator.alpha", "")
    net_type = props.get("gsm.network.type", "")
    multisim = props.get("persist.radio.multisim.config", "")
    if sim_state:
        states = [s.strip() for s in sim_state.split(",") if s.strip()]
        ops = [s.strip() for s in operator.split(",")]
        nets = [s.strip() for s in net_type.split(",")]
        net_labels = {"unknown": "Không rõ", "": "—"}
        slot_parts: list[str] = []
        if len(states) > 1:
            for i, st_raw in enumerate(states):
                st_lbl = SIM_STATE_LABELS.get(st_raw.upper(), st_raw)
                slot_parts.append(f"SIM {i + 1}: {st_lbl}")
            readable = " • ".join(slot_parts)
        else:
            readable = SIM_STATE_LABELS.get(states[0].upper(), states[0])
        detail_parts: list[str] = []
        clean_ops = [o for o in ops if o]
        if clean_ops:
            detail_parts.append(", ".join(clean_ops))
        clean_nets = [net_labels.get(n.lower(), n) for n in nets if n and n.lower() != "unknown"]
        if clean_nets:
            detail_parts.append(", ".join(clean_nets))
        elif any(n.lower() == "unknown" for n in nets):
            detail_parts.append("Loại mạng: Không rõ")
        if multisim:
            ms_map = {"dsds": "2 SIM (DSDS)", "dsda": "2 SIM (DSDA)", "ss": "1 SIM", "tsts": "3 SIM"}
            detail_parts.append(ms_map.get(multisim.lower(), multisim))
        s_status = "good" if any(s.upper() in ("READY", "LOADED") for s in states) else "info"
        sec.items.append(CheckItem("sim", "SIM / Mạng di động", readable, s_status, " • ".join(detail_parts)))

    # GPS
    if "android.hardware.location.gps" in features:
        loc_map = {
            "0": "Đang tắt",
            "1": "Chỉ thiết bị (GPS)",
            "2": "Tiết kiệm pin",
            "3": "Độ chính xác cao",
        }
        loc_val = loc_map.get(location_mode or "", "Có phần cứng GPS")
        sec.items.append(CheckItem("gps", "Định vị GPS", loc_val, "info"))

    # Không trừ điểm vì người dùng chủ động tắt Wi-Fi/BT/không lắp SIM
    sec.score = 80 if airplane_on is True else 100
    sec.status = _score_to_status(sec.score)
    summary_parts = []
    if "enabled" in wifi:
        summary_parts.append(f"Wi-Fi: {'Bật' if wifi['enabled'] else 'Tắt'}")
    if "enabled" in bt:
        summary_parts.append(f"BT: {'Bật' if bt['enabled'] else 'Tắt'}")
    sec.summary = " • ".join(summary_parts) if summary_parts else "Đã kiểm tra kết nối"
    return sec


def _build_nfc_section(
    features: dict[str, str],
    props: dict[str, str],
    svc_found: Optional[bool],
    dump_out: str,
    cmd_out: str,
    settings_nfc: dict[str, str],
) -> SectionResult:
    sec = SectionResult(key="nfc", title=MODULE_TITLES["nfc"])
    nfc_feats = {k: v for k, v in sorted(features.items()) if "nfc" in k.lower()}
    parsed = parse_dumpsys_nfc(dump_out)
    if parsed["service_missing"] and svc_found is None:
        svc_found = False

    nfc_state = parsed["state"]
    state_source = "dumpsys nfc" if nfc_state != "unknown" else ""
    cmd_state = parse_cmd_nfc_status(cmd_out)
    if nfc_state == "unknown" and cmd_state != "unknown":
        nfc_state = cmd_state
        state_source = "cmd nfc status"
    if nfc_state == "unknown" and svc_found is True:
        for k, v in settings_nfc.items():
            if v == "1":
                nfc_state = "on"
                state_source = f"settings ({k})"
                break
            if v == "0":
                nfc_state = "off"
                state_source = f"settings ({k})"
                break

    has_hw = any(k.startswith("android.hardware.nfc") for k in nfc_feats)
    if has_hw or svc_found is True or nfc_state in ("on", "off", "turning_on", "turning_off"):
        supported: Optional[bool] = True
    elif svc_found is False and not has_hw and nfc_state == "unknown":
        supported = False
    else:
        supported = None

    nfc_props = {k: v for k, v in sorted(props.items()) if NFC_PROP_KEY_RE.search(k) and v}
    sec.data = {
        "supported": supported,
        "service_found": svc_found,
        "state": nfc_state,
        "state_source": state_source,
        "screen_state": parsed["screen_state"],
        "features": nfc_feats,
        "flags": parsed["flags"],
        "chip_info": parsed["chip_info"],
        "nfc_properties": nfc_props,
        "default_payment_service": parsed["default_payment_service"],
        "registered_hce_services": parsed["registered_hce_services"],
    }

    if nfc_state == "on":
        sec.score = 100
        sec.status = "good"
        sec.summary = "NFC đang BẬT & sẵn sàng (nên chạm thử thẻ ở Live Monitor)"
    elif nfc_state == "off":
        sec.score = 85
        sec.status = "good"
        sec.summary = "Có hỗ trợ NFC (hiện đang TẮT)"
    elif nfc_state in ("turning_on", "turning_off"):
        sec.score = 80
        sec.status = "info"
        sec.summary = f"NFC {NFC_STATE_LABELS.get(nfc_state, nfc_state)}"
    elif supported is False:
        sec.score = None
        sec.status = "info"
        sec.summary = "Thiết bị không có phần cứng NFC"
    else:
        sec.score = None
        sec.status = "na"
        sec.summary = "Chưa xác định rõ trạng thái NFC"

    sup_lbl = "Có" if supported is True else "Không" if supported is False else "Chưa rõ"
    sec.items.append(CheckItem("nfc_support", "Hỗ trợ phần cứng NFC", sup_lbl, "good" if supported else "info"))
    svc_lbl = "Đang chạy (found)" if svc_found is True else "Không tồn tại" if svc_found is False else "Chưa rõ"
    sec.items.append(CheckItem("nfc_svc", "Dịch vụ hệ thống nfc", svc_lbl, "good" if svc_found else "info"))
    sec.items.append(
        CheckItem(
            "nfc_state",
            "Trạng thái bật/tắt",
            NFC_STATE_LABELS.get(nfc_state, nfc_state.upper()),
            "good" if nfc_state in ("on", "off") else "info",
            f"Nguồn: {state_source}" if state_source else "",
        )
    )
    if parsed["screen_state"]:
        sec.items.append(
            CheckItem(
                "nfc_screen",
                "Trạng thái màn hình",
                SCREEN_STATE_LABELS.get(parsed["screen_state"].upper(), parsed["screen_state"]),
                "info",
            )
        )
    if parsed["default_payment_service"]:
        sec.items.append(CheckItem("nfc_pay", "Thanh toán mặc định", parsed["default_payment_service"], "info"))
    if parsed["registered_hce_services"]:
        sec.items.append(CheckItem("nfc_hce_n", "Dịch vụ HCE đăng ký", f"~{parsed['registered_hce_services']}", "info"))

    for feat, ver in nfc_feats.items():
        desc = NFC_FEATURE_LABELS.get(feat, "Tính năng NFC")
        if ver:
            desc += f" (v{ver})"
        sec.items.append(CheckItem(feat, feat, desc, "good"))

    bool_labels = {ok: lbl for _rk, ok, lbl in DUMPSYS_BOOL_FIELDS}
    for k, v in parsed["flags"].items():
        sec.items.append(CheckItem(f"flag_{k}", bool_labels.get(k, k), "CÓ (true)" if v else "KHÔNG (false)", "info"))
    for idx, line in enumerate(parsed["chip_info"], start=1):
        sec.items.append(CheckItem(f"chip_{idx}", f"Chip / Firmware #{idx}", line, "info"))
    for k, v in nfc_props.items():
        sec.items.append(CheckItem(f"prop_{k}", k, v, "info"))

    if parsed["flags"].get("secure_nfc_enabled"):
        sec.notes.append("Secure NFC đang BẬT: máy chỉ đọc thẻ NFC khi màn hình đã mở khóa.")
    if parsed["flags"].get("reader_option_enabled") is False:
        sec.notes.append("Tùy chọn đầu đọc thẻ NFC (Reader Option) đang TẮT.")
    if parsed["flags"].get("polling_paused"):
        sec.notes.append("Dò thẻ NFC (polling) đang tạm dừng.")
    return sec


def _build_hardware_section(display: dict, sensors: dict, features: dict[str, str]) -> SectionResult:
    sec = SectionResult(key="hardware", title=MODULE_TITLES["hardware"])
    sec.data = {"display": display, "sensors": sensors}

    if display.get("physical_size"):
        detail = f"Override: {display['override_size']}" if display.get("override_size") else ""
        sec.items.append(CheckItem("res", "Độ phân giải màn hình", display["physical_size"], "info", detail))
    if display.get("physical_density"):
        detail = f"Override: {display['override_density']} dpi" if display.get("override_density") else ""
        sec.items.append(CheckItem("dpi", "Mật độ điểm ảnh (DPI)", f"{display['physical_density']} dpi", "info", detail))
    if display.get("refresh_rate_hz"):
        detail = f"Tối đa hỗ trợ: {display['max_refresh_rate_hz']} Hz" if display.get("max_refresh_rate_hz") else ""
        sec.items.append(CheckItem("fps", "Tần số quét màn hình", f"{display['refresh_rate_hz']} Hz", "good", detail))
    if display.get("hdr_types"):
        sec.items.append(CheckItem("hdr", "Hỗ trợ HDR", display["hdr_types"], "info"))

    if sensors.get("count", 0) > 0:
        sec.items.append(
            CheckItem(
                "sensors",
                "Cảm biến phần cứng",
                f"{sensors['count']} cảm biến",
                "good",
                ", ".join(sensors.get("detected", [])),
            )
        )

    present_hw = []
    for feat_key, label in KEY_HARDWARE_FEATURES:
        if feat_key in features:
            present_hw.append(label)
            sec.items.append(CheckItem(f"hw_{feat_key}", label, "Có hỗ trợ", "good", feat_key))

    sec.score = 100 if (display or sensors.get("count", 0) > 0) else None
    sec.status = _score_to_status(sec.score)
    parts = []
    if display.get("physical_size"):
        parts.append(display["physical_size"])
    if display.get("refresh_rate_hz"):
        parts.append(f"{display['refresh_rate_hz']:.0f}Hz")
    if sensors.get("count"):
        parts.append(f"{sensors['count']} cảm biến")
    sec.summary = " • ".join(parts) if parts else f"{len(present_hw)} tính năng phần cứng"
    sec.notes.append(
        "Mục Màn hình & Cảm biến chỉ kiểm tra cờ phần cứng khai báo (pm list features / dumpsys) — chưa test vật lý loa, mic, camera, cảm ứng, vân tay hay ăng-ten NFC."
    )
    return sec


def _build_stability_section(
    props: dict[str, str],
    selinux: str,
    dropbox: dict,
    dropbox_error: bool,
    last_kmsg_panic_hits: Optional[list[str]] = None,
    last_kmsg_scan_status: str = "",  # checked_clean | checked_panic | unreadable | timeout | ""
) -> SectionResult:
    sec = SectionResult(key="stability", title=MODULE_TITLES["stability"])
    score = 100.0
    hits = last_kmsg_panic_hits or []
    scan_status = last_kmsg_scan_status or ("checked_panic" if hits else "")
    sec.data = {
        "dropbox": dropbox,
        "selinux": selinux,
        "last_kmsg_panic_hits": hits,
        "last_kmsg_scan_status": scan_status,
    }

    # Bảo mật
    verified = props.get("ro.boot.verifiedbootstate", "").lower()
    if verified:
        if verified == "green":
            sec.items.append(CheckItem("vb", "Verified Boot", "An toàn (green / locked)", "good"))
        elif verified == "orange":
            sec.items.append(CheckItem("vb", "Verified Boot", "Bootloader đã mở khóa (orange)", "warn"))
            score -= 10
            sec.notes.append("Bootloader đang mở khóa — một số app ngân hàng / thanh toán có thể cảnh báo bảo mật.")
        elif verified == "red":
            sec.items.append(CheckItem("vb", "Verified Boot", "Lỗi xác minh hệ thống (red)", "critical"))
            score -= 30
            sec.notes.append("Verified Boot báo đỏ — kiểm tra lại firmware / ROM máy.")
        else:
            sec.items.append(CheckItem("vb", "Verified Boot", verified, "info"))

    crypto = props.get("ro.crypto.state", "").lower()
    if crypto:
        c_st = "good" if crypto == "encrypted" else "warn"
        if c_st == "warn":
            score -= 15
            sec.notes.append("Bộ nhớ máy chưa mã hóa (unencrypted).")
        sec.items.append(CheckItem("crypto", "Mã hóa dữ liệu", crypto, c_st))

    tags = props.get("ro.build.tags", "")
    if tags:
        t_st = "good" if "release-keys" in tags else "warn"
        if t_st == "warn":
            score -= 10
            sec.notes.append(f"ROM sử dụng chữ ký '{tags}' (không phải release-keys chính hãng).")
        sec.items.append(CheckItem("build_tags", "Chữ ký bản dựng", tags, t_st))

    if selinux:
        s_low = selinux.strip().lower()
        if "enforcing" in s_low:
            sec.items.append(CheckItem("selinux", "SELinux", "Enforcing (bảo vệ)", "good"))
        elif "permissive" in s_low:
            sec.items.append(CheckItem("selinux", "SELinux", "Permissive (đang nới lỏng)", "warn"))
            score -= 15
            sec.notes.append("SELinux ở chế độ Permissive — giảm mức bảo vệ hệ thống.")
        else:
            sec.items.append(CheckItem("selinux", "SELinux", selinux.strip(), "info"))

    # Độ ổn định (Dropbox)
    if dropbox_error:
        sec.items.append(CheckItem("dropbox", "Nhật ký crash/ANR (dropbox)", "Không có quyền đọc", "na"))
        sec.summary = "Đã kiểm tra bảo mật"
    else:
        app_c = dropbox.get("app_crash", 0)
        app_a = dropbox.get("app_anr", 0)
        sys_c = dropbox.get("system_crash", 0)
        wd = dropbox.get("watchdog", 0)
        kp = dropbox.get("kernel_panic", 0)
        last_kmsg = dropbox.get("last_kmsg", 0)
        confirmed_kmsg_panic = bool(hits)
        total_err = app_c + app_a + sys_c + wd + kp

        if kp > 0 or wd > 0 or confirmed_kmsg_panic:
            d_st = "critical"
            score -= 45
            parts_msg = []
            if kp > 0:
                parts_msg.append(f"{kp} tag kernel_panic")
            if confirmed_kmsg_panic:
                parts_msg.append(f"dấu hiệu panic trong SYSTEM_LAST_KMSG ({len(hits)} dòng)")
            if wd > 0:
                parts_msg.append(f"{wd} watchdog")
            sec.notes.append(
                f"Phát hiện {', '.join(parts_msg)} — có dấu hiệu lỗi phần cứng/kernel/ROM nghiêm trọng, cần kiểm tra kỹ."
            )
        elif sys_c > 0 or app_c >= 10 or app_a >= 10:
            d_st = "warn"
            score -= 20
            sec.notes.append(
                f"Ghi nhận {app_c} crash app, {app_a} ANR (treo app), {sys_c} lỗi hệ thống trong dropbox — "
                "nên theo dõi thêm nếu máy hay treo/đóng ứng dụng, cân nhắc xóa cache hoặc cập nhật app gây lỗi."
            )
        elif total_err > 0:
            d_st = "info"
            score -= min(10, total_err)
        else:
            d_st = "good"

        recent = dropbox.get("recent_events") or []
        if recent:
            detail_db = "Gần nhất: " + " | ".join(recent)
        elif total_err > 0:
            detail_db = ""
        else:
            detail_db = "Không ghi nhận sự cố nghiêm trọng."
        sec.items.append(
            CheckItem(
                "dropbox_summary",
                "Sự cố phần mềm (dropbox)",
                f"Crash: {app_c} • ANR: {app_a} • Hệ thống: {sys_c} • Watchdog: {wd} • Panic: {kp}",
                d_st,
                detail_db,
            )
        )
        if last_kmsg > 0:
            if hits:
                kmsg_detail = f"Phát hiện dòng nghi panic: {hits[0][:100]}"
            elif scan_status == "checked_clean":
                kmsg_detail = (
                    "Đã quét nội dung SYSTEM_LAST_KMSG, không thấy chữ ký panic/oops/watchdog; "
                    "trên Samsung (One UI) tag này có thể ghi cả khi khởi động lại bình thường."
                )
            elif scan_status == "timeout":
                kmsg_detail = (
                    "Quét nội dung SYSTEM_LAST_KMSG bị hết thời gian chờ; "
                    "không tự động tính là Panic vì Samsung có thể ghi tag này cả khi reboot bình thường."
                )
            elif scan_status == "unreadable":
                kmsg_detail = (
                    "Không đọc được nội dung SYSTEM_LAST_KMSG (trống hoặc thiếu quyền); "
                    "không tự động tính là Panic vì Samsung có thể ghi tag này cả khi reboot bình thường."
                )
            else:
                kmsg_detail = (
                    "Không tự động tính là Panic vì trên Samsung (One UI) SYSTEM_LAST_KMSG có thể ghi cả khi khởi động lại bình thường."
                )
            sec.items.append(
                CheckItem(
                    "last_kmsg",
                    "Nhật ký boot trước (SYSTEM_LAST_KMSG)",
                    f"{last_kmsg} bản ghi" + (" (có dấu hiệu panic!)" if hits else " (thông tin)"),
                    "critical" if hits else "info",
                    kmsg_detail,
                )
            )

        summary_bits = [f"Crash/ANR: {app_c + app_a}"]
        if sys_c > 0:
            summary_bits.append(f"Lỗi HT: {sys_c}")
        if wd > 0:
            summary_bits.append(f"Watchdog: {wd}")
        if kp > 0 or hits:
            summary_bits.append(f"Panic: {kp + (1 if hits and kp == 0 else 0)}")
        sec.summary = " • ".join(summary_bits)

    sec.score = _clamp_score(score)
    sec.status = _score_to_status(sec.score)
    if selinux:
        sec.summary += f" • SELinux: {selinux.strip()}"
    return sec


# ==========================
# Main Orchestrator
# ==========================

def finalize_report(report: HealthReport) -> None:
    """Tính điểm tổng thể có trọng số và đảm bảo nhãn tổng không mâu thuẫn với cảnh báo nghiêm trọng."""
    weighted_sum = 0.0
    total_weight = 0.0
    recs: list[str] = []
    seen_recs: set[str] = set()
    critical_titles: list[str] = []
    warn_titles: list[str] = []

    for key, sec in report.sections.items():
        if sec.score is not None:
            w = MODULE_WEIGHTS.get(key, 5.0)
            weighted_sum += sec.score * w
            total_weight += w
        if sec.status == "critical":
            critical_titles.append(sec.title)
        elif sec.status == "warn":
            warn_titles.append(sec.title)
        for note in sec.notes:
            # Không đưa ghi chú phạm vi kỹ thuật của hardware vào danh sách cảnh báo hành động.
            if key == "hardware" and "chỉ kiểm tra cờ phần cứng" in note.lower():
                continue
            if note not in seen_recs:
                seen_recs.add(note)
                recs.append(note)

    if total_weight > 0:
        raw_score = _clamp_score(weighted_sum / total_weight)
        if critical_titles:
            # Không bao giờ để điểm xanh lá >= 85 hoặc "SỨC KHỎE TỐT" khi có mục nghiêm trọng!
            report.overall_score = min(raw_score, 59)
            report.overall_status = "critical"
            report.overall_label = "CẢNH BÁO NGHIÊM TRỌNG"
            report.overall_summary = (
                f"Phát hiện vấn đề nghiêm trọng tại: {', '.join(critical_titles)} "
                f"(điểm TB có trọng số trước khi giới hạn: {raw_score}/100)."
            )
        elif raw_score >= 85:
            report.overall_score = raw_score
            if warn_titles:
                report.overall_status = "warn"
                report.overall_label = "KHÁ TỐT — CÓ MỤC CẦN LƯU Ý"
                report.overall_summary = f"Phần lớn chỉ số ổn định; các mục cần theo dõi thêm: {', '.join(warn_titles)}."
            else:
                report.overall_status = "good"
                report.overall_label = "SỨC KHỎE TỐT"
                report.overall_summary = "Các chỉ số chính của điện thoại đều ổn định."
        elif raw_score >= 60:
            report.overall_score = raw_score
            report.overall_status = "warn"
            report.overall_label = "CẦN LƯU Ý"
            detail = f": {', '.join(warn_titles)}" if warn_titles else ""
            report.overall_summary = f"Phát hiện một vài điểm cần tối ưu hoặc theo dõi thêm{detail}."
        else:
            report.overall_score = raw_score
            report.overall_status = "critical"
            report.overall_label = "CẢNH BÁO NGHIÊM TRỌNG"
            report.overall_summary = "Có nhiều chỉ số xuống thấp cần kiểm tra và xử lý sớm."
    else:
        report.overall_score = None
        report.overall_status = "na"
        report.overall_label = "CHƯA ĐỦ DỮ LIỆU"
        report.overall_summary = "Không đọc được đủ thông tin từ ADB để chấm điểm."

    report.recommendations = recs


def inspect_device_health(
    adb_path: str,
    device: AdbDevice,
    modules: Optional[list[str]] = None,
    timeout: float = 10.0,
    on_progress: Optional[Callable[[str, int, int], None]] = None,
) -> HealthReport:
    """Chạy kiểm tra sức khỏe toàn diện trên một thiết bị Android."""
    report = HealthReport(
        checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        serial=device.serial,
        device_state=device.state,
        adb_path=adb_path,
        model=device.model.replace("_", " ").strip(),
        device_label=device.model.replace("_", " ").strip() or device.serial,
    )

    if device.state != "device":
        report.overall_status = "critical"
        report.overall_label = f"CHƯA THỂ KIỂM TRA ({device.state_label.upper()})"
        if device.state == "unauthorized":
            report.overall_summary = (
                "Mở khóa màn hình điện thoại và bấm 'Cho phép' (Allow) trong hộp thoại gỡ lỗi USB, sau đó kiểm tra lại."
            )
        elif device.state == "offline":
            report.overall_summary = "Thiết bị đang offline. Hãy rút và cắm lại cáp USB."
        else:
            report.overall_summary = f"Trạng thái ADB hiện tại là '{device.state}'."
        return report

    selected = [m for m in (modules or list(ALL_MODULES)) if m in ALL_MODULES]
    if not selected:
        selected = list(ALL_MODULES)
    total_steps = len(selected)

    def step(idx: int, mod: str) -> None:
        if on_progress:
            on_progress(f"Đang kiểm tra {MODULE_TITLES[mod]}...", idx, total_steps)

    # Dữ liệu dùng chung để tránh gọi trùng lệnh ADB
    props: dict[str, str] = {}
    features: dict[str, str] = {}

    def ensure_props() -> dict[str, str]:
        nonlocal props
        if not props:
            code, out, err = run_adb(adb_path, ["shell", "getprop"], serial=device.serial, timeout=timeout)
            if code == 0 and out:
                props = parse_getprop(out)
                report.manufacturer = props.get("ro.product.manufacturer", "")
                report.model = props.get("ro.product.model", report.model)
                market = (
                    props.get("ro.product.marketname")
                    or props.get("ro.config.marketing_name")
                    or props.get("ro.vendor.oplus.market.name")
                    or ""
                )
                name = market or report.model
                if report.manufacturer and name and not name.lower().startswith(report.manufacturer.lower()):
                    report.device_label = f"{report.manufacturer} {name}"
                else:
                    report.device_label = name or report.manufacturer or device.serial
                report.android_version = props.get("ro.build.version.release", "")
                report.sdk_int = props.get("ro.build.version.sdk", "")
                report.platform = props.get("ro.board.platform") or props.get("ro.hardware", "")
            elif err:
                report.raw_outputs["getprop_error"] = err
        return props

    def ensure_features() -> dict[str, str]:
        nonlocal features
        if not features:
            code, out, _ = run_adb(adb_path, ["shell", "pm", "list", "features"], serial=device.serial, timeout=timeout)
            if code == 0 and "feature:" in out:
                features = parse_pm_features(out)
        return features

    for idx, mod in enumerate(selected, start=1):
        step(idx, mod)
        if mod == "device":
            p = ensure_props()
            _, up_out, _ = run_adb(adb_path, ["shell", "cat", "/proc/uptime"], serial=device.serial, timeout=timeout)
            report.sections["device"] = _build_device_section(p, parse_uptime_seconds(up_out))

        elif mod == "battery":
            code, bat_out, bat_err = run_adb(adb_path, ["shell", "dumpsys", "battery"], serial=device.serial, timeout=timeout)
            report.raw_outputs["battery"] = bat_out if bat_out else bat_err
            sysfs_cmd = (
                "for f in charge_full charge_full_design cycle_count health; do "
                'p="/sys/class/power_supply/battery/$f"; '
                '[ -r "$p" ] && echo "$f=$(cat "$p" 2>/dev/null)"; '
                "done"
            )
            _, sysfs_out, _ = run_adb(adb_path, ["shell", sysfs_cmd], serial=device.serial, timeout=timeout)
            bat_info = parse_battery_dumpsys(bat_out) if code == 0 else {}
            sysfs_info = parse_sysfs_battery(sysfs_out)
            report.sections["battery"] = _build_battery_section(bat_info, sysfs_info)

        elif mod == "storage":
            _, df_out, df_err = run_adb(
                adb_path, ["shell", "df -k /data /storage/emulated 2>/dev/null || df -k"], serial=device.serial, timeout=timeout
            )
            report.raw_outputs["df"] = df_out if df_out else df_err
            _, ds_out, _ = run_adb(adb_path, ["shell", "dumpsys", "diskstats"], serial=device.serial, timeout=timeout)
            report.raw_outputs["diskstats"] = ds_out[:8000]
            report.sections["storage"] = _build_storage_section(parse_storage_df(df_out), parse_diskstats(ds_out))

        elif mod == "performance":
            _, mem_out, _ = run_adb(adb_path, ["shell", "cat", "/proc/meminfo"], serial=device.serial, timeout=timeout)
            _, cpu_out, _ = run_adb(adb_path, ["shell", "dumpsys", "cpuinfo"], serial=device.serial, timeout=timeout)
            _, nproc_out, _ = run_adb(adb_path, ["shell", "nproc"], serial=device.serial, timeout=timeout)
            report.raw_outputs["cpuinfo"] = cpu_out[:6000]
            report.sections["performance"] = _build_performance_section(
                parse_meminfo(mem_out),
                parse_cpuinfo_dumpsys(cpu_out),
                _to_int(nproc_out),
            )

        elif mod == "thermal":
            _, th_out, _ = run_adb(adb_path, ["shell", "dumpsys", "thermalservice"], serial=device.serial, timeout=timeout)
            report.raw_outputs["thermalservice"] = th_out[:8000]
            report.sections["thermal"] = _build_thermal_section(parse_thermalservice(th_out))

        elif mod == "connectivity":
            p = ensure_props()
            f = ensure_features()
            _, wifi_out, _ = run_adb(
                adb_path,
                ["shell", "dumpsys wifi | grep -E 'Wi-Fi is|mWifiInfo' | head -n 10"],
                serial=device.serial,
                timeout=timeout,
            )
            _, bt_out, _ = run_adb(
                adb_path,
                ["shell", "dumpsys bluetooth_manager | grep -E '^ *(enabled|state):' | head -n 10"],
                serial=device.serial,
                timeout=timeout,
            )
            _, air_out, _ = run_adb(
                adb_path, ["shell", "settings", "get", "global", "airplane_mode_on"], serial=device.serial, timeout=timeout
            )
            _, loc_out, _ = run_adb(
                adb_path, ["shell", "settings", "get", "secure", "location_mode"], serial=device.serial, timeout=timeout
            )
            air_val = True if air_out.strip() == "1" else False if air_out.strip() == "0" else None
            loc_val = loc_out.strip() if loc_out.strip() not in ("", "null") else None
            report.sections["connectivity"] = _build_connectivity_section(
                parse_wifi_dumpsys(wifi_out),
                parse_bluetooth_dumpsys(bt_out),
                p,
                f,
                air_val,
                loc_val,
            )

        elif mod == "nfc":
            p = ensure_props()
            f = ensure_features()
            code_svc, svc_out, svc_err = run_adb(adb_path, ["shell", "service", "check", "nfc"], serial=device.serial, timeout=timeout)
            svc_found = parse_service_check_nfc(f"{svc_out}\n{svc_err}") if code_svc == 0 or svc_out or svc_err else None
            _, dump_out, dump_err = run_adb(adb_path, ["shell", "dumpsys", "nfc"], serial=device.serial, timeout=timeout)
            _, cmd_out, cmd_err = run_adb(adb_path, ["shell", "cmd", "nfc", "status"], serial=device.serial, timeout=timeout)
            combined_dump = dump_out if dump_out else dump_err
            combined_cmd = f"{cmd_out}\n{cmd_err}".strip()
            report.raw_outputs["nfc_dumpsys"] = combined_dump
            report.raw_outputs["nfc_cmd"] = combined_cmd
            settings_nfc: dict[str, str] = {}
            if parse_dumpsys_nfc(combined_dump)["state"] == "unknown" and parse_cmd_nfc_status(combined_cmd) == "unknown":
                for tbl, key in (("global", "nfc_on"), ("secure", "nfc_enabled"), ("global", "nfc_enabled")):
                    cs, vo, _ = run_adb(adb_path, ["shell", "settings", "get", tbl, key], serial=device.serial, timeout=timeout)
                    v = vo.strip()
                    if cs == 0 and v and v.lower() not in ("null", "error"):
                        settings_nfc[f"{tbl}.{key}"] = v
            report.sections["nfc"] = _build_nfc_section(f, p, svc_found, combined_dump, combined_cmd, settings_nfc)

        elif mod == "hardware":
            f = ensure_features()
            _, wm_size, _ = run_adb(adb_path, ["shell", "wm", "size"], serial=device.serial, timeout=timeout)
            _, wm_den, _ = run_adb(adb_path, ["shell", "wm", "density"], serial=device.serial, timeout=timeout)
            _, disp_out, _ = run_adb(
                adb_path,
                ["shell", "dumpsys display | grep -E 'mScreenState=|renderFrameRate|refreshRate|activeMode=|supportedHdrTypes' | head -n 25"],
                serial=device.serial,
                timeout=timeout,
            )
            _, sens_out, _ = run_adb(adb_path, ["shell", "dumpsys", "sensorservice"], serial=device.serial, timeout=timeout)
            report.sections["hardware"] = _build_hardware_section(
                parse_display_info(wm_size, wm_den, disp_out),
                parse_sensorservice(sens_out),
                f,
            )

        elif mod == "stability":
            p = ensure_props()
            _, sel_out, _ = run_adb(adb_path, ["shell", "getenforce"], serial=device.serial, timeout=timeout)
            code_db, db_out, db_err = run_adb(adb_path, ["shell", "dumpsys", "dropbox"], serial=device.serial, timeout=timeout)
            db_failed = code_db != 0 or "securityexception" in f"{db_out}\n{db_err}".lower()
            db_summary = parse_dropbox_summary(db_out) if not db_failed else {}
            kmsg_hits: list[str] = []
            kmsg_status = ""
            if not db_failed and db_summary.get("last_kmsg", 0) > 0:
                kmsg_status, kmsg_hits = scan_last_kmsg_for_panics(
                    adb_path, device.serial, timeout=min(timeout, 8.0)
                )
            report.sections["stability"] = _build_stability_section(
                p,
                sel_out.strip(),
                db_summary,
                dropbox_error=db_failed,
                last_kmsg_panic_hits=kmsg_hits,
                last_kmsg_scan_status=kmsg_status,
            )

    finalize_report(report)
    if on_progress:
        on_progress("Hoàn tất kiểm tra sức khỏe!", total_steps, total_steps)
    return report


# ==========================
# NFC Live Monitor & Toggle
# ==========================

def set_nfc_enabled(adb_path: str, serial: str, enable: bool, timeout: float = 10.0) -> tuple[bool, str]:
    svc_action = "enable" if enable else "disable"
    cmd_action = "enable-nfc" if enable else "disable-nfc"
    verb = "bật" if enable else "tắt"

    code, out, err = run_adb(adb_path, ["shell", "svc", "nfc", svc_action], serial=serial, timeout=timeout)
    combined = f"{out}\n{err}".strip()
    if code == 0 and not any(tok in combined.lower() for tok in ("error", "exception", "unknown command", "not found")):
        return True, f"Đã gửi lệnh {verb} NFC thành công."

    code2, out2, err2 = run_adb(adb_path, ["shell", "cmd", "nfc", cmd_action], serial=serial, timeout=timeout)
    combined2 = f"{out2}\n{err2}".strip()
    if code2 == 0 and not any(tok in combined2.lower() for tok in ("error", "exception", "unknown command", "can't find service")):
        return True, f"Đã gửi lệnh {verb} NFC thành công."

    detail = combined or combined2 or f"Mã lỗi {code}"
    return (
        False,
        f"Không thể đổi trạng thái NFC từ ADB ({detail}). "
        "Một số máy yêu cầu mở khóa màn hình, quyền hệ thống/root hoặc bật/tắt trực tiếp trong Cài đặt.",
    )


def is_nfc_log_line(line: str, tag_events_only: bool = False) -> tuple[bool, bool]:
    has_nfc_context = bool(NFC_LOG_TAG_RE.search(line))
    is_tag = bool(NFC_TAG_EVENT_RE.search(line)) and (
        has_nfc_context
        or bool(re.search(r"\b(?:rf_intf_activated|ontagdiscovered|ndef|isodep|mifare|nfca|nfcb|nfcf|nfcv)\b", line, re.IGNORECASE))
    )
    if tag_events_only:
        return is_tag, is_tag
    return (has_nfc_context or is_tag), is_tag


def stream_nfc_logcat(
    adb_path: str,
    serial: str,
    stop_event: threading.Event,
    on_line: Callable[[str, bool], None],
    on_status: Optional[Callable[[str], None]] = None,
    tag_events_only: bool = False,
) -> None:
    cmd = [adb_path, "-s", serial, "logcat", "-v", "time", "-T", "1"]
    proc: Optional[subprocess.Popen[str]] = None
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=SUBPROCESS_FLAGS,
        )
        if on_status:
            on_status("Đang lắng nghe sự kiện NFC... Mở khóa màn hình và chạm thử thẻ NFC vào mặt lưng máy.")
        assert proc.stdout is not None
        while not stop_event.is_set():
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                continue
            stripped = line.rstrip("\r\n")
            if not stripped or stripped.startswith("--------- beginning of"):
                continue
            matched, is_tag = is_nfc_log_line(stripped, tag_events_only=tag_events_only)
            if matched:
                on_line(stripped, is_tag)
    except OSError as exc:
        if on_status:
            on_status(f"Không thể khởi chạy logcat: {exc}")
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


# ==========================
# Formatters (Text / HTML)
# ==========================

def _weights_explanation() -> str:
    parts = [f"{MODULE_TITLES[k]} {w:g}%" for k, w in MODULE_WEIGHTS.items()]
    return (
        "Trọng số điểm tổng: " + ", ".join(parts)
        + " (chỉ tính các mục có điểm; nếu có mục Cảnh báo nghiêm trọng, điểm tổng được giới hạn tối đa 59/100)."
    )


def format_report_text(report: HealthReport, include_raw: bool = False) -> str:
    sep = "=" * 72
    lines: list[str] = [sep]
    score_txt = f"{report.overall_score}/100" if report.overall_score is not None else "N/A"
    lines.append(f"  BÁO CÁO SỨC KHỎE ĐIỆN THOẠI — {report.overall_label} ({score_txt})")
    lines.append(sep)
    lines.append(f"Thiết bị  : {report.device_label} (serial: {report.serial})")
    if report.android_version:
        sdk = f" (API {report.sdk_int})" if report.sdk_int else ""
        lines.append(f"Hệ thống  : Android {report.android_version}{sdk}")
    lines.append(f"Thời điểm : {report.checked_at}")
    if report.overall_summary:
        lines.append(f"Nhận định : {report.overall_summary}")
    lines.append(f"Cách tính : {_weights_explanation()}")

    if report.recommendations:
        lines.append("-" * 72)
        lines.append("Khuyến nghị cần chú ý:")
        for rec in report.recommendations:
            lines.append(f"  * {rec}")

    for sec in report.sections.values():
        lines.append("-" * 72)
        s_score = f"{sec.score}/100" if sec.score is not None else STATUS_LABELS.get(sec.status, sec.status)
        lines.append(f"[{sec.title.upper()}]  —  {s_score} | {sec.summary}")
        for item in sec.items:
            tag = {"good": "OK", "warn": "!!", "critical": "XX", "na": "--"}.get(item.status, "  ")
            extra = f" ({item.detail})" if item.detail else ""
            lines.append(f"  [{tag}] {item.label}: {item.value}{extra}")
        for err in sec.errors:
            lines.append(f"  [ERR] {err}")

    if include_raw and report.raw_outputs:
        lines.append("-" * 72)
        for name, content in report.raw_outputs.items():
            lines.append(f"[RAW: {name}]")
            lines.append(content)
            lines.append("")

    lines.append(sep)
    return "\n".join(lines)


def format_report_html(report: HealthReport) -> str:
    """Xuất báo cáo HTML tự chứa (không phụ thuộc CDN/Internet)."""
    esc = html.escape
    status_color = {
        "good": ("#065F46", "#ECFDF5", "#10B981"),
        "warn": ("#92400E", "#FFFBEB", "#F59E0B"),
        "critical": ("#991B1B", "#FEF2F2", "#EF4444"),
        "info": ("#1E40AF", "#EFF6FF", "#3B82F6"),
        "na": ("#475569", "#F1F5F9", "#94A3B8"),
    }
    fg, bg, bar = status_color.get(report.overall_status, status_color["na"])
    score_val = f"{report.overall_score}" if report.overall_score is not None else "—"

    recs_html = ""
    if report.recommendations:
        items_li = "".join(f"<li>{esc(r)}</li>" for r in report.recommendations)
        recs_html = f'<div class="card recs"><h2>Khuyến nghị</h2><ul>{items_li}</ul></div>'

    sections_html = []
    for sec in report.sections.values():
        sfg, sbg, sbar = status_color.get(sec.status, status_color["na"])
        badge = f"{sec.score}/100" if sec.score is not None else STATUS_LABELS.get(sec.status, sec.status)
        w = MODULE_WEIGHTS.get(sec.key)
        w_label = f'<span class="wt">trọng số {w:g}%</span>' if (w is not None and sec.score is not None) else ""
        rows = []
        for it in sec.items:
            ifg, ibg, _ = status_color.get(it.status, status_color["na"])
            detail_html = f'<div class="detail">{esc(it.detail)}</div>' if it.detail else ""
            rows.append(
                f"<tr><td>{esc(it.label)}</td>"
                f"<td><strong>{esc(it.value)}</strong>{detail_html}</td>"
                f'<td><span class="pill" style="color:{ifg};background:{ibg}">{esc(STATUS_LABELS.get(it.status, it.status))}</span></td></tr>'
            )
        notes_html = "".join(f'<p class="note">• {esc(n)}</p>' for n in sec.notes)
        bar_html = (
            f'<div class="bar-bg"><div class="bar-fill" style="width:{sec.score}%;background:{sbar}"></div></div>'
            if sec.score is not None
            else ""
        )
        sections_html.append(
            f"""<div class="card">
  <div class="sec-head">
    <div><h3>{esc(sec.title)} {w_label}</h3><div class="sub">{esc(sec.summary)}</div></div>
    <span class="badge" style="color:{sfg};background:{sbg};border-color:{sbar}">{esc(badge)}</span>
  </div>
  {bar_html}
  <table>{''.join(rows)}</table>
  {notes_html}
</div>"""
        )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>Báo Cáo Sức Khỏe — {esc(report.device_label)}</title>
<style>
  body {{ font-family: "Segoe UI", system-ui, sans-serif; background:#F4F6F9; color:#17202A; margin:0; padding:24px; }}
  .wrap {{ max-width:980px; margin:0 auto; }}
  .hero {{ background:{bg}; border:2px solid {bar}; border-radius:14px; padding:22px 26px; display:flex; align-items:center; gap:24px; margin-bottom:18px; }}
  .score {{ width:96px; height:96px; border-radius:50%; border:7px solid {bar}; background:#fff; display:flex; flex-direction:column; align-items:center; justify-content:center; flex-shrink:0; }}
  .score strong {{ font-size:30px; color:{fg}; line-height:1; }}
  .score span {{ font-size:12px; color:#64748B; }}
  h1 {{ margin:0 0 6px; font-size:22px; color:{fg}; }}
  h2, h3 {{ margin:0; }}
  .wt {{ font-size:12px; font-weight:500; color:#64748B; margin-left:6px; }}
  .meta {{ color:#475569; font-size:13px; margin-top:4px; }}
  .card {{ background:#fff; border:1px solid #DCE2EA; border-radius:12px; padding:16px 20px; margin-bottom:14px; }}
  .recs {{ border-left:5px solid #F59E0B; }}
  .recs ul {{ margin:8px 0 0; padding-left:20px; line-height:1.55; }}
  .sec-head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:8px; }}
  .sub {{ font-size:13px; color:#64748B; margin-top:2px; }}
  .badge {{ padding:4px 12px; border-radius:999px; border:1px solid; font-weight:700; font-size:13px; white-space:nowrap; }}
  .bar-bg {{ height:6px; background:#E2E8F0; border-radius:99px; overflow:hidden; margin-bottom:12px; }}
  .bar-fill {{ height:100%; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  td {{ padding:7px 8px; border-top:1px solid #EEF2F7; vertical-align:top; }}
  td:first-child {{ width:34%; color:#475569; }}
  td:last-child {{ width:120px; text-align:right; white-space:nowrap; }}
  .detail {{ color:#64748B; font-size:12px; margin-top:2px; }}
  .pill {{ padding:2px 8px; border-radius:99px; font-size:11px; font-weight:600; }}
  .note {{ margin:8px 0 0; font-size:13px; color:#64748B; }}
  .formula {{ font-size:12px; color:#475569; margin-bottom:14px; }}
  footer {{ text-align:center; font-size:12px; color:#64748B; margin-top:18px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div class="score"><strong>{esc(score_val)}</strong><span>/ 100</span></div>
    <div>
      <h1>{esc(report.overall_label)} — {esc(report.device_label)}</h1>
      <div>{esc(report.overall_summary)}</div>
      <div class="meta">Android {esc(report.android_version or '?')} • Serial: {esc(report.serial)} • Kiểm tra lúc: {esc(report.checked_at)}</div>
    </div>
  </div>
  <div class="card formula">{esc(_weights_explanation())}</div>
  {recs_html}
  {''.join(sections_html)}
  <footer>Xuất bởi Bộ Kiểm Tra Sức Khỏe Điện Thoại (ADB) — Lưu ý: iPhone (iOS) không mở API chẩn đoán phần cứng qua USB.</footer>
</div>
</body>
</html>"""


def print_no_device_help() -> None:
    print("Chưa phát hiện điện thoại Android nào qua ADB.")
    print()
    print("Hướng dẫn nhanh (Android):")
    print("  1. Cắm cáp USB truyền dữ liệu (không dùng cáp chỉ sạc).")
    print("  2. Mở Cài đặt -> Thông tin điện thoại -> chạm 7 lần 'Số bản dựng' (Build number).")
    print("  3. Vào Tùy chọn nhà phát triển -> bật 'Gỡ lỗi USB' (USB debugging).")
    print("  4. Mở khóa máy và bấm 'Cho phép' khi hiện hộp thoại xác nhận.")
    print()
    print("Lưu ý về iPhone (iOS):")
    print("  Apple không cung cấp API chẩn đoán pin/nhiệt độ/NFC qua USB cho máy tính Windows trên máy chưa jailbreak.")


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Bộ kiểm tra sức khỏe toàn diện cho điện thoại Android qua ADB."
    )
    parser.add_argument("--adb", help="Đường dẫn tới adb / adb.exe tùy chỉnh.")
    parser.add_argument("--serial", "-s", help="Chọn đúng thiết bị theo serial ADB.")
    parser.add_argument(
        "--only",
        help=f"Chỉ chạy các mục chỉ định, cách nhau bởi dấu phẩy ({','.join(ALL_MODULES)}).",
    )
    parser.add_argument("--json", action="store_true", help="Xuất báo cáo dạng JSON.")
    parser.add_argument("--raw", action="store_true", help="Kèm output gốc của các lệnh ADB.")
    parser.add_argument("--output", "-o", help="Lưu báo cáo ra file (.txt, .json hoặc .html).")
    parser.add_argument("--watch", action="store_true", help="Tự động kiểm tra lại theo chu kỳ.")
    parser.add_argument("--interval", type=float, default=5.0, help="Chu kỳ giây khi dùng --watch (mặc định: 5).")
    parser.add_argument("--nfc-monitor", action="store_true", help="Lắng nghe logcat NFC để chạm thử thẻ thật.")
    parser.add_argument("--tag-only", action="store_true", help="Khi dùng --nfc-monitor, chỉ hiện sự kiện thẻ / RF.")
    nfc_group = parser.add_mutually_exclusive_group()
    nfc_group.add_argument("--nfc-enable", action="store_true", help="Gửi lệnh bật NFC.")
    nfc_group.add_argument("--nfc-disable", action="store_true", help="Gửi lệnh tắt NFC.")
    parser.add_argument("--timeout", type=float, default=10.0, help="Timeout mỗi lệnh ADB (giây, mặc định: 10).")
    return parser


def _save_report(path_str: str, reports: list[HealthReport], as_json: bool, include_raw: bool) -> None:
    target = Path(path_str)
    target.parent.mkdir(parents=True, exist_ok=True)
    ext = target.suffix.lower()
    if ext == ".html":
        if len(reports) == 1:
            content = format_report_html(reports[0])
        else:
            content = "\n<hr>\n".join(format_report_html(r) for r in reports)
        target.write_text(content, encoding="utf-8")
    elif as_json or ext == ".json":
        payload = (
            reports[0].to_dict(include_raw=include_raw)
            if len(reports) == 1
            else [r.to_dict(include_raw=include_raw) for r in reports]
        )
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        content = "\n\n".join(format_report_text(r, include_raw=include_raw) for r in reports)
        target.write_text(content, encoding="utf-8")
    print(f"Đã lưu báo cáo tại: {target.resolve()}")


def main(argv: Optional[list[str]] = None) -> int:
    _configure_stdio_utf8()
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    adb_path = find_adb(args.adb)
    if not adb_path:
        msg = "Không tìm thấy ADB (Android Debug Bridge). Hãy cài Android SDK Platform-Tools hoặc truyền --adb."
        print(json.dumps({"error": msg}, ensure_ascii=False, indent=2) if args.json else msg, file=sys.stderr)
        return 2

    modules: Optional[list[str]] = None
    if args.only:
        requested = [x.strip().lower() for x in args.only.split(",") if x.strip()]
        invalid = [x for x in requested if x not in ALL_MODULES]
        if invalid:
            print(f"Mục kiểm tra không hợp lệ: {', '.join(invalid)}", file=sys.stderr)
            return 2
        modules = requested

    def run_once() -> int:
        devices, err = list_devices(adb_path, timeout=args.timeout)
        if err:
            print(json.dumps({"error": err}, ensure_ascii=False, indent=2) if args.json else err, file=sys.stderr)
            return 2
        if args.serial:
            devices = [d for d in devices if d.serial == args.serial]
            if not devices:
                msg = f"Không tìm thấy thiết bị có serial '{args.serial}'."
                print(json.dumps({"error": msg}, ensure_ascii=False, indent=2) if args.json else msg, file=sys.stderr)
                return 1
        if not devices:
            if args.json:
                print(json.dumps({"devices": [], "message": "No ADB devices connected"}, ensure_ascii=False, indent=2))
            else:
                print_no_device_help()
            return 1

        if args.nfc_enable or args.nfc_disable:
            ready = [d for d in devices if d.state == "device"]
            if not ready:
                print("Không có thiết bị ở trạng thái Sẵn sàng.", file=sys.stderr)
                return 1
            ok, msg = set_nfc_enabled(adb_path, ready[0].serial, enable=args.nfc_enable, timeout=args.timeout)
            if args.json:
                print(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False, indent=2))
            else:
                print(msg)
            return 0 if ok else 1

        if args.nfc_monitor:
            ready = [d for d in devices if d.state == "device"]
            if not ready:
                print("Không có thiết bị ở trạng thái Sẵn sàng.", file=sys.stderr)
                return 1
            stop_event = threading.Event()
            print(f"Đang theo dõi NFC trên {ready[0].display_name}. Nhấn Ctrl+C để dừng.")
            try:
                stream_nfc_logcat(
                    adb_path,
                    ready[0].serial,
                    stop_event,
                    on_line=lambda line, is_tag: print(f"{'[THẺ/RF] ' if is_tag else ''}{line}", flush=True),
                    on_status=lambda s: print(s, flush=True),
                    tag_events_only=args.tag_only,
                )
            except KeyboardInterrupt:
                stop_event.set()
                print("\nĐã dừng theo dõi.")
            return 0

        reports = [inspect_device_health(adb_path, d, modules=modules, timeout=args.timeout) for d in devices]
        if args.json:
            payload = (
                reports[0].to_dict(include_raw=args.raw)
                if len(reports) == 1
                else [r.to_dict(include_raw=args.raw) for r in reports]
            )
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for i, rep in enumerate(reports):
                if i > 0:
                    print()
                print(format_report_text(rep, include_raw=args.raw))
        if args.output:
            _save_report(args.output, reports, as_json=args.json, include_raw=args.raw)
        return 0

    if args.watch:
        interval = max(2.0, args.interval)
        try:
            while True:
                if not args.json:
                    print(f"\n--- Kiểm tra lúc {datetime.now().strftime('%H:%M:%S')} ---")
                run_once()
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\nĐã dừng chế độ theo dõi.")
            return 0

    return run_once()


if __name__ == "__main__":
    raise SystemExit(main())
