#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=============================================================================
HỆ THỐNG TỰ ĐỘNG THU THẬP SĂN DEAL MYKINGDOM & XUẤT BẢN BLOGGER (GHIỀN LẮP GHÉP)
File: sync_mykingdom_and_publish.py
Thư mục: D:\affiliate\skill-edit-blogspot\blog-deal-mykingdom
=============================================================================
"""

import os
import sys
import json
import re
import time
import argparse
import logging
from datetime import datetime
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

# Google Blogger API
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# =============================================================================
# 1. CẤU HÌNH & THIẾT LẬP MÔI TRƯỜNG
# =============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(BASE_DIR)

# Tải file .env từ thư mục hiện tại hoặc thư mục cha
env_local = os.path.join(BASE_DIR, ".env")
env_parent = os.path.join(PARENT_DIR, ".env")
if os.path.exists(env_local):
    load_dotenv(env_local)
elif os.path.exists(env_parent):
    load_dotenv(env_parent)

# Cấu hình Blogger
BLOG_ID = os.getenv("BLOG_ID", "8969372933443936458")  # Ghiền Lắp Ghép
PAGE_TITLE = os.getenv("PAGE_TITLE", "Săn Deal LEGO & Đồ Chơi Lắp Ghép Mykingdom")
TOKEN_PATH = os.getenv("TOKEN_PATH", os.path.join(PARENT_DIR, "token.json"))
CREDENTIALS_PATH = os.getenv("CREDENTIALS_PATH", os.path.join(PARENT_DIR, "credentials.json"))

# Cấu hình Affiliate & Tracking
DEFAULT_AFF_PARAM = (
    "sca_ref=12809265.mH0ZYi4eUaB2TZ&"
    "utm_source=ch%C3%A2u-nguy%E1%BB%85n-th%E1%BB%8B-h%E1%BB%93ng&"
    "utm_medium=affiliate&"
    "utm_campaign=affiliate_mykingdom_10pct&"
    "utm_content=12809265"
)
AFFILIATE_PARAM = os.getenv("AFFILIATE_PARAM", DEFAULT_AFF_PARAM)
BITLY_URL = os.getenv("BITLY_URL", "https://bit.ly/4tldybF")

# Cấu hình Telegram (tùy chọn)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Đường dẫn xuất file
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
WEB_DIR = os.path.join(OUTPUT_DIR, "web")
os.makedirs(WEB_DIR, exist_ok=True)

JSON_OUTPUT_PATH = os.path.join(OUTPUT_DIR, "mykingdom_deals.json")
ROOT_JSON_PATH = os.path.join(BASE_DIR, "mykingdom_deals.json")
HTML_OUTPUT_PATH = os.path.join(WEB_DIR, "landing_san_deal_mykingdom.html")
ROOT_HTML_PATH = os.path.join(BASE_DIR, "blogger_mykingdom_page.html")

# Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(OUTPUT_DIR, "sync.log"), encoding="utf-8")
    ]
)
logger = logging.getLogger("MykingdomDealSync")

# Headers chuẩn khi crawl
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.mykingdom.com.vn/"
}

# =============================================================================
# 2. HÀM XỬ LÝ AFFILIATE URL & PHÂN LOẠI DÒNG SẢN PHẨM LEGO
# =============================================================================
def build_affiliate_url(raw_url: str) -> str:
    """
    Gắn chuỗi tham số affiliate vào mọi URL Mykingdom:
    - Chuẩn hóa URL tương đối thành tuyệt đối.
    - Loại bỏ fragment hash (#...).
    - Nếu đã có '?' thì nối bằng '&', ngược lại nối bằng '?'.
    """
    if not raw_url:
        raw_url = "https://www.mykingdom.com.vn/"
    
    raw_url = raw_url.strip().split("#")[0]
    if raw_url.startswith("/"):
        raw_url = f"https://www.mykingdom.com.vn{raw_url}"
    elif not raw_url.startswith("http"):
        raw_url = f"https://www.mykingdom.com.vn/{raw_url}"

    sep = "&" if "?" in raw_url else "?"
    return f"{raw_url}{sep}{AFFILIATE_PARAM}"


def detect_lego_theme(title: str, tags: list) -> str:
    """
    Tự động nhận diện dòng sản phẩm LEGO / Theme dựa trên tiêu đề và tag.
    """
    combined = (title + " " + " ".join(tags)).lower()
    
    themes = [
        ("LEGO Technic", ["technic", "siêu xe", "xe đua"]),
        ("LEGO Botanicals", ["botanicals", "botanical", "bó hoa", "hoa tulip", "chậu cây", "hoa anh đào"]),
        ("LEGO Icons", ["icons", "adults", "hail mary", "10315", "11389", "11371"]),
        ("LEGO City", ["city", "cảnh sát", "cứu hỏa", "máy bay", "sân bay", "tàu hỏa"]),
        ("LEGO Ninjago", ["ninjago", "ninja", "spinjitzu", "rồng thần"]),
        ("LEGO Friends", ["friends"]),
        ("LEGO Speed Champions", ["speed champions", "ferrari", "porsche", "f1", "koenigsegg", "mclaren"]),
        ("LEGO Duplo", ["duplo", "mầm non", "preschool"]),
        ("LEGO Classic", ["classic", "thùng gạch", "gạch sáng tạo"]),
        ("LEGO Harry Potter", ["harry potter", "hogwarts"]),
        ("LEGO Star Wars", ["star wars"]),
        ("LEGO Marvel", ["marvel", "spiderman", "avengers", "iron man"]),
        ("LEGO Disney Princess", ["disney princess", "disney", "belle", "elsa", "ariel"]),
        ("LEGO Minecraft", ["minecraft"]),
        ("LEGO Art", ["lego art", "tranh lắp ráp"]),
        ("LEGO Ideas", ["ideas"]),
        ("LEGO Architecture", ["architecture", "kiến trúc"]),
    ]
    
    for theme_name, keywords in themes:
        for kw in keywords:
            if re.search(r"\b" + re.escape(kw) + r"\b", combined):
                return theme_name
                
    if "lego" in combined:
        return "LEGO Khác"
    return "Đồ Chơi Lắp Ghép"


def extract_promo_tags(title: str, tags: list, discount_pct: int) -> list:
    """
    Trích xuất các badge / tag khuyến mãi nổi bật phục vụ giao diện.
    """
    promo_tags = []
    combined = (title + " " + " ".join(tags)).lower()
    
    # Badge Black Fire-Day / Flash sale
    if any(k in combined for k in ["bf - lego", "black fire-day", "black friday", "sale rực lửa", "vta:bf"]):
        promo_tags.append("🔥 Black Fire-Day")
    
    # Mua 1 tặng 1
    if any(k in combined for k in ["mua 1 tặng 1", "mua 1 tang 1", "bogo"]):
        promo_tags.append("🎁 Mua 1 Tặng 1")
    
    # Quà tặng kèm
    if any(k in combined for k in ["quà tặng", "qua tang", "tặng kèm", "tang kem"]):
        promo_tags.append("🎁 Quà Tặng Kèm")
    
    # Độc quyền website / Online only
    if any(k in combined for k in ["chỉ bán online", "độc quyền website", "online only"]):
        promo_tags.append("🌐 Độc Quyền Online")
        
    # Mùa lễ hội / Xmas
    if any(k in combined for k in ["xmas", "noel", "giáng sinh"]):
        promo_tags.append("🎄 LEGO Xmas")

    # Giảm sâu
    if discount_pct >= 40:
        promo_tags.append(f"💥 Giảm Sốc {discount_pct}%")
    elif discount_pct >= 25:
        promo_tags.append(f"⚡ Giảm Sâu {discount_pct}%")
    elif discount_pct > 0:
        promo_tags.append(f"🏷️ Giảm {discount_pct}%")
        
    if not promo_tags:
        promo_tags.append("⭐ Deal Chính Hãng")
        
    return promo_tags[:3]


# =============================================================================
# 3. BỘ THU THẬP DỮ LIỆU ĐA TẦNG (BOOST PFS API + SHOPIFY JSON + HTML CRAWLER)
# =============================================================================
class MykingdomDealCrawler:
    """
    Thu thập sản phẩm khuyến mãi & LEGO từ Mykingdom theo 3 tầng bảo đảm.
    """
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.seen_skus = set()
        self.deals = []

    def crawl_all(self, max_pages: int = 15) -> list:
        logger.info("=" * 60)
        logger.info("🚀 BẮT ĐẦU THU THẬP DỮ LIỆU SẢN PHẨM KHUYẾN MÃI MYKINGDOM")
        logger.info("=" * 60)
        
        # Tầng 1: Thu thập qua Boost PFS Filter API (chuyên mục Hot & Giảm sâu)
        self._crawl_boost_pfs_collections()
        
        # Tầng 2: Thu thập qua Shopify Products JSON endpoint
        self._crawl_shopify_products_json(max_pages=max_pages)
        
        # Tầng 3: Nếu vẫn ít sản phẩm, bổ sung crawl trực tiếp HTML
        if len(self.deals) < 30:
            logger.info("[*] Bổ sung tầng 3: HTML Crawler trực tiếp...")
            self._crawl_html_collections()
            
        logger.info(f"[✓] Tổng số sản phẩm còn hàng đã lọc: {len(self.deals)}")
        
        # Sắp xếp ưu tiên:
        # 1. Sản phẩm giảm giá cao nhất xếp trước
        # 2. Sản phẩm có nhiều badge khuyến mãi (Black Fire-Day, Mua 1 tặng 1)
        self.deals.sort(
            key=lambda x: (
                1 if any("Black Fire-Day" in t or "Mua 1" in t for t in x.get("promo_tags", [])) else 0,
                x.get("discount_pct", 0),
                x.get("price", 0)
            ),
            reverse=True
        )
        return self.deals

    def _crawl_boost_pfs_collections(self):
        """
        Khai thác Boost PFS API cho các collection trọng điểm:
        - bf-lego (648727003500)
        - black-friday-deal-soc (648655405420)
        - lego (478596301079)
        - do-choi-lap-ghep (444947038487)
        """
        api_url = "https://services.mybcapps.com/bc-sf-filter/filter"
        collections = [
            ("648727003500", "LEGO Black Fire-Day", "percent-sale-descending", 6),
            ("648655405420", "Black Friday Deal Sốc", "percent-sale-descending", 4),
            ("478596301079", "LEGO All", "percent-sale-descending", 8),
            ("444947038487", "Đồ Chơi Lắp Ghép", "percent-sale-descending", 5)
        ]
        
        for coll_id, name, sort_by, max_p in collections:
            logger.info(f"[*] Crawling Boost PFS collection '{name}' (ID: {coll_id})...")
            for page in range(1, max_p + 1):
                params = {
                    "shop": "mykingdom-vietnam.myshopify.com",
                    "page": page,
                    "limit": 20,
                    "collection_scope": coll_id,
                    "sort": sort_by
                }
                try:
                    resp = self.session.get(api_url, params=params, timeout=12)
                    if resp.status_code != 200:
                        break
                    data = resp.json()
                    products = data.get("products", [])
                    if not products:
                        break
                    
                    added_count = 0
                    for p in products:
                        deal = self._parse_boost_product(p)
                        if deal and deal["sku"] not in self.seen_skus:
                            self.seen_skus.add(deal["sku"])
                            self.deals.append(deal)
                            added_count += 1
                            
                    logger.info(f"  -> Page {page}: lấy được {added_count} deal mới.")
                    time.sleep(0.3)
                except Exception as e:
                    logger.warning(f"  [!] Lỗi khi crawl Boost PFS {name} trang {page}: {e}")
                    break

    def _parse_boost_product(self, p: dict) -> dict:
        """Chuẩn hóa dữ liệu sản phẩm từ Boost PFS JSON."""
        # Chỉ lấy sản phẩm CÒN HÀNG
        if not p.get("available", False):
            return None
            
        title = p.get("title", "").strip()
        tags = p.get("tags", [])
        
        # Kiểm tra đồ chơi lắp ghép hoặc LEGO
        is_lego_or_build = (
            "lego" in title.lower() or 
            any("lego" in str(t).lower() for t in tags) or
            any(k in title.lower() for k in ["lắp ráp", "lắp ghép", "xếp hình", "mô hình"])
        )
        if not is_lego_or_build:
            return None

        # Giá bán & Giá gốc
        price = float(p.get("price_min", 0))
        compare_at = float(p.get("compare_at_price_min", 0) or p.get("compare_at_price_max", 0) or 0)
        
        discount_pct = int(p.get("percent_sale_min", 0))
        if discount_pct <= 0 and compare_at > price and compare_at > 0:
            discount_pct = round((compare_at - price) / compare_at * 100)

        # SKU
        skus = p.get("skus", [])
        sku = skus[0] if skus else ""
        if not sku:
            # Tìm mã số bộ LEGO trong tiêu đề (ví dụ 11389, 42151, 60456)
            m = re.search(r"\b(\d{4,5})\b", title)
            sku = m.group(1) if m else str(p.get("id"))

        # Ảnh sản phẩm chất lượng cao
        image_url = ""
        images_info = p.get("images_info", [])
        if images_info and isinstance(images_info, list):
            image_url = images_info[0].get("src", "")
        if not image_url and p.get("images"):
            imgs = p["images"]
            if isinstance(imgs, dict):
                image_url = imgs.get("1", "")
            elif isinstance(imgs, list) and imgs:
                image_url = imgs[0]
                
        if image_url.startswith("//"):
            image_url = f"https:{image_url}"

        # Handle & Affiliate Link
        handle = p.get("handle", "")
        raw_product_url = f"https://www.mykingdom.com.vn/products/{handle}"
        affiliate_url = build_affiliate_url(raw_product_url)
        
        # Nhận diện dòng LEGO & Promo tags
        theme = detect_lego_theme(title, tags)
        promo_tags = extract_promo_tags(title, tags, discount_pct)
        
        return {
            "id": p.get("id"),
            "sku": sku,
            "title": title,
            "theme": theme,
            "price": price,
            "compare_at_price": compare_at if compare_at > price else 0,
            "discount_pct": discount_pct,
            "available": True,
            "image_url": image_url,
            "handle": handle,
            "product_url": raw_product_url,
            "affiliate_url": affiliate_url,
            "promo_tags": promo_tags,
            "vendor": p.get("vendor", "MyKingdom Vietnam"),
            "tags": tags[:8]
        }

    def _crawl_shopify_products_json(self, max_pages: int = 15):
        """
        Quét danh mục tổng qua `/products.json?page={page}&limit=250`.
        """
        logger.info(f"[*] Quét danh mục qua Shopify products.json (tối đa {max_pages} trang)...")
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "application/json"
        }
        
        for page in range(1, max_pages + 1):
            url = f"https://www.mykingdom.com.vn/products.json?page={page}&limit=250"
            try:
                resp = requests.get(url, headers=headers, timeout=15)
                if resp.status_code != 200:
                    logger.warning(f"  [!] HTTP {resp.status_code} tại products.json page {page}")
                    break
                data = resp.json()
                products = data.get("products", [])
                if not products:
                    break
                    
                added_count = 0
                for p in products:
                    deal = self._parse_shopify_product(p)
                    if deal and deal["sku"] not in self.seen_skus:
                        self.seen_skus.add(deal["sku"])
                        self.deals.append(deal)
                        added_count += 1
                        
                logger.info(f"  -> Page {page}: quét được {len(products)} SP, thêm {added_count} deal LEGO hợp lệ.")
                time.sleep(1.0)
            except Exception as e:
                logger.warning(f"  [!] Lỗi khi quét products.json page {page}: {e}")
                break

    def _parse_shopify_product(self, p: dict) -> dict:
        """Chuẩn hóa dữ liệu sản phẩm từ `/products.json`."""
        title = p.get("title", "").strip()
        tags = p.get("tags", [])
        
        is_lego_or_build = (
            "lego" in title.lower() or 
            any("lego" in str(t).lower() for t in tags) or
            any(k in title.lower() for k in ["lắp ráp", "lắp ghép", "xếp hình", "mô hình"])
        )
        if not is_lego_or_build:
            return None

        # Kiểm tra variant còn hàng
        variants = p.get("variants", [])
        avail_variants = [v for v in variants if v.get("available") is True]
        if not avail_variants:
            return None  # Đã bán hết -> BỎ QUA
            
        v = avail_variants[0]
        price = float(v.get("price", 0))
        compare_at = float(v.get("compare_at_price") or 0)
        
        discount_pct = 0
        if compare_at > price and compare_at > 0:
            discount_pct = round((compare_at - price) / compare_at * 100)

        # SKU
        sku = v.get("sku") or ""
        if not sku:
            m = re.search(r"\b(\d{4,5})\b", title)
            sku = m.group(1) if m else str(p.get("id"))

        # Ảnh sản phẩm
        images = p.get("images", [])
        image_url = images[0].get("src", "") if images else ""
        if image_url.startswith("//"):
            image_url = f"https:{image_url}"

        handle = p.get("handle", "")
        raw_product_url = f"https://www.mykingdom.com.vn/products/{handle}"
        affiliate_url = build_affiliate_url(raw_product_url)
        
        theme = detect_lego_theme(title, tags)
        promo_tags = extract_promo_tags(title, tags, discount_pct)
        
        return {
            "id": p.get("id"),
            "sku": sku,
            "title": title,
            "theme": theme,
            "price": price,
            "compare_at_price": compare_at if compare_at > price else 0,
            "discount_pct": discount_pct,
            "available": True,
            "image_url": image_url,
            "handle": handle,
            "product_url": raw_product_url,
            "affiliate_url": affiliate_url,
            "promo_tags": promo_tags,
            "vendor": p.get("vendor", "MyKingdom"),
            "tags": tags[:8]
        }

    def _crawl_html_collections(self):
        """Dự phòng crawl trực tiếp HTML bằng BeautifulSoup."""
        html_urls = [
            "https://www.mykingdom.com.vn/collections/bf-lego",
            "https://www.mykingdom.com.vn/collections/lego?page=1",
            "https://www.mykingdom.com.vn/collections/lego?page=2"
        ]
        for url in html_urls:
            try:
                r = self.session.get(url, timeout=12)
                if r.status_code != 200:
                    continue
                soup = BeautifulSoup(r.text, "html.parser")
                cards = soup.select(".boost-pfs-filter-product-item")
                for card in cards:
                    # Bỏ qua nếu có nhãn "Bán hết"
                    if "sold-out" in card.get("class", []):
                        continue
                    labels = [l.get_text(strip=True) for l in card.select(".boost-pfs-filter-label")]
                    if any("bán hết" in l.lower() for l in labels):
                        continue
                        
                    title_el = card.select_one(".boost-pfs-filter-product-item-title")
                    if not title_el:
                        continue
                    title = title_el.get_text(strip=True)
                    rel_url = title_el.get("href", "")
                    
                    img_el = card.select_one("img.boost-pfs-filter-product-item-main-image, img")
                    img_src = img_el.get("src") or img_el.get("data-src") if img_el else ""
                    if img_src.startswith("//"):
                        img_src = f"https:{img_src}"
                        
                    sale_el = card.select_one(".boost-pfs-filter-product-item-sale-price")
                    reg_el = card.select_one(".boost-pfs-filter-product-item-price s, .boost-pfs-filter-product-item-regular-price")
                    
                    sale_str = sale_el.get_text(strip=True) if sale_el else ""
                    reg_str = reg_el.get_text(strip=True) if reg_el else ""
                    
                    price = float(re.sub(r"[^\d]", "", sale_str or reg_str) or 0)
                    compare_at = float(re.sub(r"[^\d]", "", reg_str) or 0) if sale_el else 0
                    
                    discount_pct = 0
                    if compare_at > price and compare_at > 0:
                        discount_pct = round((compare_at - price) / compare_at * 100)
                        
                    m = re.search(r"\b(\d{4,5})\b", title)
                    sku = m.group(1) if m else re.sub(r"[^\w]", "", title[:15])
                    
                    if sku not in self.seen_skus and price > 0:
                        self.seen_skus.add(sku)
                        self.deals.append({
                            "id": sku,
                            "sku": sku,
                            "title": title,
                            "theme": detect_lego_theme(title, []),
                            "price": price,
                            "compare_at_price": compare_at,
                            "discount_pct": discount_pct,
                            "available": True,
                            "image_url": img_src,
                            "handle": "",
                            "product_url": f"https://www.mykingdom.com.vn{rel_url}",
                            "affiliate_url": build_affiliate_url(rel_url),
                            "promo_tags": extract_promo_tags(title, labels, discount_pct),
                            "vendor": "MyKingdom",
                            "tags": labels
                        })
            except Exception as e:
                logger.warning(f"  [!] Lỗi fallback HTML {url}: {e}")


# =============================================================================
# 4. HÀM TẠO NỘI DUNG GIAO DIỆN HTML/CSS/JS (BLOGGER SOHO THEME SAFE)
# =============================================================================
def generate_deal_page_html(deals: list) -> str:
    """
    Tạo mã nguồn HTML hoàn chỉnh chứa CSS/JS độc lập,
    tương thích hoàn hảo với Blogger Soho Theme (ép full-width, không xung đột).
    """
    now_str = datetime.now().strftime("%H:%M - %d/%m/%Y")
    total_deals = len(deals)
    deep_discount_count = sum(1 for d in deals if d.get("discount_pct", 0) >= 25)
    
    # URL các chuyên mục gắn affiliate
    aff_all_url = BITLY_URL
    aff_bf_lego = build_affiliate_url("https://www.mykingdom.com.vn/collections/bf-lego")
    aff_technic = build_affiliate_url("https://www.mykingdom.com.vn/collections/lego-technic")
    aff_city = build_affiliate_url("https://www.mykingdom.com.vn/collections/lego-city")
    aff_botanicals = build_affiliate_url("https://www.mykingdom.com.vn/collections/lego-botanicals")
    aff_icons = build_affiliate_url("https://www.mykingdom.com.vn/collections/lego-icons")

    # Serialize JSON nhúng an toàn trong thẻ script
    deals_json_escaped = json.dumps(deals, ensure_ascii=False).replace("</script>", "<\\/script>")

    html = f"""<!-- ====================================================================== -->
<!-- BẮT ĐẦU TRANG SĂN DEAL LEGO & ĐỒ CHƠI LẮP GHÉP MYKINGDOM - GHIỀN LẮP GHÉP -->
<!-- ====================================================================== -->
<div id="myk-san-deal-root">
<style>
/* CSS RESET & BLOGGER SOHO THEME FULL WIDTH OVERRIDE */
#sidebar-wrapper, .sidebar-wrapper, aside, #sidebar,
.widget.BlogArchive, .widget.Label, .widget.FeaturedPost,
.widget.PopularPosts, .widget.Profile, #header-inner,
.feed-links, .post-feeds, .blog-pager, #blog-pager {{
    display: none !important;
}}
.post-body, .post, .main, #main, .content-inner, .page_body,
.centered-top-container, .centered-bottom, .main-container,
.main-content, #content, .content, .container, .wrapper {{
    max-width: 100% !important;
    width: 100% !important;
    margin: 0 !important;
    padding: 0 !important;
    box-sizing: border-box !important;
}}

