from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import re
from typing import Any
from bs4 import BeautifulSoup
from dateutil import parser as date_parser
import requests

INVESTORGAIN_URL = "https://www.investorgain.com/report/ipo-gmp-live/331/"
IPOWATCH_URL = "https://ipowatch.in/ipo-grey-market-premium-latest-ipo-gmp/"
IPOMARKET_URL = "https://www.ipomarket.in/gmp"
IPOTRACK_URL = "https://ipotrack.in/ipo-gmp"
IPOINDEX_URL = "https://ipoindex.in/ipo-gmp/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.google.com/",
}


def fetch_html(url: str) -> tuple[str | None, str]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 200:
            return resp.text, "OK (200)"
        return None, f"HTTP {resp.status_code}"
    except requests.RequestException as exc:
        return None, str(exc)


def _clean_name_and_board(raw_name: str) -> tuple[str, str]:
    text = re.sub(r"\s+", " ", raw_name).strip()
    board = "SME" if re.search(r"\bsme\b", text, flags=re.IGNORECASE) else "Mainboard"

    cleaned = re.sub(r"\b(?:BSE|NSE)?\s*SME\b", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bIPO\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+[A-Z]$", "", cleaned.strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -|")
    return cleaned or text, board


def _normalize_key(name: str) -> str:
    s = name.lower()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(
        r"\b(limited|ltd|private|pvt|india|ipo|nse|bse|sme|technologies|technology|industries|enterprises)\b",
        " ",
        s,
    )
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_gmp_float(gmp_text: str) -> float | None:
    # Look for percentage inside parentheses e.g. "(4.65%)" or standalone "+19.77%"
    m_paren = re.search(r"\(\s*([+-]?\d+(?:\.\d+)?)\s*%\s*\)", gmp_text)
    if m_paren:
        return float(m_paren.group(1))
    m_pct = re.search(r"([+-]?\d+(?:\.\d+)?)\s*%", gmp_text)
    if m_pct:
        return float(m_pct.group(1))
    return None


def _parse_issue_size(size_cell: str) -> str:
    val = re.sub(r"\s+", " ", size_cell).strip()
    if not val or val in {"-", "—", "N/A", "NA"}:
        return "N/A"
    return val if val.startswith("₹") else f"₹{val}"


def _parse_close_date(date_cell: str, reference_date):
    raw = re.sub(r"\s+", " ", date_cell).strip()
    if not raw or raw in {"-", "—", "N/A", "TBA"}:
        return None
    try:
        parsed = date_parser.parse(f"{raw} {reference_date.year}", fuzzy=True).date()
        if parsed.month < reference_date.month - 1:
            parsed = parsed.replace(year=reference_date.year + 1)
        return parsed
    except (ValueError, TypeError):
        return None


def parse_investorgain(html: str, reference_date) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if not table:
        return []

    rows_out: list[dict[str, Any]] = []
    for tr in table.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(cells) < 9:
            continue

        clean_name, board = _clean_name_and_board(cells[0])
        gmp_val = _parse_gmp_float(cells[1])
        issue_size = _parse_issue_size(cells[5])
        close_date = _parse_close_date(cells[8], reference_date)

        if not clean_name or not close_date:
            continue

        rows_out.append(
            {
                "date": close_date,
                "name": clean_name,
                "norm_key": _normalize_key(clean_name),
                "board": board,
                "issue_size": issue_size,
                "gmp_samples": {"InvestorGain": gmp_val} if gmp_val is not None else {},
            }
        )
    return rows_out


def extract_secondary_gmp_map(html: str, source_name: str) -> dict[str, dict[str, Any]]:
    """
    Extracts {normalized_ipo_name: {"gmp": float | None, "size": str | None, "board": str | None}}
    from both HTML tables and card-style blocks on IPOWatch, IPOMarket, IPOTrack, and IPOIndex.
    """
    soup = BeautifulSoup(html, "html.parser")
    extracted: dict[str, dict[str, Any]] = {}

    # 1. Check all <table> rows first
    for table in soup.find_all("table"):
        headers = [th.get_text(" ", strip=True).lower() for th in table.find_all("th")]
        for tr in table.find_all("tr"):
            cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(cells) < 2:
                continue

            row_text = " | ".join(cells)
            raw_name = cells[0]
            if headers:
                for i, h in enumerate(headers[: len(cells)]):
                    if any(k in h for k in ["ipo", "company", "name"]) and cells[i]:
                        raw_name = cells[i]
                        break

            clean_name, board = _clean_name_and_board(raw_name)
            norm = _normalize_key(clean_name)
            if len(norm) < 3:
                continue

            gmp_val = None
            for c in cells[1:]:
                gmp_val = _parse_gmp_float(c)
                if gmp_val is not None:
                    break

            size_match = re.search(r"₹\s*[\d,]+(?:\.\d+)?\s*Cr", row_text, flags=re.IGNORECASE)
            size_val = size_match.group(0).replace(" ", "") if size_match else None

            if gmp_val is not None or size_val:
                extracted[norm] = {
                    "gmp": gmp_val,
                    "size": size_val,
                    "board": board if "sme" in row_text.lower() else None,
                }

    # 2. Check card/article/list containers (used by IPOMarket & IPOIndex)
    for block in soup.find_all(["article", "div", "li"]):
        text = block.get_text(" ", strip=True)
        # Skip huge wrapper divs or tiny labels
        if not (35 <= len(text) <= 450):
            continue
        if "%" not in text:
            continue

        gmp_val = _parse_gmp_float(text)
        if gmp_val is None:
            continue

        # Usually the company name sits in the first heading, bold tag, or anchor inside the card
        title_el = block.find(["h2", "h3", "h4", "strong", "a"])
        if not title_el:
            continue
        candidate_name = title_el.get_text(" ", strip=True)
        if len(candidate_name) < 4 or len(candidate_name) > 70:
            continue

        clean_name, board = _clean_name_and_board(candidate_name)
        norm = _normalize_key(clean_name)
        if len(norm) < 3 or norm in extracted:
            continue

        size_match = re.search(r"₹\s*[\d,]+(?:\.\d+)?\s*Cr", text, flags=re.IGNORECASE)
        size_val = size_match.group(0).replace(" ", "") if size_match else None

        extracted[norm] = {
            "gmp": gmp_val,
            "size": size_val,
            "board": board if "sme" in text.lower() else None,
        }

    return extracted


