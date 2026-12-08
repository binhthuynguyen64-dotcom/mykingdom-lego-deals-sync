@echo off
chcp 65001 >nul
echo =====================================================================
echo    TỰ ĐỘNG THU THẬP SĂN DEAL MYKINGDOM & XUẤT BẢN BLOGGER
echo               BLOG: GHIỀN LẮP GHÉP
echo =====================================================================
echo.

cd /d "D:\affiliate\skill-edit-blogspot\blog-deal-mykingdom"

echo [*] Đang kiểm tra Python và thư viện...
python -c "import requests, bs4, googleapiclient" 2>nul
if %errorlevel% neq 0 (
    echo [!] Đang cài đặt thư viện cần thiết...
    pip install -r requirements.txt
)

echo [*] Khởi chạy quá trình đồng bộ và xuất bản...
python sync_mykingdom_and_publish.py

if %errorlevel% equ 0 (
    echo.
    echo [✓] ĐỒNG BỘ THÀNH CÔNG VÀ ĐÃ XUẤT BẢN LÊN BLOGGER!
) else (
    echo.
    echo [!] CÓ LỖI XẢY RA TRONG QUÁ TRÌNH THỰC THI. VUI LÒNG KIỂM TRA LOG!
)

echo.
timeout /t 10
