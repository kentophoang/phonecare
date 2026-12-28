# PhoneCare Roadmap

## v1.2 — UI/UX Polish & Dark Mode Persistence (Completed locally)
- Lưu cấu hình giao diện Sáng/Tối (`theme`) bền vững trong `settings.json` (không ghi đè ngôn ngữ).
- Thiết kế lại Hero Card với viền nhấn trái (`hero_accent`) theo trạng thái sức khỏe.
- Cải thiện tương phản `BatteryGraphic` (pill nền khi pin `35%–68%`) và đa ngôn ngữ cho `ScoreGauge`.
- Tùy chỉnh màu ô tick `ttk.Checkbutton` trong chế độ Tối.
- Tách riêng hàng **Tìm kiếm & Hãng** trên trang *Xóa app rác* để không bị cắt ở `1020px`, thu gọn `device_combo`.
- Tự động co giãn `wraplength` khi resize cửa sổ cho Hero, thẻ tổng quan 3×3 và footer Debloater.
- Bổ sung dòng xen kẽ (zebra striping) và sắp xếp theo cột (▲/▼) trên mọi bảng `Treeview`.
- Tách riêng nút **Khởi động lại máy** khỏi **Tối ưu ART** kèm dòng nhắc an toàn.
- Thêm hiệu ứng hover (thẻ lối tắt nhanh, nút footer sidebar), toast tự ẩn 6 giây, thanh tiến trình `indeterminate`, và phím tắt (`F5`, `Ctrl+F`, `Esc`).
- Bổ sung unit test cho `load_theme` / `save_theme` (25/25 test đạt, smoke-test GUI OK).

## v1.3 — Planned
- Đa ngôn ngữ (VI/EN) cho toàn bộ nội dung động trong các modal xác nhận (gỡ app, lịch sử khôi phục, hộp thoại khởi động lại) và danh sách hãng trong `pkg_vendor_combo`.
- Thay các ký tự Unicode icon (`◉`, `⚡`, `▤`, `⌫`, ...) trên sidebar bằng icon SVG/PNG sắc nét đồng bộ khi đóng gói.