/* THEME TOÀN TRANG: ĐỎ - VÀNG - XANH DƯƠNG LEGO */
#myk-san-deal-root {{
    --lego-red: #D11013;
    --lego-red-hover: #B00D10;
    --lego-yellow: #FFD500;
    --lego-yellow-light: #FFF8D6;
    --lego-blue: #0055BF;
    --lego-blue-dark: #003B82;
    --bg-page: #F8FAFC;
    --text-dark: #0F172A;
    --text-muted: #64748B;
    --card-border: #E2E8F0;
    --card-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -2px rgba(0, 0, 0, 0.05);
    --card-shadow-hover: 0 12px 20px -3px rgba(209, 16, 19, 0.12), 0 4px 8px -4px rgba(0, 0, 0, 0.08);

    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background-color: var(--bg-page);
    color: var(--text-dark);
    margin: 0;
    padding: 0 0 40px 0;
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
}}

#myk-san-deal-root * {{
    box-sizing: border-box;
}}

/* CONTAINER CHÍNH */
.myk-container {{
    max-width: 1240px;
    margin: 0 auto;
    padding: 0 16px;
}}

/* HEADER HERO BANNER */
.myk-hero {{
    background: linear-gradient(135deg, #B00D10 0%, #D11013 50%, #E62024 100%);
    color: #ffffff;
    padding: 40px 20px;
    border-radius: 0 0 24px 24px;
    box-shadow: 0 10px 25px -5px rgba(209, 16, 19, 0.35);
    margin-bottom: 24px;
    position: relative;
    overflow: hidden;
}}
.myk-hero::before {{
    content: "";
    position: absolute;
    top: -50px;
    right: -50px;
    width: 200px;
    height: 200px;
    background: radial-gradient(circle, rgba(255, 213, 0, 0.25) 0%, rgba(255, 213, 0, 0) 70%);
    border-radius: 50%;
}}
.myk-hero-content {{
    max-width: 900px;
    margin: 0 auto;
    text-align: center;
    position: relative;
    z-index: 2;
}}
.myk-badge-official {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--lego-yellow);
    color: #8A0B0E;
    font-size: 13px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    padding: 6px 14px;
    border-radius: 9999px;
    margin-bottom: 14px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.15);
}}
.myk-hero-title {{
    font-size: 32px;
    font-weight: 900;
    margin: 0 0 10px 0;
    line-height: 1.25;
    color: #FFFFFF;
    text-shadow: 0 2px 4px rgba(0,0,0,0.2);
}}
@media (max-width: 768px) {{
    .myk-hero-title {{ font-size: 24px; }}
    .myk-hero {{ padding: 30px 16px; border-radius: 0 0 16px 16px; }}
}}
.myk-hero-desc {{
    font-size: 15px;
    color: #FFE6E6;
    margin: 0 auto 18px auto;
    max-width: 680px;
}}
.myk-time-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(0, 0, 0, 0.25);
    padding: 6px 12px;
    border-radius: 8px;
    font-size: 13px;
    color: #FFF;
    margin-bottom: 20px;
}}
.myk-hero-cta {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: var(--lego-yellow);
    color: #940C0E;
    font-size: 16px;
    font-weight: 800;
    padding: 14px 28px;
    border-radius: 12px;
    text-decoration: none !important;
    box-shadow: 0 6px 16px rgba(0,0,0,0.25);
    transition: transform 0.2s, background-color 0.2s;
}}
.myk-hero-cta:hover {{
    transform: translateY(-2px);
    background: #FFE033;
    color: #6E080A;
}}

