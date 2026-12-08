import os
import re
import json
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
import requests
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# ==============================================================================
# CẤU HÌNH HỆ THỐNG (ĐỌC TỪ ENV / GITHUB SECRETS)
# ==============================================================================
VN_TZ = timezone(timedelta(hours=7))

MKD_BLOG_ID = os.environ.get("MKD_BLOG_ID", "8969372933443936458")
MKD_PAGE_ID = os.environ.get("MKD_PAGE_ID", "5375825917743239271")
PAGE_TITLE = "Săn Deal LEGO Mykingdom Chính Hãng - Ghiền Lắp Ghép"

AFFILIATE_PARAMS = {
    "sca_ref": "12809265.mH0ZYi4eUaB2TZ",
    "utm_source": "châu-nguyễn-thị-hồng",
    "utm_medium": "affiliate",
    "utm_campaign": "affiliate_mykingdom_10pct",
    "utm_content": "12809265",
}
HOME_AFFILIATE_URL = "https://bit.ly/4tldybF"

COLLECTIONS = [
    ("lego", 616466645269),
    ("bf-lego", 622820884757),
    ("do-choi-lap-ghep", 616466678037),
    ("deal-soc", 616466776341),
]
BOOST_API_URL = "https://services.mybcapps.com/bc-sf-filter/filter"
SHOP_DOMAIN = "mykingdom.myshopify.com"
BASE_SITE = "https://www.mykingdom.com.vn"


# ==============================================================================
# 1. GẮN & KIỂM TRA LINK AFFILIATE
# ==============================================================================
def build_affiliate_url(raw_url: str) -> str:
    if not raw_url:
        return HOME_AFFILIATE_URL
    parsed = urllib.parse.urlparse(raw_url)
    query_dict = dict(urllib.parse.parse_qsl(parsed.query))
    query_dict.update(AFFILIATE_PARAMS)
    new_query = urllib.parse.urlencode(query_dict)
    return urllib.parse.urlunparse((
        parsed.scheme or "https",
        parsed.netloc or "www.mykingdom.com.vn",
        parsed.path,
        parsed.params,
        new_query,
        parsed.fragment,
    ))


def validate_affiliate_links(products: list) -> None:
    required_ref = AFFILIATE_PARAMS["sca_ref"]
    for p in products:
        aff = p.get("affiliate_url", "")
        if required_ref not in aff or "utm_source=" not in aff:
            raise ValueError(f"[AFFILIATE ERROR] Sản phẩm {p.get('sku')} thiếu tham số affiliate: {aff}")
    print(f"[PASS] Đã kiểm tra 100% ({len(products)} sản phẩm) gắn đúng sca_ref={required_ref}")


# ==============================================================================
# 2. PHÂN LOẠI CHỦ ĐỀ, ĐỘ TUỔI & GIỚI TÍNH TỪ DỮ LIỆU LEGO
# ==============================================================================
def is_lego_product(item: dict) -> bool:
    title = (item.get("title") or "").lower()
    ptype = (item.get("product_type") or "").lower()
    tags_str = " ".join(item.get("tags") or []).lower()
    if "lego" in title or "lego" in ptype:
        return True
    if any(t in tags_str for t in ["bf - lego", "lego đồ chơi lắp ghép", "uu dai lego", "lego mega sale"]):
        return True
    return False


def detect_lego_theme(title: str, tags: list) -> str:
    text = f"{title} {' '.join(tags)}".lower()
    mapping = [
        ("LEGO Technic", ["technic", "speed champions", "ferrari", "lamborghini", "bugatti", "f1", "mclaren", "porsche", "ducati", "bmw"]),
        ("LEGO City", ["lego city", "city"]),
        ("LEGO Ninjago", ["ninjago"]),
        ("LEGO Botanicals", ["botanical", "bó hoa", "chậu cây", "hoa lan", "bonsai", "hoa đào", "hoa hồng", "cúc họa mi", "hoa anh đào"]),
        ("LEGO Icons & Ideas", ["icons", "ideas", "architecture", "adults", "star wars", "harry potter"]),
        ("LEGO Friends & Disney", ["friends", "disney", "princess", "elsa", "ariel", "minnie"]),
        ("LEGO Minecraft", ["minecraft"]),
        ("LEGO Duplo & Classic", ["duplo", "classic", "preschool"]),
        ("LEGO Superheroes", ["superheroes", "spider-man", "batman", "hulk", "thor", "captain america"]),
    ]
    for theme_name, keywords in mapping:
        if any(kw in text for kw in keywords):
            return theme_name
    return "LEGO Khác"


def detect_age_group(title: str, tags: list, theme: str) -> str:
    t_str = f"{title} {' '.join(tags)}".lower()
    if any(k in t_str for k in ["0-12 tháng", "1-3 tuổi", "1.5+", "2+", "3+", "3-6 tuổi", "4-6 tuổi", "preschool", "duplo"]):
        return "1-6"
    if any(k in t_str for k in ["adults", "18+", "16+", "12 tuổi trở lên", "icons", "architecture", "botanical"]):
        return "12+"
    if theme in ["LEGO Botanicals", "LEGO Icons & Ideas"]:
        return "12+"
    return "6-11"


