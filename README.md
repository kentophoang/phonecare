# PhoneCare — Kiểm Tra Sức Khỏe, Xóa App Rác & Tối Ưu Android (ADB)

Bộ công cụ desktop hiện đại (thuần Python stdlib + Tkinter, **không cần cài thư viện ngoài**) dành cho điện thoại **Android** kết nối qua cáp USB/ADB.

## Giao diện mới
- Điều hướng **Sidebar trái** tối giản với 8 trang chức năng riêng biệt.
- Hỗ trợ chuyển nhanh **Giao diện Sáng / Giao diện Tối**.
- Đồ họa vector sắc nét: logo `PhoneCare`, đồng hồ điểm sức khỏe **0–100**, minh họa pin sạc trực quan, thanh đo bộ nhớ/RAM bo tròn và thẻ điểm sức khỏe có hiệu ứng hover.
- Hộp thoại **xác nhận an toàn** khi gỡ app/khởi động lại, thông báo kết quả (toast bar) hiển thị rõ dung lượng/RAM thu hồi.

## Tính năng chính
### 1. Chẩn đoán sức khỏe toàn diện (9 nhóm)
1. **Thiết bị & Hệ thống**: model, Android/API, bản dựng, độ cũ bản vá bảo mật, uptime.
2. **Pin & Sạc**: %, trạng thái sạc, sức khỏe pin, độ chai (`mSavedBatteryAsoc` / `sysfs`), số chu kỳ, nhiệt độ, điện áp, dòng điện `(+ / −)`.
3. **Bộ nhớ trong**: dung lượng trống/đã dùng `/data`, độ trễ ghi `512B`, tốc độ ghi và phân loại dung lượng (`diskstats`).
4. **RAM & CPU**: RAM khả dụng, Swap/zRAM, số nhân, tổng tải CPU (kèm `irq/softirq`), Top 5 tiến trình (quy đổi 1 nhân → toàn máy).
5. **Nhiệt độ hệ thống**: trạng thái throttling (`thermalservice`) và các cảm biến nhiệt HAL.
6. **Kết nối & SIM**: chế độ máy bay, Wi-Fi (dBm, tốc độ link, băng tần, chuẩn Wi-Fi), Bluetooth, SIM 1/2, GPS.
7. **NFC**: phần cứng, dịch vụ `nfc`, trạng thái bật/tắt, firmware chip, nút **Bật/Tắt NFC** và **Theo dõi quét thẻ Live** (logcat).
8. **Màn hình & Cảm biến**: độ phân giải, DPI, tần số quét (Hz), HDR, cảm biến & tính năng khai báo.
9. **Ổn định & Bảo mật**: Verified Boot, mã hóa, SELinux, thống kê Crash/ANR/Watchdog/Panic và **quét nội dung `SYSTEM_LAST_KMSG` theo luồng** để tránh báo giả panic trên Samsung.

### 2. Xóa app rác an toàn (Debloater)
- Quét toàn bộ ứng dụng hệ thống, ứng dụng người dùng, đã tắt và đã gỡ (`--user 0`).
- **CSDL nhận diện bloatware có chú thích tiếng Việt** cho: **Samsung/One UI**, **Xiaomi/MIUI/HyperOS**, **OPPO/Realme**, **Google**, **Facebook/Meta**, **Microsoft**, và **app rác bên thứ 3**.
- Phân loại 3 mức rõ ràng:
  - **Rác an toàn**: gợi ý có nút *Chọn rác an toàn* 1 chạm.
  - **Cân nhắc**: không bao giờ tự chọn, yêu cầu kiểm tra trước.
  - **Hệ thống cốt lõi (🔒)**: khóa cứng chống gỡ/tắt/dừng để tránh bootloop.
- Hỗ trợ tùy chọn **giữ dữ liệu (`-k`)**, **vô hiệu hóa (Disable)**, **buộc dừng**, **hạn chế chạy nền**, **mở thông tin app trên điện thoại**.
- **Sao lưu lịch sử tự động** theo từng thiết bị (`backups/history_<serial>.json`) để **khôi phục / bật lại** bất cứ lúc nào kể cả sau khi đóng mở lại app.

### 3. Tối ưu máy (Non-root, an toàn)
- **Tối ưu nhanh an toàn (1 chạm)**: dọn cache (`pm trim-caches`), giải phóng RAM nền (`am kill-all`), tùy chọn đặt animation `0.5×` và tối ưu biên dịch ART (`bg-dexopt-job`), đo lại dung lượng/RAM thu hồi thực tế.
- **Tốc độ hiệu ứng chuyển cảnh**: nút chọn nhanh `0×`, `0.5× (Khuyên dùng)`, `1.0× (Mặc định)`.
- **Biên dịch tối ưu ART (`cmd package bg-dexopt-job`)**: có nút Hủy giữa chừng.
- **Quản lý ứng dụng chiếm RAM cao nhất**: buộc dừng, hạn chế/bật lại chạy nền.
- **Khởi động lại máy** (có hộp thoại xác nhận).

## Cách sử dụng
### Giao diện đồ họa (khuyên dùng)
Bấm đúp [Chay_Kiem_Tra_Suc_Khoe.bat](Chay_Kiem_Tra_Suc_Khoe.bat) hoặc:
```powershell
py phone_health_gui.py
```

### Dòng lệnh (CLI kiểm tra sức khỏe)
```powershell
py phone_health.py
py phone_health.py --only battery,storage,nfc
py phone_health.py --output bao_cao.html
py phone_health.py --json --output report.json
py phone_health.py --nfc-monitor --tag-only
```

## Đóng gói bản Release (Windows / Linux / macOS)
### Tự động trên GitHub Actions
Workflow [`.github/workflows/release.yml`](.github/workflows/release.yml) sẽ tự động chạy unit test, đóng gói, smoke-test và tạo **GitHub Release** kèm `SHA256SUMS.txt` cho cả 3 hệ điều hành khi bạn đẩy tag `v*` (ví dụ `v1.0.0`) hoặc chạy thủ công qua **Actions → Build & Release PhoneCare**:
- `PhoneCare-<tag>-windows-x64.exe`
- `PhoneCare-<tag>-linux-x64.tar.gz`
- `PhoneCare-<tag>-macos-arm64.zip` (Apple Silicon)
- `PhoneCare-<tag>-macos-x64.zip` (Intel)

### Build thủ công cho hệ điều hành hiện tại
```powershell
py -m pip install pyinstaller
py scripts/build_release.py --version v1.0.0
```
Kết quả nằm trong thư mục `release/`.

> **Lưu ý về macOS / Linux:** Với bản tải từ GitHub chưa ký chứng chỉ (unsigned), trên Linux cần `chmod +x PhoneCare`; trên macOS nếu bị Gatekeeper chặn hãy mở lần đầu bằng chuột phải → **Open** (hoặc `xattr -dr com.apple.quarantine PhoneCare.app`).

## Chạy kiểm thử đơn vị
```powershell
py -m unittest -v test_phone_health.py test_phone_optimizer.py
```

> **Lưu ý về iPhone (iOS):** Apple không cung cấp API chẩn đoán pin/nhiệt độ/NFC hay gỡ app qua cáp USB trên Windows cho máy chưa jailbreak.
