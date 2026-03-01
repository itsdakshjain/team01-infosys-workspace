"""
DealHunt Comparison Agent
==========================

API strategy (per platform):
  Amazon          → SerpAPI  (engine=amazon, amazon_domain=amazon.in)
  Flipkart        → scrape.do  (JS-rendered search page)
  Croma           → Tavily  (site:croma.com)
  Reliance Digital→ Tavily  (site:reliancedigital.in)
  Myntra          → Tavily  (site:myntra.com)

All five searches run in parallel via ThreadPoolExecutor → low latency.
URL / text / image input all supported.
"""

import re
import json
import logging
import os
from dataclasses import dataclass, asdict
from typing import Optional
from urllib.parse import urlparse, urlencode, quote
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from bs4 import BeautifulSoup
from difflib import SequenceMatcher
from dotenv import load_dotenv

load_dotenv()

SCRAPE_DO_KEY = os.getenv("SCRAPE_DO_API_KEY", "")
SERPAPI_KEY   = os.getenv("SERPAPI_API_KEY", "")
TAVILY_KEY    = os.getenv("TAVILY_API_KEY", "")

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


@dataclass
class ProductResult:
    source:         str = ""  
    platform_label: str = ""
    product_name:   str = ""
    price:          Optional[float] = None
    price_str:      str = "N/A"
    delivery_date:  str = "N/A"
    availability:   str = "Unknown"
    seller:         str = ""
    seller_website: str = ""
    rating:         Optional[float] = None
    review_count:   Optional[int]   = None
    image_url:      str = ""
    url:            str = ""
    match_score:    float = 0.0



def _scraped(url: str, render_js: bool = True) -> Optional[BeautifulSoup]:
    """Fetch URL via scrape.do. Returns BeautifulSoup or None."""
    if not SCRAPE_DO_KEY:
        logger.error("SCRAPE_DO_API_KEY not set")
        return None
    try:
        params = {
            "token":   SCRAPE_DO_KEY,
            "url":     url,
            "render":  "true" if render_js else "false",
            "super":   "true",
            "geoCode": "in",
        }
        resp = requests.get(
            f"https://api.scrape.do?{urlencode(params)}",
            timeout=60
        )
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except Exception as e:
        logger.warning(f"scrape.do error for {url}: {e}")
        return None


def _serpapi(params: dict) -> dict:
    """Generic SerpAPI call. Returns result dict or {}."""
    if not SERPAPI_KEY:
        logger.warning("SERPAPI_API_KEY not set")
        return {}
    try:
        base = dict(api_key=SERPAPI_KEY, **params)
        resp = requests.get("https://serpapi.com/search", params=base, timeout=20)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning(f"SerpAPI error: {e}")
        return {}


def _tavily(query: str, domains: list[str] | None = None,
            max_results: int = 6) -> list[dict]:
    """
    Tavily search. Returns list of {title, url, content, score}.
    Pass `domains` to restrict to specific sites (e.g. ["croma.com"]).
    """
    if not TAVILY_KEY:
        logger.warning("TAVILY_API_KEY not set")
        return []
    try:
        body = {
            "api_key":      TAVILY_KEY,
            "query":        query,
            "search_depth": "basic",
            "max_results":  max_results,
        }
        if domains:
            body["include_domains"] = domains
        resp = requests.post("https://api.tavily.com/search", json=body, timeout=15)
        resp.raise_for_status()
        return resp.json().get("results", [])
    except Exception as e:
        logger.warning(f"Tavily error for '{query}': {e}")
        return []




KNOWN_BRANDS = [
    "Samsung", "Apple", "OnePlus", "Xiaomi", "Redmi", "Realme", "OPPO", "Vivo",
    "Nokia", "Motorola", "Sony", "LG", "Lenovo", "HP", "Dell", "Asus", "Acer",
    "Bosch", "Philips", "Havells", "Dyson", "JBL", "Bose", "Boat", "Noise",
    "Nike", "Adidas", "Puma", "Google", "Microsoft", "HMD", "iQOO", "Nothing",
    "Whirlpool", "Voltas", "Panasonic", "Hitachi", "TCL", "Hisense", "Logitech",
    "Titan", "Fossil", "Garmin", "Fitbit", "AMD", "Intel", "Nvidia",
]


def infer_brand(text: str) -> str:
    for b in KNOWN_BRANDS:
        if b.lower() in text.lower():
            return b
    parts = text.split()
    return parts[0] if parts else ""