/* KHU VỰC EVENT BANNER & VOUCHER */
.myk-event-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    margin-bottom: 24px;
}}
@media (max-width: 992px) {{
    .myk-event-grid {{ grid-template-columns: repeat(2, 1fr); }}
}}
@media (max-width: 480px) {{
    .myk-event-grid {{ grid-template-columns: 1fr; }}
}}
.myk-event-card {{
    background: #FFFFFF;
    border-radius: 14px;
    border: 1px solid var(--card-border);
    padding: 16px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: var(--card-shadow);
    transition: transform 0.2s;
}}
.myk-event-card:hover {{
    transform: translateY(-3px);
}}
.myk-event-badge {{
    display: inline-block;
    align-self: flex-start;
    padding: 3px 8px;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 700;
    margin-bottom: 8px;
}}
.myk-event-title {{
    font-size: 15px;
    font-weight: 800;
    color: var(--text-dark);
    margin: 0 0 4px 0;
}}
.myk-event-desc {{
    font-size: 12px;
    color: var(--text-muted);
    margin: 0 0 12px 0;
}}
.myk-coupon-box {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: var(--lego-yellow-light);
    border: 1px dashed #D4A000;
    border-radius: 8px;
    padding: 6px 10px;
}}
.myk-coupon-code {{
    font-weight: 800;
    color: #8A0B0E;
    font-size: 13px;
    letter-spacing: 0.5px;
}}
.myk-coupon-btn {{
    background: var(--lego-red);
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 700;
    cursor: pointer;
    transition: background 0.2s;
}}
.myk-coupon-btn:hover {{
    background: var(--lego-red-hover);
}}

