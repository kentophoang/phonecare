#!/usr/bin/env python3
"""Module tối ưu máy và gỡ ứng dụng rác (debloater) an toàn cho Android qua ADB.

Chỉ sử dụng thư viện chuẩn Python (không cần cài gói bên thứ ba).
Tất cả thao tác đều là non-root, minh bạch, có danh sách bảo vệ chống xóa nhầm
hệ thống và hỗ trợ sao lưu/khôi phục đối với ứng dụng hệ thống gỡ cho user 0.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from typing import Callable, Optional

from phone_health import (
    format_bytes_gb,
    parse_meminfo,
    parse_storage_df,
    run_adb,
)


def _is_dir_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def resolve_backup_dir(
    *,
    frozen: Optional[bool] = None,
    executable: Optional[Path] = None,
    platform_name: Optional[str] = None,
    home_dir: Optional[Path] = None,
) -> Path:
    """Trả về thư mục lưu lịch sử backup bền vững (không mất khi chạy bản đóng gói PyInstaller)."""
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if not is_frozen:
        return Path(__file__).resolve().parent / "backups"

    plat = sys.platform if platform_name is None else platform_name
    home = Path.home() if home_dir is None else home_dir
    exe = Path(sys.executable).resolve() if executable is None else executable

    if plat == "win32":
        portable = exe.parent / "backups"
        if _is_dir_writable(portable):
            return portable
        local_app = os.environ.get("LOCALAPPDATA")
        base = Path(local_app) if local_app else home
        return base / "PhoneCare" / "backups"
    if plat == "darwin":
        return home / "Library" / "Application Support" / "PhoneCare" / "backups"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else (home / ".local" / "share")
    return base / "phonecare" / "backups"


APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
BACKUP_DIR = resolve_backup_dir()

# Các gói hệ thống tuyệt đối không được phép gỡ/vô hiệu hóa để tránh bootloop/mất chức năng cốt lõi.
PROTECTED_EXACT: set[str] = {
    "android",
    "com.android.systemui",
    "com.android.settings",
    "com.android.phone",
    "com.android.server.telecom",
    "com.android.incallui",
    "com.android.dialer",
    "com.android.contacts",
    "com.android.shell",
    "com.android.keyguard",
    "com.android.packageinstaller",
    "com.google.android.packageinstaller",
    "com.android.permissioncontroller",
    "com.google.android.permissioncontroller",
    "com.android.providers.settings",
    "com.android.providers.telephony",
    "com.android.providers.contacts",
    "com.android.providers.media",
    "com.android.providers.media.module",
    "com.android.providers.downloads",
    "com.android.bluetooth",
    "com.android.nfc",
    "com.android.webview",
    "com.google.android.webview",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.android.vending",
    "com.android.externalstorage",
    "com.android.documentsui",
    "com.google.android.documentsui",
    "com.android.inputmethod.latin",
    "com.google.android.inputmethod.latin",
    "com.samsung.android.honeyboard",
    "com.sec.android.inputmethod",
    "com.sec.android.app.launcher",
    "com.sec.android.app.camera",
    "com.sec.imsservice",
    "com.sec.phone",
    "com.samsung.android.incallui",
    "com.samsung.android.dialer",
    "com.samsung.android.app.contacts",
    "com.samsung.android.biometrics.app.setting",
    "com.samsung.android.lool",
    "com.samsung.android.sm",
    "com.miui.home",
    "com.miui.securitycenter",
    "com.miui.systemui.devices.overlay",
    "com.oppo.launcher",
    "com.coloros.safecenter",
    "com.bbk.launcher2",
}

PROTECTED_PREFIXES: tuple[str, ...] = (
    "com.android.providers.",
    "com.android.internal.",
    "com.android.server.",
    "com.android.wifi",
    "com.android.networkstack",
    "com.google.android.networkstack",
    "com.android.cellbroadcast",
    "com.google.android.ext.",
    "com.samsung.android.knox.",
    "com.sec.android.knox.",
    "com.samsung.android.biometrics.",
    "com.samsung.android.authfw",
    "com.samsung.android.kgclient",
    "com.samsung.android.app.telephonyui",
    "com.qualcomm.",
    "com.qti.",
    "vendor.",
)

# Cơ sở dữ liệu ứng dụng rác phổ biến (pkg -> (vendor, risk, label, note)).
# risk: "safe" (an toàn gỡ/tắt), "caution" (cân nhắc tùy nhu cầu).
BLOATWARE_DB: dict[str, tuple[str, str, str, str]] = {
    # --- Facebook / Meta ---
    "com.facebook.appmanager": ("Facebook/Meta", "safe", "Meta App Manager", "Dịch vụ nền tự cập nhật app Facebook/Meta cài sẵn."),
    "com.facebook.services": ("Facebook/Meta", "safe", "Meta Services", "Dịch vụ chạy nền của Facebook không bắt buộc."),
    "com.facebook.system": ("Facebook/Meta", "safe", "Meta App Installer", "Trình cài đặt ứng dụng Facebook ẩn."),
    "com.facebook.katana": ("Facebook/Meta", "caution", "Facebook", "Gỡ nếu bạn không sử dụng Facebook."),
    "com.instagram.android": ("Facebook/Meta", "caution", "Instagram", "Gỡ nếu bạn không sử dụng Instagram."),
    # --- Microsoft ---
    "com.microsoft.skydrive": ("Microsoft", "caution", "OneDrive", "Gỡ nếu không đồng bộ ảnh/tài liệu lên OneDrive."),
    "com.microsoft.office.officehubrow": ("Microsoft", "safe", "Microsoft 365 (Office)", "Ứng dụng Office cài sẵn trên Samsung/OEM."),
    "com.microsoft.office.outlook": ("Microsoft", "caution", "Outlook", "Gỡ nếu không dùng email Outlook."),
    "com.microsoft.office.word": ("Microsoft", "caution", "Word", "Gỡ nếu không dùng Word."),
    "com.microsoft.office.excel": ("Microsoft", "caution", "Excel", "Gỡ nếu không dùng Excel."),
    "com.microsoft.office.powerpoint": ("Microsoft", "caution", "PowerPoint", "Gỡ nếu không dùng PowerPoint."),
    "com.linkedin.android": ("Microsoft", "safe", "LinkedIn", "Mạng xã hội LinkedIn cài sẵn."),
    "com.microsoft.appmanager": ("Microsoft", "caution", "Link to Windows", "Chỉ giữ nếu dùng kết nối điện thoại với Windows."),
    # --- Google ---
    "com.google.android.videos": ("Google", "safe", "Google TV / Play Movies", "Thuê/xem phim Google, ít dùng tại VN."),
    "com.google.android.music": ("Google", "safe", "Google Play Music", "Dịch vụ cũ đã ngừng hoạt động."),
    "com.google.android.apps.magazines": ("Google", "safe", "Google News", "Đọc tin tức Google News cài sẵn."),
    "com.google.android.apps.podcasts": ("Google", "safe", "Google Podcasts", "Ứng dụng podcast đã ngừng hỗ trợ."),
    "com.google.android.apps.books": ("Google", "safe", "Google Play Books", "Đọc sách điện tử Google Books."),
    "com.google.android.feedback": ("Google", "safe", "Google Feedback", "Gửi phản hồi lỗi hệ thống."),
    "com.google.android.printservice.recommendation": ("Google", "safe", "Print Service Recommendation", "Gợi ý dịch vụ in ấn không cần thiết."),
    "com.google.android.apps.tachyon": ("Google", "safe", "Google Meet / Duo", "Gỡ nếu không gọi video qua Google Meet."),
    "com.google.android.apps.subscriptions.red": ("Google", "safe", "Google One", "Quảng cáo/quản lý gói dung lượng Google One."),
    "com.google.android.apps.youtube.music": ("Google", "caution", "YouTube Music", "Gỡ nếu dùng Spotify/Zing/NCT hoặc không nghe nhạc."),
    "com.google.android.apps.docs": ("Google", "caution", "Google Drive", "Giữ lại nếu cần đồng bộ Google Drive."),
    "com.google.android.apps.wellbeing": ("Google", "caution", "Digital Wellbeing", "Theo dõi thời gian dùng màn hình (gỡ giúp nhẹ nền nhẹ)."),
    "com.google.android.apps.turbo": ("Google", "caution", "Device Health Services", "Dự đoán thời lượng pin thích ứng của Google."),
    "com.google.ar.core": ("Google", "caution", "ARCore", "Dịch vụ thực tế tăng cường (chỉ cần cho app/game AR)."),
    "com.google.android.apps.googleassistant": ("Google", "caution", "Google Assistant", "Gỡ nếu không dùng trợ lý giọng nói Google."),
    "com.google.android.googlequicksearchbox": ("Google", "caution", "Google App", "Thanh tìm kiếm/Discover Google (ảnh hưởng Google Lens/Assistant)."),
    "com.android.chrome": ("Google", "caution", "Google Chrome", "Chỉ gỡ nếu đã có trình duyệt khác (như Brave/Firefox)."),
    # --- Samsung / One UI ---
    "com.samsung.android.bixby.agent": ("Samsung", "safe", "Bixby Voice", "Trợ lý ảo Bixby (ít dùng tiếng Việt)."),
    "com.samsung.android.bixby.service": ("Samsung", "safe", "Bixby Service", "Dịch vụ nền Bixby."),
    "com.samsung.android.bixby.wakeup": ("Samsung", "safe", "Bixby Voice Wakeup", "Lắng nghe gọi Bixby chạy nền."),
    "com.samsung.android.bixbyvision.framework": ("Samsung", "safe", "Bixby Vision", "Dịch vụ nhận diện ảnh Bixby Vision."),
    "com.samsung.android.visionintelligence": ("Samsung", "safe", "Bixby Vision Framework", "Module phân tích hình ảnh của Bixby."),
    "com.samsung.android.app.spage": ("Samsung", "safe", "Samsung Free / Bixby Home", "Trang tin bên trái màn hình chính."),
    "com.samsung.android.aremoji": ("Samsung", "safe", "AR Emoji", "Biểu tượng cảm xúc AR ít dùng."),
    "com.samsung.android.aremojieditor": ("Samsung", "safe", "AR Emoji Editor", "Trình chỉnh sửa AR Emoji."),
    "com.samsung.android.ardrawing": ("Samsung", "safe", "AR Doodle", "Vẽ AR trong camera."),
    "com.samsung.android.arzone": ("Samsung", "safe", "AR Zone", "Trung tâm tính năng AR Zone."),
    "com.samsung.android.livestickers": ("Samsung", "safe", "DECO PIC", "Sticker AR camera Samsung."),
    "com.sec.android.mimage.avatarstickers": ("Samsung", "safe", "Avatar Stickers", "Sticker nhân vật AR Samsung."),
    "com.samsung.android.kidsinstaller": ("Samsung", "safe", "Samsung Kids", "Trình cài chế độ trẻ em Samsung Kids."),
    "com.samsung.android.app.tips": ("Samsung", "safe", "Samsung Tips", "Ứng dụng mẹo vặt Samsung."),
    "com.samsung.android.mateagent": ("Samsung", "safe", "Samsung Galaxy Friends", "Dịch vụ phụ kiện tương tác Samsung."),
    "com.samsung.android.app.watchmanagerstub": ("Samsung", "safe", "Galaxy Wearable Stub", "Trình cài đồng hồ Galaxy Watch."),
    "com.samsung.android.tvplus": ("Samsung", "safe", "Samsung TV Plus", "Dịch vụ TV trực tuyến không hỗ trợ tốt tại VN."),
    "com.samsung.android.app.social": ("Samsung", "safe", "What's New / Social", "Tính năng mạng xã hội cũ của Samsung."),
    "com.samsung.android.rubin.app": ("Samsung", "safe", "Customization Service", "Thu thập hành vi cá nhân hóa quảng cáo Samsung."),
    "com.samsung.android.game.gamehome": ("Samsung", "safe", "Game Launcher", "Trình gom game & hiển thị quảng cáo game."),
    "com.samsung.android.email.provider": ("Samsung", "safe", "Samsung Email", "Ứng dụng email Samsung cũ."),
    "com.samsung.android.voc": ("Samsung", "safe", "Samsung Members", "Cộng đồng/chẩn đoán Samsung Members."),
    "com.samsung.android.app.reminder": ("Samsung", "safe", "Samsung Reminder", "Gỡ nếu không dùng ghi chú/nhắc nhở Samsung."),
    "com.samsung.android.app.galaxyfinder": ("Samsung", "caution", "Finder", "Tìm kiếm toàn máy Samsung (mất ô tìm kiếm app drawer nếu gỡ)."),
    "com.samsung.android.game.gametools": ("Samsung", "caution", "Game Booster", "Ghi màn hình/tối ưu khi chơi game."),
    "com.samsung.android.game.gos": ("Samsung", "caution", "Game Optimizing Service", "Quản lý nhiệt/xung khi chơi game; gỡ có thể nóng máy hơn."),
    "com.samsung.android.scloud": ("Samsung", "caution", "Samsung Cloud", "Giữ lại nếu sao lưu dữ liệu lên Samsung Cloud."),
    "com.samsung.android.themestore": ("Samsung", "caution", "Galaxy Themes", "Chỉ gỡ nếu không đổi chủ đề/hình nền Galaxy."),
    "com.samsung.android.spay": ("Samsung", "caution", "Samsung Wallet / Pay", "Giữ lại nếu thanh toán bằng Samsung Pay."),
    "com.samsung.android.spayfw": ("Samsung", "caution", "Samsung Pay Framework", "Khung nền Samsung Pay."),
    "com.sec.android.app.sbrowser": ("Samsung", "caution", "Samsung Internet", "Gỡ nếu chỉ dùng trình duyệt khác."),
    "com.sec.android.app.billing": ("Samsung", "caution", "Samsung Checkout", "Dịch vụ mua sắm trong Galaxy Store."),
    "com.samsung.android.oneconnect": ("Samsung", "caution", "SmartThings", "Giữ lại nếu điều khiển thiết bị nhà thông minh/SmartTag."),
    "com.samsung.android.mdx": ("Samsung", "caution", "Link to Windows (Samsung)", "Chỉ giữ nếu kết nối điện thoại với PC Windows."),
    "com.samsung.android.mdecservice": ("Samsung", "caution", "Call & Text on other devices", "Gọi/nhắn tin đồng bộ trên tablet Samsung."),
    "com.samsung.android.app.routines": ("Samsung", "caution", "Bixby Routines / Modes", "Tự động hóa chế độ trên One UI."),
    "com.samsung.android.forest": ("Samsung", "caution", "Digital Wellbeing (Samsung)", "Thống kê thời gian dùng máy."),
    "com.sec.android.app.samsungapps": ("Samsung", "caution", "Galaxy Store", "Kho ứng dụng Samsung (cần để cập nhật app Samsung gốc)."),
    "com.samsung.android.app.sharelive": ("Samsung", "caution", "Quick Share", "Chia sẻ file nhanh giữa máy Samsung."),
    "com.samsung.android.beaconmanager": ("Samsung", "safe", "Nearby Device Scanning", "Quét thiết bị lân cận chạy nền."),
    "com.sec.android.daemonapp": ("Samsung", "caution", "Samsung Weather", "Widget thời tiết Samsung."),
    "com.sec.android.diagmonagent": ("Samsung", "safe", "DiagMonAgent", "Gửi báo cáo chẩn đoán về Samsung."),
    "com.sec.android.easyonehand": ("Samsung", "safe", "One-Handed Mode", "Chế độ dùng một tay (gỡ nếu không cần)."),
    "com.sec.android.emergencylauncher": ("Samsung", "caution", "Emergency Mode Launcher", "Chế độ tiết kiệm pin khẩn cấp."),
    "com.samsung.android.svoiceime": ("Samsung", "safe", "Samsung Voice Input", "Nhập giọng nói Samsung cũ."),
    "com.samsung.android.service.peoplestripe": ("Samsung", "safe", "People Edge", "Thanh danh bạ cạnh màn hình Edge."),
    "com.samsung.android.app.taskedge": ("Samsung", "safe", "Tasks Edge", "Thanh tác vụ cạnh màn hình Edge."),
    "com.samsung.android.app.cocktailbarservice": ("Samsung", "caution", "Edge Panels", "Bảng cạnh màn hình Samsung."),
    "com.samsung.android.dynamiclock": ("Samsung", "safe", "Dynamic Lock Screen", "Tự đổi hình nền màn hình khóa."),
    "com.samsung.android.sm.devicesecurity": ("Samsung", "safe", "Device Security (McAfee)", "Bộ quét virus McAfee tích hợp (tiêu hao RAM nền)."),
    # --- Xiaomi / MIUI / HyperOS ---
    "com.miui.analytics": ("Xiaomi", "safe", "MIUI Analytics", "Dịch vụ thống kê/quảng cáo Xiaomi."),
    "com.miui.msa.global": ("Xiaomi", "safe", "MSA (MIUI System Ads)", "Dịch vụ phân phối quảng cáo hệ thống Xiaomi."),
    "com.miui.daemon": ("Xiaomi", "safe", "MIUI Daemon", "Dịch vụ theo dõi/log nền của Xiaomi."),
    "com.xiaomi.mipicks": ("Xiaomi", "safe", "GetApps", "Kho ứng dụng phụ Xiaomi (thường gửi thông báo rác)."),
    "com.miui.android.fashiongallery": ("Xiaomi", "safe", "Wallpaper Carousel", "Màn hình khóa tạp chí quảng cáo."),
    "com.mi.globalbrowser": ("Xiaomi", "safe", "Mi Browser", "Trình duyệt Xiaomi có quảng cáo."),
    "com.miui.player": ("Xiaomi", "safe", "Mi Music", "Trình nghe nhạc mặc định Xiaomi."),
    "com.miui.videoplayer": ("Xiaomi", "safe", "Mi Video", "Trình xem video mặc định Xiaomi."),
    "com.miui.yellowpage": ("Xiaomi", "safe", "Yellow Pages", "Danh bạ doanh nghiệp ít dùng tại VN."),
    "com.miui.bugreport": ("Xiaomi", "safe", "Mi Feedback", "Báo lỗi Xiaomi."),
    "com.miui.compass": ("Xiaomi", "safe", "Mi Compass", "La bàn mặc định Xiaomi."),
    "com.miui.fm": ("Xiaomi", "safe", "FM Radio", "Đài FM cài sẵn."),
    "com.xiaomi.glgm": ("Xiaomi", "safe", "Mi Games", "Trung tâm game rác Xiaomi."),
    "com.xiaomi.joyose": ("Xiaomi", "caution", "Joyose", "Dịch vụ SMS/tối ưu game Xiaomi."),
    # --- OPPO / Realme / OnePlus ---
    "com.heytap.browser": ("OPPO/Realme", "safe", "HeyTap Browser", "Trình duyệt mặc định có thông báo quảng cáo."),
    "com.heytap.market": ("OPPO/Realme", "safe", "App Market", "Kho app phụ của OPPO/Realme."),
    "com.heytap.pictorial": ("OPPO/Realme", "safe", "Lock Screen Magazine", "Màn hình khóa tạp chí."),
    "com.heytap.music": ("OPPO/Realme", "safe", "OPPO Music", "Trình nghe nhạc cài sẵn."),
    "com.heytap.cloud": ("OPPO/Realme", "caution", "HeyTap Cloud", "Giữ lại nếu sao lưu lên Cloud OPPO."),
    "com.coloros.video": ("OPPO/Realme", "safe", "OPPO Video", "Trình xem video cài sẵn."),
    "com.coloros.childrenspace": ("OPPO/Realme", "safe", "Kid Space", "Không gian trẻ em."),
    "com.coloros.compass2": ("OPPO/Realme", "safe", "Compass", "La bàn cài sẵn."),
    "com.coloros.gamespace": ("OPPO/Realme", "caution", "Game Space", "Quản lý chế độ chơi game."),
    "com.finshell.fin": ("OPPO/Realme", "safe", "FinShell Pay", "Ứng dụng tài chính/quảng cáo cài sẵn."),
    "com.glance.internet": ("OPPO/Realme", "safe", "Glance", "Màn hình khóa tin tức quảng cáo."),
    # --- Bên thứ 3 rác cài sẵn ---
    "com.netflix.partner.activation": ("Bên thứ 3", "safe", "Netflix Partner Activation", "Dịch vụ kích hoạt Netflix cài sẵn."),
    "com.netflix.mediaclient": ("Bên thứ 3", "caution", "Netflix", "Gỡ nếu không xem Netflix."),
    "com.spotify.music": ("Bên thứ 3", "caution", "Spotify", "Gỡ nếu không dùng Spotify."),
    "com.zhiliaoapp.musically": ("Bên thứ 3", "caution", "TikTok", "Gỡ nếu không dùng TikTok."),
    "com.booking": ("Bên thứ 3", "safe", "Booking.com", "Ứng dụng đặt phòng quảng cáo cài sẵn."),
    "com.agoda.mobile.consumer": ("Bên thứ 3", "safe", "Agoda", "Ứng dụng đặt phòng cài sẵn."),
    "com.tripadvisor.tripadvisor": ("Bên thứ 3", "safe", "TripAdvisor", "Ứng dụng du lịch cài sẵn."),
    "com.amazon.mShop.android.shopping": ("Bên thứ 3", "safe", "Amazon Shopping", "Ứng dụng mua sắm Amazon cài sẵn."),
    "com.amazon.avod.thirdpartyclient": ("Bên thứ 3", "safe", "Prime Video", "Ứng dụng phim Amazon cài sẵn."),
    "com.ebay.mobile": ("Bên thứ 3", "safe", "eBay", "Ứng dụng mua sắm eBay cài sẵn."),
    "com.opera.browser": ("Bên thứ 3", "safe", "Opera Browser", "Trình duyệt Opera cài sẵn."),
    "com.opera.mini.native": ("Bên thứ 3", "safe", "Opera Mini", "Trình duyệt Opera Mini cài sẵn."),
    "com.aura.oobe.samsung": ("Bên thứ 3", "safe", "Aura AppCloud (Samsung)", "Trình gợi ý cài app rác của nhà mạng/Samsung."),
    "com.ironsource.appcloud.oobe": ("Bên thứ 3", "safe", "AppCloud Bloatware", "Trình tự cài game/app rác."),
}

# Prefix bloatware động (như các biến thể nhà mạng của appcloud)
BLOATWARE_PREFIXES: list[tuple[str, tuple[str, str, str, str]]] = [
    ("com.ironsource.appcloud.", ("Bên thứ 3", "safe", "AppCloud Installer", "Trình gợi ý cài ứng dụng rác tự động.")),
    ("com.aura.oobe.", ("Bên thứ 3", "safe", "Aura AppCloud", "Trình gợi ý cài ứng dụng rác theo nhà mạng.")),
]


@dataclass
class AppPackage:
    package: str
    is_system: bool = False
    installed: bool = True  # False => uninstalled for user 0 (can restore if system)
    disabled: bool = False
    apk_path: str = ""
    vendor: str = "Khác"
    risk: str = "unknown"  # safe | caution | protected | user | system
    label: str = ""
    note: str = ""
    standby_bucket: str = ""

    @property
    def state_label(self) -> str:
        if not self.installed:
            return "Đã gỡ (khôi phục được)" if self.is_system else "Đã gỡ"
        if self.disabled:
            return "Đã tắt"
        return "Đang cài"

    @property
    def risk_label(self) -> str:
        return {
            "safe": "Rác an toàn",
            "caution": "Cân nhắc",
            "protected": "Hệ thống cốt lõi",
            "user": "App người dùng",
            "system": "App hệ thống",
        }.get(self.risk, self.risk)


@dataclass
class ActionRecord:
    timestamp: str
    serial: str
    package: str
    action: str  # uninstall | disable | enable | restore | kill | restrict_bg | allow_bg
    ok: bool
    message: str
    is_system: bool = False


@dataclass
class RunningProcess:
    pid: str
    name: str
    ram_mb: float
    cpu_pct: Optional[float] = None
    is_package: bool = False


@dataclass
class OptimizeResult:
    ok: bool
    title: str
    summary: str
    details: list[str] = field(default_factory=list)
    freed_storage_mb: float = 0.0
    freed_ram_mb: float = 0.0


def is_protected_package(pkg: str) -> bool:
    low = pkg.strip().lower()
    if low in PROTECTED_EXACT:
        return True
    return any(low.startswith(pref) for pref in PROTECTED_PREFIXES)


def lookup_bloatware(pkg: str) -> Optional[tuple[str, str, str, str]]:
    if pkg in BLOATWARE_DB:
        return BLOATWARE_DB[pkg]
    low = pkg.lower()
    for pref, meta in BLOATWARE_PREFIXES:
        if low.startswith(pref):
            return meta
    return None


def _guess_vendor_from_pkg(pkg: str) -> str:
    low = pkg.lower()
    if low.startswith(("com.samsung.", "com.sec.", "com.osp.")):
        return "Samsung"
    if low.startswith(("com.xiaomi.", "com.miui.", "com.mi.")):
        return "Xiaomi"
    if low.startswith(("com.oppo.", "com.coloros.", "com.heytap.", "com.realme", "com.oneplus.")):
        return "OPPO/Realme"
    if low.startswith(("com.vivo.", "com.bbk.", "com.iqoo.")):
        return "Vivo"
    if low.startswith(("com.google.", "com.android.chrome")):
        return "Google"
    if low.startswith(("com.facebook.", "com.instagram.", "com.whatsapp")):
        return "Facebook/Meta"
    if low.startswith(("com.microsoft.", "com.linkedin.")):
        return "Microsoft"
    if low.startswith("com.android."):
        return "Android"
    return "Bên thứ 3"


def _humanize_package_name(pkg: str) -> str:
    parts = [p for p in pkg.split(".") if p and p not in ("com", "org", "net", "android", "sec", "app", "apps")]
    if not parts:
        return pkg
    return " ".join(p.replace("_", " ").title() for p in parts[-2:])


def parse_pm_list_packages(output: str) -> set[str]:
    pkgs: set[str] = set()
    for raw in output.splitlines():
        line = raw.strip()
        if line.startswith("package:"):
            val = line[8:].strip()
            # Handle optional `-f` format: package:/path/to/base.apk=com.example.app
            if "=" in val:
                val = val.rsplit("=", 1)[-1].strip()
            if val:
                pkgs.add(val)
    return pkgs


def parse_pm_list_packages_with_paths(output: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for raw in output.splitlines():
        line = raw.strip()
        if not line.startswith("package:"):
            continue
        val = line[8:].strip()
        if "=" in val:
            path, pkg = val.rsplit("=", 1)
            pkg = pkg.strip()
            if pkg:
                mapping[pkg] = path.strip()
        elif val:
            mapping[val] = ""
    return mapping


def _is_system_apk_path(path: str) -> bool:
    p = path.strip()
    return p.startswith(("/system/", "/product/", "/vendor/", "/system_ext/", "/oem/", "/apex/"))


def list_device_packages(
    adb_path: str,
    serial: str,
    timeout: float = 12.0,
) -> tuple[list[AppPackage], Optional[str]]:
    """Lấy toàn bộ danh sách ứng dụng (kể cả đã tắt / đã gỡ cho user 0) và phân loại rủi ro."""
    c_all, out_all, err_all = run_adb(adb_path, ["shell", "pm", "list", "packages", "-f", "-u"], serial=serial, timeout=timeout)
    if c_all != 0 or "package:" not in out_all:
        return [], f"Không đọc được danh sách ứng dụng: {(err_all or out_all).strip()}"

    all_paths = parse_pm_list_packages_with_paths(out_all)
    _, out_sys, _ = run_adb(adb_path, ["shell", "pm", "list", "packages", "-s", "-u"], serial=serial, timeout=timeout)
    _, out_3p, _ = run_adb(adb_path, ["shell", "pm", "list", "packages", "-3", "-u"], serial=serial, timeout=timeout)
    _, out_cur, _ = run_adb(adb_path, ["shell", "pm", "list", "packages"], serial=serial, timeout=timeout)
    _, out_dis, _ = run_adb(adb_path, ["shell", "pm", "list", "packages", "-d"], serial=serial, timeout=timeout)

    sys_set = parse_pm_list_packages(out_sys)
    user_set = parse_pm_list_packages(out_3p)
    installed_set = parse_pm_list_packages(out_cur)
    disabled_set = parse_pm_list_packages(out_dis)

    items: list[AppPackage] = []
    for pkg in sorted(all_paths.keys()):
        apk_path = all_paths[pkg]
        is_sys = pkg in sys_set or (pkg not in user_set and _is_system_apk_path(apk_path))
        installed = pkg in installed_set or pkg in disabled_set
        disabled = pkg in disabled_set

        meta = lookup_bloatware(pkg)
        if is_protected_package(pkg):
            vendor = _guess_vendor_from_pkg(pkg)
            risk = "protected"
            label = meta[2] if meta else _humanize_package_name(pkg)
            note = "Thành phần cốt lõi của Android/hãng — khóa không cho gỡ để tránh lỗi máy."
        elif meta:
            vendor, risk, label, note = meta
        elif is_sys:
            vendor = _guess_vendor_from_pkg(pkg)
            risk = "system"
            label = _humanize_package_name(pkg)
            note = "Ứng dụng hệ thống (chưa có trong danh sách rác đã kiểm chứng — thận trọng trước khi gỡ)."
        else:
            vendor = _guess_vendor_from_pkg(pkg)
            risk = "user"
            label = _humanize_package_name(pkg)
            note = "Ứng dụng do người dùng cài đặt (gỡ sẽ cần cài lại từ kho ứng dụng)."

        items.append(
            AppPackage(
                package=pkg,
                is_system=is_sys,
                installed=installed,
                disabled=disabled,
                apk_path=apk_path,
                vendor=vendor,
                risk=risk,
                label=label,
                note=note,
            )
        )

    risk_order = {"safe": 0, "caution": 1, "user": 2, "system": 3, "protected": 4}
    items.sort(key=lambda x: (risk_order.get(x.risk, 9), not x.installed, x.vendor, x.package))
    return items, None


# ==========================
# Backup & History (per device serial)
# ==========================

def _history_path(serial: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in serial)
    return BACKUP_DIR / f"history_{safe}.json"


def load_action_history(serial: str) -> list[ActionRecord]:
    path = _history_path(serial)
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        records: list[ActionRecord] = []
        for entry in raw:
            if isinstance(entry, dict) and "package" in entry and "action" in entry:
                records.append(
                    ActionRecord(
                        timestamp=str(entry.get("timestamp", "")),
                        serial=str(entry.get("serial", serial)),
                        package=str(entry["package"]),
                        action=str(entry["action"]),
                        ok=bool(entry.get("ok", False)),
                        message=str(entry.get("message", "")),
                        is_system=bool(entry.get("is_system", False)),
                    )
                )
        return records
    except Exception:
        return []


def append_action_history(serial: str, new_records: list[ActionRecord]) -> None:
    if not new_records:
        return
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        existing = load_action_history(serial)
        merged = existing + new_records
        # Giữ tối đa 500 bản ghi gần nhất để file gọn nhẹ
        trimmed = merged[-500:]
        _history_path(serial).write_text(
            json.dumps([asdict(r) for r in trimmed], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def export_package_list(path: Path, packages: list[AppPackage], serial: str) -> None:
    payload = {
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "serial": serial,
        "count": len(packages),
        "packages": [
            {
                "package": p.package,
                "label": p.label,
                "vendor": p.vendor,
                "risk": p.risk,
                "is_system": p.is_system,
                "state": p.state_label,
            }
            for p in packages
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# ==========================
# Package Actions (Safe, Guarded)
# ==========================

def _run_package_action(
    adb_path: str,
    serial: str,
    pkg: str,
    action: str,
    is_system: bool = False,
    keep_data: bool = True,
    timeout: float = 15.0,
) -> ActionRecord:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if action in ("uninstall", "disable", "restrict_bg", "force_stop") and is_protected_package(pkg):
        return ActionRecord(
            ts, serial, pkg, action, False,
            "Bị chặn: gói hệ thống cốt lõi được bảo vệ để tránh lỗi máy.", is_system,
        )

    if action == "uninstall":
        if is_system:
            cmd = ["shell", "pm", "uninstall", "--user", "0"]
            if keep_data:
                cmd.insert(3, "-k")
            cmd.append(pkg)
        else:
            cmd = ["shell", "pm", "uninstall"]
            if keep_data:
                cmd.append("-k")
            cmd.append(pkg)
        code, out, err = run_adb(adb_path, cmd, serial=serial, timeout=timeout)
        combined = f"{out}\n{err}".strip()
        ok = code == 0 and "success" in combined.lower()
        msg = "Đã gỡ thành công" if ok else (combined or f"Mã lỗi {code}")
        return ActionRecord(ts, serial, pkg, action, ok, msg, is_system)

    if action == "disable":
        code, out, err = run_adb(adb_path, ["shell", "pm", "disable-user", "--user", "0", pkg], serial=serial, timeout=timeout)
        combined = f"{out}\n{err}".strip()
        ok = code == 0 and ("disabled" in combined.lower() or "new state" in combined.lower())
        msg = "Đã vô hiệu hóa" if ok else (combined or f"Mã lỗi {code}")
        return ActionRecord(ts, serial, pkg, action, ok, msg, is_system)

    if action == "enable":
        code, out, err = run_adb(adb_path, ["shell", "pm", "enable", pkg], serial=serial, timeout=timeout)
        combined = f"{out}\n{err}".strip()
        ok = code == 0 and ("enabled" in combined.lower() or "new state" in combined.lower())
        msg = "Đã bật lại" if ok else (combined or f"Mã lỗi {code}")
        return ActionRecord(ts, serial, pkg, action, ok, msg, is_system)

    if action == "restore":
        code, out, err = run_adb(adb_path, ["shell", "cmd", "package", "install-existing", pkg], serial=serial, timeout=timeout)
        combined = f"{out}\n{err}".strip()
        ok = code == 0 and ("installed" in combined.lower() and "error" not in combined.lower())
        if not ok:
            code2, out2, err2 = run_adb(adb_path, ["shell", "pm", "install-existing", pkg], serial=serial, timeout=timeout)
            combined2 = f"{out2}\n{err2}".strip()
            ok = code2 == 0 and "installed" in combined2.lower()
            combined = combined2 or combined
        # Nếu khôi phục xong mà còn ở trạng thái disabled thì enable luôn
        if ok:
            run_adb(adb_path, ["shell", "pm", "enable", pkg], serial=serial, timeout=timeout)
        msg = "Đã khôi phục thành công" if ok else (combined or f"Mã lỗi {code}")
        return ActionRecord(ts, serial, pkg, action, ok, msg, is_system)

    if action == "force_stop":
        code, out, err = run_adb(adb_path, ["shell", "am", "force-stop", pkg], serial=serial, timeout=timeout)
        combined = f"{out}\n{err}".strip()
        ok = code == 0
        return ActionRecord(ts, serial, pkg, action, ok, "Đã buộc dừng" if ok else (combined or f"Mã lỗi {code}"), is_system)

    if action == "restrict_bg":
        code1, out1, err1 = run_adb(adb_path, ["shell", "cmd", "appops", "set", pkg, "RUN_IN_BACKGROUND", "ignore"], serial=serial, timeout=timeout)
        code2, _, _ = run_adb(adb_path, ["shell", "am", "set-standby-bucket", pkg, "rare"], serial=serial, timeout=timeout)
        ok = code1 == 0 or code2 == 0
        msg = "Đã hạn chế chạy nền (rare/ignore)" if ok else (f"{out1}\n{err1}".strip() or "Không được hỗ trợ")
        return ActionRecord(ts, serial, pkg, action, ok, msg, is_system)

    if action == "allow_bg":
        code1, out1, err1 = run_adb(adb_path, ["shell", "cmd", "appops", "set", pkg, "RUN_IN_BACKGROUND", "allow"], serial=serial, timeout=timeout)
        code2, _, _ = run_adb(adb_path, ["shell", "am", "set-standby-bucket", pkg, "active"], serial=serial, timeout=timeout)
        ok = code1 == 0 or code2 == 0
        msg = "Đã cho phép chạy nền lại (mặc định)" if ok else (f"{out1}\n{err1}".strip() or "Không được hỗ trợ")
        return ActionRecord(ts, serial, pkg, action, ok, msg, is_system)

    if action == "open_info":
        code, out, err = run_adb(
            adb_path,
            ["shell", "am", "start", "-a", "android.settings.APPLICATION_DETAILS_SETTINGS", "-d", f"package:{pkg}"],
            serial=serial,
            timeout=timeout,
        )
        ok = code == 0
        return ActionRecord(ts, serial, pkg, action, ok, "Đã mở trang thông tin app trên điện thoại" if ok else (err or out).strip(), is_system)

    return ActionRecord(ts, serial, pkg, action, False, f"Hành động không hợp lệ: {action}", is_system)


def batch_package_action(
    adb_path: str,
    serial: str,
    packages: list[AppPackage],
    action: str,
    keep_data: bool = True,
    on_progress: Optional[Callable[[str, int, int], None]] = None,
) -> list[ActionRecord]:
    results: list[ActionRecord] = []
    total = len(packages)
    for idx, app in enumerate(packages, start=1):
        if on_progress:
            on_progress(f"({idx}/{total}) {app.label} ({app.package})...", idx - 1, total)
        rec = _run_package_action(
            adb_path, serial, app.package, action, is_system=app.is_system, keep_data=keep_data
        )
        results.append(rec)
    if on_progress:
        on_progress("Hoàn tất thao tác ứng dụng!", total, total)
    if action in ("uninstall", "disable", "enable", "restore", "restrict_bg", "allow_bg"):
        append_action_history(serial, [r for r in results if r.ok])
    return results


# ==========================
# Device Optimizer Functions
# ==========================

def _read_data_avail_mb(adb_path: str, serial: str, timeout: float = 10.0) -> Optional[float]:
    code, out, _ = run_adb(
        adb_path, ["shell", "df -k /data /storage/emulated 2>/dev/null || df -k"], serial=serial, timeout=timeout
    )
    if code != 0 or not out:
        return None
    entries = parse_storage_df(out)
    target = next((e for e in entries if e["mount"] == "/data"), None)
    if not target:
        target = next((e for e in entries if e["mount"] in ("/storage/emulated", "/sdcard")), None)
    if not target:
        return None
    return target["avail_bytes"] / (1024**2)


def _read_ram_avail_mb(adb_path: str, serial: str, timeout: float = 10.0) -> Optional[float]:
    code, out, _ = run_adb(adb_path, ["shell", "cat", "/proc/meminfo"], serial=serial, timeout=timeout)
    if code != 0 or not out:
        return None
    mem = parse_meminfo(out)
    if not mem:
        return None
    return mem["avail_bytes"] / (1024**2)


def trim_app_caches(adb_path: str, serial: str, timeout: float = 25.0) -> OptimizeResult:
    """Dọn cache an toàn toàn máy bằng `pm trim-caches` (không xóa dữ liệu đăng nhập app)."""
    before = _read_data_avail_mb(adb_path, serial)
    code, out, err = run_adb(adb_path, ["shell", "pm", "trim-caches", "999G"], serial=serial, timeout=timeout)
    combined = f"{out}\n{err}".strip()
    if code != 0 and "securityexception" in combined.lower():
        return OptimizeResult(False, "Dọn cache ứng dụng", f"Bị ROM hạn chế quyền trim-caches: {combined}")
    if code != 0:
        return OptimizeResult(False, "Dọn cache ứng dụng", combined or f"Mã lỗi {code}")

    after = _read_data_avail_mb(adb_path, serial)
    freed = max(0.0, (after - before)) if (before is not None and after is not None) else 0.0
    if before is not None and after is not None:
        if freed >= 1.0:
            summary = f"Đã dọn cache! Giải phóng khoảng +{freed:.0f} MB (trống {format_bytes_gb(after * 1024**2)})."
        else:
            summary = f"Đã gửi lệnh dọn cache. Bộ nhớ trống hiện tại: {format_bytes_gb(after * 1024**2)} (cache đã khá sạch)."
    else:
        summary = "Đã hoàn tất lệnh dọn bộ nhớ đệm (pm trim-caches)."
    return OptimizeResult(True, "Dọn bộ nhớ đệm (Cache)", summary, freed_storage_mb=freed)


def kill_background_processes(adb_path: str, serial: str, timeout: float = 12.0) -> OptimizeResult:
    """Giải phóng tiến trình cached đang ngủ nền bằng `am kill-all` (an toàn)."""
    before = _read_ram_avail_mb(adb_path, serial)
    code, out, err = run_adb(adb_path, ["shell", "am", "kill-all"], serial=serial, timeout=timeout)
    if code != 0:
        return OptimizeResult(False, "Giải phóng RAM nền", (err or out).strip() or f"Mã lỗi {code}")
    after = _read_ram_avail_mb(adb_path, serial)
    freed = max(0.0, after - before) if (before is not None and after is not None) else 0.0
    if before is not None and after is not None:
        if freed >= 5.0:
            summary = f"Đã đóng tiến trình cached nền! Tăng thêm +{freed:.0f} MB RAM khả dụng."
        else:
            summary = f"Đã giải phóng tiến trình nền. RAM khả dụng hiện tại: {after:.0f} MB."
    else:
        summary = "Đã chạy lệnh am kill-all."
    return OptimizeResult(True, "Giải phóng RAM nền", summary, freed_ram_mb=freed)


def get_animation_scales(adb_path: str, serial: str, timeout: float = 8.0) -> dict[str, Optional[float]]:
    keys = ("window_animation_scale", "transition_animation_scale", "animator_duration_scale")
    result: dict[str, Optional[float]] = {}
    for k in keys:
        code, out, _ = run_adb(adb_path, ["shell", "settings", "get", "global", k], serial=serial, timeout=timeout)
        val = out.strip()
        if code == 0 and val and val.lower() != "null":
            try:
                result[k] = float(val)
            except ValueError:
                result[k] = None
        else:
            result[k] = None
    return result


def set_animation_scales(adb_path: str, serial: str, scale: float, timeout: float = 10.0) -> OptimizeResult:
    """Chỉnh đồng bộ 3 tỷ lệ hiệu ứng chuyển cảnh (0.0, 0.5, 1.0...)."""
    clamped = max(0.0, min(2.0, float(scale)))
    val_str = "0" if clamped == 0.0 else f"{clamped:g}"
    keys = ("window_animation_scale", "transition_animation_scale", "animator_duration_scale")
    errors: list[str] = []
    for k in keys:
        code, out, err = run_adb(adb_path, ["shell", "settings", "put", "global", k, val_str], serial=serial, timeout=timeout)
        if code != 0:
            errors.append(f"{k}: {(err or out).strip()}")
    if errors:
        return OptimizeResult(False, "Tốc độ hiệu ứng", "Không thể chỉnh một số thiết lập", details=errors)
    label = "Tắt hẳn (siêu nhanh)" if clamped == 0 else f"{val_str}×"
    return OptimizeResult(True, "Tốc độ hiệu ứng", f"Đã đặt tốc độ hiệu ứng hệ thống về {label}.")


def run_dexopt_optimize(
    adb_path: str,
    serial: str,
    timeout: float = 300.0,
    stop_event: Optional[threading.Event] = None,
) -> OptimizeResult:
    """Chạy `cmd package bg-dexopt-job` để biên dịch tối ưu hóa mã ART của app (non-root)."""
    import subprocess
    from phone_health import SUBPROCESS_FLAGS

    cmd = [adb_path, "-s", serial, "shell", "cmd", "package", "bg-dexopt-job"]
    proc: Optional[subprocess.Popen[str]] = None
    timed_out = threading.Event()
    timer: Optional[threading.Timer] = None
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

        def _kill_on_timeout() -> None:
            timed_out.set()
            try:
                if proc and proc.poll() is None:
                    proc.terminate()
            except Exception:
                pass

        timer = threading.Timer(max(5.0, timeout), _kill_on_timeout)
        timer.daemon = True
        timer.start()

        # Đọc dòng trên luồng phụ để stop_event có thể hủy ngay cả khi stdout đang chặn.
        output_lines: list[str] = []

        def _reader() -> None:
            assert proc is not None and proc.stdout is not None
            for line in proc.stdout:
                txt_ln = line.strip()
                if txt_ln:
                    output_lines.append(txt_ln)

        reader = threading.Thread(target=_reader, daemon=True)
        reader.start()

        while proc.poll() is None:
            if stop_event and stop_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except Exception:
                    proc.kill()
                return OptimizeResult(False, "Tối ưu biên dịch ART (dexopt)", "Đã hủy bởi người dùng.")
            time.sleep(0.2)

        reader.join(timeout=2.0)
        if timed_out.is_set():
            return OptimizeResult(
                False,
                "Tối ưu biên dịch ART (dexopt)",
                f"Hết thời gian chờ ({timeout:.0f}s). Bạn có thể thử lại khi cắm sạc và tắt màn hình.",
            )
        txt = " ".join(output_lines).strip()
        if proc.returncode == 0 and "failure" not in txt.lower():
            return OptimizeResult(
                True,
                "Tối ưu biên dịch ART (dexopt)",
                "Đã biên dịch tối ưu lại toàn bộ ứng dụng thành công (mở app mượt & tiết kiệm pin hơn).",
                details=[txt[:200]] if txt else [],
            )
        return OptimizeResult(
            False,
            "Tối ưu biên dịch ART (dexopt)",
            txt[:240] or f"Không hoàn tất (mã lỗi {proc.returncode}). Có thể máy cần cắm sạc & khóa màn hình hoặc ROM giới hạn.",
        )
    except OSError as exc:
        return OptimizeResult(False, "Tối ưu biên dịch ART (dexopt)", f"Lỗi thực thi: {exc}")
    finally:
        if timer:
            timer.cancel()
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass


def parse_running_processes(output: str) -> list[RunningProcess]:
    """Phân tích output từ `ps -A -o PID,RSS,PCPU,NAME` hoặc fallback `ps -o PID,RSS,NAME`."""
    procs: list[RunningProcess] = []
    seen: set[str] = set()
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("pid"):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        pid = parts[0]
        try:
            rss_kb = float(parts[1])
        except ValueError:
            continue
        cpu_val: Optional[float] = None
        if len(parts) >= 4:
            try:
                cpu_val = float(parts[2])
                name = parts[3]
            except ValueError:
                name = parts[2]
        else:
            name = parts[2]
        # Lọc bỏ process kernel dạng [kworker/...]
        if name.startswith("[") and name.endswith("]"):
            continue
        if rss_kb < 1024:
            continue
        # Chỉ ưu tiên tên gói Android hoặc app nổi bật
        is_pkg = bool(re.match(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z0-9_]+)+(:[a-zA-Z0-9_]+)?$", name))
        if not is_pkg:
            continue
        base_pkg = name.split(":", 1)[0]
        if base_pkg in seen:
            continue
        seen.add(base_pkg)
        procs.append(RunningProcess(pid=pid, name=base_pkg, ram_mb=round(rss_kb / 1024.0, 1), cpu_pct=cpu_val, is_package=True))
    procs.sort(key=lambda p: p.ram_mb, reverse=True)
    return procs[:40]


def list_heavy_running_apps(adb_path: str, serial: str, timeout: float = 10.0) -> list[RunningProcess]:
    code, out, _ = run_adb(
        adb_path, ["shell", "ps -A -o PID,RSS,PCPU,NAME 2>/dev/null || ps -A -o PID,RSS,NAME 2>/dev/null || ps"], serial=serial, timeout=timeout
    )
    if code != 0 or not out:
        return []
    return parse_running_processes(out)


def reboot_device(adb_path: str, serial: str, timeout: float = 10.0) -> tuple[bool, str]:
    code, out, err = run_adb(adb_path, ["reboot"], serial=serial, timeout=timeout)
    if code == 0:
        return True, "Đã gửi lệnh khởi động lại điện thoại. Đợi ~30–60 giây để máy lên lại."
    return False, (err or out).strip() or f"Mã lỗi {code}"


def run_quick_optimize(
    adb_path: str,
    serial: str,
    apply_fast_anim: bool = False,
    run_dexopt: bool = False,
    on_progress: Optional[Callable[[str, int, int], None]] = None,
) -> list[OptimizeResult]:
    steps: list[str] = ["trim", "kill"]
    if apply_fast_anim:
        steps.append("anim")
    if run_dexopt:
        steps.append("dexopt")

    results: list[OptimizeResult] = []
    total = len(steps)
    for i, step in enumerate(steps, start=1):
        if step == "trim":
            if on_progress:
                on_progress("Đang dọn bộ nhớ đệm toàn máy...", i - 1, total)
            results.append(trim_app_caches(adb_path, serial))
        elif step == "kill":
            if on_progress:
                on_progress("Đang giải phóng tiến trình cached nền...", i - 1, total)
            results.append(kill_background_processes(adb_path, serial))
        elif step == "anim":
            if on_progress:
                on_progress("Đang tối ưu tốc độ hiệu ứng về 0.5×...", i - 1, total)
            results.append(set_animation_scales(adb_path, serial, 0.5))
        elif step == "dexopt":
            if on_progress:
                on_progress("Đang tối ưu biên dịch ART (có thể mất vài phút)...", i - 1, total)
            results.append(run_dexopt_optimize(adb_path, serial))

    if on_progress:
        on_progress("Hoàn tất tối ưu nhanh!", total, total)
    return results