def infer_category(text: str) -> str:
    t = text.lower()
    for cat, kws in {
        "smartphone":  ["iphone", "galaxy", "oneplus", "pixel", "smartphone", "mobile", "phone"],
        "laptop":      ["laptop", "macbook", "thinkpad", "notebook"],
        "tablet":      ["ipad", "tablet"],
        "headphones":  ["headphone", "earphone", "airpods", "earbuds", "tws", "neckband", "buds"],
        "tv":          ["television", "smart tv", "qled", "oled", " tv "],
        "appliance":   ["washing machine", "refrigerator", "fridge", "air conditioner", " ac "],
        "camera":      ["camera", "dslr", "mirrorless", "gopro"],
        "smartwatch":  ["watch", "smartwatch", "fitbit", "band"],
        "beauty":      ["makeup", "lipstick", "perfume", "cream", "lotion", "serum", "trimmer", "shaver"],
        "fashion":     ["shirt", "t-shirt", "jeans", "shoes", "sneakers", "dress", "jacket", "kurta", "saree"],
    }.items():
        if any(kw in t for kw in kws):
            return cat
    return "unknown"


def extract_attributes(text: str) -> list:
    attrs = []
    attrs += re.findall(r'\b(\d+\s*(?:GB|TB|MB))\b', text, re.IGNORECASE)
    attrs += re.findall(r'\b(\d+\s*GB\s*RAM)\b', text, re.IGNORECASE)
    colors = re.findall(
        r'\b(Black|White|Blue|Red|Green|Gold|Silver|Gray|Grey|Purple|Pink|'
        r'Midnight|Starlight|Titanium|Graphite|Lavender|Yellow|Orange)\b',
        text, re.IGNORECASE
    )
    attrs += colors
    return list(dict.fromkeys(attrs))


def _parse_inr(text: str) -> Optional[float]:
    """Extract a numeric price from a string like '₹1,29,990' or 'Rs. 12999'."""
    clean = re.sub(r'[^\d.]', '', text.replace(',', ''))
    try:
        v = float(clean)
        return v if v > 0 else None
    except ValueError:
        return None


def _make_price_str(price: Optional[float]) -> str:
    if price is None:
        return "N/A"
    return f"₹{int(price):,}"


def score_result(r: ProductResult, brand: str, query: str, attrs: list) -> float:
    """0–1 relevance score based on brand, model keywords, attributes."""
    title = r.product_name.lower()
    b = brand.lower()
    brand_hit = 1.0 if b in title else SequenceMatcher(None, b, title[:max(1, len(b))]).ratio()
    kws = [w for w in query.lower().split() if len(w) > 2]
    model_score = (sum(1 for k in kws if k in title) / len(kws)) if kws else 0.5
    attr_score  = (sum(1 for a in attrs if a.lower() in title) / len(attrs)) if attrs else 0.5
    return round(brand_hit * 0.35 + model_score * 0.40 + attr_score * 0.25, 3)



def search_amazon(query: str) -> list[ProductResult]:
    """
    Uses SerpAPI's Amazon engine to get product listings from amazon.in.
    Falls back to Google Shopping (site:amazon.in) if Amazon engine unavailable.
    """
    logger.info(f"[Amazon/SerpAPI] query: {query}")
    results = []

    data = _serpapi({
        "engine":        "amazon",
        "amazon_domain": "amazon.in",
        "k":             query,
        "type":          "search",
    })

    items = data.get("organic_results") or data.get("results") or []

    # Fallback: Google Shopping filtered to amazon.in
    if not items:
        logger.info("[Amazon] falling back to Google Shopping")
        data = _serpapi({
            "engine": "google_shopping",
            "q":      f"{query} site:amazon.in",
            "gl":     "in",
            "hl":     "en",
            "num":    "10",
        })
        items = data.get("shopping_results", [])
        for item in items:
            price = _parse_inr(item.get("price", ""))
            r = ProductResult(
                source="amazon",
                platform_label="Amazon India",
                product_name=item.get("title", ""),
                price=price,
                price_str=_make_price_str(price) if price else item.get("price", "N/A"),
                availability="In Stock" if price else "Unknown",
                seller=item.get("source", "Amazon"),
                seller_website="https://www.amazon.in",
                rating=float(item["rating"]) if item.get("rating") else None,
                review_count=int(item["reviews"]) if item.get("reviews") else None,
                image_url=item.get("thumbnail", ""),
                url=item.get("link", ""),
            )
            results.append(r)
        return results

    for item in items[:8]:
        price_raw = (
            item.get("price")
            or (item.get("prices") or [{}])[0].get("raw")
            or ""
        )
        price = _parse_inr(str(price_raw))
        rating_raw = item.get("rating")
        rating = float(rating_raw) if rating_raw else None
        rc_raw = item.get("reviews")
        try:
            rc = int(str(rc_raw).replace(",", "")) if rc_raw else None
        except (ValueError, TypeError):
            rc = None

        link = item.get("url") or item.get("link") or ""
        if link and not link.startswith("http"):
            link = "https://www.amazon.in" + link

        r = ProductResult(
            source="amazon",
            platform_label="Amazon India",
            product_name=item.get("title", ""),
            price=price,
            price_str=_make_price_str(price) if price else "Check Price",
            availability="In Stock" if price else "Unknown",
            seller=item.get("seller_name", "Amazon"),
            seller_website="https://www.amazon.in",
            rating=rating,
            review_count=rc,
            image_url=item.get("thumbnail", ""),
            url=link,
        )
        results.append(r)
    return results