def detect_gender(title: str, tags: list, theme: str) -> str:
    t_str = f"{title} {' '.join(tags)}".lower()
    is_boy = any(k in t_str for k in ["be trai", "boy", "ninjago", "technic", "speed champions", "superheroes", "star wars", "minecraft"])
    is_girl = any(k in t_str for k in ["be gai", "girl", "friends", "disney", "princess", "botanical", "bó hoa", "túi xách"])
    if is_boy and not is_girl:
        return "boy"
    if is_girl and not is_boy:
        return "girl"
    if theme in ["LEGO Friends & Disney", "LEGO Botanicals"]:
        return "girl"
    if theme in ["LEGO Technic", "LEGO Ninjago", "LEGO Superheroes", "LEGO Minecraft"]:
        return "boy"
    return "unisex"


# ==============================================================================
# 3. THU THẬP DỮ LIỆU TỪ MYKINGDOM (CHỈ LẤY LEGO CÒN HÀNG)
# ==============================================================================
def fetch_all_lego_deals() -> list:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }
    raw_map = {}

    for handle, col_id in COLLECTIONS:
        page = 1
        while page <= 10:
            params = {
                "shop": SHOP_DOMAIN,
                "collection_scope": col_id,
                "page": page,
                "limit": 50,
                "sort": "best-selling",
                "product_available": "true",
            }
            try:
                resp = requests.get(BOOST_API_URL, params=params, headers=headers, timeout=20)
                if resp.status_code != 200:
                    break
                data = resp.json()
                products = data.get("products", [])
                if not products:
                    break
                for item in products:
                    pid = item.get("id")
                    if pid and pid not in raw_map:
                        raw_map[pid] = item
                if len(products) < 50:
                    break
                page += 1
                time.sleep(0.3)
            except Exception as e:
                print(f"[WARN] Lỗi collection {handle} trang {page}: {e}")
                break

    if len(raw_map) < 20:
        for p_idx in range(1, 6):
            try:
                r = requests.get(f"{BASE_SITE}/collections/lego/products.json?limit=250&page={p_idx}", headers=headers, timeout=20)
                if r.status_code == 200:
                    items = r.json().get("products", [])
                    if not items:
                        break
                    for it in items:
                        if it.get("id") not in raw_map:
                            raw_map[it["id"]] = it
            except Exception:
                break

    cleaned = []
    for pid, item in raw_map.items():
        if not is_lego_product(item):
            continue

        variants = item.get("variants") or []
        available = item.get("available", False)
        if variants:
            available = any(v.get("available", False) for v in variants)
        if not available:
            continue

        price = float(item.get("price_min") or (variants[0].get("price") if variants else 0) or 0)
        compare_price = float(item.get("compare_at_price_min") or (variants[0].get("compare_at_price") if variants else 0) or 0)
        if price <= 0:
            continue

        discount_pct = 0
        if compare_price > price:
            discount_pct = round((compare_price - price) / compare_price * 100)
        else:
            compare_price = 0

        sku = ""
        if variants and variants[0].get("sku"):
            sku = str(variants[0]["sku"]).strip()
        if not sku:
            m = re.search(r"\b(\d{4,6}(?:-LG)?)\b", item.get("title", ""))
            sku = m.group(1) if m else str(pid)[-5:]

        images = item.get("images") or []
        img_url = ""
        if isinstance(images, list) and images:
            first_img = images[0]
            img_url = first_img.get("src", "") if isinstance(first_img, dict) else str(first_img)
        elif isinstance(images, dict):
            img_url = next(iter(images.values()), "")
        if img_url.startswith("//"):
            img_url = "https:" + img_url

        tags = item.get("tags") or []
        title = item.get("title", "").strip()
        handle_slug = item.get("handle", "")
        product_url = f"{BASE_SITE}/products/{handle_slug}"
        affiliate_url = build_affiliate_url(product_url)
        theme = detect_lego_theme(title, tags)
        age_group = detect_age_group(title, tags, theme)
        gender = detect_gender(title, tags, theme)

        tags_lower = " ".join(tags).lower()
        promo_tags = []
        if "bf - lego" in tags_lower or "black" in tags_lower:
            promo_tags.append("🔥 Black Fire-Day")
        if "xmas" in tags_lower:
            promo_tags.append("🎄 LEGO Xmas")
        if "mua 1" in tags_lower or "tặng" in tags_lower or "uu dai mua kem" in tags_lower:
            promo_tags.append("🎁 Quà Tặng Kèm")
        if discount_pct >= 25:
            promo_tags.append(f"💥 Giảm Sốc {discount_pct}%")
        elif discount_pct > 0:
            promo_tags.append(f"🏷️ Giảm {discount_pct}%")
        if not promo_tags:
            promo_tags.append("⭐ LEGO Chính Hãng")

        cleaned.append({
            "id": pid,
            "sku": sku,
            "title": title,
            "theme": theme,
            "age_group": age_group,
            "gender": gender,
            "price": price,
            "compare_at_price": compare_price,
            "discount_pct": discount_pct,
            "available": True,
            "image_url": img_url,
            "product_url": product_url,
            "affiliate_url": affiliate_url,
            "promo_tags": promo_tags,
            "tags": tags,
        })

    cleaned.sort(key=lambda x: (x["discount_pct"], "🔥 Black Fire-Day" in x["promo_tags"], x["price"]), reverse=True)
    return cleaned