/* BỘ LỌC & TÌM KIẾM */
.myk-filter-box {{
    background: #FFFFFF;
    border-radius: 16px;
    border: 1px solid var(--card-border);
    padding: 18px;
    margin-bottom: 24px;
    box-shadow: var(--card-shadow);
}}
.myk-search-row {{
    display: flex;
    gap: 12px;
    margin-bottom: 16px;
}}
@media (max-width: 600px) {{
    .myk-search-row {{ flex-direction: column; }}
}}
.myk-search-wrapper {{
    position: relative;
    flex: 1;
}}
.myk-search-input {{
    width: 100%;
    padding: 12px 14px 12px 42px;
    border: 2px solid #E2E8F0;
    border-radius: 12px;
    font-size: 14px;
    outline: none;
    transition: border-color 0.2s;
}}
.myk-search-input:focus {{
    border-color: var(--lego-blue);
}}
.myk-search-icon {{
    position: absolute;
    left: 14px;
    top: 50%;
    transform: translateY(-50%);
    color: #94A3B8;
    pointer-events: none;
}}
.myk-sort-select {{
    padding: 10px 14px;
    border: 2px solid #E2E8F0;
    border-radius: 12px;
    font-size: 14px;
    font-weight: 600;
    color: var(--text-dark);
    background-color: #FFFFFF;
    outline: none;
    cursor: pointer;
}}

/* TABS LỌC CHUYÊN MỤC */
.myk-tabs-wrapper {{
    display: flex;
    gap: 8px;
    overflow-x: auto;
    padding-bottom: 6px;
    scrollbar-width: thin;
}}
.myk-tab-btn {{
    white-space: nowrap;
    padding: 8px 14px;
    border-radius: 9999px;
    font-size: 13px;
    font-weight: 700;
    border: 1px solid #E2E8F0;
    background: #F1F5F9;
    color: #475569;
    cursor: pointer;
    transition: all 0.2s;
}}
.myk-tab-btn:hover {{
    background: #E2E8F0;
    color: #0F172A;
}}
.myk-tab-btn.active {{
    background: var(--lego-red);
    color: #FFFFFF;
    border-color: var(--lego-red);
    box-shadow: 0 2px 6px rgba(209, 16, 19, 0.3);
}}

/* THANH THỐNG KÊ DEAL */
.myk-count-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 16px;
    font-size: 14px;
    color: var(--text-muted);
}}
.myk-count-badge {{
    font-weight: 800;
    color: var(--lego-red);
}}