def search_flipkart(query: str) -> list[ProductResult]:
    """Scrapes Flipkart search via scrape.do (JS-rendered)."""
    logger.info(f"[Flipkart/scrape.do] query: {query}")
    url = f"https://www.flipkart.com/search?q={quote(query)}&otracker=search"
    soup = _scraped(url, render_js=True)
    if not soup:
        return []

    results = []
    # Flipkart uses multiple card class patterns across layouts
    cards = (
        soup.select("div[data-id]")
        or soup.select("div._1AtVbE")
        or soup.select("div._2kHMtA")
        or soup.select("div.tUxRFH")
    )

    for card in cards[:10]:
        try:
            name_tag = (
                card.select_one("div.KzDlHZ") or
                card.select_one("div._4rR01T") or
                card.select_one("a.IRpwTa") or
                card.select_one("a.s1Q9rs") or
                card.select_one("[class*='title']")
            )
            name = name_tag.get_text(strip=True) if name_tag else ""
            if not name:
                continue

            link_tag = card.select_one("a[href*='/p/']")
            link = ("https://www.flipkart.com" + link_tag["href"]) if link_tag else ""

            price_tag = (
                card.select_one("div._30jeq3") or
                card.select_one("div.Nx9bqj") or
                card.select_one("[class*='price']")
            )
            price = _parse_inr(price_tag.get_text()) if price_tag else None

            rating_tag = (
                card.select_one("div._3LWZlK") or
                card.select_one("div.XQDdHH") or
                card.select_one("[class*='rating']")
            )
            rating = None
            if rating_tag:
                try:
                    rating = float(rating_tag.get_text(strip=True))
                except ValueError:
                    pass

            img_tag = card.select_one("img._396cs4") or card.select_one("img._2r_T1I") or card.select_one("img")
            img = img_tag.get("src", "") if img_tag else ""

            results.append(ProductResult(
                source="flipkart",
                platform_label="Flipkart",
                product_name=name,
                price=price,
                price_str=_make_price_str(price),
                availability="In Stock" if price else "Unknown",
                seller="Flipkart",
                seller_website="https://www.flipkart.com",
                rating=rating,
                image_url=img,
                url=link,
            ))
        except Exception as e:
            logger.debug(f"Flipkart card parse error: {e}")
            continue

    return results



def _tavily_to_results(items: list[dict], source: str, label: str,
                       site_url: str) -> list[ProductResult]:
    """Convert Tavily search results into ProductResult objects."""
    results = []
    for item in items:
        title   = item.get("title", "")
        url     = item.get("url", "")
        snippet = item.get("content", "")

        # Try to extract price from snippet
        price = None
        m = re.search(r'[₹Rs\.]\s*([\d,]+)', snippet)
        if m:
            price = _parse_inr(m.group(1))

        # Extract rating from snippet
        rating = None
        m2 = re.search(r'(\d+\.?\d*)\s*(?:out of\s*5|/5|stars?)', snippet, re.IGNORECASE)
        if m2:
            try:
                rating = float(m2.group(1))
            except ValueError:
                pass

        results.append(ProductResult(
            source=source,
            platform_label=label,
            product_name=title,
            price=price,
            price_str=_make_price_str(price),
            availability="In Stock" if price else "Unknown",
            seller=label,
            seller_website=site_url,
            rating=rating,
            url=url,
        ))
    return results


def search_croma(query: str) -> list[ProductResult]:
    logger.info(f"[Croma/Tavily] query: {query}")
    items = _tavily(query, domains=["croma.com"])
    return _tavily_to_results(items, "croma", "Croma", "https://www.croma.com")