# ==============================================================================
# 4. RENDER GIAO DIỆN HTML/CSS/JS CHO BLOGGER (BANNER MỚI + LỌC TUỔI/GIỚI TÍNH)
# ==============================================================================
def render_blogger_html(products: list, updated_str: str) -> str:
    deep_sale_count = sum(1 for p in products if p["discount_pct"] >= 25)
    json_payload = json.dumps(products, ensure_ascii=False)

    html = f"""<!-- ====================================================================== -->
<!-- BẮT ĐẦU TRANG SĂN DEAL LEGO MYKINGDOM - GHIỀN LẮP GHÉP                  -->
<!-- ====================================================================== -->
<div id="myk-san-deal-root">
<style>
/* BLOGGER SOHO FULL WIDTH OVERRIDE */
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

#myk-san-deal-root {{
    --lego-red: #D11013;
    --lego-red-dark: #8F090C;
    --lego-yellow: #FFD500;
    --lego-yellow-light: #FFFBEB;
    --lego-blue: #0055BF;
    --bg-page: #F8FAFC;
    --text-dark: #0F172A;
    --text-muted: #64748B;
    --card-border: #E2E8F0;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background-color: var(--bg-page);
    color: var(--text-dark);
    padding-bottom: 48px;
    line-height: 1.5;
}}
#myk-san-deal-root * {{ box-sizing: border-box; }}

.myk-container {{
    max-width: 1240px;
    margin: 0 auto;
    padding: 0 16px;
}}

/* HERO BANNER LEGO BRICK PATTERN SANG TRỌNG */
.myk-hero {{
    background:
        radial-gradient(rgba(255, 255, 255, 0.08) 18%, transparent 19%) 0 0 / 28px 28px,
        radial-gradient(rgba(0, 0, 0, 0.14) 18%, transparent 19%) 14px 14px / 28px 28px,
        linear-gradient(135deg, #8F090C 0%, #D11013 52%, #B80D10 100%);
    color: #FFFFFF;
    padding: 44px 20px 48px;
    border-radius: 0 0 28px 28px;
    box-shadow: 0 14px 30px -8px rgba(176, 13, 16, 0.42);
    margin-bottom: 26px;
    position: relative;
    overflow: hidden;
    border-bottom: 5px solid var(--lego-yellow);
}}
.myk-hero::after {{
    content: "";
    position: absolute;
    inset: 0;
    background: radial-gradient(circle at 85% 20%, rgba(255, 213, 0, 0.22), transparent 45%);
    pointer-events: none;
}}
.myk-hero-content {{
    max-width: 860px;
    margin: 0 auto;
    text-align: center;
    position: relative;
    z-index: 2;
}}
.myk-badge-official {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: var(--lego-yellow);
    color: #7C080A;
    font-size: 12px;
    font-weight: 900;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    padding: 6px 16px;
    border-radius: 9999px;
    margin-bottom: 16px;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.22);
}}
.myk-hero-title {{
    font-size: 34px;
    font-weight: 900;
    margin: 0 0 12px 0;
    line-height: 1.22;
    letter-spacing: -0.5px;
    color: #FFFFFF;
    text-shadow: 0 3px 10px rgba(0, 0, 0, 0.28);
}}
.myk-hero-desc {{
    font-size: 15.5px;
    color: #FFF1F2;
    margin: 0 auto 20px auto;
    max-width: 650px;
    font-weight: 500;
}}
.myk-hero-meta {{
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 10px;
    margin-bottom: 24px;
}}
.myk-meta-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(15, 23, 42, 0.32);
    backdrop-filter: blur(6px);
    border: 1px solid rgba(255, 255, 255, 0.18);
    padding: 6px 14px;
    border-radius: 9999px;
    font-size: 13px;
    font-weight: 600;
    color: #FFFFFF;
}}
.myk-hero-cta {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    background: var(--lego-yellow);
    color: #7C080A !important;
    font-size: 16px;
    font-weight: 900;
    padding: 15px 30px;
    border-radius: 14px;
    text-decoration: none !important;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.28), inset 0 -3px 0 rgba(0, 0, 0, 0.15);
    transition: transform 0.2s, background-color 0.2s;
}}
.myk-hero-cta:hover {{
    transform: translateY(-2px);
    background: #FFE033;
}}
@media (max-width: 768px) {{
    .myk-hero {{ padding: 32px 16px 36px; border-radius: 0 0 20px 20px; }}
    .myk-hero-title {{ font-size: 24px; }}
    .myk-hero-desc {{ font-size: 14px; }}
}}

/* EVENT CARDS (3 CỘT - ĐÃ BỎ FREESHIP & HỎA TỐC) */
.myk-event-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
    margin-bottom: 24px;
}}
@media (max-width: 768px) {{
    .myk-event-grid {{ grid-template-columns: 1fr; }}
}}
.myk-event-card {{
    background: #FFFFFF;
    border-radius: 16px;
    border: 1px solid var(--card-border);
    padding: 18px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 4px 10px rgba(15, 23, 42, 0.04);
}}
.myk-event-badge {{
    display: inline-block;
    align-self: flex-start;
    padding: 4px 10px;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 800;
    margin-bottom: 8px;
}}
.myk-event-title {{
    font-size: 16px;
    font-weight: 800;
    margin: 0 0 6px 0;
}}
.myk-event-desc {{
    font-size: 13px;
    color: var(--text-muted);
    margin: 0 0 14px 0;
}}
.myk-coupon-box {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: var(--lego-yellow-light);
    border: 1.5px dashed #EAB308;
    border-radius: 10px;
    padding: 8px 12px;
}}
.myk-coupon-code {{
    font-weight: 900;
    color: #8A0B0E;
    font-size: 14px;
}}
.myk-coupon-btn {{
    background: var(--lego-red);
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
}}

/* BỘ LỌC TÌM KIẾM + ĐỘ TUỔI + GIỚI TÍNH + DÒNG LEGO */
.myk-filter-box {{
    background: #FFFFFF;
    border-radius: 18px;
    border: 1px solid var(--card-border);
    padding: 18px;
    margin-bottom: 20px;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
}}
.myk-search-row {{
    display: grid;
    grid-template-columns: 2fr 1fr 1fr 1.1fr;
    gap: 10px;
    margin-bottom: 14px;
}}
@media (max-width: 960px) {{
    .myk-search-row {{ grid-template-columns: 1fr 1fr; }}
}}
@media (max-width: 540px) {{
    .myk-search-row {{ grid-template-columns: 1fr; }}
}}
.myk-search-wrapper {{ position: relative; }}
.myk-search-input {{
    width: 100%;
    padding: 11px 14px 11px 38px;
    border: 1.5px solid #CBD5E1;
    border-radius: 12px;
    font-size: 13.5px;
    outline: none;
}}
.myk-search-input:focus {{ border-color: var(--lego-blue); }}
.myk-search-icon {{
    position: absolute;
    left: 13px;
    top: 50%;
    transform: translateY(-50%);
    color: #94A3B8;
}}
.myk-select {{
    width: 100%;
    padding: 11px 12px;
    border: 1.5px solid #CBD5E1;
    border-radius: 12px;
    font-size: 13.5px;
    font-weight: 700;
    color: var(--text-dark);
    background-color: #FFFFFF;
    cursor: pointer;
    outline: none;
}}
.myk-select:focus {{ border-color: var(--lego-blue); }}

.myk-tabs-wrapper {{
    display: flex;
    gap: 8px;
    overflow-x: auto;
    padding-bottom: 4px;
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
.myk-tab-btn:hover {{ background: #E2E8F0; color: #0F172A; }}
.myk-tab-btn.active {{
    background: var(--lego-red);
    color: #FFFFFF;
    border-color: var(--lego-red);
}}

.myk-count-bar {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 16px;
    font-size: 14px;
    color: var(--text-muted);
}}
.myk-count-badge {{ font-weight: 800; color: var(--lego-red); }}

/* GRID SẢN PHẨM */
.myk-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
}}
@media (max-width: 1100px) {{ .myk-grid {{ grid-template-columns: repeat(3, 1fr); }} }}
@media (max-width: 768px) {{ .myk-grid {{ grid-template-columns: repeat(2, 1fr); gap: 10px; }} }}

.myk-card {{
    background: #FFFFFF;
    border: 1px solid var(--card-border);
    border-radius: 16px;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.04);
    transition: transform 0.2s, box-shadow 0.2s;
}}
.myk-card:hover {{
    transform: translateY(-4px);
    box-shadow: 0 12px 20px -4px rgba(209, 16, 19, 0.14);
    border-color: #FCA5A5;
}}
.myk-card-thumb {{
    position: relative;
    width: 100%;
    padding-top: 100%;
    background: #FFFFFF;
}}
.myk-card-img {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
    padding: 12px;
}}
.myk-discount-tag {{
    position: absolute;
    top: 8px;
    right: 8px;
    background: var(--lego-red);
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 900;
    padding: 4px 8px;
    border-radius: 8px;
}}
.myk-theme-tag {{
    position: absolute;
    bottom: 8px;
    left: 8px;
    background: rgba(0, 85, 191, 0.92);
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 6px;
}}
.myk-card-body {{
    padding: 12px;
    display: flex;
    flex-direction: column;
    flex: 1;
}}
.myk-sku-row {{
    display: flex;
    justify-content: space-between;
    font-size: 11px;
    font-weight: 700;
    color: var(--lego-blue);
    margin-bottom: 4px;
}}
.myk-product-title {{
    font-size: 13.5px;
    font-weight: 700;
    color: var(--text-dark);
    margin: 0 0 8px 0;
    line-height: 1.35;
    height: 38px;
    overflow: hidden;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
}}
.myk-badge-list {{
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-bottom: 10px;
}}
.myk-mini-badge {{
    font-size: 10px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
    background: #FEE2E2;
    color: #991B1B;
}}
.myk-age-badge {{
    font-size: 10px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
    background: #EFF6FF;
    color: #1D4ED8;
}}
.myk-price-row {{ margin-top: auto; margin-bottom: 10px; }}
.myk-sale-price {{
    font-size: 17px;
    font-weight: 900;
    color: var(--lego-red);
}}
.myk-compare-price {{
    font-size: 12px;
    color: #94A3B8;
    text-decoration: line-through;
    margin-left: 6px;
}}
.myk-save-amount {{
    font-size: 11px;
    font-weight: 700;
    color: #16A34A;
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
    padding: 10px 12px;
    border-radius: 10px;
    transition: background-color 0.2s;
}}
.myk-cta-btn:hover {{ background: #B00D10; }}

.myk-load-more-wrap {{
    text-align: center;
    margin-top: 24px;
}}
.myk-load-more-btn {{
    background: #FFFFFF;
    color: var(--lego-red);
    border: 2px solid var(--lego-red);
    padding: 12px 28px;
    border-radius: 12px;
    font-size: 14px;
    font-weight: 800;
    cursor: pointer;
    transition: all 0.2s;
}}
.myk-load-more-btn:hover {{
    background: var(--lego-red);
    color: #FFFFFF;
}}

.myk-empty-state {{
    display: none;
    text-align: center;
    padding: 48px 20px;
    background: #FFFFFF;
    border-radius: 16px;
    border: 1px dashed #CBD5E1;
}}

/* FOOTER CAM KẾT (3 CỘT - ĐÃ BỎ FREESHIP & HỎA TỐC) */
.myk-footer-trust {{
    margin-top: 36px;
    background: #FFFFFF;
    border-radius: 16px;
    border: 1px solid var(--card-border);
    padding: 22px 18px;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
}}
@media (max-width: 768px) {{ .myk-footer-trust {{ grid-template-columns: 1fr; }} }}
.myk-trust-item {{ display: flex; align-items: center; gap: 12px; }}
.myk-trust-icon {{
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: #FEF3C7;
    color: #B00D10;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    flex-shrink: 0;
}}
.myk-trust-title {{ font-size: 13.5px; font-weight: 800; margin: 0; }}
.myk-trust-sub {{ font-size: 12px; color: var(--text-muted); margin: 2px 0 0 0; }}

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
    z-index: 999999;
    opacity: 0;
    transition: all 0.3s ease;
    display: flex;
    align-items: center;
    gap: 8px;
}}
.myk-toast.show {{ transform: translateX(-50%) translateY(0); opacity: 1; }}
</style>

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700;800;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">

<!-- HERO BANNER -->
<section class="myk-hero">
    <div class="myk-hero-content">
        <div class="myk-badge-official">
            <i class="fa-solid fa-cubes"></i> GHIỀN LẮP GHÉP × MYKINGDOM OFFICIAL
        </div>
        <h1 class="myk-hero-title">Săn Deal LEGO Chính Hãng Mykingdom</h1>
        <p class="myk-hero-desc">
            Tổng hợp 100% bộ lắp ráp LEGO chính hãng đang giảm giá sâu, Black Fire-Day và quà tặng độc quyền từ hệ thống Mykingdom Việt Nam.
        </p>
        <div class="myk-hero-meta">
            <span class="myk-meta-pill"><i class="fa-regular fa-clock"></i> Cập nhật: {updated_str}</span>
            <span class="myk-meta-pill"><i class="fa-solid fa-box-open"></i> {len(products)} bộ LEGO còn hàng</span>
            <span class="myk-meta-pill"><i class="fa-solid fa-fire"></i> {deep_sale_count} deal giảm ≥ 25%</span>
        </div>
        <div>
            <a href="{HOME_AFFILIATE_URL}" target="_blank" rel="nofollow noopener" class="myk-hero-cta">
                <i class="fa-solid fa-gift"></i> Khám Phá Toàn Bộ Gian Hàng LEGO <i class="fa-solid fa-arrow-right"></i>
            </a>
        </div>
    </div>
</section>

<div class="myk-container">
    <!-- EVENT & VOUCHER CARDS -->
    <div class="myk-event-grid">
        <div class="myk-event-card">
            <div>
                <span class="myk-event-badge" style="background:#FEE2E2; color:#991B1B;">🔥 DEAL SỐC LEGO</span>
                <h3 class="myk-event-title">Black Fire-Day LEGO</h3>
                <p class="myk-event-desc">Giảm sâu các dòng Technic, City, Ninjago, Botanicals, Icons chính hãng.</p>
            </div>
            <a href="{build_affiliate_url('https://www.mykingdom.com.vn/collections/bf-lego')}" target="_blank" rel="nofollow noopener" class="myk-cta-btn">
                Săn Deal Ngay <i class="fa-solid fa-arrow-right"></i>
            </a>
        </div>

        <div class="myk-event-card">
            <div>
                <span class="myk-event-badge" style="background:#DBEAFE; color:#1E40AF;">🧱 BỘ SƯU TẬP MỚI</span>
                <h3 class="myk-event-title">Tất Cả Dòng LEGO</h3>
                <p class="myk-event-desc">Đầy đủ các bộ từ Duplo cho bé nhỏ đến Technic & Icons cho người sưu tầm.</p>
            </div>
            <a href="{build_affiliate_url('https://www.mykingdom.com.vn/collections/lego')}" target="_blank" rel="nofollow noopener" class="myk-cta-btn" style="background:#0055BF;">
                Xem Bộ Sưu Tập <i class="fa-solid fa-arrow-right"></i>
            </a>
        </div>

        <div class="myk-event-card">
            <div>
                <span class="myk-event-badge" style="background:#FEF3C7; color:#92400E;">🎁 MÃ GIẢM 50K</span>
                <h3 class="myk-event-title">Voucher Độc Quyền</h3>
                <p class="myk-event-desc">Áp dụng giảm thêm 50.000đ cho đơn hàng LEGO từ 699K tại bước thanh toán.</p>
            </div>
            <div class="myk-coupon-box">
                <span class="myk-coupon-code">MYK50K</span>
                <button class="myk-coupon-btn" onclick="copyCouponCode('MYK50K')">
                    <i class="fa-regular fa-copy"></i> Sao chép
                </button>
            </div>
        </div>
    </div>

    <!-- BỘ LỌC TÌM KIẾM, ĐỘ TUỔI, GIỚI TÍNH & DÒNG LEGO -->
    <div class="myk-filter-box">
        <div class="myk-search-row">
            <div class="myk-search-wrapper">
                <i class="fa-solid fa-magnifying-glass myk-search-icon"></i>
                <input type="text" id="myk-search-input" class="myk-search-input" placeholder="Tìm tên hoặc mã LEGO (VD: 42151, Technic, Bó hoa)...">
            </div>

            <select id="myk-age-select" class="myk-select" onchange="applyFiltersAndSort(true)">
                <option value="all">🎂 Tất cả độ tuổi</option>
                <option value="1-6">👶 1 - 6 tuổi (Duplo / Classic)</option>
                <option value="6-11">🧒 6 - 11 tuổi (Thiếu nhi)</option>
                <option value="12+">🧑 12+ & Người lớn sưu tầm</option>
            </select>

            <select id="myk-gender-select" class="myk-select" onchange="applyFiltersAndSort(true)">
                <option value="all">👦👧 Tất cả giới tính</option>
                <option value="boy">👦 Bé trai</option>
                <option value="girl">👧 Bé gái</option>
                <option value="unisex">✨ Unisex (Cả hai)</option>
            </select>

            <select id="myk-sort-select" class="myk-select" onchange="applyFiltersAndSort(true)">
                <option value="discount-desc">🔥 Giảm % nhiều nhất</option>
                <option value="price-asc">💰 Giá: Thấp đến Cao</option>
                <option value="price-desc">💎 Giá: Cao đến Thấp</option>
                <option value="name-asc">🔤 Tên: A đến Z</option>
            </select>
        </div>

        <div class="myk-tabs-wrapper" id="myk-tabs">
            <button class="myk-tab-btn active" data-filter="all">Tất Cả LEGO</button>
            <button class="myk-tab-btn" data-filter="deep-sale">🔥 Giảm Sâu (≥25%)</button>
            <button class="myk-tab-btn" data-filter="black-friday">⚡ Black Fire-Day</button>
            <button class="myk-tab-btn" data-filter="technic">🏎️ Technic & Speed</button>
            <button class="myk-tab-btn" data-filter="city">🏙️ LEGO City</button>
            <button class="myk-tab-btn" data-filter="ninjago">🥷 Ninjago</button>
            <button class="myk-tab-btn" data-filter="botanicals">🌸 Botanicals</button>
            <button class="myk-tab-btn" data-filter="icons">🏛️ Icons & Ideas</button>
            <button class="myk-tab-btn" data-filter="friends">👭 Friends & Disney</button>
            <button class="myk-tab-btn" data-filter="duplo">🧱 Duplo & Classic</button>
            <button class="myk-tab-btn" data-filter="under-500k">💵 Dưới 500K</button>
        </div>
    </div>

    <div class="myk-count-bar">
        <div>Đang hiển thị: <span id="myk-shown-count" class="myk-count-badge">{len(products)}</span> bộ LEGO còn hàng</div>
        <div>Chỉ lọc 100% sản phẩm LEGO chính hãng</div>
    </div>

    <div class="myk-grid" id="myk-product-grid"></div>

    <div class="myk-load-more-wrap" id="myk-load-more-wrap" style="display:none;">
        <button class="myk-load-more-btn" onclick="loadMoreDeals()">
            Xem thêm bộ LEGO khác <i class="fa-solid fa-chevron-down"></i>
        </button>
    </div>

    <div class="myk-empty-state" id="myk-empty-state">
        <i class="fa-solid fa-cubes" style="font-size:44px; color:#CBD5E1; margin-bottom:12px;"></i>
        <h3 style="margin:0 0 8px 0; font-size:18px;">Không tìm thấy bộ LEGO nào khớp bộ lọc!</h3>
        <p style="color:#64748B; font-size:14px; margin:0 0 16px 0;">Hãy thử chọn lại độ tuổi, giới tính hoặc tìm trực tiếp trên Mykingdom.</p>
        <a href="{HOME_AFFILIATE_URL}" target="_blank" rel="nofollow noopener" class="myk-hero-cta" style="font-size:14px; padding:10px 20px;">
            Tìm Trên Mykingdom
        </a>
    </div>

    <!-- CAM KẾT CHÍNH HÃNG (3 CỘT) -->
    <div class="myk-footer-trust">
        <div class="myk-trust-item">
            <div class="myk-trust-icon"><i class="fa-solid fa-shield-halved"></i></div>
            <div>
                <p class="myk-trust-title">100% LEGO Chính Hãng</p>
                <p class="myk-trust-sub">Nhập khẩu chính ngạch bởi hệ thống Mykingdom</p>
            </div>
        </div>
        <div class="myk-trust-item">
            <div class="myk-trust-icon"><i class="fa-solid fa-tags"></i></div>
            <div>
                <p class="myk-trust-title">Cập Nhật Giá Tự Động</p>
                <p class="myk-trust-sub">Đồng bộ khuyến mãi thực tế 2 lần mỗi ngày</p>
            </div>
        </div>
        <div class="myk-trust-item">
            <div class="myk-trust-icon"><i class="fa-solid fa-rotate-left"></i></div>
            <div>
                <p class="myk-trust-title">Bảo Hành & Đổi Trả</p>
                <p class="myk-trust-sub">Hỗ trợ chính hãng toàn quốc qua Mykingdom</p>
            </div>
        </div>
    </div>
</div>

<div id="myk-toast" class="myk-toast">
    <i class="fa-solid fa-circle-check" style="color:#22C55E;"></i>
    <span id="myk-toast-text">Đã sao chép mã voucher thành công!</span>
</div>

<script>
const MYK_RAW_DEALS = {json_payload};
let currentTab = 'all';
let visibleLimit = 24;
let filteredList = [];

const AGE_LABELS = {{ '1-6': '1-6 tuổi', '6-11': '6-11 tuổi', '12+': '12+ / Người lớn' }};
const GENDER_LABELS = {{ 'boy': 'Bé trai', 'girl': 'Bé gái', 'unisex': 'Unisex' }};

function formatVND(num) {{
    return Math.round(num).toString().replace(/\\B(?=(\\d{{3}})+(?!\\d))/g, ".") + "đ";
}}

function copyCouponCode(code) {{
    navigator.clipboard.writeText(code).then(() => {{
        const toast = document.getElementById('myk-toast');
        document.getElementById('myk-toast-text').innerText = 'Đã sao chép mã ' + code + '!';
        toast.classList.add('show');
        setTimeout(() => toast.classList.remove('show'), 2500);
    }});
}}

function applyFiltersAndSort(resetLimit = true) {{
    if (resetLimit) visibleLimit = 24;
    const kw = document.getElementById('myk-search-input').value.trim().toLowerCase();
    const ageVal = document.getElementById('myk-age-select').value;
    const genderVal = document.getElementById('myk-gender-select').value;
    const sortVal = document.getElementById('myk-sort-select').value;

    filteredList = MYK_RAW_DEALS.filter(item => {{
        if (kw && !item.title.toLowerCase().includes(kw) && !item.sku.toLowerCase().includes(kw)) return false;
        if (ageVal !== 'all' && item.age_group !== ageVal) return false;
        if (genderVal !== 'all' && item.gender !== genderVal && item.gender !== 'unisex') return false;

        if (currentTab === 'deep-sale' && item.discount_pct < 25) return false;
        if (currentTab === 'black-friday' && !item.promo_tags.some(t => t.includes('Black Fire-Day'))) return false;
        if (currentTab === 'technic' && item.theme !== 'LEGO Technic') return false;
        if (currentTab === 'city' && item.theme !== 'LEGO City') return false;
        if (currentTab === 'ninjago' && item.theme !== 'LEGO Ninjago') return false;
        if (currentTab === 'botanicals' && item.theme !== 'LEGO Botanicals') return false;
        if (currentTab === 'icons' && item.theme !== 'LEGO Icons & Ideas') return false;
        if (currentTab === 'friends' && item.theme !== 'LEGO Friends & Disney') return false;
        if (currentTab === 'duplo' && item.theme !== 'LEGO Duplo & Classic') return false;
        if (currentTab === 'under-500k' && item.price >= 500000) return false;
        return true;
    }});

    filteredList.sort((a, b) => {{
        if (sortVal === 'discount-desc') return b.discount_pct - a.discount_pct || b.price - a.price;
        if (sortVal === 'price-asc') return a.price - b.price;
        if (sortVal === 'price-desc') return b.price - a.price;
        if (sortVal === 'name-asc') return a.title.localeCompare(b.title);
        return 0;
    }});

    renderGrid();
}}

function loadMoreDeals() {{
    visibleLimit += 24;
    renderGrid();
}}

function renderGrid() {{
    const grid = document.getElementById('myk-product-grid');
    const empty = document.getElementById('myk-empty-state');
    const loadWrap = document.getElementById('myk-load-more-wrap');
    document.getElementById('myk-shown-count').innerText = filteredList.length;

    if (filteredList.length === 0) {{
        grid.innerHTML = '';
        empty.style.display = 'block';
        loadWrap.style.display = 'none';
        return;
    }}
    empty.style.display = 'none';

    const slice = filteredList.slice(0, visibleLimit);
    loadWrap.style.display = filteredList.length > visibleLimit ? 'block' : 'none';

    grid.innerHTML = slice.map(p => {{
        const discountHtml = p.discount_pct > 0 ? `<span class="myk-discount-tag">-${{p.discount_pct}}%</span>` : '';
        const compareHtml = p.compare_at_price > p.price ? `<span class="myk-compare-price">${{formatVND(p.compare_at_price)}}</span>` : '';
        const saveHtml = p.compare_at_price > p.price ? `<div class="myk-save-amount">Tiết kiệm ${{formatVND(p.compare_at_price - p.price)}}</div>` : '';
        const badges = p.promo_tags.map(t => `<span class="myk-mini-badge">${{t}}</span>`).join('');
        const ageGenderBadge = `<span class="myk-age-badge">${{AGE_LABELS[p.age_group] || ''}} • ${{GENDER_LABELS[p.gender] || ''}}</span>`;

        return `
        <div class="myk-card">
            <a href="${{p.affiliate_url}}" target="_blank" rel="nofollow noopener" class="myk-card-thumb">
                <img src="${{p.image_url}}" alt="${{p.title}}" class="myk-card-img" loading="lazy">
                ${{discountHtml}}
                <span class="myk-theme-tag">${{p.theme}}</span>
            </a>
            <div class="myk-card-body">
                <div class="myk-sku-row">
                    <span>MÃ: ${{p.sku}}</span>
                    <span>CÒN HÀNG</span>
                </div>
                <h3 class="myk-product-title" title="${{p.title}}">${{p.title}}</h3>
                <div class="myk-badge-list">${{badges}}${{ageGenderBadge}}</div>
                <div class="myk-price-row">
                    <div>
                        <span class="myk-sale-price">${{formatVND(p.price)}}</span>
                        ${{compareHtml}}
                    </div>
                    ${{saveHtml}}
                </div>
                <a href="${{p.affiliate_url}}" target="_blank" rel="nofollow noopener" class="myk-cta-btn">
                    Mua Chính Hãng <i class="fa-solid fa-arrow-up-right-from-square"></i>
                </a>
            </div>
        </div>`;
    }}).join('');
}}

document.querySelectorAll('#myk-tabs .myk-tab-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
        document.querySelectorAll('#myk-tabs .myk-tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentTab = btn.getAttribute('data-filter');
        applyFiltersAndSort(true);
    }});
}});
document.getElementById('myk-search-input').addEventListener('input', () => applyFiltersAndSort(true));
applyFiltersAndSort(true);
</script>
</div>
"""
    return html


