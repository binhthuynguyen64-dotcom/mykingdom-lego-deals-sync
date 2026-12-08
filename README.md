# 🚀 HỆ THỐNG TỰ ĐỘNG THU THẬP SĂN DEAL MYKINGDOM & XUẤT BẢN BLOGGER (GHIỀN LẮP GHÉP)

Hệ thống tự động hóa toàn diện thu thập sản phẩm khuyến mãi, LEGO và đồ chơi lắp ghép từ website chính thức [Mykingdom](https://www.mykingdom.com.vn/), gắn link affiliate độc quyền và xuất bản lên Static Page trên blog **Ghiền Lắp Ghép** ([ghienlapghep.blogspot.com](https://ghienlapghep.blogspot.com/)), tương tự kiến trúc trang **Săn Deal Bách Hóa Xanh** ([nhagonsongnhan.blogspot.com](https://nhagonsongnhan.blogspot.com/p/san-deal-bach-hoa-xanh-hom-nay.html)).

---

## 📂 CẤU TRÚC THƯ MỤC DỰ ÁN

```
D:\affiliate\skill-edit-blogspot\blog-deal-mykingdom\
├── sync_mykingdom_and_publish.py      # Core script cào dữ liệu, lọc thông minh & xuất bản Blogger API v3
├── run_sync_mykingdom.bat             # Batch script 1-click & lên lịch Windows Task Scheduler
├── requirements.txt                   # Danh sách thư viện Python
├── .env                               # Cấu hình Blog ID, Affiliate Tracking, Telegram Bot
├── README.md                          # Tài liệu hướng dẫn sử dụng chi tiết
├── mykingdom_deals.json               # Dữ liệu deal sau khi crawl (định dạng JSON)
├── blogger_mykingdom_page.html        # File HTML hoàn chỉnh (dán thủ công vào Blogger nếu cần)
└── output/
    ├── mykingdom_deals.json           # Dữ liệu backup JSON
    ├── sync.log                       # Nhật ký log quá trình thu thập & đồng bộ
    └── web/
        └── landing_san_deal_mykingdom.html # Giao diện HTML web tĩnh
```

---

## ✨ CÁC TÍNH NĂNG NỔI BẬT

### 1. Thu Thập Dữ Liệu Đa Tầng (Multi-tier Scraper)
- **Tầng 1 - Boost PFS Filter API**: Khai thác trực tiếp API CDN tốc độ cao của app Boost Commerce đang vận hành trên Mykingdom (`https://services.mybcapps.com/bc-sf-filter/filter`) cho các collection trọng điểm:
  - `bf-lego` (ID: `648727003500`) - Black Fire-Day LEGO sale rực lửa.
  - `black-friday-deal-soc` (ID: `648655405420`) - Deal sốc Black Friday.
  - `lego` (ID: `478596301079`) - Toàn bộ kho LEGO sắp xếp theo % giảm sâu nhất.
  - `do-choi-lap-ghep` (ID: `444947038487`) - Đồ chơi lắp ghép đa dạng.
- **Tầng 2 - Shopify Products JSON**: Quét sâu endpoint `/products.json?page={page}&limit=250` để phủ toàn bộ danh mục sản phẩm của Mykingdom.
- **Tầng 3 - Fallback HTML Parser**: Tự động kích hoạt BeautifulSoup cào trực tiếp từ HTML nếu API gặp trục trặc mạng.

### 2. Bộ Lọc Thông Minh & Nhận Diện Chủ Đề LEGO
- **Chỉ lấy sản phẩm CÒN HÀNG** (`available == True`), loại bỏ hoàn toàn các sản phẩm "Đã bán hết" / `sold-out`.
- **Phân loại Theme/Line LEGO tự động**: Nhận diện chuẩn xác các dòng:
  - LEGO Technic, LEGO Botanicals, LEGO Icons / Adults, LEGO City, LEGO Ninjago, LEGO Friends, LEGO Speed Champions, LEGO Duplo, LEGO Classic, LEGO Harry Potter, LEGO Star Wars, LEGO Marvel, LEGO Disney Princess, LEGO Minecraft, LEGO Art, LEGO Ideas...
- **Trích xuất Badge & Tag Khuyến Mãi**:
  - `🔥 Black Fire-Day`
  - `⚡ Giảm Sâu (>= 25%)`
  - `🎁 Mua 1 Tặng 1`
  - `🎁 Quà Tặng Kèm`
  - `🌐 Độc Quyền Online`
  - `🎄 LEGO Xmas`
  - `Mã SKU / Set Number` (ví dụ: `11389`, `42151`, `60456`).

### 3. Tự Động Gắn Link Affiliate Độc Quyền
Mọi link sản phẩm và link banner đều tự động gắn chuỗi tracking:
```
?sca_ref=12809265.mH0ZYi4eUaB2TZ&utm_source=ch%C3%A2u-nguy%E1%BB%85n-th%E1%BB%8B-h%E1%BB%93ng&utm_medium=affiliate&utm_campaign=affiliate_mykingdom_10pct&utm_content=12809265
```
- Nút CTA chính trên Header và Empty State dẫn về link rút gọn: `https://bit.ly/4tldybF` ("Xem Toàn Bộ Ưu Đãi Tại Mykingdom").

### 4. Giao Diện Frontend Nhúng Blogger (Theme Soho Safe)
- **Tông màu LEGO & Mykingdom**: Đỏ rực (`#D11013`), Vàng tươi (`#FFD500`), Xanh dương (`#0055BF`).
- **Tương thích tuyệt đối Blogger Soho Theme**: Tự động vô hiệu hóa sidebar, ép full-width 100% không bị co rúm, không xung đột CSS trang chủ.
- **Hero Header**: Hiển thị thời gian cập nhật thực tế gần nhất + Nút CTA chính.
- **4 Banner Sự Kiện & Voucher**: Black Fire-Day, Freeship 500k, Hỏa Tốc 4H, Voucher độc quyền `MYK50K` (kèm nút 1-click Copy mã có Toast thông báo mượt mà).
- **Bộ Lọc Nhanh & Tìm Kiếm Tức Thì (Instant Search)**:
  - Gõ tìm kiếm theo tên hoặc mã bộ (ví dụ: gõ "11389", "42151", "Hoa", "Xe").
  - 11 Tab lọc tiện lợi: *Tất Cả, Giảm Sâu >=25%, Black Fire-Day, Technic, City, Ninjago, Botanicals & Icons, Friends, Duplo & Classic, Dưới 500K, Mua 1 Tặng 1*.
  - Sắp xếp: Giảm % nhiều nhất, Giá thấp đến cao, Giá cao đến thấp, Tên A-Z.
- **Card Sản Phẩm Bóng Bẩy**: Ảnh nét phóng to nhẹ khi hover, badge % giảm giá, badge dòng LEGO, mã bộ SKU, giá bán, giá gốc gạch ngang, số tiền tiết kiệm và nút "Săn Deal Ngay".
- **Empty State Thân Thiện**: Gợi ý tìm kiếm trực tiếp trên Mykingdom qua link affiliate rút gọn.
- **Cam Kết Chân Trang**: 100% Chính Hãng, Giao 4H, Freeship 500k, Đổi trả dễ dàng.

### 5. Xuất Bản Tự Động Qua Blogger API v3
- Sử dụng trực tiếp `token.json` và `credentials.json` đã xác thực tại `D:\affiliate\skill-edit-blogspot`.
- Tự động kiểm tra trang tĩnh trên blog **Ghiền Lắp Ghép** (Blog ID: `8969372933443936458`):
  - Nếu đã có trang Săn Deal: Tự động `PATCH` cập nhật nội dung mới.
  - Nếu chưa có: Tự động `INSERT` tạo mới trang tĩnh và trả về URL chính thức.
- Xuất file dự phòng `blogger_mykingdom_page.html` để copy-paste thủ công vào Blogger nếu cần.

---

## 🛠️ HƯỚNG DẪN SỬ DỤNG

### Bước 1: Kiểm Tra Cài Đặt Thư Viện
Mở PowerShell hoặc CMD tại thư mục dự án và chạy:
```powershell
pip install -r requirements.txt
```

### Bước 2: Chạy Thử Nghiệm Đồng Bộ & Xuất Bản
Chạy trực tiếp script:
```powershell
python sync_mykingdom_and_publish.py
```
Hoặc chạy thử chế độ DRY-RUN (không đẩy lên Blogger, chỉ tạo file HTML và JSON):
```powershell
python sync_mykingdom_and_publish.py --dry-run
```

Hoặc chỉ đẩy file HTML có sẵn lên Blogger:
```powershell
python sync_mykingdom_and_publish.py --publish-only
```

### Bước 3: Chạy 1-Click Bằng File Batch
Nhấp đúp chuột vào file:
`run_sync_mykingdom.bat`

---

## ⏰ CÀI ĐẶT LỊCH TỰ ĐỘNG CHẠY HẰNG NGÀY (WINDOWS TASK SCHEDULER)

Để hệ thống tự động cập nhật deal mới lúc **07:00 sáng** và **12:00 trưa** mỗi ngày:
1. Mở menu Start gõ **Task Scheduler**.
2. Chọn **Create Basic Task...** (Tạo tác vụ cơ bản).
3. Đặt tên: `Mykingdom Deal Sync Daily`.
4. Trigger: Chọn **Daily** (Hằng ngày), đặt giờ bắt đầu (ví dụ `07:00:00`).
5. Action: Chọn **Start a program**.
   - **Program/script**: `D:\affiliate\skill-edit-blogspot\blog-deal-mykingdom\run_sync_mykingdom.bat`
   - **Start in (optional)**: `D:\affiliate\skill-edit-blogspot\blog-deal-mykingdom\`
6. Bấm **Finish** để hoàn tất.
