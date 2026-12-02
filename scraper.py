from datetime import datetime, timedelta
from typing import Any
from bs4 import BeautifulSoup
from dateutil import parser as date_parser
import requests

INVESTORGAIN_URL = "https://www.investorgain.com/report/ipo-gmp-live/331/"
IPOPREMIUM_URL = "https://www.ipopremium.in/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def fetch_html(url: str) -> str | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        return resp.text
    except requests.RequestException:
        return None


def parse_table_rows(html: str, source_name: str) -> list[dict[str, Any]]:
    """
    Adapt header matching here after inspecting live table headers on each site.
    Expected normalized keys: date, name, board, issue_size, gmp_pct, source
    """
    soup = BeautifulSoup(html, "html.parser")
    rows_out: list[dict[str, Any]] = []

    for table in soup.find_all("table"):
        headers = [th.get_text(" ", strip=True).lower() for th in table.find_all("th")]
        if not headers:
            continue

        for tr in table.find_all("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            if len(cells) < 3:
                continue

            row_map = {headers[i]: cells[i] for i in range(min(len(headers), len(cells)))}
            raw_name = (
                row_map.get("ipo")
                or row_map.get("ipo name")
                or row_map.get("company")
                or cells[0]
            )
            raw_board = row_map.get("type") or row_map.get("board") or ""
            board = "SME" if "sme" in f"{raw_name} {raw_board}".lower() else "Mainboard"

            issue_size = (
                row_map.get("issue size")
                or row_map.get("size")
                or row_map.get("ipo size")
                or "N/A"
            )
            gmp_pct = (
                row_map.get("gmp (%)")
                or row_map.get("gmp")
                or row_map.get("est. listing")
                or "N/A"
            )
            raw_date = (
                row_map.get("open date")
                or row_map.get("date")
                or row_map.get("listing date")
                or ""
            )

            parsed_date = None
            if raw_date:
                try:
                    parsed_date = date_parser.parse(raw_date, fuzzy=True).date()
                except (ValueError, TypeError):
                    parsed_date = None

            if raw_name and parsed_date:
                rows_out.append(
                    {
                        "date": parsed_date,
                        "name": raw_name.strip(),
                        "board": board,
                        "issue_size": issue_size.strip(),
                        "gmp_pct": gmp_pct.strip(),
                        "source": source_name,
                    }
                )
    return rows_out


def get_next_7_days_ipos(start_date: datetime | None = None) -> dict[str, list[dict[str, Any]]]:
    today = (start_date or datetime.now()).date()
    end_date = today + timedelta(days=7)

    combined: list[dict[str, Any]] = []
    for url, label in [(INVESTORGAIN_URL, "InvestorGain"), (IPOPREMIUM_URL, "IPOPremium")]:
        html = fetch_html(url)
        if html:
            combined.extend(parse_table_rows(html, label))

    # Deduplicate by (date, normalized name)
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for item in combined:
        if today <= item["date"] <= end_date:
            key = (item["date"].isoformat(), item["name"].lower())
            if key not in deduped:
                deduped[key] = item
            else:
                # Fill missing fields from secondary source
                existing = deduped[key]
                if existing["issue_size"] == "N/A" and item["issue_size"] != "N/A":
                    existing["issue_size"] = item["issue_size"]
                if existing["gmp_pct"] == "N/A" and item["gmp_pct"] != "N/A":
                    existing["gmp_pct"] = item["gmp_pct"]
                existing["source"] = f"{existing['source']} + {item['source']}"

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in sorted(deduped.values(), key=lambda x: (x["date"], x["name"])):
        d_str = item["date"].strftime("%Y-%m-%d (%a)")
        grouped.setdefault(d_str, []).append(item)

    return grouped


def format_vertical_text(grouped: dict[str, list[dict[str, Any]]]) -> str:
    if not grouped:
        return "No IPOs found in the next 7 days."
    lines: list[str] = []
    for date_label, items in grouped.items():
        lines.append(date_label)
        for it in items:
            lines.append(
                f"  - {it['name']} ({it['board']}) | Size: {it['issue_size']} | GMP: {it['gmp_pct']}"
            )
        lines.append("")
    return "\n".join(lines).strip()