# ==============================================================================
# 5. ĐĂNG BLOGGER & BÁO CÁO TELEGRAM
# ==============================================================================
def publish_to_blogger(html_content: str) -> str:
    token_json_str = os.environ.get("BLOGGER_TOKEN_JSON", "").strip()
    if not token_json_str:
        local_token = os.path.join(os.path.dirname(__file__), "..", "token.json")
        if os.path.exists(local_token):
            with open(local_token, "r", encoding="utf-8") as f:
                token_json_str = f.read()

    if not token_json_str:
        print("[SKIP] Không tìm thấy BLOGGER_TOKEN_JSON, bỏ qua bước đẩy lên Blogger.")
        return ""

    info = json.loads(token_json_str)
    creds = Credentials.from_authorized_user_info(info, scopes=["https://www.googleapis.com/auth/blogger"])
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    service = build("blogger", "v3", credentials=creds)
    page = service.pages().get(blogId=MKD_BLOG_ID, pageId=MKD_PAGE_ID).execute()
    page["title"] = PAGE_TITLE
    page["content"] = html_content
    updated = service.pages().update(blogId=MKD_BLOG_ID, pageId=MKD_PAGE_ID, body=page).execute()
    return updated.get("url", "")


def send_telegram_report(products: list, page_url: str, updated_str: str) -> None:
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        print("[SKIP] Thiếu TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID.")
        return

    top5 = products[:5]
    lines = [
        f"🧱 <b>CẬP NHẬT DEAL LEGO MYKINGDOM</b>",
        f"🕒 Thời gian: <code>{updated_str}</code>",
        f"📦 Tổng số bộ LEGO còn hàng: <b>{len(products)}</b> bộ",
        f"🔥 Giảm sâu ≥ 25%: <b>{sum(1 for p in products if p['discount_pct'] >= 25)}</b> bộ",
        "",
        "🏆 <b>TOP 5 DEAL LEGO GIẢM MẠNH NHẤT:</b>",
    ]
    for idx, p in enumerate(top5, 1):
        lines.append(
            f"{idx}. <b>[{p['sku']}]</b> {p['title']}\n"
            f"   💰 <b>{int(p['price']):,}đ</b> (-{p['discount_pct']}%) | "
            f"<a href=\"{p['affiliate_url']}\">Xem deal</a>"
        )
    if page_url:
        lines.append(f"\n🌐 Xem trang tổng hợp: {page_url}")

    requests.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": "\n".join(lines),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=15,
    )


def main():
    now_vn = datetime.now(VN_TZ)
    updated_str = now_vn.strftime("%H:%M - %d/%m/%Y")
    print(f"=== BẮT ĐẦU ĐỒNG BỘ LEGO MYKINGDOM ({updated_str}) ===")

    products = fetch_all_lego_deals()
    print(f"[INFO] Thu thập được {len(products)} bộ LEGO chính hãng còn hàng.")
    if not products:
        raise RuntimeError("Không lấy được sản phẩm LEGO nào từ Mykingdom!")

    validate_affiliate_links(products)
    html_out = render_blogger_html(products, updated_str)

    out_dir = os.path.join(os.path.dirname(__file__), "..", "output")
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, "landing_san_deal_lego_mykingdom.html")
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html_out)
    print(f"[INFO] Đã xuất file HTML tại: {out_file}")

    page_url = publish_to_blogger(html_out)
    if page_url:
        print(f"[SUCCESS] Đã cập nhật Blogger: {page_url}")

    send_telegram_report(products, page_url, updated_str)
    print("=== HOÀN TẤT ===")


if __name__ == "__main__":
    main()