def search_reliance(query: str) -> list[ProductResult]:
    logger.info(f"[Reliance Digital/Tavily] query: {query}")
    items = _tavily(query, domains=["reliancedigital.in"])
    return _tavily_to_results(items, "reliancedigital", "Reliance Digital",
                              "https://www.reliancedigital.in")


def search_myntra(query: str) -> list[ProductResult]:
    logger.info(f"[Myntra/Tavily] query: {query}")
    items = _tavily(query, domains=["myntra.com"])
    return _tavily_to_results(items, "myntra", "Myntra", "https://www.myntra.com")


def scrape_source_url(url: str) -> Optional[ProductResult]:
    """Scrape a product page the user pasted. Returns a single ProductResult."""
    domain = urlparse(url).netloc.lower()
    soup = _scraped(url, render_js=True)
    if not soup:
        return None

    if "amazon" in domain:
        return _parse_amazon_product(soup, url)
    elif "flipkart" in domain:
        return _parse_flipkart_product(soup, url)
    else:
        return _parse_generic_product(soup, url, domain)


def _parse_amazon_product(soup: BeautifulSoup, url: str) -> ProductResult:
    name = (soup.find(id="productTitle") or BeautifulSoup("", "html.parser").new_tag("x"))
    name = name.get_text(strip=True) if hasattr(name, "get_text") else ""

    price = None
    whole = soup.find("span", class_="a-price-whole")
    frac  = soup.find("span", class_="a-price-fraction")
    if whole:
        price_raw = whole.get_text(strip=True).replace(",", "").replace(".", "")
        frac_raw  = frac.get_text(strip=True) if frac else "00"
        price = _parse_inr(f"{price_raw}.{frac_raw}")

    rt = soup.find("span", {"data-hook": "rating-out-of-text"}) or soup.find("span", class_="a-icon-alt")
    rating = None
    if rt:
        m = re.search(r"([\d.]+)", rt.get_text())
        rating = float(m.group(1)) if m else None

    rc_tag = soup.find(id="acrCustomerReviewText")
    review_count = None
    if rc_tag:
        rc = re.sub(r"[^\d]", "", rc_tag.get_text())
        review_count = int(rc) if rc else None

    delivery = "N/A"
    for sel in ["#mir-layout-DELIVERY_BLOCK", "#deliveryMessageMirId"]:
        dt = soup.select_one(sel)
        if dt:
            delivery = dt.get_text(strip=True)
            break

    avail_tag = soup.find(id="availability")
    avail = avail_tag.get_text(strip=True) if avail_tag else "In Stock"

    seller_tag = soup.find(id="sellerProfileTriggerId")
    seller = seller_tag.get_text(strip=True) if seller_tag else "Amazon"

    img_tag = soup.select_one("#landingImage, #imgBlkFront")
    img = img_tag.get("src", "") if img_tag else ""

    return ProductResult(
        source="amazon", platform_label="Amazon India",
        product_name=name, price=price, price_str=_make_price_str(price),
        delivery_date=delivery, availability=avail,
        seller=seller, seller_website="https://www.amazon.in",
        rating=rating, review_count=review_count,
        image_url=img, url=url, match_score=1.0,
    )


def _parse_flipkart_product(soup: BeautifulSoup, url: str) -> ProductResult:
    name_tag = (soup.select_one("span.B_NuCI") or
                soup.select_one("h1.yhB1nd") or soup.find("h1"))
    name = name_tag.get_text(strip=True) if name_tag else ""

    price_tag = soup.select_one("div._30jeq3") or soup.select_one("div.Nx9bqj")
    price = _parse_inr(price_tag.get_text()) if price_tag else None

    rating_tag = soup.select_one("div._3LWZlK") or soup.select_one("div.XQDdHH")
    rating = None
    if rating_tag:
        try:
            rating = float(rating_tag.get_text(strip=True))
        except ValueError:
            pass

    delivery_tag = soup.select_one("div._3XINqE") or soup.select_one("div.aMaAEs")
    delivery = delivery_tag.get_text(strip=True) if delivery_tag else "N/A"

    seller_tag = soup.select_one("div#sellerName") or soup.select_one("div._3g0xZe")
    seller = seller_tag.get_text(strip=True) if seller_tag else "Flipkart"

    img_tag = soup.select_one("img._396cs4") or soup.select_one("img._2r_T1I")
    img = img_tag.get("src", "") if img_tag else ""

    return ProductResult(
        source="flipkart", platform_label="Flipkart",
        product_name=name, price=price, price_str=_make_price_str(price),
        delivery_date=delivery, availability="In Stock" if price else "Unknown",
        seller=seller, seller_website="https://www.flipkart.com",
        rating=rating, image_url=img, url=url, match_score=1.0,
    )