/* GRID SẢN PHẨM */
.myk-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
}}
@media (max-width: 1100px) {{
    .myk-grid {{ grid-template-columns: repeat(3, 1fr); }}
}}
@media (max-width: 768px) {{
    .myk-grid {{ grid-template-columns: repeat(2, 1fr); gap: 10px; }}
}}
@media (max-width: 400px) {{
    .myk-grid {{ grid-template-columns: 1fr; }}
}}

/* PRODUCT CARD */
.myk-card {{
    background: #FFFFFF;
    border: 1px solid var(--card-border);
    border-radius: 16px;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    box-shadow: var(--card-shadow);
    transition: transform 0.2s, box-shadow 0.2s;
    position: relative;
}}
.myk-card:hover {{
    transform: translateY(-4px);
    box-shadow: var(--card-shadow-hover);
    border-color: #FCA5A5;
}}
.myk-card-thumb {{
    position: relative;
    width: 100%;
    padding-top: 100%;
    background-color: #F8FAFC;
    overflow: hidden;
}}
.myk-card-img {{
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
    padding: 10px;
    transition: transform 0.3s ease;
}}
.myk-card:hover .myk-card-img {{
    transform: scale(1.05);
}}
.myk-discount-tag {{
    position: absolute;
    top: 8px;
    right: 8px;
    background: var(--lego-red);
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 900;
    padding: 4px 8px;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.2);
    z-index: 2;
}}
.myk-theme-tag {{
    position: absolute;
    bottom: 8px;
    left: 8px;
    background: rgba(0, 85, 191, 0.9);
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 6px;
    z-index: 2;
}}

.myk-card-body {{
    padding: 12px;
    display: flex;
    flex-direction: column;
    flex: 1;
    justify-content: space-between;
}}
.myk-sku-row {{
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    font-weight: 700;
    color: #0055BF;
    margin-bottom: 4px;
}}
.myk-product-title {{
    font-size: 13px;
    font-weight: 700;
    color: var(--text-dark);
    margin: 0 0 8px 0;
    line-height: 1.35;
    height: 36px;
    overflow: hidden;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
}}
.myk-badge-list {{
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-bottom: 8px;
    min-height: 20px;
}}
.myk-mini-badge {{
    font-size: 10px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
    background: #FEE2E2;
    color: #991B1B;
}}

.myk-price-row {{
    margin-top: auto;
    margin-bottom: 10px;
}}
.myk-sale-price {{
    font-size: 17px;
    font-weight: 900;
    color: var(--lego-red);
    line-height: 1.2;
}}
.myk-compare-price {{
    font-size: 12px;
    color: #94A3B8;
    text-decoration: line-through;
    margin-left: 6px;
}}
.myk-save-amount {{
    font-size: 11px;
    font-weight: 600;
    color: #16A34A;
    margin-top: 2px;
}}

.myk-cta-btn {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    background: var(--lego-red);
    color: #FFFFFF !important;
    text-decoration: none !important;
    font-size: 13px;
    font-weight: 800;
    padding: 9px 12px;
    border-radius: 10px;
    transition: background-color 0.2s, transform 0.1s;
    box-shadow: 0 2px 6px rgba(209, 16, 19, 0.25);
}}
.myk-cta-btn:hover {{
    background: var(--lego-red-hover);
    transform: translateY(-1px);
}}

/* TRẠNG THÁI RỖNG */
.myk-empty-state {{
    display: none;
    text-align: center;
    padding: 50px 20px;
    background: #FFFFFF;
    border-radius: 16px;
    border: 1px dashed #CBD5E1;
}}
.myk-empty-icon {{
    font-size: 48px;
    color: #CBD5E1;
    margin-bottom: 14px;
}}
.myk-empty-title {{
    font-size: 18px;
    font-weight: 800;
    color: var(--text-dark);
    margin: 0 0 8px 0;
}}
.myk-empty-desc {{
    font-size: 14px;
    color: var(--text-muted);
    max-width: 450px;
    margin: 0 auto 16px auto;
}}

/* CAM KẾT CHÍNH HÃNG MYKINGDOM FOOTER */
.myk-footer-trust {{
    margin-top: 40px;
    background: #FFFFFF;
    border-radius: 16px;
    border: 1px solid var(--card-border);
    padding: 24px 16px;
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
    box-shadow: var(--card-shadow);
}}
@media (max-width: 768px) {{
    .myk-footer-trust {{ grid-template-columns: repeat(2, 1fr); }}
}}
@media (max-width: 480px) {{
    .myk-footer-trust {{ grid-template-columns: 1fr; }}
}}
.myk-trust-item {{
    display: flex;
    align-items: center;
    gap: 12px;
}}
.myk-trust-icon {{
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: var(--lego-yellow-light);
    color: #B00D10;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    flex-shrink: 0;
}}
.myk-trust-title {{
    font-size: 13px;
    font-weight: 800;
    color: var(--text-dark);
    margin: 0;
}}
.myk-trust-sub {{
    font-size: 11px;
    color: var(--text-muted);
    margin: 2px 0 0 0;
}}

/* TOAST THÔNG BÁO SAO CHÉP MÃ */
.myk-toast {{
    position: fixed;
    bottom: 24px;
    left: 50%;
    transform: translateX(-50%) translateY(100px);
    background: #0F172A;
    color: #FFFFFF;
    padding: 12px 20px;
    border-radius: 9999px;
    font-size: 14px;
    font-weight: 700;
    box-shadow: 0 10px 25px rgba(0,0,0,0.3);
    z-index: 999999;
    opacity: 0;
    transition: transform 0.3s ease, opacity 0.3s ease;
    display: flex;
    align-items: center;
    gap: 8px;
}}
.myk-toast.show {{
    transform: translateX(-50%) translateY(0);
    opacity: 1;
}}
</style>

<!-- GOOGLE FONTS & FONTAWESOME -->
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">

<!-- HERO BANNER -->
<section class="myk-hero">
    <div class="myk-hero-content">
        <div class="myk-badge-official">
            <i class="fa-solid fa-certificate"></i> Mykingdom Official Affiliate
        </div>
        <h1 class="myk-hero-title">Săn Deal LEGO & Đồ Chơi Lắp Ghép Mykingdom</h1>
        <p class="myk-hero-desc">
            Tổng hợp các bộ LEGO chính hãng giảm sâu, Black Fire-Day, Mua 1 Tặng 1 và quà tặng độc quyền tại hệ thống Mykingdom Việt Nam.
        </p>
        <div class="myk-time-pill">
            <i class="fa-regular fa-clock"></i> Cập nhật thực tế: {now_str}
        </div>
        <div>
            <a href="{aff_all_url}" target="_blank" rel="nofollow noopener" class="myk-hero-cta">
                <i class="fa-solid fa-gift"></i> Xem Toàn Bộ Ưu Đãi Tại Mykingdom <i class="fa-solid fa-arrow-right"></i>
            </a>
        </div>
    </div>
</section>