def _names_match(key_a: str, key_b: str) -> bool:
    if not key_a or not key_b:
        return False
    if key_a == key_b:
        return True
    # Match when first two significant words are identical (e.g. "shree balajee tapes...")
    words_a = key_a.split()
    words_b = key_b.split()
    if len(words_a) >= 2 and len(words_b) >= 2 and words_a[:2] == words_b[:2]:
        return True
    if len(words_a) == 1 and words_a[0] == words_b[0] and len(words_a[0]) >= 6:
        return True
    return False


def get_next_7_days_ipos(
    start_date: datetime | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    today = (start_date or datetime.now()).date()
    end_date = today + timedelta(days=7)

    sources = [
        ("InvestorGain", INVESTORGAIN_URL),
        ("IPOWatch", IPOWATCH_URL),
        ("IPOMarket", IPOMARKET_URL),
        ("IPOTrack", IPOTRACK_URL),
        ("IPOIndex", IPOINDEX_URL),
    ]

    notes: list[str] = []
    html_results: dict[str, tuple[str | None, str]] = {}

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {name: pool.submit(fetch_html, url) for name, url in sources}
        for name, fut in futures.items():
            html_results[name] = fut.result()

    ig_html, ig_status = html_results["InvestorGain"]
    if not ig_html:
        notes.append(f"InvestorGain: {ig_status}")
        return {}, notes

    base_rows = parse_investorgain(ig_html, today)
    notes.append(f"InvestorGain: {len(base_rows)} IPO rows parsed ({ig_status})")

    secondary_maps: dict[str, dict[str, dict[str, Any]]] = {}
    for name in ["IPOWatch", "IPOMarket", "IPOTrack", "IPOIndex"]:
        html, status = html_results[name]
        if html:
            parsed_map = extract_secondary_gmp_map(html, name)
            secondary_maps[name] = parsed_map
            notes.append(f"{name}: {len(parsed_map)} IPO entries extracted ({status})")
        else:
            notes.append(f"{name}: skipped ({status})")

    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for item in base_rows:
        if not (today <= item["date"] <= end_date):
            continue

        # Merge GMP % and missing issue size from secondary sources
        for sec_name, sec_map in secondary_maps.items():
            for sec_key, sec_data in sec_map.items():
                if _names_match(item["norm_key"], sec_key):
                    if sec_data.get("gmp") is not None:
                        item["gmp_samples"][sec_name] = sec_data["gmp"]
                    if item["issue_size"] == "N/A" and sec_data.get("size"):
                        item["issue_size"] = sec_data["size"]
                    if sec_data.get("board") == "SME":
                        item["board"] = "SME"
                    break

        samples: dict[str, float] = item["gmp_samples"]
        if samples:
            avg_val = sum(samples.values()) / len(samples)
            item["gmp_pct"] = f"{avg_val:.2f}%"
            item["gmp_breakdown"] = ", ".join(f"{k}: {v:.2f}%" for k, v in samples.items())
            item["source_count"] = len(samples)
        else:
            item["gmp_pct"] = "N/A"
            item["gmp_breakdown"] = "No numeric GMP available"
            item["source_count"] = 0

        key = (item["date"].isoformat(), item["norm_key"] or item["name"].lower())
        if key not in deduped:
            deduped[key] = item

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in sorted(deduped.values(), key=lambda x: (x["date"], x["name"])):
        d_str = item["date"].strftime("%Y-%m-%d (%a)")
        grouped.setdefault(d_str, []).append(item)

    return grouped, notes


def format_vertical_text(grouped: dict[str, list[dict[str, Any]]]) -> str:
    if not grouped:
        return "No IPOs closing in the next 7 days."
    blocks: list[str] = []
    for date_label, items in grouped.items():
        lines = [f"Close Date: {date_label}"]
        for it in items:
            avg_tag = f" (avg of {it['source_count']})" if it["source_count"] > 1 else ""
            lines.append(
                f"  - {it['name']} ({it['board']}) | Size: {it['issue_size']} | GMP: {it['gmp_pct']}{avg_tag}"
            )
        blocks.append("\n".join(lines))
    return "\n\n\n".join(blocks)