def _parse_generic_product(soup: BeautifulSoup, url: str, domain: str) -> ProductResult:
    name_tag = soup.find("h1") or soup.find("title")
    name = name_tag.get_text(strip=True) if name_tag else ""
    price = None
    for tag in soup.find_all(string=re.compile(r'[₹]\s*[\d,]+')):
        m = re.search(r'[₹]\s*([\d,]+)', str(tag))
        if m:
            price = _parse_inr(m.group(1))
            break
    return ProductResult(
        source=domain.replace("www.", ""),
        platform_label=domain.replace("www.", "").split(".")[0].title(),
        product_name=name, price=price, price_str=_make_price_str(price),
        availability="In Stock" if price else "Unknown",
        seller=domain, seller_website=f"https://{urlparse(url).netloc}",
        url=url, match_score=1.0,
    )




def run_search(
    user_input: str,
    has_image: bool = False,
    min_score: float = 0.25,
) -> dict:
    """
    Main entry point. Returns:
    {
        "query":            str,
        "product_identity": {brand, category, attributes},
        "results": {
            "amazon":          [ProductResult dicts ...],
            "flipkart":        [...],
            "croma":           [...],
            "reliancedigital": [...],
            "myntra":          [...],
        },
        "total_results": int,
    }
    """
    # Classify input 
    parsed = urlparse(user_input.strip())
    is_url = parsed.scheme in ("http", "https") and bool(parsed.netloc)

    source_result: Optional[ProductResult] = None
    source_domain: str = ""

    if is_url:
        logger.info(f"Input is URL: {user_input}")
        source_result = scrape_source_url(user_input)
        source_domain = parsed.netloc.lower()
        seed_text = source_result.product_name if (source_result and source_result.product_name) else user_input
    else:
        seed_text = user_input

    #  Build identity 
    brand   = infer_brand(seed_text)
    attrs   = extract_attributes(seed_text)
    category = infer_category(seed_text)

    # Build clean search query
    model = seed_text.replace(brand, "").strip()
    attr_str = " ".join(attrs[:2])
    query = f"{brand} {model} {attr_str}".strip()
    if not query:
        query = seed_text

    logger.info(f"Search query: '{query}' | Brand: '{brand}' | Attrs: {attrs}")

    product_identity = {
        "brand":      brand,
        "query":      query,
        "category":   category,
        "attributes": attrs,
    }
    # ── Step 3: Parallel search across all platforms ──────────────────────────
    tasks = {}
    skip_amazon   = "amazon"   in source_domain
    skip_flipkart = "flipkart" in source_domain

    valid_myntra = category in ["smartwatch", "headphones", "beauty", "fashion", "unknown"]
    valid_electronics = category in ["smartphone", "laptop", "tablet", "tv", "appliance", "camera", "smartwatch", "headphones", "unknown"]

    with ThreadPoolExecutor(max_workers=5) as pool:
        if not skip_amazon:
            tasks["amazon"]          = pool.submit(search_amazon,   query)
        if not skip_flipkart:
            tasks["flipkart"]        = pool.submit(search_flipkart,  query)
        
        if valid_electronics:
            tasks["croma"]               = pool.submit(search_croma,     query)
            tasks["reliancedigital"]     = pool.submit(search_reliance,  query)
            
        if valid_myntra:
            tasks["myntra"]              = pool.submit(search_myntra,    query)

    raw = {k: [] for k in ["amazon", "flipkart", "croma", "reliancedigital", "myntra"]}

    # Inject source URL result first
    if source_result:
        bucket = "amazon" if "amazon" in source_domain else \
                 "flipkart" if "flipkart" in source_domain else "amazon"
        raw[bucket].insert(0, source_result)

    # Collect futures
    for key, future in tasks.items():
        try:
            raw[key] = future.result(timeout=65)
        except Exception as e:
            logger.warning(f"Search failed for {key}: {e}")
            raw[key] = []

    results = {}
    total = 0
    for key, items in raw.items():
        for r in items:
            if r.match_score == 0.0:    
                r.match_score = score_result(r, brand, query, attrs)
        filtered = [r for r in items if r.match_score >= min_score]
        filtered.sort(key=lambda r: (r.price is None, r.price or 0))
        results[key] = [asdict(r) for r in filtered]
        total += len(filtered)

    return {
        "query":            query,
        "product_identity": product_identity,
        "results":          results,
        "total_results":    total,
    }


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python agent.py '<product name or URL>'")
        sys.exit(1)

    out = run_search(sys.argv[1])
    print(json.dumps(out, indent=2, ensure_ascii=False))
