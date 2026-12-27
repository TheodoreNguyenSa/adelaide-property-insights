"""Refresh the 'latest figures' block in reports/real_estate_market_report.md
from the freshest scrape in data/. Run before build_website.py/generate_pdf.py
so the dashboard report chapter and branded PDF carry current numbers.
Historical analysis chapters are left untouched."""
import pathlib
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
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
    summary = sold.get("summary", {})
    auction = load("domain_weekly_auction_results.json") or {}
    auc = auction.get("summary", {})
    active = load("active_listings_under_1.2m.json") or []
    expanded = load("expanded_safe_listings_under_1.2m.json") or []

    updated = summary.get("last_updated", "")
    date_str = updated[:10]
    if date_str:
        y, m, d = date_str.split("-")
        date_str = f"{d}/{m}/{y}"

    prices = [p["price_min"] for p in active if p.get("price_min")]
    active_median = statistics.median(prices) if prices else None
    auc_date = (auction.get("auction_date") or "")[:10]
    if auc_date:
        y, m, d = auc_date.split("-")
        auc_date = f"{d}/{m}/{y}"
    clearance = auc.get("adjClearanceRate")

    lines = [
        START,
        f"## 📅 SỐ LIỆU MỚI NHẤT (Cập nhật {date_str})",
        "",
        f"*Tự động tổng hợp từ dữ liệu quét mới nhất ngày {date_str} — các chương phân tích bên dưới giữ nguyên bối cảnh lịch sử.*",
        "",
        f"- **Nhà vừa bán 7 ngày qua:** {summary.get('total_sold_last_7_days', '—')} căn · **14 ngày:** {summary.get('total_sold_last_14_days', '—')} căn · **30 ngày:** {summary.get('total_sold_last_30_days', '—')} căn",
        f"- **Giá bán trung vị (công khai):** {money(summary.get('median_sold_price'))} · Đã công bố giá: {summary.get('disclosed_price_count', 0):,} căn",
        f"- **Tổng giao dịch đã chốt trong khu vực an toàn (2026):** {summary.get('total_sold_all_2026', 0):,} căn (Bán thỏa thuận: {summary.get('private_treaty_count', 0):,} · Đấu giá: {summary.get('auction_count', 0):,})",
    ]
    if active:
        lines.append(
            f"- **Nhà 3 phòng ngủ dưới $1.2M đang chào bán (danh sách rút gọn):** {len(active)} căn"
            + (f", giá rao trung vị {money(active_median)}" if active_median else "")
        )
    if expanded:
        lines.append(f"- **Bất động sản an toàn đang chào bán (quét mở rộng):** {len(expanded)} căn")
    if auc:
        lines.append(
            f"- **Đấu giá Domain gần nhất trong dữ liệu ({auc_date}):** tỷ lệ chốt {clearance * 100:.1f}%, "
            f"giá trung vị {money(auc.get('median'))}, {auc.get('numberSold', '—')}/{auc.get('numberListedForAuction', '—')} căn đã bán"
            if clearance is not None else
            f"- **Đấu giá Domain gần nhất trong dữ liệu ({auc_date}):** giá trung vị {money(auc.get('median'))}"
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
        # Insert after the title block (first horizontal rule)
        idx = text.find("\n---\n")
        if idx == -1:
            text = block + "\n" + text
        else:
            text = text[: idx + 5] + "\n" + block + text[idx + 5 :]
    md_path.write_text(text, encoding="utf-8")
    print(f"Latest-data block updated in {md_path} (data date {date_str})")


if __name__ == "__main__":
    main()
