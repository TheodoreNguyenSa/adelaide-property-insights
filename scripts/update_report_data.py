"""Refresh the 'latest figures' block in reports/real_estate_market_report.md
from the freshest scrape in data/ plus scripts/latest_external_reports.json.
All statistics are recomputed from the listings themselves (per calendar year,
inclusive windows anchored to the latest sold_date) - never trusted from a
precomputed summary. Run before build_website.py/generate_pdf.py."""
import pathlib
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
import collections
import datetime
import json
import statistics

START = "<!-- LATEST-DATA:START -->"
END = "<!-- LATEST-DATA:END -->"


def load(name):
    p = BASE_DIR / "data" / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def money(n):
    return f"${int(n):,} AUD" if n else "—"


def main():
    sold = load("recently_sold_properties.json") or {}
    listings = sold.get("listings", [])
    summary = sold.get("summary", {})
    active = load("active_listings_under_1.2m.json") or []
    expanded = load("expanded_safe_listings_under_1.2m.json") or []
    ext_path = BASE_DIR / "scripts" / "latest_external_reports.json"
    ext = json.loads(ext_path.read_text(encoding="utf-8")) if ext_path.exists() else {}

    updated = summary.get("last_updated", "")
    date_str = updated[:10]
    if date_str:
        y, m, d = date_str.split("-")
        date_str = f"{d}/{m}/{y}"

    by_year = collections.Counter(x["sold_date"][:4] for x in listings if x.get("sold_date"))
    ref_date = max((x["sold_date"] for x in listings), default="")
    ref = datetime.date.fromisoformat(ref_date) if ref_date else None

    def window(days):
        if not ref:
            return []
        lo = str(ref - datetime.timedelta(days=days - 1))
        return [x for x in listings if lo <= x["sold_date"] <= ref_date]

    def median_priced(rows):
        ps = [x["price_val"] for x in rows if x.get("price_val")]
        return (int(statistics.median(ps)) if ps else None), len(ps)

    lines = [
        START,
        f"## 📅 SỐ LIỆU MỚI NHẤT (Cập nhật {date_str})",
        "",
        f"*Tự động tổng hợp từ dữ liệu quét mới nhất ngày {date_str}; cửa sổ 7/14/30 ngày tính lùi từ ngày bán gần nhất trong dữ liệu ({ref_date}). Các chương phân tích bên dưới giữ nguyên bối cảnh lịch sử.*",
        "",
    ]
    for days in (7, 14, 30):
        rows = window(days)
        med, npriced = median_priced(rows)
        lines.append(
            f"- **Nhà vừa bán {days} ngày gần nhất:** {len(rows)} căn"
            f" (có giá công bố: {npriced}, trung vị giá công bố: {money(med)})"
        )
    for year in sorted(by_year):
        rows = [x for x in listings if x["sold_date"].startswith(year)]
        med, npriced = median_priced(rows)
        auc = sum(1 for x in rows if "Auction" in x.get("sale_type", ""))
        lines.append(
            f"- **Giao dịch năm {year}:** {len(rows):,} bản ghi"
            f" (có giá công bố: {npriced:,}, trung vị giá công bố: {money(med)};"
            f" đấu giá xác minh: {auc}, còn lại chưa xác minh phương thức bán)"
        )
    lines.append(
        f"- **Tổng bản ghi mọi năm trong bộ dữ liệu:** {len(listings):,} "
        f"({', '.join(f'{y}: {by_year[y]:,}' for y in sorted(by_year))}) — không phải riêng năm 2026."
    )

    def shortlist(rows, label):
        verified = [p for p in rows if p.get("price_min") and p["price_min"] <= 1_200_000]
        cross = [p for p in verified if p.get("price_max") and p["price_max"] > 1_200_000]
        unknown = [p for p in rows if not p.get("price_min")]
        over = [p for p in rows if p.get("price_min") and p["price_min"] > 1_200_000]
        prices = [p["price_min"] for p in verified]
        med = statistics.median(prices) if prices else None
        return (
            f"- **{label}:** {len(verified)} căn giá rao cận dưới ≤ $1.2M (trong đó {len(cross)} căn khoảng giá vượt $1.2M)"
            + (f" (trung vị giá rao {money(med)})" if med else "")
            + f"; {len(unknown)} căn chưa công bố giá (không tính là dưới $1.2M)"
            + (f"; {len(over)} căn giá trên $1.2M" if over else "")
            + f". Tổng danh sách: {len(rows)} căn."
        )

    if active:
        lines.append(shortlist(active, "Nhà 3 phòng ngủ đang chào bán (danh sách rút gọn)"))
    if expanded:
        lines.append(shortlist(expanded, "Bất động sản đang chào bán (quét mở rộng)"))

    if ext.get("reports"):
        lines += ["", f"### Báo cáo thị trường bên ngoài mới nhất (kiểm tra {ext.get('checked','')})", "",
                  f"*{ext.get('note_vi','')}*", ""]
        for r in ext["reports"]:
            lines.append(
                f"- **{r['publisher']} — {r['name']}** (kỳ: {r['period']}; công bố: {r['published']}): "
                f"{r['figures_vi']} Nguồn: {r['url']}"
            )
    lines += ["", END, ""]
    block = "\n".join(lines)

    md_path = BASE_DIR / "reports" / "real_estate_market_report.md"
    text = md_path.read_text(encoding="utf-8")
    if START in text and END in text:
        before, rest = text.split(START, 1)
        _, after = rest.split(END, 1)
        text = before + block.rstrip("\n") + after
    else:
        idx = text.find("\n---\n")
        text = block + "\n" + text if idx == -1 else text[: idx + 5] + "\n" + block + text[idx + 5 :]
    md_path.write_text(text, encoding="utf-8")
    print(f"Latest-data block updated (data date {date_str}, ref {ref_date}, years {dict(sorted(by_year.items()))})")


if __name__ == "__main__":
    main()