<div class="myk-container">
    <!-- KHU VỰC EVENT BANNER & VOUCHER -->
    <div class="myk-event-grid">
        <div class="myk-event-card">
            <div>
                <span class="myk-event-badge" style="background:#FEE2E2; color:#991B1B;">🔥 HOT NHẤT</span>
                <h3 class="myk-event-title">Black Fire-Day LEGO</h3>
                <p class="myk-event-desc">Giảm rực lửa đến 50%++ các bộ Technic, City, Ninjago, Botanicals.</p>
            </div>
            <a href="{aff_bf_lego}" target="_blank" rel="nofollow noopener" class="myk-cta-btn" style="background:#B00D10;">
                Săn Deal Ngay <i class="fa-solid fa-arrow-right"></i>
            </a>
        </div>

        <div class="myk-event-card">
            <div>
                <span class="myk-event-badge" style="background:#DCFCE7; color:#166534;">🚚 MIỄN PHÍ SHIP</span>
                <h3 class="myk-event-title">Freeship Đơn Từ 500K</h3>
                <p class="myk-event-desc">Áp dụng giao hàng toàn quốc cho tất cả đơn hàng đồ chơi chính hãng.</p>
            </div>
            <a href="{aff_all_url}" target="_blank" rel="nofollow noopener" class="myk-cta-btn" style="background:#0055BF;">
                Xem Chi Tiết <i class="fa-solid fa-truck-fast"></i>
            </a>
        </div>

        <div class="myk-event-card">
            <div>
                <span class="myk-event-badge" style="background:#FEF9C3; color:#854D0E;">⚡ GIAO 4 GIỜ</span>
                <h3 class="myk-event-title">Hỏa Tốc 4H Nội Thành</h3>
                <p class="myk-event-desc">Đặt là giao ngay trong 4 tiếng tại TP.HCM & Hà Nội, không lo trễ hẹn.</p>
            </div>
            <a href="{aff_all_url}" target="_blank" rel="nofollow noopener" class="myk-cta-btn" style="background:#D97706;">
                Mua Ngay <i class="fa-solid fa-bolt"></i>
            </a>
        </div>

        <div class="myk-event-card">
            <div>
                <span class="myk-event-badge" style="background:#E0E7FF; color:#3730A3;">🎁 MÃ GIẢM 50K</span>
                <h3 class="myk-event-title">Voucher Độc Quyền</h3>
                <p class="myk-event-desc">Giảm thêm 50.000đ cho đơn hàng LEGO & Lắp ghép từ 699K.</p>
            </div>
            <div class="myk-coupon-box">
                <span class="myk-coupon-code">MYK50K</span>
                <button class="myk-coupon-btn" onclick="copyCouponCode('MYK50K')">
                    <i class="fa-regular fa-copy"></i> Sao chép
                </button>
            </div>
        </div>
    </div>

    <!-- KHU VỰC TÌM KIẾM & BỘ LỌC TABS -->
    <div class="myk-filter-box">
        <div class="myk-search-row">
            <div class="myk-search-wrapper">
                <i class="fa-solid fa-magnifying-glass myk-search-icon"></i>
                <input type="text" id="myk-search-input" class="myk-search-input" placeholder="Tìm theo tên bộ hoặc mã LEGO (ví dụ: 11389, 42151, Technic, City, Xe đua, Bó hoa)...">
            </div>
            <select id="myk-sort-select" class="myk-sort-select" onchange="applyFiltersAndSort()">
                <option value="discount-desc">🔥 Giảm % nhiều nhất</option>
                <option value="price-asc">💰 Giá: Thấp đến Cao</option>
                <option value="price-desc">💎 Giá: Cao đến Thấp</option>
                <option value="name-asc">🔤 Tên: A đến Z</option>
            </select>
        </div>

        <div class="myk-tabs-wrapper" id="myk-tabs">
            <button class="myk-tab-btn active" data-filter="all">Tất Cả Deal</button>
            <button class="myk-tab-btn" data-filter="deep-sale">🔥 Giảm Sâu (>=25%)</button>
            <button class="myk-tab-btn" data-filter="black-friday">⚡ Black Fire-Day</button>
            <button class="myk-tab-btn" data-filter="technic">🏎️ LEGO Technic</button>
            <button class="myk-tab-btn" data-filter="city">🏙️ LEGO City</button>
            <button class="myk-tab-btn" data-filter="ninjago">🥷 LEGO Ninjago</button>
            <button class="myk-tab-btn" data-filter="botanicals">🌸 Botanicals & Icons</button>
            <button class="myk-tab-btn" data-filter="friends">👭 LEGO Friends</button>
            <button class="myk-tab-btn" data-filter="duplo">👶 Duplo & Classic</button>
            <button class="myk-tab-btn" data-filter="under-500k">💵 Dưới 500K</button>
            <button class="myk-tab-btn" data-filter="gift">🎁 Mua 1 Tặng 1 / Quà Tặng</button>
        </div>
    </div>

    <!-- THANH THỐNG KÊ DEAL -->
    <div class="myk-count-bar">
        <div>
            Đang hiển thị: <span id="myk-shown-count" class="myk-count-badge">{total_deals}</span> deal LEGO chính hãng còn hàng
        </div>
        <div>
            Ưu tiên: <span class="myk-count-badge">{deep_discount_count}</span> deal giảm sâu từ 25% trở lên
        </div>
    </div>

    <!-- GRID SẢN PHẨM -->
    <div class="myk-grid" id="myk-product-grid">
        <!-- Render động bằng JavaScript phía dưới -->
    </div>

    <!-- TRẠNG THÁI RỖNG -->
    <div class="myk-empty-state" id="myk-empty-state">
        <div class="myk-empty-icon">
            <i class="fa-solid fa-box-open"></i>
        </div>
        <h3 class="myk-empty-title">Không tìm thấy bộ LEGO nào phù hợp!</h3>
        <p class="myk-empty-desc">
            Có thể bộ bạn tìm đang tạm hết hoặc thuộc danh mục khác. Hãy thử tìm kiếm trực tiếp trên website Mykingdom để nhận đủ khuyến mãi.
        </p>
        <a href="{aff_all_url}" target="_blank" rel="nofollow noopener" class="myk-hero-cta" style="font-size:14px; padding:10px 20px;">
            <i class="fa-solid fa-magnifying-glass"></i> Tìm Kiếm Trực Tiếp Trên Mykingdom
        </a>
    </div>

    <!-- CAM KẾT CHÍNH HÃNG -->
    <div class="myk-footer-trust">
        <div class="myk-trust-item">
            <div class="myk-trust-icon"><i class="fa-solid fa-shield-halved"></i></div>
            <div>
                <p class="myk-trust-title">100% Chính Hãng</p>
                <p class="myk-trust-sub">Đồ chơi LEGO nhập khẩu chính ngạch Mykingdom</p>
            </div>
        </div>
        <div class="myk-trust-item">
            <div class="myk-trust-icon"><i class="fa-solid fa-bolt"></i></div>
            <div>
                <p class="myk-trust-title">Giao Hỏa Tốc 4H</p>
                <p class="myk-trust-sub">Nội thành TP.HCM & Hà Nội nhận hàng nhanh</p>
            </div>
        </div>
        <div class="myk-trust-item">
            <div class="myk-trust-icon"><i class="fa-solid fa-truck-fast"></i></div>
            <div>
                <p class="myk-trust-title">Freeship Từ 500K</p>
                <p class="myk-trust-sub">Miễn phí giao hàng toàn quốc đơn từ 500.000đ</p>
            </div>
        </div>
        <div class="myk-trust-item">
            <div class="myk-trust-icon"><i class="fa-solid fa-rotate-left"></i></div>
            <div>
                <p class="myk-trust-title">Đổi Trả Dễ Dàng</p>
                <p class="myk-trust-sub">Hỗ trợ nhanh chóng qua hệ thống cửa hàng</p>
            </div>
        </div>
    </div>
</div>

<!-- TOAST NOTIFICATION -->
<div id="myk-toast" class="myk-toast">
    <i class="fa-solid fa-circle-check" style="color:#22C55E;"></i>
    <span id="myk-toast-text">Đã sao chép mã voucher thành công!</span>
</div>

<!-- DỮ LIỆU & JAVASCRIPT ĐIỀU KHIỂN TƯƠNG TÁC -->
<script>
const MYK_RAW_DEALS = {deals_json_escaped};

let currentTabFilter = 'all';

function formatVND(num) {{
    return new Intl.NumberFormat('vi-VN').format(num) + '₫';
}}

