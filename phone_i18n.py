#!/usr/bin/env python3
"""Đa ngôn ngữ (i18n) và lưu cấu hình người dùng cho PhoneCare (thuần Python stdlib).

Hỗ trợ Tiếng Việt ('vi', mặc định) và Tiếng Anh ('en') với đường dẫn lưu settings.json
an toàn cho cả bản chạy mã nguồn lẫn bản đóng gói PyInstaller trên Windows/macOS/Linux.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from phone_optimizer import resolve_backup_dir


SUPPORTED_LANGS: tuple[str, ...] = ("vi", "en")
DEFAULT_LANG = "vi"
LANG_LABELS: dict[str, str] = {
    "vi": "Tiếng Việt",
    "en": "English",
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "vi": {
        "app_title": "PhoneCare — Kiểm Tra Sức Khỏe, Xóa App Rác & Tối Ưu Android",
        "brand_sub": "Health & Optimizer",
        "grp_diag": "CHẨN ĐOÁN",
        "grp_opt": "TỐI ƯU & DỌN DẸP",
        "grp_sys": "HỆ THỐNG",
        "nav_overview": "Tổng quan",
        "nav_battery": "Pin & Nhiệt độ",
        "nav_storage": "Bộ nhớ & Hiệu năng",
        "nav_debloat": "Xóa app rác",
        "nav_optimize": "Tối ưu máy",
        "nav_nfc": "Kết nối & NFC",
        "nav_hardware": "Phần cứng & Bảo mật",
        "nav_raw": "Chi tiết & Raw",
        "theme_to_dark": "☾  Giao diện tối",
        "theme_to_light": "☀  Giao diện sáng",
        "lang_switch_btn": "🌐  English",
        "choose_adb": "⚙  Chọn adb.exe...",
        "adb_missing": "Chưa thấy ADB",
        "ios_note": "(iOS không hỗ trợ USB chẩn đoán)",
        "conn_disconnected": "● Chưa kết nối",
        "conn_ready": "● Sẵn sàng",
        "conn_unauth": "● Chưa cấp quyền",
        "btn_scan_all": "↻  Quét toàn bộ",
        "btn_export": "Xuất báo cáo",
        "status_ready": "Sẵn sàng",
        "status_no_device": "Chưa có thiết bị kết nối",
        "footer_safety": "Mọi thao tác dọn rác & tối ưu đều không cần root và có bảo vệ chống lỗi máy.",
        # Page titles & subtitles
        "page_overview_title": "Tổng quan sức khỏe",
        "page_overview_sub": "Chẩn đoán nhanh toàn bộ trạng thái phần cứng, pin, bộ nhớ và bảo mật",
        "page_battery_title": "Pin & Nhiệt độ",
        "page_battery_sub": "Theo dõi mức pin, độ chai pin, dòng sạc và cảm biến nhiệt HAL",
        "page_storage_title": "Bộ nhớ & Hiệu năng",
        "page_storage_sub": "Phân tích dung lượng trống, độ trễ ghi, RAM và tải CPU",
        "page_debloat_title": "Xóa app rác (Debloater)",
        "page_debloat_sub": "Gỡ hoặc vô hiệu hóa app rác an toàn — khóa bảo vệ lõi & hỗ trợ khôi phục",
        "page_optimize_title": "Tối ưu máy",
        "page_optimize_sub": "Dọn cache, giải phóng RAM nền, chỉnh tốc độ hiệu ứng và tối ưu ART",
        "page_nfc_title": "Kết nối & NFC",
        "page_nfc_sub": "Kiểm tra Wi-Fi, Bluetooth, SIM, NFC và theo dõi quét thẻ trực tiếp",
        "page_hardware_title": "Phần cứng & Bảo mật",
        "page_hardware_sub": "Thông số màn hình, cảm biến, Verified Boot, SELinux và lịch sử crash",
        "page_raw_title": "Chi tiết & Dữ liệu gốc",
        "page_raw_sub": "Tìm kiếm mọi chỉ số chẩn đoán và xem output thô từ ADB",
        # Module titles
        "mod_device": "Thiết bị & Hệ thống",
        "mod_battery": "Pin & Sạc",
        "mod_storage": "Bộ nhớ trong",
        "mod_performance": "RAM & CPU",
        "mod_thermal": "Nhiệt độ hệ thống",
        "mod_connectivity": "Kết nối & SIM",
        "mod_nfc": "NFC",
        "mod_hardware": "Màn hình & Cảm biến",
        "mod_stability": "Ổn định & Bảo mật",
        # Overview
        "hero_preparing": "Đang chuẩn bị kiểm tra...",
        "hero_preparing_meta": "Cắm điện thoại Android (bật USB Debugging) để bắt đầu chẩn đoán.",
        "hero_no_device": "CHƯA PHÁT HIỆN ĐIỆN THOẠI ANDROID",
        "hero_no_device_meta": "1. Dùng cáp USB truyền dữ liệu  •  2. Bật Gỡ lỗi USB (USB Debugging)  •  3. Bấm 'Cho phép' trên điện thoại",
        "hero_no_device_ios": "Lưu ý: iPhone (iOS) không mở API chẩn đoán pin/nhiệt độ/NFC hay xóa app qua USB trên Windows.",
        "qa_debloat_title": "⌫  Quét & xóa app rác",
        "qa_debloat_desc": "Loại bỏ bloatware an toàn",
        "qa_opt_title": "✦  Tối ưu nhanh an toàn",
        "qa_opt_desc": "Dọn cache & giải phóng RAM",
        "qa_nfc_title": "◈  Theo dõi thẻ NFC",
        "qa_nfc_desc": "Test ăng-ten NFC thời gian thực",
        "qa_raw_title": "▤  Lọc tất cả thông số",
        "qa_raw_desc": "Tìm kiếm nhanh & xem Raw ADB",
        "card_not_scanned": "Chưa kiểm tra",
        "card_no_device": "Chưa kết nối thiết bị",
        # Battery & Storage
        "bat_kpi_status": "Trạng thái",
        "bat_kpi_health": "Tình trạng pin",
        "bat_kpi_wear": "Độ chai / Dung lượng",
        "bat_kpi_cycle": "Số chu kỳ sạc",
        "bat_kpi_temp": "Nhiệt độ pin",
        "bat_kpi_voltage": "Điện áp",
        "bat_sec_detail": "Chi tiết Pin & Sạc",
        "bat_sec_thermal": "Cảm biến nhiệt (HAL)",
        "bar_storage": "Bộ nhớ trong (/data)",
        "bar_ram": "RAM đang sử dụng",
        "sec_storage_detail": "Phân loại bộ nhớ (df / diskstats)",
        "sec_perf_detail": "RAM, CPU & Top tiến trình",
        # Debloater
        "pkg_kpi_total": "Tổng ứng dụng",
        "pkg_kpi_safe": "Rác an toàn",
        "pkg_kpi_caution": "Cân nhắc",
        "pkg_kpi_inactive": "Đã tắt / Đã gỡ",
        "pill_safe_or_all": "Gợi ý rác",
        "pill_safe": "Rác an toàn",
        "pill_caution": "Cân nhắc",
        "pill_user": "Người dùng",
        "pill_system": "Hệ thống",
        "pill_disabled": "Đã tắt",
        "pill_removed": "Đã gỡ",
        "pill_all": "Tất cả",
        "lbl_search": "Tìm:",
        "btn_scan_pkg": "↻  Quét app",
        "btn_sel_safe": "Chọn rác an toàn",
        "btn_clear_sel": "Bỏ chọn",
        "btn_rm_selected": "Gỡ đã chọn ({count})",
        "btn_disable": "Vô hiệu hóa",
        "btn_restore": "Khôi phục / Bật lại",
        "btn_export_list": "Xuất DS",
        "btn_history": "Lịch sử & Khôi phục",
        "chk_keep_data": "Giữ lại dữ liệu app khi gỡ (-k) — an toàn hơn nếu muốn khôi phục sau",
        "pkg_hint_scan": "Bấm 'Quét app' để nạp danh sách từ điện thoại.",
        "pkg_footer_hint": "Chọn một dòng để xem mô tả, đường dẫn APK và thao tác nhanh. Bấm vào cột 'Chọn' hoặc phím Space để tick.",
        "btn_open_info": "Mở info trên máy",
        "btn_restrict_bg": "Hạn chế nền",
        "btn_force_stop": "Buộc dừng",
        # Optimizer
        "opt_hero_title": "✦  Tối ưu nhanh an toàn (1 chạm)",
        "opt_hero_desc": "Dọn bộ nhớ đệm toàn máy (giữ nguyên dữ liệu đăng nhập) và giải phóng các tiến trình cached đang ngủ nền.",
        "opt_chk_anim": "Giảm tốc độ hiệu ứng về 0.5× (mượt hơn rõ rệt)",
        "opt_chk_dexopt": "Chạy tối ưu biên dịch ART / dexopt (mất 1–5 phút)",
        "btn_opt_now": "✦  Tối ưu ngay",
        "opt_c1_title": "Dọn bộ nhớ đệm (Cache)",
        "opt_c1_desc": "Chạy pm trim-caches để thu hồi dung lượng cache rác mà không làm mất tài khoản hay tin nhắn.",
        "btn_trim_cache": "Dọn cache ngay",
        "opt_c2_title": "Giải phóng RAM nền",
        "opt_c2_desc": "Đóng an toàn các tiến trình cached nền (am kill-all) để trả lại RAM trống tức thì.",
        "btn_kill_ram": "Giải phóng RAM",
        "opt_c3_title": "Tốc độ hiệu ứng chuyển cảnh",
        "opt_c3_desc": "Giảm animation scale giúp phản hồi thao tác cảm giác nhanh và mượt hơn rõ rệt.",
        "btn_anim_0": "0× (Siêu nhanh)",
        "btn_anim_05": "0.5× (Khuyên dùng)",
        "btn_anim_1": "1.0× (Mặc định)",
        "opt_c4_title": "Biên dịch ART & Khởi động lại",
        "opt_c4_desc": "Biên dịch lại ứng dụng (bg-dexopt-job) sau khi cập nhật/gỡ app rác; nên cắm sạc và đợi 1–5 phút.",
        "btn_dexopt": "Tối ưu ART (dexopt)",
        "btn_cancel": "Hủy",
        "btn_reboot": "↻ Khởi động lại máy",
        "opt_proc_title": "Ứng dụng đang chiếm RAM nhiều nhất",
        "btn_allow_bg": "Cho phép chạy nền",
        "btn_refresh": "↻ Làm mới",
        # NFC & Hardware & Raw
        "sec_conn": "Wi-Fi, Bluetooth, SIM & GPS",
        "sec_nfc": "Chi tiết NFC",
        "btn_nfc_on": "Bật NFC",
        "btn_nfc_off": "Tắt NFC",
        "btn_nfc_mon": "◈  Theo dõi quét thẻ NFC (Live)",
        "btn_nfc_stop": "■  Dừng theo dõi NFC",
        "btn_clear_log": "Xóa log",
        "chk_tag_only": "Chỉ hiện sự kiện thẻ/RF",
        "sec_hw": "Màn hình & Cảm biến",
        "hw_note": "Lưu ý: Chỉ kiểm tra cờ phần cứng khai báo — chưa test vật lý loa, mic, camera, cảm ứng hay ăng-ten NFC.",
        "sec_stab": "Ổn định & Bảo mật",
        "lbl_filter": "Lọc chỉ số:",
        "lbl_raw_src": "Nguồn Raw:",
        "btn_copy_raw": "Sao chép Raw",
        # Status labels
        "st_good": "Tốt",
        "st_warn": "Cần lưu ý",
        "st_critical": "Cảnh báo",
        "st_info": "Thông tin",
        "st_na": "Không có dữ liệu",
        # Generic headings
        "col_label": "Hạng mục",
        "col_value": "Giá trị",
        "col_status": "Đánh giá",
        "col_detail": "Ghi chú",
        "col_section": "Nhóm",
        "col_sensor": "Cảm biến",
        "col_temp": "Nhiệt độ",
        "col_conn": "Kết nối",
        "col_state": "Trạng thái",
        "col_sel": "Chọn",
        "col_app_name": "Tên ứng dụng",
        "col_package": "Tên gói (Package)",
        "col_vendor": "Nhóm / Hãng",
        "col_risk": "Phân loại",
        "col_ram": "RAM (RSS)",
        "col_protect": "Ghi chú an toàn",
        # Toast/message
        "toast_lang_changed": "Đã chuyển sang Tiếng Việt.",
        "toast_raw_copied": "Đã sao chép dữ liệu gốc vào clipboard.",
        "anim_current": "Hiện tại: {val}",
        "pkg_count": "Hiển thị {shown} / {total} ứng dụng",
        "gauge_not_scanned": "Chưa quét",
        "all_vendors": "Tất cả hãng",
        "nfc_counter": "Thẻ/RF: {count}",
        "toast_theme_dark": "Đã bật giao diện Tối.",
        "toast_theme_light": "Đã bật giao diện Sáng.",
        "status_scanning_apps": "Đang quét toàn bộ ứng dụng trên điện thoại...",
        "status_optimizing": "Đang tối ưu máy...",
        "status_dexopt": "Đang chạy tối ưu biên dịch ART (bg-dexopt-job)... có thể mất vài phút.",
        "status_no_adb": "Thiếu adb.exe",
        "status_adb_error": "Lỗi ADB",
        "status_scan_done": "Hoàn tất quét lúc {time} — {serial}",
        "toast_hint_esc": "Nhấn Esc để ẩn thông báo",
        "sort_hint": "Bấm tiêu đề cột để sắp xếp",
        "opt_reboot_warn": "Khởi động lại sẽ tạm ngắt kết nối ADB.",
    },
    "en": {
        "app_title": "PhoneCare — Android Health Checker, Debloater & Optimizer",
        "brand_sub": "Health & Optimizer",
        "grp_diag": "DIAGNOSTICS",
        "grp_opt": "OPTIMIZE & CLEAN",
        "grp_sys": "SYSTEM",
        "nav_overview": "Overview",
        "nav_battery": "Battery & Thermal",
        "nav_storage": "Storage & Perf",
        "nav_debloat": "Debloater",
        "nav_optimize": "Optimizer",
        "nav_nfc": "Connectivity & NFC",
        "nav_hardware": "Hardware & Security",
        "nav_raw": "Details & Raw",
        "theme_to_dark": "☾  Dark Theme",
        "theme_to_light": "☀  Light Theme",
        "lang_switch_btn": "🌐  Tiếng Việt",
        "choose_adb": "⚙  Select adb.exe...",
        "adb_missing": "ADB not found",
        "ios_note": "(iOS blocks USB diagnostics)",
        "conn_disconnected": "● Disconnected",
        "conn_ready": "● Ready",
        "conn_unauth": "● Unauthorized",
        "btn_scan_all": "↻  Scan All",
        "btn_export": "Export Report",
        "status_ready": "Ready",
        "status_no_device": "No device connected",
        "footer_safety": "All cleanup and optimization actions are non-root and protected against system damage.",
        # Page titles & subtitles
        "page_overview_title": "Health Overview",
        "page_overview_sub": "Quick diagnosis of hardware, battery, storage, thermal, and security health",
        "page_battery_title": "Battery & Thermal",
        "page_battery_sub": "Monitor charge level, battery wear, current, and HAL temperature sensors",
        "page_storage_title": "Storage & Performance",
        "page_storage_sub": "Analyze free space, write latency, RAM usage, and CPU load",
        "page_debloat_title": "App Debloater",
        "page_debloat_sub": "Safely uninstall or disable bloatware — core packages locked with restore history",
        "page_optimize_title": "Device Optimizer",
        "page_optimize_sub": "Trim caches, free background RAM, tune animation scales, and run ART dexopt",
        "page_nfc_title": "Connectivity & NFC",
        "page_nfc_sub": "Inspect Wi-Fi, Bluetooth, SIM, NFC state, and live tag polling",
        "page_hardware_title": "Hardware & Security",
        "page_hardware_sub": "Display specs, sensors, Verified Boot, SELinux, and crash/ANR history",
        "page_raw_title": "Details & Raw Output",
        "page_raw_sub": "Search every diagnostic metric and inspect raw ADB output",
        # Module titles
        "mod_device": "Device & System",
        "mod_battery": "Battery & Charging",
        "mod_storage": "Internal Storage",
        "mod_performance": "RAM & CPU",
        "mod_thermal": "System Thermal",
        "mod_connectivity": "Connectivity & SIM",
        "mod_nfc": "NFC",
        "mod_hardware": "Display & Sensors",
        "mod_stability": "Stability & Security",
        # Overview
        "hero_preparing": "Preparing scan...",
        "hero_preparing_meta": "Connect an Android phone with USB Debugging enabled to start diagnostics.",
        "hero_no_device": "NO ANDROID DEVICE DETECTED",
        "hero_no_device_meta": "1. Use a data USB cable  •  2. Enable USB Debugging  •  3. Tap 'Allow' on the phone",
        "hero_no_device_ios": "Note: iPhone (iOS) does not expose battery/thermal/NFC diagnostics or app removal over USB on Windows.",
        "qa_debloat_title": "⌫  Scan & Remove Bloatware",
        "qa_debloat_desc": "Safely remove unwanted apps",
        "qa_opt_title": "✦  Safe Quick Optimize",
        "qa_opt_desc": "Trim cache & free RAM",
        "qa_nfc_title": "◈  Live NFC Tag Monitor",
        "qa_nfc_desc": "Test NFC antenna in real time",
        "qa_raw_title": "▤  Filter All Metrics",
        "qa_raw_desc": "Quick search & raw ADB output",
        "card_not_scanned": "Not scanned",
        "card_no_device": "No device connected",
        # Battery & Storage
        "bat_kpi_status": "Status",
        "bat_kpi_health": "Battery Health",
        "bat_kpi_wear": "Wear / Capacity",
        "bat_kpi_cycle": "Charge Cycles",
        "bat_kpi_temp": "Battery Temp",
        "bat_kpi_voltage": "Voltage",
        "bat_sec_detail": "Battery & Charging Details",
        "bat_sec_thermal": "Thermal Sensors (HAL)",
        "bar_storage": "Internal Storage (/data)",
        "bar_ram": "RAM Usage",
        "sec_storage_detail": "Storage Breakdown (df / diskstats)",
        "sec_perf_detail": "RAM, CPU & Top Processes",
        # Debloater
        "pkg_kpi_total": "Total Apps",
        "pkg_kpi_safe": "Safe Bloat",
        "pkg_kpi_caution": "Caution",
        "pkg_kpi_inactive": "Disabled / Removed",
        "pill_safe_or_all": "Suggested",
        "pill_safe": "Safe Bloat",
        "pill_caution": "Caution",
        "pill_user": "User Apps",
        "pill_system": "System",
        "pill_disabled": "Disabled",
        "pill_removed": "Removed",
        "pill_all": "All",
        "lbl_search": "Search:",
        "btn_scan_pkg": "↻  Scan Apps",
        "btn_sel_safe": "Select Safe Bloat",
        "btn_clear_sel": "Clear",
        "btn_rm_selected": "Remove ({count})",
        "btn_disable": "Disable",
        "btn_restore": "Restore / Enable",
        "btn_export_list": "Export List",
        "btn_history": "History & Restore",
        "chk_keep_data": "Keep app data when removing (-k) — safer for restoring later",
        "pkg_hint_scan": "Click 'Scan Apps' to load packages from the phone.",
        "pkg_footer_hint": "Select a row to view description and quick actions. Click 'Select' column or press Space to toggle.",
        "btn_open_info": "Open App Info",
        "btn_restrict_bg": "Restrict BG",
        "btn_force_stop": "Force Stop",
        # Optimizer
        "opt_hero_title": "✦  Safe Quick Optimize (1-Click)",
        "opt_hero_desc": "Trims system caches (preserves app logins) and releases cached background processes.",
        "opt_chk_anim": "Set animation scales to 0.5× (snappier UI)",
        "opt_chk_dexopt": "Run ART dexopt optimization (takes 1–5 min)",
        "btn_opt_now": "✦  Optimize Now",
        "opt_c1_title": "Trim App Caches",
        "opt_c1_desc": "Runs pm trim-caches to reclaim cached junk without clearing accounts or messages.",
        "btn_trim_cache": "Trim Cache",
        "opt_c2_title": "Free Background RAM",
        "opt_c2_desc": "Safely closes idle cached processes (am kill-all) to reclaim free memory.",
        "btn_kill_ram": "Free RAM",
        "opt_c3_title": "Transition Animation Speed",
        "opt_c3_desc": "Lowering animation scales makes taps and navigation feel noticeably faster.",
        "btn_anim_0": "0× (Instant)",
        "btn_anim_05": "0.5× (Recommended)",
        "btn_anim_1": "1.0× (Default)",
        "opt_c4_title": "ART Compile & Reboot",
        "opt_c4_desc": "Recompiles app bytecode (bg-dexopt-job); keep charging and wait 1–5 minutes.",
        "btn_dexopt": "ART Optimize (dexopt)",
        "btn_cancel": "Cancel",
        "btn_reboot": "↻ Reboot Phone",
        "opt_proc_title": "Top RAM-Consuming Apps",
        "btn_allow_bg": "Allow Background",
        "btn_refresh": "↻ Refresh",
        # NFC & Hardware & Raw
        "sec_conn": "Wi-Fi, Bluetooth, SIM & GPS",
        "sec_nfc": "NFC Details",
        "btn_nfc_on": "Enable NFC",
        "btn_nfc_off": "Disable NFC",
        "btn_nfc_mon": "◈  Monitor NFC Tags (Live)",
        "btn_nfc_stop": "■  Stop NFC Monitor",
        "btn_clear_log": "Clear Log",
        "chk_tag_only": "Tag / RF events only",
        "sec_hw": "Display & Sensors",
        "hw_note": "Note: Checks declared hardware flags only — does not physically test speakers, mic, camera, touch, or NFC coil.",
        "sec_stab": "Stability & Security",
        "lbl_filter": "Filter:",
        "lbl_raw_src": "Raw source:",
        "btn_copy_raw": "Copy Raw",
        # Status labels
        "st_good": "Good",
        "st_warn": "Warning",
        "st_critical": "Critical",
        "st_info": "Info",
        "st_na": "N/A",
        # Generic headings
        "col_label": "Item",
        "col_value": "Value",
        "col_status": "Status",
        "col_detail": "Notes",
        "col_section": "Group",
        "col_sensor": "Sensor",
        "col_temp": "Temp",
        "col_conn": "Connection",
        "col_state": "State",
        "col_sel": "Select",
        "col_app_name": "App Name",
        "col_package": "Package Name",
        "col_vendor": "Vendor",
        "col_risk": "Category",
        "col_ram": "RAM (RSS)",
        "col_protect": "Safety Note",
        # Toast/message
        "toast_lang_changed": "Switched language to English.",
        "toast_raw_copied": "Copied raw output to clipboard.",
        "anim_current": "Current: {val}",
        "pkg_count": "Showing {shown} / {total} apps",
        "gauge_not_scanned": "Not scanned",
        "all_vendors": "All vendors",
        "nfc_counter": "Tags/RF: {count}",
        "toast_theme_dark": "Switched to Dark theme.",
        "toast_theme_light": "Switched to Light theme.",
        "status_scanning_apps": "Scanning all installed apps on device...",
        "status_optimizing": "Optimizing device...",
        "status_dexopt": "Running ART optimization (bg-dexopt-job)... this may take a few minutes.",
        "status_no_adb": "Missing adb.exe",
        "status_adb_error": "ADB error",
        "status_scan_done": "Scan completed at {time} — {serial}",
        "toast_hint_esc": "Press Esc to dismiss",
        "sort_hint": "Click a column header to sort",
        "opt_reboot_warn": "Rebooting will temporarily disconnect ADB.",
    },
}


def resolve_settings_path() -> Path:
    """Lưu settings.json cùng cấp thư mục backups/ để bền vững khi đóng gói PyInstaller."""
    return resolve_backup_dir().parent / "settings.json"


def tr(key: str, lang: str = DEFAULT_LANG, **kwargs: object) -> str:
    code = lang if lang in TRANSLATIONS else DEFAULT_LANG
    text = TRANSLATIONS[code].get(key) or TRANSLATIONS[DEFAULT_LANG].get(key) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def load_language(settings_path: Optional[Path] = None) -> str:
    path = settings_path or resolve_settings_path()
    try:
        if not path.is_file():
            return DEFAULT_LANG
        data = json.loads(path.read_text(encoding="utf-8"))
        lang = str(data.get("language", DEFAULT_LANG)).lower()
        return lang if lang in SUPPORTED_LANGS else DEFAULT_LANG
    except Exception:
        return DEFAULT_LANG


SUPPORTED_THEMES: tuple[str, ...] = ("light", "dark")
DEFAULT_THEME = "light"


def load_theme(settings_path: Optional[Path] = None) -> str:
    path = settings_path or resolve_settings_path()
    try:
        if not path.is_file():
            return DEFAULT_THEME
        data = json.loads(path.read_text(encoding="utf-8"))
        theme = str(data.get("theme", DEFAULT_THEME)).lower()
        return theme if theme in SUPPORTED_THEMES else DEFAULT_THEME
    except Exception:
        return DEFAULT_THEME


def save_theme(theme: str, settings_path: Optional[Path] = None) -> bool:
    code = theme if theme in SUPPORTED_THEMES else DEFAULT_THEME
    path = settings_path or resolve_settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        existing: dict = {}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing = loaded
            except Exception:
                existing = {}
        existing["theme"] = code
        path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


def save_language(lang: str, settings_path: Optional[Path] = None) -> bool:
    code = lang if lang in SUPPORTED_LANGS else DEFAULT_LANG
    path = settings_path or resolve_settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        existing: dict = {}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing = loaded
            except Exception:
                existing = {}
        existing["language"] = code
        path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False