function renderProducts(deals) {{
    const grid = document.getElementById('myk-product-grid');
    const empty = document.getElementById('myk-empty-state');
    const countEl = document.getElementById('myk-shown-count');

    countEl.innerText = deals.length;

    if (deals.length === 0) {{
        grid.innerHTML = '';
        empty.style.display = 'block';
        return;
    }}

    empty.style.display = 'none';

    let html = '';
    for (const d of deals) {{
        const discountBadge = d.discount_pct > 0 
            ? `<div class="myk-discount-tag">-${{d.discount_pct}}%</div>` 
            : '';

        const themeBadge = d.theme 
            ? `<div class="myk-theme-tag">${{d.theme}}</div>` 
            : '';

        let badgesHtml = '';
        if (d.promo_tags && d.promo_tags.length > 0) {{
            badgesHtml = d.promo_tags.map(t => `<span class="myk-mini-badge">${{t}}</span>`).join('');
        }}

        const compareHtml = (d.compare_at_price > d.price)
            ? `<span class="myk-compare-price">${{formatVND(d.compare_at_price)}}</span>`
            : '';

        const saveDiff = d.compare_at_price - d.price;
        const saveHtml = (saveDiff > 0)
            ? `<div class="myk-save-amount">Tiết kiệm: ${{formatVND(saveDiff)}}</div>`
            : '';

        const skuLabel = d.sku ? `Set #${{d.sku}}` : 'Chính hãng';

        html += `
        <div class="myk-card">
            <div class="myk-card-thumb">
                <a href="${{d.affiliate_url}}" target="_blank" rel="nofollow noopener">
                    <img class="myk-card-img" src="${{d.image_url || 'https://www.mykingdom.com.vn/cdn/shop/t/112/assets/boost-pfs-no-image.gif'}}" alt="${{d.title}}" loading="lazy" onerror="this.src='https://www.mykingdom.com.vn/cdn/shop/t/112/assets/boost-pfs-no-image.gif';">
                </a>
                ${{discountBadge}}
                ${{themeBadge}}
            </div>
            <div class="myk-card-body">
                <div>
                    <div class="myk-sku-row">
                        <i class="fa-solid fa-cube"></i> ${{skuLabel}}
                    </div>
                    <a href="${{d.affiliate_url}}" target="_blank" rel="nofollow noopener" style="text-decoration:none;">
                        <h4 class="myk-product-title" title="${{d.title}}">${{d.title}}</h4>
                    </a>
                    <div class="myk-badge-list">
                        ${{badgesHtml}}
                    </div>
                </div>

                <div>
                    <div class="myk-price-row">
                        <span class="myk-sale-price">${{formatVND(d.price)}}</span>
                        ${{compareHtml}}
                        ${{saveHtml}}
                    </div>
                    <a href="${{d.affiliate_url}}" target="_blank" rel="nofollow noopener" class="myk-cta-btn">
                        <i class="fa-solid fa-cart-shopping"></i> SĂN DEAL NGAY
                    </a>
                </div>
            </div>
        </div>`;
    }}

    grid.innerHTML = html;
}}

function applyFiltersAndSort() {{
    const query = document.getElementById('myk-search-input').value.trim().toLowerCase();
    const sortVal = document.getElementById('myk-sort-select').value;

    let filtered = MYK_RAW_DEALS.filter(item => {{
        // Lọc theo từ khóa tìm kiếm (tên, mã SKU, dòng sản phẩm, tags)
        if (query) {{
            const matchTitle = item.title && item.title.toLowerCase().includes(query);
            const matchSku = item.sku && String(item.sku).toLowerCase().includes(query);
            const matchTheme = item.theme && item.theme.toLowerCase().includes(query);
            const matchTags = item.tags && item.tags.some(t => String(t).toLowerCase().includes(query));
            if (!matchTitle && !matchSku && !matchTheme && !matchTags) {{
                return false;
            }}
        }}

        // Lọc theo tab chuyên mục
        if (currentTabFilter === 'deep-sale') {{
            return item.discount_pct >= 25;
        }} else if (currentTabFilter === 'black-friday') {{
            return item.promo_tags && item.promo_tags.some(t => t.includes('Black Fire') || t.includes('Giảm'));
        }} else if (currentTabFilter === 'technic') {{
            return item.theme && (item.theme.includes('Technic') || item.theme.includes('Speed'));
        }} else if (currentTabFilter === 'city') {{
            return item.theme && item.theme.includes('City');
        }} else if (currentTabFilter === 'ninjago') {{
            return item.theme && item.theme.includes('Ninjago');
        }} else if (currentTabFilter === 'botanicals') {{
            return item.theme && (item.theme.includes('Botanicals') || item.theme.includes('Icons') || item.theme.includes('Adults'));
        }} else if (currentTabFilter === 'friends') {{
            return item.theme && item.theme.includes('Friends');
        }} else if (currentTabFilter === 'duplo') {{
            return item.theme && (item.theme.includes('Duplo') || item.theme.includes('Classic'));
        }} else if (currentTabFilter === 'under-500k') {{
            return item.price < 500000;
        }} else if (currentTabFilter === 'gift') {{
            return item.promo_tags && item.promo_tags.some(t => t.includes('Mua 1') || t.includes('Quà'));
        }}

        return true;
    }});

    // Sắp xếp
    if (sortVal === 'discount-desc') {{
        filtered.sort((a, b) => (b.discount_pct || 0) - (a.discount_pct || 0));
    }} else if (sortVal === 'price-asc') {{
        filtered.sort((a, b) => a.price - b.price);
    }} else if (sortVal === 'price-desc') {{
        filtered.sort((a, b) => b.price - a.price);
    }} else if (sortVal === 'name-asc') {{
        filtered.sort((a, b) => a.title.localeCompare(b.title));
    }}

    renderProducts(filtered);
}}

// Lắng nghe sự kiện gõ tìm kiếm với debounce
let searchTimer = null;
document.getElementById('myk-search-input').addEventListener('input', function() {{
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {{
        applyFiltersAndSort();
    }}, 200);
}});

// Lắng nghe sự kiện click Tab
document.querySelectorAll('#myk-tabs .myk-tab-btn').forEach(btn => {{
    btn.addEventListener('click', function() {{
        document.querySelectorAll('#myk-tabs .myk-tab-btn').forEach(b => b.classList.remove('active'));
        this.classList.add('active');
        currentTabFilter = this.getAttribute('data-filter');
        applyFiltersAndSort();
    }});
}});

// Sao chép mã voucher
function copyCouponCode(code) {{
    if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(code).then(() => {{
            showToast('Đã sao chép mã ' + code + '! Hãy dùng khi thanh toán.');
        }}).catch(() => {{
            promptManualCopy(code);
        }});
    }} else {{
        promptManualCopy(code);
    }}
}}

function promptManualCopy(code) {{
    window.prompt('Sao chép mã voucher:', code);
    showToast('Đã lấy mã voucher ' + code + '!');
}}

function showToast(msg) {{
    const toast = document.getElementById('myk-toast');
    const toastText = document.getElementById('myk-toast-text');
    toastText.innerText = msg;
    toast.classList.add('show');
    setTimeout(() => {{
        toast.classList.remove('show');
    }}, 3000);
}}

// Khởi chạy render lần đầu
document.addEventListener('DOMContentLoaded', () => {{
    applyFiltersAndSort();
}});
// Fallback nếu DOMContentLoaded đã kích hoạt
if (document.readyState === 'complete' || document.readyState === 'interactive') {{
    applyFiltersAndSort();
}}
</script>
</div>
<!-- ====================================================================== -->
<!-- KẾT THÚC TRANG SĂN DEAL LEGO & ĐỒ CHƠI LẮP GHÉP MYKINGDOM -->
<!-- ====================================================================== -->
"""
    return html


# =============================================================================
# 5. XUẤT BẢN TRANG TĨNH LÊN BLOGGER QUA BLOGGER API V3
# =============================================================================
def publish_to_blogger(html_content: str, dry_run: bool = False) -> str:
    """
    Tự động cập nhật (patch) hoặc tạo mới (insert) Static Page trên Blogger.
    Sử dụng OAuth2 token.json hoặc credentials.json từ D:\affiliate\skill-edit-blogspot.
    """
    logger.info("=" * 60)
    logger.info("🚀 TIẾN HÀNH XUẤT BẢN LÊN BLOGGER (GHIỀN LẮP GHÉP)")
    logger.info(f"👉 Blog ID: {BLOG_ID}")
    logger.info(f"👉 Tiêu đề trang: {PAGE_TITLE}")
    logger.info("=" * 60)

    if dry_run:
        logger.info("[!] Chế độ DRY-RUN bật: Không gọi Blogger API.")
        return ""

    # Kiểm tra & Tải Token
    creds = None
    if os.path.exists(TOKEN_PATH):
        try:
            creds = Credentials.from_authorized_user_file(TOKEN_PATH)
        except Exception as e:
            logger.warning(f"[!] Không đọc được token.json: {e}")

    valid_creds = False
    if creds:
        try:
            if creds.expired and creds.refresh_token:
                logger.info("[*] Đang làm mới Access Token...")
                creds.refresh(Request())
                with open(TOKEN_PATH, "w", encoding="utf-8") as f:
                    f.write(creds.to_json())
                logger.info("[✓] Đã làm mới token thành công!")
            if creds.valid:
                valid_creds = True
        except Exception as e:
            logger.warning(f"[!] Token cũ hết hạn hoặc bị lỗi: {e}")
            valid_creds = False

    if not valid_creds:
        logger.error(
            f"[X] Không có token.json hợp lệ tại {TOKEN_PATH}. "
            "Vui lòng chạy luồng xác thực OAuth2 hoặc kiểm tra lại credentials."
        )
        return ""

    try:
        service = build("blogger", "v3", credentials=creds)
        logger.info("[*] Đang truy vấn danh sách trang tĩnh trên Blog...")
        pages_res = service.pages().list(blogId=BLOG_ID).execute()
        pages = pages_res.get("items", [])
        
        target_page = None
        for p in pages:
            title_lower = p.get("title", "").lower()
            url_lower = p.get("url", "").lower()
            if (
                "săn deal" in title_lower or 
                "mykingdom" in title_lower or 
                "lego" in title_lower or
                "san-deal" in url_lower or 
                "mykingdom" in url_lower
            ):
                target_page = p
                break

        body = {
            "title": PAGE_TITLE,
            "content": html_content
        }

        if target_page:
            page_id = target_page["id"]
            logger.info(f"[+] Tìm thấy trang tĩnh hiện có: '{target_page.get('title')}' (ID: {page_id})")
            logger.info("[*] Đang cập nhật nội dung mới lên Blogger...")
            updated = service.pages().patch(blogId=BLOG_ID, pageId=page_id, body=body).execute()
            page_url = updated.get("url", "")
            logger.info("🎉🎉🎉 CẬP NHẬT THÀNH CÔNG TRANG SĂN DEAL MYKINGDOM! 🎉🎉🎉")
            logger.info(f"👉 URL CHÍNH THỨC: {page_url}")
            return page_url
        else:
            logger.info("[+] Chưa có trang tương ứng. Đang tạo mới Static Page trên Blogger...")
            new_p = service.pages().insert(blogId=BLOG_ID, body=body).execute()
            page_url = new_p.get("url", "")
            logger.info("🎉🎉🎉 TẠO MỚI THÀNH CÔNG TRANG SĂN DEAL MYKINGDOM! 🎉🎉🎉")
            logger.info(f"👉 URL CHÍNH THỨC: {page_url}")
            return page_url
    except Exception as e:
        logger.error(f"[X] Lỗi khi gọi Blogger API: {e}")
        return ""


# =============================================================================
# 6. THÔNG BÁO TELEGRAM (TÙY CHỌN)
# =============================================================================
def send_telegram_notification(total_deals: int, top_deals: list, page_url: str):
    """Gửi thông báo tổng hợp sang Telegram sau khi hoàn tất sync."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return

    top_text = ""
    for idx, d in enumerate(top_deals[:5], 1):
        top_text += f"\n{idx}. [{d['discount_pct']}% OFF] {d['title'][:40]}... - {d['price']:,.0f}đ"

    msg = (
        f"🤖 <b>[GHIỀN LẮP GHÉP] ĐÃ ĐỒNG BỘ DEAL MYKINGDOM MỚI NHẤT!</b>\n\n"
        f"📊 Tổng số deal còn hàng: <b>{total_deals}</b> bộ LEGO & Lắp ghép\n"
        f"🔥 Top deal giảm sâu nhất:{top_text}\n\n"
        f"🔗 <b>Xem trang săn deal:</b> {page_url or 'Đã xuất file HTML'}\n"
        f"⏰ Thời gian: {datetime.now().strftime('%H:%M - %d/%m/%Y')}"
    )

    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        requests.post(url, json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": msg,
            "parse_mode": "HTML"
        }, timeout=8)
        logger.info("[✓] Đã gửi thông báo đến Telegram thành công.")
    except Exception as e:
        logger.warning(f"[!] Không gửi được Telegram: {e}")


# =============================================================================
# 7. MAIN ORCHESTRATOR
# =============================================================================
def main():
    parser = argparse.ArgumentParser(description="Mykingdom Deal Collector & Blogger Publisher")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ cào dữ liệu và tạo file, không đẩy Blogger API")
    parser.add_argument("--publish-only", action="store_true", help="Chỉ đẩy file HTML hiện có lên Blogger")
    parser.add_argument("--max-pages", type=int, default=15, help="Số trang tối đa khi quét products.json")
    args = parser.parse_args()

    deals = []
    
    if not args.publish_only:
        crawler = MykingdomDealCrawler()
        deals = crawler.crawl_all(max_pages=args.max_pages)
        
        # 1. Lưu file JSON
        with open(JSON_OUTPUT_PATH, "w", encoding="utf-8") as f:
            json.dump(deals, f, ensure_ascii=False, indent=2)
        with open(ROOT_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(deals, f, ensure_ascii=False, indent=2)
        logger.info(f"[✓] Đã lưu dữ liệu JSON vào: {JSON_OUTPUT_PATH} & {ROOT_JSON_PATH}")

        # 2. Render giao diện HTML
        html_content = generate_deal_page_html(deals)
        with open(HTML_OUTPUT_PATH, "w", encoding="utf-8") as f:
            f.write(html_content)
        with open(ROOT_HTML_PATH, "w", encoding="utf-8") as f:
            f.write(html_content)
        logger.info(f"[✓] Đã render giao diện HTML vào: {HTML_OUTPUT_PATH} & {ROOT_HTML_PATH}")
    else:
        # Chế độ publish-only
        if os.path.exists(ROOT_HTML_PATH):
            with open(ROOT_HTML_PATH, "r", encoding="utf-8") as f:
                html_content = f.read()
        elif os.path.exists(HTML_OUTPUT_PATH):
            with open(HTML_OUTPUT_PATH, "r", encoding="utf-8") as f:
                html_content = f.read()
        else:
            logger.error(f"[X] Không tìm thấy file HTML tại {ROOT_HTML_PATH}")
            return

    # 3. Xuất bản lên Blogger qua API
    page_url = publish_to_blogger(html_content, dry_run=args.dry_run)

    # 4. Gửi thông báo Telegram
    if deals and not args.dry_run:
        send_telegram_notification(len(deals), deals, page_url)

    logger.info("=" * 60)
    logger.info("✨✨ HOÀN TẤT TOÀN BỘ QUY TRÌNH ĐỒNG BỘ VÀ XUẤT BẢN! ✨✨")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
