import pathlib
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
import json
import os
import datetime
import re
import html as _html
from urllib.parse import urlparse as _urlparse
from markdown_it import MarkdownIt

DATA_JSON = str(BASE_DIR / 'data/expanded_safe_listings_under_1.2m.json')
AUCTION_JSON = str(BASE_DIR / 'data/domain_weekly_auction_results.json')
RECENTLY_SOLD_JSON = str(BASE_DIR / 'data/recently_sold_properties.json')
MD_REPORT = str(BASE_DIR / 'reports/real_estate_market_report.md')
OUTPUT_INDEX = str(BASE_DIR / 'index.html')

def get_rendered_report_html():
    if not os.path.exists(MD_REPORT):
        return "<p>Báo cáo chưa sẵn sàng.</p>"

    with open(MD_REPORT, 'r', encoding='utf-8') as f:
        md_text = f.read()

    # Replace relative chart links to point to reports/charts/ with cache buster
    ts = int(datetime.datetime.now().timestamp())
    md_text = re.sub(r'\(charts/([a-zA-Z0-9_]+)\.png\)', rf'(reports/charts/\1.png?v={ts})', md_text)
    md_text = md_text.replace('(charts/', '(reports/charts/')

    md = MarkdownIt('gfm-like', {'html': True, 'linkify': False})
    rendered_html = md.render(md_text)

    # Slugs for each chapter
    slug_map = {
        '1': 'chuong-1-tong-quan',
        '2': 'chuong-2-suburb-thuong-luu',
        '3': 'chuong-3-loc-an-ninh-theo-suburb',
        '4': 'chuong-4-he-thong-8-bieu-do',
        '5': 'chuong-5-phan-bien-kinh-te-do-thi',
        '6': 'chuong-6-phan-tich-6-hanh-lang',
        '7': 'chuong-7-so-sanh-chi-phi-house-townhouse-unit',
        '8': 'chuong-8-huong-dan-thuc-chien-phap-ly-solar',
        '9': 'chuong-9-danh-gia-chien-luoc-mua-hay-doi',
        '10': 'chuong-10-top-bat-dong-san-form-1'
    }

    # Add id and styling to H2 elements and partition into chapter blocks
    def replace_h2(match):
        num = match.group(1)
        title = match.group(2)
        slug = slug_map.get(num, f'chuong-{num}')
        return f'</div><div class="report-chapter-block" id="block-{slug}" data-chapter="{num}"><h2 id="{slug}" class="report-h2"><span class="report-chap-badge">Chương {num}</span> {title}</h2>'

    rendered_html = '<div class="report-chapter-block" data-chapter="0">' + rendered_html
    rendered_html = re.sub(r'<h2>(\d+)\.\s*(.*?)</h2>', replace_h2, rendered_html)
    rendered_html += '</div>'

    # Wrap tables in responsive wrapper
    rendered_html = re.sub(
        r'(<table>[\s\S]*?</table>)',
        r'<div class="report-table-wrapper">\1</div>',
        rendered_html
    )

    # Enhance math formula presentation
    rendered_html = re.sub(
        r'\$\$([\s\S]*?)\$\$',
        r'<div class="report-math-box"><code>\1</code></div>',
        rendered_html
    )

    return rendered_html

def build():
    with open(DATA_JSON, 'r', encoding='utf-8') as f:
        properties = json.load(f)
    # Legacy-data sanitation (round 4): malformed price grouping -> Unknown;
    # status derived from price_raw when listing_status absent; estimated
    # year_built labelled; distance reference is Wilgena Ave, Myrtle Bank.
    import re as _re

    def _parse_price_endpoint(tok, other_suffix=None):
        """Parse one price endpoint independently (k / m / full number).
        Returns (value, suffix) or (None, suffix). A bare small number only
        inherits the other endpoint's unit when that is unambiguous
        (e.g. $850-$900K -> 850k); otherwise it is Unknown."""
        tok = tok.strip().strip('$').strip()
        m = re.fullmatch(r'(\d[\d,]*(?:\.\d+)?)\s*([kKmM])?', tok)
        if not m:
            return None, None
        num_s, suffix = m.group(1), (m.group(2) or '').lower() or None
        if ',' in num_s and not re.fullmatch(r'\d{1,3}(,\d{3})+(\.\d+)?', num_s):
            return None, suffix  # malformed comma grouping -> Unknown
        num = float(num_s.replace(',', ''))
        if suffix == 'k':
            return num * 1_000, suffix
        if suffix == 'm':
            return num * 1_000_000, suffix
        if num >= 10_000:
            return num, suffix  # full number, e.g. 1,250,000
        if other_suffix == 'k' and 100 <= num <= 9_999:
            return num * 1_000, suffix
        if other_suffix == 'm' and num < 100:
            return num * 1_000_000, suffix
        return None, suffix  # ambiguous bare number -> Unknown


    def _parse_price_range(price_str):
        """Return (min, max) parsing each range endpoint independently so
        mixed formats keep both ends: $950k-$1.02m, $850-$900K,
        $1.1m-$1,250,000. Ambiguous/malformed -> (None, None)."""
        if not price_str:
            return None, None
        s = str(price_str).strip()
        # Candidate endpoints: $-prefixed or unit-suffixed or full numbers,
        # joined by a dash / 'to'. Take the first range or single price.
        ep = r'\$?\s*\d[\d,]*(?:\.\d+)?\s*[kKmM]?'
        m = re.search(r'(' + ep + r')\s*(?:-|–|—|\bto\b)\s*(' + ep + r')', s)
        if m:
            a_raw, b_raw = m.group(1), m.group(2)
            _, a_suf = _parse_price_endpoint(a_raw)
            _, b_suf = _parse_price_endpoint(b_raw)
            a, _ = _parse_price_endpoint(a_raw, other_suffix=b_suf)
            b, _ = _parse_price_endpoint(b_raw, other_suffix=a_suf)
            if a is None or b is None:
                return None, None
            return min(a, b), max(a, b)
        m = re.search(r'\$\s*(\d[\d,]*(?:\.\d+)?\s*[kKmM]?)', s)
        if not m:
            m = re.search(r'(\d[\d,]*(?:\.\d+)?\s*[kKmM])\b', s)
        if not m:
            return None, None
        v, _ = _parse_price_endpoint(m.group(1))
        if v is None:
            return None, None
        return v, v

    for _p in properties:
        # Reparse asking price from raw text with the round-5 parser so
        # mixed ranges ($950k-$1.02m, $1.1m-$1,250,000) keep both ends
        # even in legacy data scraped by the old parser.
        _lo, _hi = _parse_price_range(str(_p.get('price_raw') or ''))
        if _lo is not None:
            _p['price_min'], _p['price_max'] = _lo, _hi
        elif _p.get('price_min') is not None and '$' in str(_p.get('price_raw') or ''):
            _p['price_min'] = None; _p['price_max'] = None
            _p['price_note'] = 'Giá rao có định dạng không rõ — chưa xác minh'
        _raw = str(_p.get('price_raw') or '')
        for _tok in _re.findall(r'\$?\s*(\d[\d,]*\d|\d)', _raw):
            if ',' in _tok and not _re.fullmatch(r'\d{1,3}(,\d{3})+', _tok):
                _p['price_min'] = None; _p['price_max'] = None
                _p['price_note'] = 'Giá rao có định dạng không rõ — chưa xác minh'
                break
        if not _p.get('listing_status'):
            _t = _raw.lower()
            if _re.search(r'\bsold\b', _t) and 'unless sold prior' not in _t:
                _p['listing_status'] = 'SOLD'
            elif 'under contract' in _t or 'contracted by' in _t:
                _p['listing_status'] = 'UNDER CONTRACT'
            elif 'under offer' in _t:
                _p['listing_status'] = 'UNDER OFFER'
            else:
                _p['listing_status'] = 'FOR SALE'
        if str(_p.get('year_built') or '').startswith('c.'):
            _p['year_built'] = 'Ước tính: ' + _p['year_built']
            _p['year_built_estimated'] = True
    available_properties = [p for p in properties if p.get('listing_status') == 'FOR SALE']
    unavailable_count = len(properties) - len(available_properties)

    # Sort by distance
    properties.sort(key=lambda x: (x.get('distance_km_from_wilgena') if x.get('distance_km_from_wilgena') is not None else 999, x.get('price_min') or 9999999))

    total_listings = len(available_properties)
    verified = [p for p in available_properties if p.get('price_min') and p['price_min'] <= 1200000]
    verified_in = [p for p in verified if not p.get('price_max') or p['price_max'] <= 1200000]
    verified_cross = [p for p in verified if p.get('price_max') and p['price_max'] > 1200000]
    unknown_price = [p for p in available_properties if not p.get('price_min')]
    over_price = [p for p in available_properties if p.get('price_min') and p['price_min'] > 1200000]
    prices = sorted(p['price_min'] for p in verified)
    import statistics as _statistics
    # True median: average the two middle values for even n.
    median_price = _statistics.median(prices) if prices else None
    median_price_str = f"${median_price/1000:,.0f}k AUD" if median_price else "Đang cập nhật"
    # Latest external market reports (checked manually, dated)
    ext_reports = []
    ext_checked = ""
    ext_note_vi = ""
    try:
        _ext = json.load(open(BASE_DIR / 'scripts/latest_external_reports.json', encoding='utf-8'))
        ext_reports = _ext.get('reports', [])
        ext_checked = _ext.get('checked', '')
        ext_note_vi = _ext.get('note_vi', '')
    except Exception:
        pass
    def _safe_ext_url(u):
        try:
            pr = _urlparse(str(u or ''))
        except Exception:
            return '#'
        return _html.escape(str(u), quote=True) if pr.scheme in ('http', 'https') and pr.netloc else '#'
    ext_rows_html = "".join(
        f'<tr><td><strong>{_html.escape(str(r.get("publisher","")))}</strong><br>{_html.escape(str(r.get("name","")))}</td>'
        f'<td>{_html.escape(str(r.get("period","")))}<br><span style="color:#64748b;">Công bố: {_html.escape(str(r.get("published","")))}</span></td>'
        f'<td>{_html.escape(str(r.get("figures_vi","")))}</td>'
        f'<td><a href="{_safe_ext_url(r.get("url"))}" target="_blank" rel="noopener noreferrer">Nguồn</a></td></tr>'
        for r in ext_reports)

    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    # Load Domain Auction Data
    auction_data = {}
    if os.path.exists(AUCTION_JSON):
        try:
            with open(AUCTION_JSON, 'r', encoding='utf-8') as f_auc:
                auction_data = json.load(f_auc)
        except Exception:
            pass

    auc_summary = auction_data.get('summary', {})
    auc_listings = auction_data.get('listings', [])
    auc_clearance = auc_summary.get('adjClearanceRate', 0.392) * 100
    auc_last_year = auc_summary.get('lastYearClearanceRate', 0.477) * 100
    auc_median = auc_summary.get('median', 917750)
    auc_total_sales = auc_summary.get('totalSales', 21721500)
    auc_listed = auc_summary.get('numberListedForAuction', 103)
    auc_sold = auc_summary.get('numberSold', 31)
    auc_passed_in = auc_summary.get('numberPassedIn', 40)
    auc_withdrawn = auc_summary.get('numberWithdrawn', 8)
    auc_date_raw = auction_data.get('auction_date', '2026-09-26')
    try:
        auc_date_str = datetime.datetime.fromisoformat(auc_date_raw.replace('Z', '')).strftime('%d/%m/%Y')
    except Exception:
        auc_date_str = '26/09/2026'

    # Load Recently Sold Data (Private Treaty + Auction)
    sold_data = {}
    if os.path.exists(RECENTLY_SOLD_JSON):
        try:
            with open(RECENTLY_SOLD_JSON, 'r', encoding='utf-8') as f_sold:
                sold_data = json.load(f_sold)
        except Exception:
            pass

    # Merge same address+date pairs where one record discloses the price
    # and the other does not (same transaction reported twice); keep the
    # disclosed-price record. Distinct prices/dates are never merged.
    _sold_by_key = {}
    for _x in sold_data.get('listings', []):
        _k = (str(_x.get('address','')).strip().lower(), _x.get('sold_date'))
        _prev = _sold_by_key.get(_k)
        if _prev is None:
            _sold_by_key[_k] = _x
        elif not _prev.get('price_val') and _x.get('price_val'):
            _sold_by_key[_k] = _x
        elif _prev.get('price_val') and _x.get('price_val') and _prev['price_val'] != _x['price_val']:
            _sold_by_key[(_k, _x['price_val'])] = _x
    sold_data['listings'] = list(_sold_by_key.values())
    sold_summary = sold_data.get('summary', {})
    sold_listings = sold_data.get('listings', [])
    # Recompute from listings: per-year, inclusive windows anchored to latest sold_date.
    import collections as _col, statistics as _stats
    sold_ref_date = max((x.get('sold_date','') for x in sold_listings), default='')
    _ref = datetime.date.fromisoformat(sold_ref_date) if sold_ref_date else None
    def _window(days):
        if not _ref: return []
        lo = str(_ref - datetime.timedelta(days=days - 1))
        return [x for x in sold_listings if lo <= x.get('sold_date','') <= sold_ref_date]
    def _med(rows):
        ps = [x['price_val'] for x in rows if x.get('price_val')]
        return (int(_stats.median(ps)) if ps else 0), len(ps)
    sold_total_7d = len(_window(7)); sold_total_14d = len(_window(14)); sold_total_30d = len(_window(30))
    sold_median_30d, sold_priced_30d = _med(_window(30))
    sold_by_year = dict(sorted(_col.Counter(x['sold_date'][:4] for x in sold_listings if x.get('sold_date')).items()))
    _cur_year = str(_ref.year) if _ref else '2026'
    _cur_rows = [x for x in sold_listings if x.get('sold_date','').startswith(_cur_year)]
    sold_median, sold_disclosed_count = _med(_cur_rows)
    sold_total_all = len(sold_listings)
    sold_auc_count = sum(1 for x in sold_listings if 'Auction' in x.get('sale_type',''))
    sold_auc_cur = sum(1 for x in sold_listings if 'Auction' in x.get('sale_type','') and x.get('sold_date','').startswith(_cur_year))
    sold_auc_hist = sold_auc_count - sold_auc_cur
    # Legacy records labelled 'Private Treaty' were never verified as such;
    # only auction cross-references are verified. Everything else = unknown.
    sold_pt_count = 0
    sold_unknown_count = sold_total_all - sold_auc_count
    sold_years_str = ", ".join(f"{y}: {n:,}" for y, n in sold_by_year.items())
    sold_updated_str = (sold_summary.get('last_updated','')[:10] or sold_ref_date)
    # Data-status surface (item 9): age of the latest sold date at build time.
    try:
        sold_age_days = (datetime.date.today() - _ref).days if _ref else None
    except Exception:
        sold_age_days = None
    sold_stale = sold_age_days is not None and sold_age_days > 7
    sold_stale_html = (
        f' <strong style="color:#b45309;">⚠️ Dữ liệu bán đã cũ {sold_age_days} ngày so với ngày dựng trang — '
        f'cửa sổ 7/14/30 ngày tính lùi từ {sold_ref_date}, không phải từ hôm nay.</strong>'
        if sold_stale else
        ' <span>Cửa sổ 7/14/30 ngày tính lùi từ ngày bán gần nhất trong dữ liệu.</span>')

    # Escape '</' so scraped strings can never close the <script> element.
    properties_json_str = json.dumps(properties, ensure_ascii=False).replace('</', '<\\/')
    auction_listings_json_str = json.dumps(auc_listings, ensure_ascii=False).replace('</', '<\\/')
    report_html = get_rendered_report_html()

    html_content = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Adelaide Property Dashboard | Toan Nguyen In OZ — Greater Adelaide Market Data</title>
  <meta name="description" content="Greater Adelaide property market dashboard: latest PropTrack, Cotality, Domain and SA Valuer-General figures, recent sales, auctions and listings under A$1.2m. Song ngữ Việt–Anh.">
  <link rel="canonical" href="https://adelaide-property.pages.dev/">
  <meta property="og:type" content="website">
  <meta property="og:title" content="Adelaide Property Dashboard | Toan Nguyen In OZ">
  <meta property="og:description" content="Latest Adelaide housing figures with sources and dates, recent sales and listings. Bilingual VI/EN.">
  <meta property="og:url" content="https://adelaide-property.pages.dev/">
  <meta name="twitter:card" content="summary">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    :root {{
      --primary: #1e3a8a;
      --primary-dark: #0f172a;
      --accent: #2563eb;
      --cyan: #0284c7;
      --emerald: #059669;
      --amber: #d97706;
      --rose: #e11d48;
      --slate-50: #f8fafc;
      --slate-100: #f1f5f9;
      --slate-200: #e2e8f0;
      --slate-600: #475569;
      --slate-700: #334155;
      --slate-900: #0f172a;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Plus Jakarta Sans', -apple-system, sans-serif;
      background-color: #f8fafc;
      color: var(--slate-700);
      line-height: 1.55;
    }}
    a {{ color: var(--accent); text-decoration: none; }}
    
    /* Navbar */
    .navbar {{
      background: rgba(15, 23, 42, 0.95);
      backdrop-filter: blur(10px);
      color: white;
      padding: 14px 24px;
      position: sticky;
      top: 0;
      z-index: 100;
      border-bottom: 1px solid rgba(255,255,255,0.1);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .nav-brand {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .brand-title {{
      font-size: 19px;
      font-weight: 800;
      letter-spacing: 0.5px;
      color: #38bdf8;
    }}
    .brand-sub {{
      font-size: 11px;
      color: #94a3b8;
      display: block;
    }}
    .nav-actions {{
      display: flex;
      gap: 12px;
      align-items: center;
    }}
    .btn-pdf {{
      background: linear-gradient(135deg, #2563eb, #1d4ed8);
      color: white;
      padding: 8px 16px;
      border-radius: 8px;
      font-size: 12px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      border: none;
      cursor: pointer;
      box-shadow: 0 2px 8px rgba(37,99,235,0.3);
      transition: all 0.2s;
    }}
    .btn-pdf:hover {{
      background: #1e40af;
      transform: translateY(-1px);
    }}
    
    /* Hero Banner */
    .hero {{
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #1d4ed8 100%);
      color: white;
      padding: 48px 24px;
      text-align: center;
      position: relative;
    }}
    .hero-badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: rgba(255,255,255,0.12);
      padding: 5px 14px;
      border-radius: 20px;
      font-size: 11.5px;
      font-weight: 600;
      margin-bottom: 16px;
      border: 1px solid rgba(255,255,255,0.2);
    }}
    .hero h1 {{
      font-size: 30px;
      font-weight: 800;
      max-width: 850px;
      margin: 0 auto 12px auto;
      line-height: 1.25;
    }}
    .hero p {{
      font-size: 14.5px;
      color: #cbd5e1;
      max-width: 700px;
      margin: 0 auto 24px auto;
    }}
    
    /* Stats Bar */
    .stats-container {{
      max-width: 1200px;
      margin: -24px auto 32px auto;
      padding: 0 16px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 16px;
      position: relative;
      z-index: 10;
    }}
    .stat-card {{
      background: white;
      padding: 18px 20px;
      border-radius: 12px;
      box-shadow: 0 4px 20px rgba(0,0,0,0.06);
      border: 1px solid var(--slate-200);
      display: flex;
      align-items: center;
      gap: 14px;
    }}
    .stat-icon {{
      width: 44px;
      height: 44px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 20px;
    }}
    .stat-val {{
      font-size: 20px;
      font-weight: 800;
      color: var(--slate-900);
    }}
    .stat-lbl {{
      font-size: 11.5px;
      color: var(--slate-600);
      font-weight: 600;
    }}
    
    /* Main Layout */
    .main-wrapper {{
      max-width: 1240px;
      margin: 0 auto;
      padding: 0 16px 60px 16px;
    }}
    
    /* Filter Bar */
    .filter-card {{
      background: white;
      padding: 20px;
      border-radius: 12px;
      border: 1px solid var(--slate-200);
      box-shadow: 0 2px 10px rgba(0,0,0,0.03);
      margin-bottom: 24px;
    }}
    .filter-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin-bottom: 14px;
    }}
    .region-pills {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .pill-btn {{
      padding: 6px 14px;
      border-radius: 20px;
      border: 1px solid var(--slate-200);
      background: var(--slate-50);
      color: var(--slate-700);
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .pill-btn:hover, .pill-btn.active {{
      background: var(--primary);
      color: white;
      border-color: var(--primary);
    }}
    .filter-inputs {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      width: 100%;
    }}
    .search-input, .select-input {{
      padding: 8px 12px;
      border-radius: 8px;
      border: 1px solid var(--slate-200);
      font-size: 12.5px;
      font-family: inherit;
      outline: none;
    }}
    .search-input {{ flex: 1; min-width: 200px; }}
    .select-input {{ min-width: 160px; }}
    
    /* Property Grid */
    .grid-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 16px;
    }}
    .grid-title {{
      font-size: 18px;
      font-weight: 800;
      color: var(--slate-900);
    }}
    .property-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 20px;
    }}
    .property-card {{
      background: white;
      border-radius: 12px;
      border: 1px solid var(--slate-200);
      overflow: hidden;
      box-shadow: 0 2px 10px rgba(0,0,0,0.03);
      display: flex;
      flex-direction: column;
      transition: all 0.2s;
    }}
    .property-card:hover {{
      transform: translateY(-3px);
      box-shadow: 0 8px 24px rgba(0,0,0,0.08);
      border-color: #93c5fd;
    }}
    .card-head {{
      padding: 14px 16px;
      border-bottom: 1px solid var(--slate-100);
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
    }}
    .card-region {{
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      color: var(--cyan);
      margin-bottom: 2px;
    }}
    .card-address {{
      font-size: 14.5px;
      font-weight: 800;
      color: var(--slate-900);
      line-height: 1.3;
    }}
    .card-badge-safe {{
      background: #ecfdf5;
      color: var(--emerald);
      border: 1px solid #a7f3d0;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 10px;
      font-weight: 700;
      white-space: nowrap;
    }}
    .card-body {{
      padding: 14px 16px;
      flex: 1;
    }}
    .card-price {{
      font-size: 18px;
      font-weight: 800;
      color: var(--rose);
      margin-bottom: 10px;
    }}
    .card-features {{
      display: flex;
      gap: 12px;
      font-size: 12px;
      color: var(--slate-600);
      margin-bottom: 12px;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--slate-100);
    }}
    .feat-item {{
      display: flex;
      align-items: center;
      gap: 4px;
      font-weight: 600;
    }}
    .card-tags {{
      display: flex;
      flex-direction: column;
      gap: 6px;
      font-size: 11.5px;
    }}
    .tag-row {{
      display: flex;
      align-items: flex-start;
      gap: 6px;
    }}
    .tag-label {{
      font-weight: 700;
      color: var(--slate-700);
      min-width: 75px;
    }}
    .card-foot {{
      padding: 12px 16px;
      background: var(--slate-50);
      border-top: 1px solid var(--slate-100);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .card-dist {{
      font-size: 11.5px;
      font-weight: 700;
      color: var(--primary);
    }}
    .btn-group-foot {{
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    .btn-homely {{
      background: #0ea5e9;
      color: white;
      padding: 6px 12px;
      border-radius: 6px;
      font-size: 11.5px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      gap: 4px;
      transition: all 0.15s;
    }}
    .btn-homely:hover {{
      background: #0284c7;
      color: white;
      box-shadow: 0 2px 6px rgba(14,165,233,0.35);
    }}
    .btn-domain {{
      background: #f8fafc;
      color: #00875a;
      border: 1px solid #86efac;
      padding: 5px 10px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      gap: 3px;
      transition: all 0.15s;
    }}
    .btn-domain:hover {{
      background: #ecfdf5;
      color: #006644;
      border-color: #00875a;
    }}
    
    .btn-calc {{
      background: #7c3aed;
      color: white;
      border: none;
      padding: 6px 11px;
      border-radius: 6px;
      font-size: 11.5px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      gap: 4px;
      cursor: pointer;
      transition: all 0.15s;
      text-decoration: none;
    }}
    .btn-calc:hover {{
      background: #6d28d9;
      color: white;
      box-shadow: 0 2px 6px rgba(124,58,237,0.35);
    }}
    .floating-calc-btn {{
      position: fixed;
      bottom: 24px;
      right: 24px;
      background: linear-gradient(135deg, #7c3aed 0%, #6d28d9 100%);
      color: white;
      font-weight: 800;
      font-size: 13px;
      padding: 12px 18px;
      border-radius: 30px;
      border: 2px solid white;
      box-shadow: 0 8px 24px rgba(124, 58, 237, 0.45);
      cursor: pointer;
      z-index: 999;
      display: flex;
      align-items: center;
      gap: 8px;
      transition: all 0.2s;
    }}
    .floating-calc-btn:hover {{
      transform: translateY(-3px) scale(1.03);
      box-shadow: 0 12px 30px rgba(124, 58, 237, 0.6);
    }}
    /* User Auth & Premium Lock Styling */
    .user-auth-btn {{
      background: rgba(255, 255, 255, 0.15);
      border: 1px solid rgba(255, 255, 255, 0.3);
      color: white;
      padding: 6px 14px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.2s;
    }}
    .user-auth-btn:hover {{
      background: rgba(255, 255, 255, 0.28);
      transform: translateY(-1px);
    }}
    .premium-lock-overlay {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: linear-gradient(135deg, rgba(248, 250, 252, 0.96), rgba(239, 246, 255, 0.96));
      border: 2px dashed #93c5fd;
      border-radius: 12px;
      padding: 40px 24px;
      text-align: center;
      margin: 20px 0;
      box-shadow: 0 8px 24px rgba(37, 99, 235, 0.08);
    }}
    .premium-lock-icon {{
      font-size: 42px;
      margin-bottom: 12px;
    }}
    .auth-tab-btn {{
      flex: 1;
      padding: 10px;
      background: #f1f5f9;
      border: none;
      font-size: 13px;
      font-weight: 700;
      color: #64748b;
      cursor: pointer;
      transition: all 0.2s;
    }}
    .auth-tab-btn.active {{
      background: white;
      color: #1e3a8a;
      border-bottom: 2px solid #2563eb;
    }}
    /* Mortgage Modal Styling */
    .modal-overlay {{
      display: none;
      position: fixed;
      top: 0;
      left: 0;
      width: 100%;
      height: 100%;
      background: rgba(15, 23, 42, 0.75);
      backdrop-filter: blur(6px);
      z-index: 10000;
      justify-content: center;
      align-items: center;
      padding: 16px;
      overflow-y: auto;
    }}
    .modal-overlay.active {{
      display: flex;
    }}
    .modal-card {{
      background: white;
      border-radius: 16px;
      max-width: 980px;
      width: 100%;
      max-height: 92vh;
      overflow-y: auto;
      box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.25);
      border: 1px solid #e2e8f0;
      display: flex;
      flex-direction: column;
      animation: modalFadeIn 0.2s ease-out;
    }}
    @keyframes modalFadeIn {{
      from {{ opacity: 0; transform: scale(0.96); }}
      to {{ opacity: 1; transform: scale(1); }}
    }}
    .modal-header {{
      padding: 20px 24px;
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
      color: white;
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      border-top-left-radius: 16px;
      border-top-right-radius: 16px;
    }}
    .modal-header h3 {{
      font-size: 18px;
      font-weight: 800;
      margin: 0;
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .modal-close-btn {{
      background: rgba(255, 255, 255, 0.15);
      border: none;
      color: white;
      font-size: 22px;
      width: 32px;
      height: 32px;
      border-radius: 50%;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: all 0.15s;
    }}
    .modal-close-btn:hover {{
      background: rgba(255, 255, 255, 0.3);
    }}
    .modal-body {{
      padding: 18px 20px;
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
      background: #f8fafc;
    }}
    @media (max-width: 820px) {{
      .modal-body {{
        grid-template-columns: 1fr;
      }}
    }}
    .calc-panel {{
      background: white;
      border-radius: 12px;
      padding: 16px 18px;
      border: 1px solid #e2e8f0;
      box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }}
    .calc-group {{
      margin-bottom: 12px;
    }}
    .calc-label {{
      font-size: 12.5px;
      font-weight: 700;
      color: #334155;
      margin-bottom: 6px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .calc-input-wrapper {{
      position: relative;
      display: flex;
      align-items: center;
    }}
    .calc-input-prefix {{
      position: absolute;
      left: 12px;
      font-weight: 700;
      color: #64748b;
      font-size: 14px;
    }}
    .calc-input-suffix {{
      position: absolute;
      right: 12px;
      font-weight: 700;
      color: #64748b;
      font-size: 12px;
    }}
    .calc-input {{
      width: 100%;
      padding: 10px 48px 10px 28px;
      border: 1.5px solid #cbd5e1;
      border-radius: 8px;
      font-size: 14px;
      font-weight: 700;
      color: #0f172a;
      outline: none;
      transition: border-color 0.15s;
    }}
    .calc-input:focus {{
      border-color: #0284c7;
      box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.15);
    }}
    .calc-quick-btns {{
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      margin-top: 6px;
    }}
    .calc-pill {{
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 600;
      color: #475569;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .calc-pill:hover, .calc-pill.active {{
      background: #e0f2fe;
      color: #0284c7;
      border-color: #0284c7;
    }}

    /* Analytics & Charts Section */
    .section-box {{
      background: white;
      border-radius: 12px;
      border: 1px solid var(--slate-200);
      padding: 28px;
      margin-top: 40px;
    }}
    .section-head {{
      margin-bottom: 20px;
    }}
    .section-head h2 {{
      font-size: 20px;
      font-weight: 800;
      color: var(--slate-900);
      margin-bottom: 4px;
    }}
    .chart-tabs {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 20px;
      border-bottom: 1px solid var(--slate-200);
      padding-bottom: 10px;
    }}
    .chart-tab-btn {{
      padding: 8px 16px;
      border-radius: 8px;
      border: 1px solid transparent;
      background: var(--slate-100);
      font-size: 12px;
      font-weight: 700;
      color: var(--slate-700);
      cursor: pointer;
      transition: all 0.2s;
    }}
    .chart-tab-btn.active {{
      background: var(--primary);
      color: white;
    }}
    .chart-display {{
      text-align: center;
    }}
    .chart-img {{
      max-width: 100%;
      height: auto;
      border-radius: 10px;
      border: 1px solid var(--slate-200);
      box-shadow: 0 4px 20px rgba(0,0,0,0.06);
    }}
    
    /* Content Articles */
    .article-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 20px;
      margin-top: 24px;
    }}
    .article-card {{
      background: var(--slate-50);
      padding: 20px;
      border-radius: 10px;
      border: 1px solid var(--slate-200);
    }}
    .article-card h3 {{
      font-size: 15px;
      font-weight: 800;
      color: var(--primary);
      margin-bottom: 10px;
    }}
    .article-card p, .article-card li {{
      font-size: 12px;
      color: var(--slate-700);
      margin-bottom: 8px;
    }}
    
    /* Full Report Styling (10 Chapters) */
    .full-report-container {{
      background: white;
      border-radius: 16px;
      border: 1px solid var(--slate-200);
      box-shadow: 0 10px 30px rgba(0,0,0,0.04);
      margin-top: 40px;
      margin-bottom: 30px;
      overflow: hidden;
    }}
    .report-hero-head {{
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 70%, #1d4ed8 100%);
      color: white;
      padding: 36px 32px;
      position: relative;
    }}
    .report-badge-top {{
      display: inline-block;
      background: rgba(56, 189, 248, 0.2);
      color: #38bdf8;
      border: 1px solid rgba(56, 189, 248, 0.4);
      padding: 4px 12px;
      border-radius: 20px;
      font-size: 11px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      margin-bottom: 12px;
    }}
    .report-hero-head h2 {{
      font-size: 24px;
      font-weight: 800;
      line-height: 1.3;
      margin-bottom: 8px;
      color: #ffffff;
    }}
    .report-hero-head p {{
      font-size: 13.5px;
      color: #cbd5e1;
      max-width: 850px;
      margin-bottom: 18px;
    }}
    .report-meta-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      align-items: center;
      font-size: 12px;
      color: #94a3b8;
      border-top: 1px solid rgba(255,255,255,0.15);
      padding-top: 14px;
    }}
    .report-meta-item strong {{
      color: white;
    }}
    .report-head-btns {{
      margin-left: auto;
      display: flex;
      gap: 10px;
    }}
    .report-action-btn {{
      padding: 7px 14px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      border: none;
      transition: all 0.2s;
    }}
    .report-btn-pdf {{
      background: #059669;
      color: white;
    }}
    .report-btn-pdf:hover {{
      background: #047857;
      color: white;
    }}
    .report-btn-print {{
      background: rgba(255,255,255,0.15);
      color: white;
      border: 1px solid rgba(255,255,255,0.3);
    }}
    .report-btn-print:hover {{
      background: rgba(255,255,255,0.25);
    }}

    /* Weekly Auction Section Styles */
    .auction-kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
      margin-bottom: 22px;
    }}
    .auction-kpi-card {{
      background: white;
      border: 1px solid var(--slate-200);
      border-radius: 10px;
      padding: 16px;
      box-shadow: 0 2px 6px rgba(0,0,0,0.03);
      position: relative;
      overflow: hidden;
    }}
    .auction-kpi-val {{
      font-size: 22px;
      font-weight: 800;
      color: var(--primary);
      margin-bottom: 2px;
    }}
    .auction-kpi-lbl {{
      font-size: 11.5px;
      font-weight: 600;
      color: var(--slate-600);
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }}
    .auction-kpi-sub {{
      font-size: 11px;
      color: #64748b;
      margin-top: 4px;
    }}
    .badge-ausd {{
      background: #ecfdf5;
      color: #047857;
      border: 1px solid #a7f3d0;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      display: inline-block;
    }}
    .badge-ausp {{
      background: #eff6ff;
      color: #1d4ed8;
      border: 1px solid #bfdbfe;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      display: inline-block;
    }}
    .badge-aupi {{
      background: #fffbeb;
      color: #b45309;
      border: 1px solid #fde68a;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      display: inline-block;
    }}
    .badge-auw {{
      background: #fef2f2;
      color: #b91c1c;
      border: 1px solid #fecaca;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      display: inline-block;
    }}
    .badge-private-type {{
      background: #ecfdf5;
      color: #047857;
      border: 1px solid #a7f3d0;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      display: inline-block;
    }}
    .badge-auction-type {{
      background: #f5f3ff;
      color: #6d28d9;
      border: 1px solid #ddd6fe;
      font-weight: 700;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      display: inline-block;
    }}
    .auction-table-scroll {{
      max-height: 520px;
      overflow-y: auto;
      border: 1px solid var(--slate-200);
      border-radius: 10px;
      background: white;
    }}
    .auction-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 12.5px;
      text-align: left;
    }}
    .auction-table th {{
      position: sticky;
      top: 0;
      background: #0f172a;
      color: white;
      padding: 10px 12px;
      font-weight: 700;
      z-index: 10;
      font-size: 11.5px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }}
    .auction-table td {{
      padding: 10px 12px;
      border-bottom: 1px solid var(--slate-100);
    }}
    .auction-table tr:hover {{
      background: #f8fafc;
    }}

    .chapter-nav-bar {{
      background: #f1f5f9;
      border-bottom: 1px solid var(--slate-200);
      padding: 10px 20px;
      display: flex;
      gap: 8px;
      overflow-x: auto;
      white-space: nowrap;
      position: sticky;
      top: 60px;
      z-index: 90;
    }}
    .chap-nav-pill {{
      padding: 6px 12px;
      background: white;
      border: 1px solid var(--slate-200);
      border-radius: 6px;
      font-size: 11.5px;
      font-weight: 700;
      color: var(--slate-700);
      text-decoration: none;
      transition: all 0.15s;
    }}
    .chap-nav-pill:hover {{
      background: var(--primary);
      color: white;
      border-color: var(--primary);
    }}
    .report-article-body {{
      padding: 36px 32px;
      font-size: 14.5px;
      line-height: 1.8;
      color: var(--slate-700);
    }}
    .report-article-body p {{
      margin-bottom: 14px;
    }}
    .report-article-body ul, .report-article-body ol {{
      margin-bottom: 16px;
      padding-left: 24px;
    }}
    .report-article-body li {{
      margin-bottom: 6px;
    }}
    .report-h2 {{
      font-size: 20px;
      font-weight: 800;
      color: var(--slate-900);
      border-bottom: 2px solid var(--slate-200);
      padding-bottom: 8px;
      margin-top: 40px;
      margin-bottom: 16px;
      scroll-margin-top: 120px;
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .report-chap-badge {{
      background: var(--primary);
      color: white;
      font-size: 11.5px;
      font-weight: 800;
      padding: 3px 9px;
      border-radius: 6px;
      letter-spacing: 0.5px;
    }}
    .report-article-body h3 {{
      font-size: 16px;
      font-weight: 800;
      color: var(--primary);
      margin-top: 24px;
      margin-bottom: 10px;
      scroll-margin-top: 120px;
    }}
    .report-article-body h4 {{
      font-size: 14.5px;
      font-weight: 700;
      color: var(--cyan);
      margin-top: 18px;
      margin-bottom: 6px;
    }}
    .report-article-body hr {{
      border: none;
      border-top: 1px dashed var(--slate-200);
      margin: 36px 0;
    }}
    .report-article-body strong {{
      color: var(--slate-900);
      font-weight: 700;
    }}
    .report-article-body code {{
      background: #eff6ff;
      color: #1d4ed8;
      padding: 2px 6px;
      border-radius: 4px;
      font-family: Consolas, Monaco, monospace;
      font-size: 13px;
      font-weight: 600;
    }}
    .report-math-box {{
      background: #f8fafc;
      border-left: 4px solid var(--accent);
      padding: 14px 18px;
      border-radius: 0 8px 8px 0;
      margin: 18px 0;
    }}
    .report-math-box code {{
      background: transparent;
      padding: 0;
      font-size: 15px;
      font-weight: 700;
      color: var(--primary);
    }}
    .report-table-wrapper {{
      width: 100%;
      overflow-x: auto;
      margin: 20px 0;
      border-radius: 8px;
      border: 1px solid var(--slate-200);
    }}
    .report-article-body table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
      text-align: left;
    }}
    .report-article-body th {{
      background: var(--primary);
      color: white;
      padding: 10px 12px;
      font-weight: 700;
      white-space: nowrap;
    }}
    .report-article-body td {{
      padding: 9px 12px;
      border-bottom: 1px solid var(--slate-100);
    }}
    .report-article-body tr:nth-child(even) {{
      background: var(--slate-50);
    }}
    .report-article-body tr:hover {{
      background: #eff6ff;
    }}
    .report-article-body img {{
      max-width: 100%;
      height: auto;
      border-radius: 10px;
      border: 1px solid var(--slate-200);
      margin: 16px 0;
      box-shadow: 0 4px 15px rgba(0,0,0,0.05);
    }}
    .nav-links {{
      display: flex;
      gap: 6px;
      align-items: center;
    }}
    .nav-link {{
      color: #cbd5e1;
      font-size: 12px;
      font-weight: 600;
      padding: 6px 12px;
      border-radius: 6px;
      transition: all 0.2s;
    }}
    .nav-link:hover {{
      color: white;
      background: rgba(255,255,255,0.1);
    }}
    .nav-link-highlight {{
      color: #38bdf8;
      background: rgba(56, 189, 248, 0.12);
      border: 1px solid rgba(56, 189, 248, 0.25);
    }}
    .hero-buttons {{
      display: flex;
      justify-content: center;
      gap: 12px;
      flex-wrap: wrap;
      margin-top: 16px;
    }}
    .hero-btn {{
      padding: 9px 20px;
      border-radius: 8px;
      font-size: 12.5px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.2s;
    }}
    .hero-btn-primary {{
      background: #38bdf8;
      color: #0f172a;
    }}
    .hero-btn-primary:hover {{
      background: #7dd3fc;
      transform: translateY(-2px);
      color: #0f172a;
    }}
    .hero-btn-secondary {{
      background: rgba(255,255,255,0.15);
      color: white;
      border: 1px solid rgba(255,255,255,0.3);
    }}
    .hero-btn-secondary:hover {{
      background: rgba(255,255,255,0.25);
      transform: translateY(-2px);
      color: white;
    }}
    
    /* Footer */
    footer {{
      background: var(--slate-900);
      color: #94a3b8;
      padding: 40px 20px;
      text-align: center;
      font-size: 12px;
      margin-top: 60px;
      border-top: 1px solid rgba(255,255,255,0.1);
    }}
    footer strong {{ color: white; }}

    @media (max-width: 768px) {{
      .nav-links {{ display: none; }}
      .report-hero-head h2 {{ font-size: 20px; }}
      .report-article-body {{ padding: 20px 14px; }}
      .report-head-btns {{ width: 100%; margin-top: 10px; }}
      .hero h1 {{ font-size: 24px; }}
    }}

    /* Round-2: 320px overflow + print-only address report */
    html, body {{ overflow-x: hidden; }}
    .section-box, .main-wrapper, .stats-container, .property-grid, .filter-card {{ min-width: 0; max-width: 100%; }}
    .auction-table-scroll, .report-table-wrapper {{ overflow-x: auto; max-width: 100%; -webkit-overflow-scrolling: touch; }}
    img, table {{ max-width: 100%; }}
    .search-input, .select-input, input, select {{ max-width: 100%; min-width: 0; }}
    @media (max-width: 480px) {{
      .navbar {{ padding: 10px 12px; flex-wrap: wrap; gap: 8px; }}
      .hero {{ padding-left: 14px; padding-right: 14px; }}
      .hero h1 {{ font-size: 24px; overflow-wrap: break-word; }}
      .section-box {{ margin-left: 8px !important; margin-right: 8px !important; padding: 14px 12px; }}
      #addressReportSection > div {{ flex-direction: column; }}
      #addressReportSection input, #addressReportSection select, #addressReportSection button {{ flex: 1 1 auto !important; width: 100%; }}
    }}
    @media print {{
      @page {{ size: A4; margin: 12mm; }}
      body > *:not(#addressReportSection) {{ display: none !important; }}
      #addressReportSection {{ position: static !important; margin: 0 !important; padding: 0 !important; max-width: none !important; border: none !important; font-size: 11pt; }}
      #addressReportSection input, #addressReportSection select, #addressReportSection button, #addressReportSection datalist, #addressReportSection .no-print {{ display: none !important; }}
      #addressReportSection h2 {{ font-size: 16pt; margin: 0 0 6pt; break-after: avoid; }}
      #addrReportOut {{ font-size: 10.5pt !important; line-height: 1.45 !important; }}
      #addrReportOut h3, #addrReportOut h4 {{ break-after: avoid; page-break-after: avoid; margin: 10pt 0 4pt; }}
      #addrReportOut p {{ margin: 0 0 6pt; orphans: 3; widows: 3; }}
      /* Keep the indicative-range line with the disclaimer that follows it,
         so the disclaimer never lands alone on a near-empty last page. */
      #addrReportOut p:nth-last-child(2) {{ break-after: avoid; page-break-after: avoid; }}
      #addrReportOut p:last-child {{ break-before: avoid; page-break-before: avoid; }}
      #addrReportOut table {{ font-size: 9.5pt !important; break-inside: auto; }}
      #addrReportOut thead {{ display: table-header-group; }}
      #addrReportOut tr {{ break-inside: avoid; page-break-inside: avoid; }}
      .report-table-wrapper {{ overflow: visible !important; }}
    }}
  </style>
</head>
<body>

  <!-- Navbar -->
  <nav class="navbar">
    <a href="#" class="nav-brand" style="text-decoration:none;">
      <div>
        <span class="brand-title">TOAN NGUYEN IN OZ</span>
        <span class="brand-sub">Adelaide Real Estate Intelligence &bull; Daily Automated Updates ~6:00 AM Adelaide</span>
      </div>
    </a>
    <div class="nav-links">
      <a href="#propertySection" class="nav-link">🏡 Tìm Nhà ({total_listings})</a>
      <a href="#addressReportSection" class="nav-link" style="color:#60a5fa; font-weight:800;">🏠 Báo Cáo Theo Địa Chỉ</a>
      <a href="#soldSection" class="nav-link" style="color:#10b981; font-weight:700;">🤝 Nhà Vừa Bán ({sold_total_30d})</a>
      <a href="#auctionSection" class="nav-link" style="color:#38bdf8;">🔨 Đấu Giá (Dữ Liệu {auc_date_str})</a>
      <a href="#snapshotSection" class="nav-link" style="color:#f59e0b; font-weight:800;">📉 Số Liệu Mới Nhất (T11/2026)</a>
      <a href="#analyticsSection" class="nav-link">📊 12 Biểu Đồ</a>
      <button type="button" onclick="openMortgageModal('Mẫu Dự Toán Tài Chính', 1100000)" class="nav-link" style="color:#c084fc; font-weight:800; display:inline-flex; align-items:center; gap:4px; background:none; border:none; cursor:pointer; font:inherit;">🧮 Tính Vay Mua Nhà</button>
      <a href="#economicsSection" class="nav-link">🏛️ Kinh Tế Đô Thị</a>
      <a href="#fullReportSection" class="nav-link nav-link-highlight">📖 Toàn Văn Báo Cáo (10 Chương)</a>
    </div>
    <div class="nav-actions">
      <span id="langToggleSlot" style="display:inline-flex; align-items:center;"></span>
      <button type="button" onclick="handleDownloadRequest('modal')" class="btn-pdf" style="border:none; cursor:pointer;">
        📥 Tải Báo Cáo PDF (3 Bản)
      </button>
    </div>
  </nav>

  <!-- Hero -->
  <header class="hero">
    <div class="hero-badge">
      🛡️ Dữ Liệu Có Nguồn &amp; Ngày Rõ Ràng &bull; Cập nhật lúc {now_str}
    </div>
    <h1>CỔNG PHÂN TÍCH BẤT ĐỘNG SẢN GREATER ADELAIDE</h1>
    <p>Hệ thống tự động tổng hợp {total_listings} tin rao (trong đó {len(verified)} căn giá rao cận dưới ≤ $1.2M AUD (trong đó {len(verified_cross)} căn khoảng giá vượt $1.2M), {len(unknown_price)} căn chưa công bố giá; đã loại {unavailable_count} tin SOLD/UNDER CONTRACT/UNDER OFFER khỏi danh sách đang bán), trường học và an ninh chỉ ước tính theo suburb (tham khảo, kiểm tra theo địa chỉ cụ thể và năm nhập học; không phải số liệu SAPOL đã xác minh cho từng địa chỉ, không phải cam kết an toàn tuyệt đối).</p>
    <div class="hero-buttons">
      <a href="#propertySection" class="hero-btn hero-btn-primary">
        🔍 Khảo Sát {total_listings} Nhà Đang Bán
      </a>
      <a href="#proptrackSection" class="hero-btn" style="background:#f59e0b; color:#0f172a; font-weight:800;">
        📉 Số Liệu Mới Nhất T11/2026
      </a>
      <button type="button" onclick="handleDownloadRequest('modal')" class="hero-btn" style="background:#0284c7; color:white; border:none; cursor:pointer;">
        📥 Tải Báo Cáo PDF
      </button>
      <button type="button" onclick="openMortgageModal('Mẫu Dự Toán Tài Chính Toàn Vùng', 1100000)" class="hero-btn" style="background:#7c3aed; color:white; border:none; cursor:pointer; font:inherit;">
        🧮 Bảng Tính Vay &amp; Chi Phí Mua Nhà
      </button>
      <a href="#soldSection" class="hero-btn" style="background:#10b981; color:white;">
        🤝 Xem {sold_total_30d} Nhà Vừa Bán (30 ngày)
      </a>
      <a href="#fullReportSection" class="hero-btn hero-btn-secondary">
        📖 Đọc Toàn Văn Báo Cáo (10 Chương)
      </a>
    </div>
  </header>

  <!-- Data status: date / source / staleness, fed by sold-data metadata -->
  <div id="dataStatusBar" role="status" style="max-width:1240px; margin:14px auto 0; padding:10px 16px; background:#eff6ff; border:1px solid #bfdbfe; border-radius:10px; font-size:12.5px; color:#1e3a5f;">
    📅 <strong>Trạng thái dữ liệu:</strong> dữ liệu bán cập nhật {sold_updated_str} · ngày bán gần nhất {sold_ref_date} · nguồn: giao dịch tổng hợp từ các cổng công khai (Domain, realestate.com.au/Homely) và đấu giá Domain.{sold_stale_html}
  </div>

  <!-- Stats -->
  <div class="stats-container">
    <div class="stat-card">
      <div class="stat-icon" style="background:#eff6ff; color:#2563eb;">🏡</div>
      <div>
        <div class="stat-val">{total_listings} Căn</div>
        <div class="stat-lbl">Tin Rao Đang Chào Bán ({len(verified)} giá rao cận dưới ≤ $1.2M, {len(verified_cross)} khoảng giá vượt · {len(unknown_price)} chưa công bố giá)</div>
      </div>
    </div>
    <div class="stat-card">
      <div class="stat-icon" style="background:#ecfdf5; color:#059669;">🤝</div>
      <div>
        <div class="stat-val">{sold_total_7d} Căn (7 Ngày)</div>
        <div class="stat-lbl">Vừa Bán ({sold_total_30d} căn/30 ngày tới {sold_ref_date} &bull; Trung vị giá công bố 30 ngày ${sold_median_30d/1000:,.0f}k, n={sold_priced_30d})</div>
      </div>
    </div>
    <div class="stat-card">
      <div class="stat-icon" style="background:#f0fdf4; color:#059669;">🛡️</div>
      <div>
        <div class="stat-val">Ước Tính Theo Suburb*</div>
        <div class="stat-lbl">An ninh ước tính theo suburb — không phải thống kê SAPOL đã xác minh; loại trừ Elizabeth, Salisbury, Morphett Vale. *Không phải cam kết an toàn tuyệt đối.</div>
      </div>
    </div>
    <div class="stat-card">
      <div class="stat-icon" style="background:#fef3c7; color:#d97706;">💰</div>
      <div>
        <div class="stat-val">{median_price_str}</div>
        <div class="stat-lbl">Giá Rao Trung Vị (chỉ {len(verified)} căn giá rao cận dưới ≤ $1.2M)</div>
      </div>
    </div>
    <div class="stat-card">
      <div class="stat-icon" style="background:#fdf2f8; color:#db2777;">🏫</div>
      <div>
        <div class="stat-val">5 Trường Top</div>
        <div class="stat-lbl">GIHS, Norwood Int, Henley, Brighton, Unley</div>
      </div>
    </div>
  </div>


  <!-- Market Snapshot: latest external reports + own data, sourced & dated -->
  <section id="snapshotSection" class="section-box" style="border:2px solid #f59e0b; background:#fffbeb; margin:18px auto; max-width:1240px;">
    <h2 style="color:#0f172a; font-size:22px;">📉 Market Snapshot — Số Liệu Thị Trường Mới Nhất</h2>
    <p style="font-size:13px; color:#475569;">Báo cáo bên ngoài mới nhất (kiểm tra {ext_checked}). {ext_note_vi} Mỗi chỉ số ghi rõ nguồn, kỳ dữ liệu và ngày công bố; các phương pháp đo khác nhau cho kết quả khác nhau, không so sánh trực tiếp.</p>
    <div class="report-table-wrapper"><table style="width:100%; border-collapse:collapse; font-size:12.5px; text-align:left;">
      <thead><tr><th>Nguồn / Báo cáo</th><th>Kỳ dữ liệu</th><th>Số liệu Adelaide</th><th>Liên kết</th></tr></thead>
      <tbody>{ext_rows_html}</tbody>
    </table></div>
    <p style="font-size:12.5px; color:#334155; margin-top:12px;">
      <strong>Dữ liệu tự tổng hợp của trang</strong> (cập nhật {sold_updated_str}, ngày bán gần nhất {sold_ref_date}):
      7 ngày {sold_total_7d} căn · 14 ngày {sold_total_14d} căn · 30 ngày {sold_total_30d} căn
      (trung vị giá công bố 30 ngày ${sold_median_30d:,} AUD, cỡ mẫu có giá n={sold_priced_30d}).
      Tổng bản ghi mọi năm: {sold_total_all:,} ({sold_years_str}) — trung vị giá công bố năm hiện tại ${sold_median:,} AUD (n={sold_disclosed_count:,}).
      Đấu giá xác minh: {sold_auc_count}; chưa xác minh phương thức bán: {sold_unknown_count:,}.
      Tin rao: {len(verified)} căn giá rao cận dưới ≤ $1.2M ({len(verified_in)} trọn trong ngân sách, {len(verified_cross)} khoảng giá vượt $1.2M), {len(unknown_price)} căn chưa công bố giá, {len(over_price)} căn trên $1.2M.
    </p>
    <p style="font-size:12px; color:#64748b;">Báo cáo PropTrack tháng 9–10/2026 ở phần dưới là tài liệu lịch sử. Biểu đồ PNG và PDF dài hiện chỉ có tiếng Việt.</p>
  </section>


  <!-- Address Property Report module: client-side, from shipped sold data -->
  <section id="addressReportSection" class="section-box" style="border:2px solid #2563eb; background:#ffffff; margin:18px auto; max-width:1240px;">
    <h2 style="color:#0f172a; font-size:22px;">🏠 Báo Cáo Căn Nhà Theo Địa Chỉ</h2>
    <p style="font-size:13px; color:#475569;">Gõ vài ký tự để chọn địa chỉ/suburb từ gợi ý, hoặc nhập địa chỉ đầy đủ để tạo báo cáo từ dữ liệu giao dịch của trang. Chỉ mang tính tham khảo, không phải định giá.</p>
    <div style="display:flex; gap:10px; flex-wrap:wrap; margin:14px 0;">
      <div style="position:relative; flex:2 1 260px; min-width:0;">
        <input id="addrInput" type="text" autocomplete="off" autocapitalize="words" spellcheck="false" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="addrSuggestions" aria-label="Địa chỉ hoặc suburb" placeholder="Gõ số nhà, tên đường hoặc suburb…" style="width:100%; box-sizing:border-box; padding:12px 14px; border:1.5px solid #cbd5e1; border-radius:10px; font-size:14px;">
        <div id="addrSuggestions" role="listbox" aria-label="Gợi ý địa chỉ" hidden></div>
      </div>
      <select id="addrType" style="flex:1 1 150px; padding:12px; border:1.5px solid #cbd5e1; border-radius:10px; font-size:14px;">
        <option value="">Mọi loại hình</option><option>House</option><option>Townhouse</option><option>Unit</option><option>Apartment</option>
      </select>
      <select id="addrBeds" style="flex:1 1 130px; padding:12px; border:1.5px solid #cbd5e1; border-radius:10px; font-size:14px;">
        <option value="">Mọi phòng ngủ</option><option value="1">1 Phòng ngủ</option><option value="2">2 Phòng ngủ</option><option value="3">3 Phòng ngủ</option><option value="4">4 Phòng ngủ</option><option value="5">5+ Phòng ngủ</option>
      </select>
      <button type="button" id="addrBtn" disabled aria-disabled="true" title="Đang chờ dữ liệu bán" onclick="generateAddressReport()" style="flex:1 1 160px; background:linear-gradient(135deg,#2563eb,#1d4ed8); color:#fff; border:none; padding:12px 18px; border-radius:10px; font-weight:800; font-size:14px; cursor:not-allowed; opacity:0.55;">Tạo Báo Cáo</button>
      <button type="button" onclick="window.print()" style="flex:0 1 140px; background:#0f172a; color:#fff; border:none; padding:12px 18px; border-radius:10px; font-weight:700; font-size:14px; cursor:pointer;">In Báo Cáo</button>
    </div>
    <div id="addrDataStatus" class="no-print" role="status" aria-live="polite" style="font-size:12.5px; color:#475569; margin-bottom:8px;"></div>
    <div id="addrReportOut" tabindex="-1" aria-live="polite" style="font-size:13.5px; color:#334155; line-height:1.65;"></div>
  </section>
  <!-- address report JS injected from scripts/address_report.html -->

  <!-- Main Content -->
  <main class="main-wrapper">

    <!-- Property Section -->
    <section id="propertySection">
      <!-- Filters -->
      <div class="filter-card">
        <div class="filter-row">
          <span style="font-size:12px; font-weight:700; color:var(--slate-900);">Hành Lang Đô Thị:</span>
          <div class="region-pills" id="regionPills">
            <button class="pill-btn active" onclick="setRegion('all', this)">Tất cả ({total_listings})</button>
            <button class="pill-btn" onclick="setRegion('City of Burnside & Core East', this)">Burnside & Toorak Gdns</button>
            <button class="pill-btn" onclick="setRegion('City of Unley & Prestige South', this)">Unley & Unley Park</button>
            <button class="pill-btn" onclick="setRegion('City of Mitcham & Foothills', this)">Mitcham & Foothills</button>
            <button class="pill-btn" onclick="setRegion('Norwood, Campbelltown & North-East Core', this)">Norwood & Campbelltown</button>
            <button class="pill-btn" onclick="setRegion('Western Coastal & Beachside', this)">Ven Biển Henley/Brighton</button>
            <button class="pill-btn" onclick="setRegion('Adelaide Hills & North-East Enclaves', this)">Adelaide Hills & Golden Grove</button>
          </div>
        </div>
        <div class="filter-inputs">
          <input type="text" id="searchInput" class="search-input" placeholder="🔍 Tìm kiếm địa chỉ, vùng ngoại ô (suburb), trường học..." oninput="renderProperties()">
          <select id="typeFilter" class="select-input" onchange="renderProperties()">
            <option value="all">Mọi loại hình</option>
            <option value="House">Freestanding House</option>
            <option value="Townhouse">Townhouse</option>
            <option value="Unit">Unit / Villa Trệt</option>
          </select>
          <select id="sortFilter" class="select-input" onchange="renderProperties()">
            <option value="dist">Gần Wilgena Ave, Myrtle Bank nhất (ước tính)</option>
            <option value="price_asc">Giá: Thấp đến Cao</option>
            <option value="price_desc">Giá: Cao đến Thấp</option>
          </select>
        </div>
      </div>

      <!-- Properties Grid -->
      <div class="grid-header">
        <div class="grid-title">Danh Sách Bất Động Sản Đang Rao (<span id="matchCount">{total_listings}</span> căn phù hợp)</div>
        <div style="font-size:12px; color:var(--slate-600);">Khoảng cách đo thẳng từ điểm tham chiếu Wilgena Ave, Myrtle Bank (tâm suburb) — không phải khoảng cách tới Adelaide CBD</div>
      </div>
      <div class="property-grid" id="propertyGrid"></div>
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-top:14px;">
        <span id="propsShowing" style="font-size:12px; font-weight:700; color:#334155;"></span>
        <button type="button" id="propsLoadMore" onclick="loadMoreProps()" style="background:#2563eb; color:white; border:none; padding:9px 20px; border-radius:8px; font-weight:800; font-size:12.5px; cursor:pointer;">Xem thêm</button>
      </div>
    </section>
    <!-- Recently Sold Properties Section (Private Treaty + Auction) -->
    <section id="soldSection" class="section-box" style="border: 2px solid #059669; background: #ffffff;">
      <div class="section-head" style="border-bottom: 2px solid #d1fae5; padding-bottom: 14px; margin-bottom: 18px;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
          <div>
            <div style="display:inline-block; background:#059669; color:white; font-size:11px; font-weight:800; padding:4px 10px; border-radius:6px; margin-bottom:6px; text-transform:uppercase; letter-spacing:0.5px;">
              Giao Dịch Đã Ghi Nhận &bull; Phương Thức Bán Chỉ Ghi Khi Xác Minh Được
            </div>
            <h2 style="color:#0f172a; font-size:22px; margin-top:2px;">🤝 Báo Cáo Nhà Vừa Bán &amp; Giá Bán Chốt Thực Tế</h2>
            <p style="font-size:13px; color:#475569;">
              Theo dõi sát sao các bất động sản vừa giao dịch thành công trên 137 vùng an toàn tại Adelaide. Đầy đủ cả hình thức đàm phán thông thường và đấu giá.
            </p>
          </div>
          <div>
            <span style="background:#ecfdf5; border:1px solid #a7f3d0; color:#047857; font-size:12px; font-weight:700; padding:8px 16px; border-radius:6px; display:inline-flex; align-items:center; gap:6px;">
              🛡️ Phạm Vi Quét: 137 Suburb (theo tiêu chí trang)
            </span>
          </div>
        </div>
      </div>

      <!-- Sold KPI Grid -->
      <div class="auction-kpi-grid">
        <div class="auction-kpi-card" style="border-left:4px solid #059669;">
          <div class="auction-kpi-val" style="color:#059669;">{sold_total_7d} Căn (7 Ngày)</div>
          <div class="auction-kpi-lbl">Nhà Vừa Bán Tuần Qua</div>
          <div class="auction-kpi-sub">14 ngày: {sold_total_14d} căn &bull; 30 ngày: {sold_total_30d} căn</div>
        </div>
        <div class="auction-kpi-card" style="border-left:4px solid #0284c7;">
          <div class="auction-kpi-val" style="color:#0284c7;">${sold_median/1000:,.0f}k AUD</div>
          <div class="auction-kpi-lbl">Trung Vị Giá Công Bố — Năm Hiện Tại</div>
          <div class="auction-kpi-sub">Cỡ mẫu có giá năm hiện tại: n={sold_disclosed_count:,}; tổng bản ghi mọi năm {sold_total_all:,} ({sold_years_str})</div>
        </div>
        <div class="auction-kpi-card" style="border-left:4px solid #10b981;">
          <div class="auction-kpi-val" style="color:#10b981;">{sold_unknown_count:,}</div>
          <div class="auction-kpi-lbl">Chưa Xác Minh Phương Thức Bán</div>
          <div class="auction-kpi-sub">Không suy đoán là bán thỏa thuận khi nguồn không ghi rõ</div>
        </div>
        <div class="auction-kpi-card" style="border-left:4px solid #8b5cf6;">
          <div class="auction-kpi-val" style="color:#8b5cf6;">{sold_auc_count} Căn Đấu Giá</div>
          <div class="auction-kpi-lbl">Bán Qua Sàn Đấu Giá</div>
          <div class="auction-kpi-sub">Năm hiện tại: {sold_auc_cur} · Lịch sử: {sold_auc_hist} · Chiếm {sold_auc_count/max(sold_total_all,1)*100:.1f}% tổng bản ghi mọi năm</div>
        </div>
      </div>

      <!-- Callout to Charts 9, 10 & 11 (Sold Analytics) -->
      <div style="background: linear-gradient(135deg, #ecfdf5 0%, #f0fdf4 100%); border: 1.5px solid #a7f3d0; border-radius: 8px; padding: 14px 18px; margin-bottom: 18px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
        <div style="display:flex; align-items:center; gap:12px;">
          <span style="font-size:28px;">📊</span>
          <div>
            <div style="font-weight:800; color:#065f46; font-size:14px;">Báo Cáo Chuyên Sâu Nhà Đã Bán &amp; Giá Bán Thực Tế ({sold_total_all:,} Bản Ghi Mọi Năm Toàn Greater Adelaide)</div>
            <div style="font-size:12px; color:#047857; margin-top:2px;">Xem chi tiết theo: Chu kỳ 2 năm (BĐ 9), Phân loại nhà &amp; Số PN (BĐ 10), 6 Vùng an toàn (BĐ 11), và Chu kỳ tuần theo Loại nhà &amp; PN (BĐ 12).</div>
          </div>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <a href="#analyticsSection" onclick="switchChart(9, document.querySelectorAll('.chart-tab-btn')[8])" style="background:#059669; color:white; font-size:11.5px; font-weight:700; padding:6px 12px; border-radius:6px; text-decoration:none; display:inline-flex; align-items:center; gap:4px; box-shadow:0 2px 4px rgba(5,150,105,0.2);">
            📈 BĐ 9: Chu Kỳ 2 Năm &rarr;
          </a>
          <a href="#analyticsSection" onclick="switchChart(10, document.querySelectorAll('.chart-tab-btn')[9])" style="background:#0284c7; color:white; font-size:11.5px; font-weight:700; padding:6px 12px; border-radius:6px; text-decoration:none; display:inline-flex; align-items:center; gap:4px; box-shadow:0 2px 4px rgba(2,132,199,0.2);">
            🏡 BĐ 10: Loại Nhà &amp; PN &rarr;
          </a>
          <a href="#analyticsSection" onclick="switchChart(11, document.querySelectorAll('.chart-tab-btn')[10])" style="background:#0d9488; color:white; font-size:11.5px; font-weight:700; padding:6px 12px; border-radius:6px; text-decoration:none; display:inline-flex; align-items:center; gap:4px; box-shadow:0 2px 4px rgba(13,148,136,0.2);">
            🛡️ BĐ 11: 6 Vùng An Toàn &rarr;
          </a>
          <a href="#analyticsSection" onclick="switchChart(12, document.querySelectorAll('.chart-tab-btn')[11])" style="background:#7c3aed; color:white; font-size:11.5px; font-weight:700; padding:6px 12px; border-radius:6px; text-decoration:none; display:inline-flex; align-items:center; gap:4px; box-shadow:0 2px 4px rgba(124,58,237,0.2);">
            📆 BĐ 12: Tuần Loại Nhà &amp; PN &rarr;
          </a>
        </div>
      </div>

      <!-- Sold Filters & Search -->
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:12px;">
        <div style="font-size:13.5px; font-weight:800; color:#0f172a;">
          100 giao dịch gần nhất (mọi năm, xếp theo ngày bán) — khớp bộ lọc: <span id="soldMatchCount" style="color:#059669;">—</span> căn:
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <input type="text" id="soldSearch" class="search-input" style="padding:6px 12px; font-size:12px; width:180px;" placeholder="Tìm suburb, đường..." oninput="filterSoldTable()">
          <select id="soldFilterPropType" class="select-input" style="padding:6px 10px; font-size:12px;" onchange="filterSoldTable()">
            <option value="all">Mọi loại nhà (All Types)</option>
            <option value="House">🏡 House (Nhà riêng)</option>
            <option value="Townhouse">🏘️ Townhouse (Nhà liên kế)</option>
            <option value="Unit">🏢 Unit / Villa (Căn hộ thấp tầng)</option>
            <option value="Apartment">🏙️ Apartment (Chung cư)</option>
          </select>
          <select id="soldFilterBedrooms" class="select-input" style="padding:6px 10px; font-size:12px;" onchange="filterSoldTable()">
            <option value="all">Mọi phòng ngủ</option>
            <option value="1">1 Phòng ngủ</option>
            <option value="2">2 Phòng ngủ</option>
            <option value="3">3 Phòng ngủ</option>
            <option value="4">4 Phòng ngủ</option>
            <option value="5+">5+ Phòng ngủ</option>
          </select>
          <select id="soldFilterRegion" class="select-input" style="padding:6px 10px; font-size:12px; max-width:180px;" onchange="filterSoldTable()">
            <option value="all">Mọi khu vực (All Regions)</option>
            <option value="Western Coastal Corridors">Western Coastal</option>
            <option value="Norwood, Campbelltown & North-East Core">Norwood &amp; Campbelltown</option>
            <option value="City of Mitcham & Foothills">Mitcham &amp; Foothills</option>
            <option value="Adelaide Hills & Tea Tree Gully Safe Enclaves">Hills &amp; Tea Tree Gully</option>
            <option value="City of Burnside & Core East">Burnside &amp; Core East</option>
            <option value="City of Unley & Prestige South">Unley &amp; Prestige South</option>
          </select>
          <select id="soldFilterTime" class="select-input" style="padding:6px 10px; font-size:12px;" onchange="filterSoldTable()">
            <option value="30d">30 ngày tới {sold_ref_date} ({sold_total_30d} căn)</option>
            <option value="14d">14 ngày tới {sold_ref_date} ({sold_total_14d} căn)</option>
            <option value="7d">7 ngày tới {sold_ref_date} ({sold_total_7d} căn)</option>
            <option value="all">Tất cả ({sold_total_all} căn)</option>
          </select>
          <select id="soldFilterType" class="select-input" style="padding:6px 10px; font-size:12px;" onchange="filterSoldTable()">
            <option value="all">Mọi hình thức</option>
            <option value="Unknown">Chưa xác minh phương thức bán</option>
            <option value="Auction">Bán đấu giá (Auction, xác minh)</option>
          </select>
          <select id="soldFilterPrice" class="select-input" style="padding:6px 10px; font-size:12px;" onchange="filterSoldTable()">
            <option value="all">Mọi trạng thái giá</option>
            <option value="Disclosed">Đã công bố giá</option>
            <option value="Undisclosed">Chờ công bố (Bảo mật)</option>
          </select>
          <select id="soldSort" class="select-input" style="padding:6px 10px; font-size:12px;" onchange="filterSoldTable()">
            <option value="date_desc">Ngày bán mới nhất</option>
            <option value="price_asc">Giá: Thấp &rarr; Cao</option>
            <option value="price_desc">Giá: Cao &rarr; Thấp</option>
            <option value="dist">Gần trung tâm Adelaide nhất</option>
          </select>
        </div>
      </div>

      <div id="soldDataStatus" role="status" aria-live="polite" style="font-size:12.5px; color:#475569; margin-bottom:10px;"></div>
      <!-- Scrollable Sold Table -->
      <div class="auction-table-scroll" style="max-height: 560px;">
        <table class="auction-table">
          <thead>
            <tr>
              <th>Ngày bán &amp; Địa chỉ / Suburb</th>
              <th>Loại hình / Phòng</th>
              <th>Hình thức bán</th>
              <th>Mức giá chốt</th>
              <th>Thao tác</th>
            </tr>
          </thead>
          <tbody id="soldTableBody">
            <!-- Populated via JavaScript -->
          </tbody>
        </table>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-top:10px;">
        <span id="soldShowing" style="font-size:12px; font-weight:700; color:#334155;"></span>
        <button type="button" id="soldLoadMore" onclick="loadMoreSold()" style="background:#059669; color:white; border:none; padding:8px 18px; border-radius:8px; font-weight:800; font-size:12.5px; cursor:pointer;">Xem thêm</button>
      </div>
      <div style="font-size:11.5px; color:#64748b; margin-top:8px; text-align:right;">
        * Dữ liệu bán từ các đại lý BĐS Nam Úc &amp; Homely. Cập nhật ngày {now_str}.
      </div>
    </section>

    <!-- Domain Weekly Auction Intelligence Section -->
    <section id="auctionSection" class="section-box" style="border: 2px solid #0284c7; background: #ffffff;">
      <div class="section-head" style="border-bottom: 2px solid #e0f2fe; padding-bottom: 14px; margin-bottom: 18px;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
          <div>
            <div style="display:inline-block; background:#0284c7; color:white; font-size:11px; font-weight:800; padding:4px 10px; border-radius:6px; margin-bottom:6px; text-transform:uppercase; letter-spacing:0.5px;">
              Dữ Liệu Đấu Giá Chính Thức Từ Domain.com.au &bull; Adelaide
            </div>
            <h2 style="color:#0f172a; font-size:22px; margin-top:2px;">🔨 Đấu Giá Adelaide — Dữ Liệu Lịch Sử Trong Bộ Dữ Liệu ({auc_date_str})</h2>
            <p style="font-size:13px; color:#475569;">
              Theo dõi sát sao áp lực thị trường qua tỷ lệ chốt thành công (Clearance Rate) và danh sách chi tiết các căn nhà bán tại sàn đấu giá.
            </p>
          </div>
          <div>
            <a href="https://www.domain.com.au/auction-results/adelaide/" target="_blank" rel="noopener noreferrer" style="background:#0284c7; color:white; font-size:12px; font-weight:700; padding:8px 16px; border-radius:6px; display:inline-flex; align-items:center; gap:6px;">
              Xem trang gốc trên Domain.com.au &rarr;
            </a>
          </div>
        </div>
      </div>

      <!-- Auction KPI Grid -->
      <div class="auction-kpi-grid">
        <div class="auction-kpi-card" style="border-left:4px solid #0284c7;">
          <div class="auction-kpi-val" style="color:#0284c7;">{auc_clearance:.1f}%</div>
          <div class="auction-kpi-lbl">Tỷ Lệ Chốt Thành Công</div>
          <div class="auction-kpi-sub">Cùng kỳ năm trước: {auc_last_year:.1f}%</div>
        </div>
        <div class="auction-kpi-card" style="border-left:4px solid #059669;">
          <div class="auction-kpi-val" style="color:#059669;">${auc_median/1000:,.0f}k AUD</div>
          <div class="auction-kpi-lbl">Giá Trung Vị Đấu Giá</div>
          <div class="auction-kpi-sub">Tổng DS: ${auc_total_sales/1000000:,.1f}M AUD</div>
        </div>
        <div class="auction-kpi-card" style="border-left:4px solid #2563eb;">
          <div class="auction-kpi-val" style="color:#2563eb;">{auc_sold} / {auc_listed}</div>
          <div class="auction-kpi-lbl">Căn Đã Bán / Đưa Ra Đấu Giá</div>
          <div class="auction-kpi-sub">Bán trước + Bán tại sàn</div>
        </div>
        <div class="auction-kpi-card" style="border-left:4px solid #d97706;">
          <div class="auction-kpi-val" style="color:#d97706;">{auc_passed_in} Căn</div>
          <div class="auction-kpi-lbl">Không Đạt Giá Kỳ Vọng (Passed In)</div>
          <div class="auction-kpi-sub">Rút lui (Withdrawn): {auc_withdrawn} căn</div>
        </div>
      </div>

      <!-- Auction Table Search & Filters -->
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:12px;">
        <div style="font-size:13.5px; font-weight:800; color:#0f172a;">
          Danh Sách {len(auc_listings)} Bất Động Sản Trong Phiên Đấu Giá Vừa Qua:
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <input type="text" id="auctionSearch" class="search-input" style="padding:6px 12px; font-size:12px; width:220px;" placeholder="Tìm theo suburb, đường..." oninput="filterAuctionTable()">
          <select id="auctionFilterResult" class="select-input" style="padding:6px 10px; font-size:12px;" onchange="filterAuctionTable()">
            <option value="all">Tất cả kết quả</option>
            <option value="sold">✅ Tất cả nhà ĐÃ BÁN (31 căn)</option>
            <option value="AUSD">Đã bán tại sàn (AUSD)</option>
            <option value="AUSP">Đã bán trước (AUSP)</option>
            <option value="AUPI">Không bán được (AUPI)</option>
            <option value="AUW">Rút khỏi đấu giá (AUW)</option>
          </select>
        </div>
      </div>

      <!-- Scrollable Auction Table -->
      <div class="auction-table-scroll">
        <table class="auction-table">
          <thead>
            <tr>
              <th>Địa chỉ &amp; Suburb</th>
              <th>Loại hình / Phòng</th>
              <th>Kết quả đấu giá</th>
              <th>Mức giá chốt</th>
              <th>Đại lý (Agency)</th>
              <th>Thao tác</th>
            </tr>
          </thead>
          <tbody id="auctionTableBody">
            <!-- Populated via JavaScript -->
          </tbody>
        </table>
      </div>
      <div style="font-size:11.5px; color:#64748b; margin-top:8px; text-align:right;">
        * Dữ liệu lịch sử trong bộ dữ liệu của trang, nguồn Domain Group, ngày {auc_date_str} — không phải tuần hiện tại. Số đấu giá mới nhất xem ở Market Snapshot (Domain tuần 13–19/12/2026, sơ bộ).
      </div>
    </section>

    <!-- Analytics Section -->
    <section id="analyticsSection" class="section-box">
      <div class="section-head">
        <h2>📊 Hệ Thống 12 Biểu Đồ Thẩm Định Thị Trường Adelaide</h2>
        <p style="font-size:12.5px; color:var(--slate-600);">Dữ liệu độc quyền phân tích rủi ro, cung cầu, phân loại hình nhà, số phòng ngủ, xu hướng giá tuần và chu kỳ bán 2 năm bởi Toan Nguyen In OZ.</p>
      </div>

      <div class="chart-tabs">
        <button class="chart-tab-btn active" onclick="switchChart(1, this)">1. Giá Trung Vị Theo Vùng</button>
        <button class="chart-tab-btn" onclick="switchChart(2, this)">2. Tương Quan Cự Ly &amp; Giá</button>
        <button class="chart-tab-btn" onclick="switchChart(3, this)">3. Bản Đồ Nguồn Cung Mới</button>
        <button class="chart-tab-btn" onclick="switchChart(4, this)">4. Phân Hóa Cắt Giảm Di Trú</button>
        <button class="chart-tab-btn" onclick="switchChart(5, this)">5. Ước Tính An Ninh Theo Suburb (Tham Khảo)</button>
        <button class="chart-tab-btn" onclick="switchChart(6, this)">6. Ma Trận Giá vs Đất vs Lối Sống</button>
        <button class="chart-tab-btn" onclick="switchChart(7, this)">7. Chi Phí House vs Townhouse vs Unit</button>
        <button class="chart-tab-btn" onclick="switchChart(8, this)" style="border: 2px solid #0284c7; font-weight:800; color:#0284c7;">8. Xu Hướng Giá &amp; Đấu Giá (Lịch Sử)</button>
        <button class="chart-tab-btn" onclick="switchChart(9, this)" style="border: 2px solid #059669; font-weight:800; color:#059669;">9. Chu Kỳ Nhà Bán &amp; Giá 2 Năm</button>
        <button class="chart-tab-btn" onclick="switchChart(10, this)" style="border: 2px solid #0284c7; font-weight:800; color:#0284c7;">10. Loại Nhà &amp; Số Phòng Ngủ</button>
        <button class="chart-tab-btn" onclick="switchChart(11, this)" style="border: 2px solid #0d9488; font-weight:800; color:#0d9488;">11. Nhà Bán Theo 6 Vùng An Toàn</button>
        <button class="chart-tab-btn" onclick="switchChart(12, this)" style="border: 2px solid #7c3aed; font-weight:800; color:#7c3aed;">12. Chu Kỳ Tuần: Loại Nhà &amp; Số PN</button>
      </div>

      <div class="chart-display">
        <img id="activeChartImg" src="reports/charts/chart1_median_prices.png" alt="Adelaide Real Estate Chart" class="chart-img">
      </div>
    </section>

    <!-- PropTrack September 2026 Official Home Price Report Section -->
    <section id="proptrackSection" class="section-box" style="border: 2px solid #f59e0b; background: linear-gradient(to bottom, #ffffff, #fffbeb);">
      <div class="section-head" style="border-bottom: 2px solid #fde68a; padding-bottom: 14px; margin-bottom: 18px;">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:10px;">
          <div>
            <div style="display:inline-block; background:#d97706; color:white; font-size:11px; font-weight:800; padding:4px 10px; border-radius:6px; margin-bottom:8px; text-transform:uppercase; letter-spacing:0.5px;">
              Báo Cáo Chính Thức &bull; PropTrack / realestate.com.au (01/10/2026)
            </div>
            <h2 style="color:#92400e; font-size:23px; margin:0 0 6px 0;">📉 Adelaide Giảm Giá Nhà Mạnh Nhất Toàn Úc Tháng 9/2026 (-0.6%)</h2>
            <p style="font-size:13.5px; color:#451a03; font-weight:500; margin:0;">
              Chuyên gia kinh tế cao cấp Eleanor Creagh công bố: Tháng giảm thứ 4 liên tiếp, giá hạ -2.5% từ đỉnh tháng 5/2026. Tuy nhiên vẫn <strong>tăng +5.6% so với cùng kỳ năm trước</strong>.
            </p>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <button type="button" onclick="handleDownloadRequest('october')" class="badge" style="background:#d97706; color:white; border:none; padding:8px 14px; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer; box-shadow:0 2px 6px rgba(217,119,6,0.3);">
              📥 Tải Báo Cáo Tháng 10 PDF
            </button>
            <button type="button" onclick="handleViewMarkdownReport()" class="badge" style="background:#b45309; color:white; border:none; padding:8px 14px; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer;">
              📄 Xem Toàn Văn MD
            </button>
          </div>
        </div>
      </div>

      <!-- KPI Summary Cards -->
      <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap:12px; margin-bottom:20px;">
        <div style="background:white; border:1px solid #fde68a; border-radius:10px; padding:14px; box-shadow:0 2px 5px rgba(217,119,6,0.06); text-align:center;">
          <div style="font-size:11px; font-weight:700; color:#92400e; text-transform:uppercase;">Biến Động Tháng 9/2026</div>
          <div style="font-size:26px; font-weight:900; color:#dc2626; margin:4px 0;">-0.6%</div>
          <div style="font-size:11.5px; color:#78350f;">Mức giảm mạnh nhất trong các thủ phủ Úc</div>
        </div>
        <div style="background:white; border:1px solid #fde68a; border-radius:10px; padding:14px; box-shadow:0 2px 5px rgba(217,119,6,0.06); text-align:center;">
          <div style="font-size:11px; font-weight:700; color:#92400e; text-transform:uppercase;">So Với Đỉnh (Tháng 5/2026)</div>
          <div style="font-size:26px; font-weight:900; color:#ea580c; margin:4px 0;">-2.5%</div>
          <div style="font-size:11.5px; color:#78350f;">Tháng giảm thứ 4 liên tiếp (chu kỳ hạ nhiệt)</div>
        </div>
        <div style="background:white; border:1px solid #fde68a; border-radius:10px; padding:14px; box-shadow:0 2px 5px rgba(217,119,6,0.06); text-align:center;">
          <div style="font-size:11px; font-weight:700; color:#92400e; text-transform:uppercase;">Tăng Trưởng 12 Tháng (YoY)</div>
          <div style="font-size:26px; font-weight:900; color:#16a34a; margin:4px 0;">+5.6%</div>
          <div style="font-size:11.5px; color:#78350f;">Vẫn duy trì đà tăng trung hạn rất vững chắc</div>
        </div>
        <div style="background:white; border:1px solid #fde68a; border-radius:10px; padding:14px; box-shadow:0 2px 5px rgba(217,119,6,0.06); text-align:center;">
          <div style="font-size:11px; font-weight:700; color:#92400e; text-transform:uppercase;">Giá Trung Vị Toàn Vùng</div>
          <div style="font-size:26px; font-weight:900; color:#2563eb; margin:4px 0;">$915,000</div>
          <div style="font-size:11.5px; color:#78350f;">Mức giá trung bình nhà ở Adelaide</div>
        </div>
      </div>

      <!-- Trang 1: Comparative Table -->
      <div style="background:white; border-radius:10px; border:1px solid #fde68a; padding:16px; margin-bottom:16px;">
        <h4 style="color:#92400e; font-size:14px; margin:0 0 10px 0; display:flex; align-items:center; gap:6px;">
          📊 1. So Sánh Biến Động Giá Các Thủ Phủ Úc (Tháng 9/2026)
        </h4>
        <table style="width:100%; border-collapse:collapse; font-size:12.5px; text-align:left;">
          <thead>
            <tr style="background:#fef3c7; color:#78350f;">
              <th style="padding:6px 8px; border-bottom:1px solid #fde68a;">Thành Phố / Vùng</th>
              <th style="padding:6px 8px; border-bottom:1px solid #fde68a; text-align:right;">Tháng 9 (MoM)</th>
              <th style="padding:6px 8px; border-bottom:1px solid #fde68a; text-align:right;">So Với Đỉnh</th>
            </tr>
          </thead>
          <tbody>
            <tr style="background:#fff7ed; font-weight:700;">
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6;">📍 Adelaide</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#dc2626;">-0.6%</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#dc2626;">-2.5% (từ T5/26)</td>
            </tr>
            <tr>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6;">Sydney</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#dc2626;">-0.3%</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#475569;">-3.8%</td>
            </tr>
            <tr>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6;">Perth</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#dc2626;">-0.3%</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#475569;">-1.2%</td>
            </tr>
            <tr>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6;">Melbourne</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#dc2626;">-0.2%</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#475569;">-4.6%</td>
            </tr>
            <tr>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6;">Brisbane</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#dc2626;">-0.2%</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#475569;">-1.8%</td>
            </tr>
            <tr>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6;">Darwin</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#16a34a;">+0.1%</td>
              <td style="padding:6px 8px; border-bottom:1px solid #f3f4f6; text-align:right; color:#475569;">Ổn định</td>
            </tr>
            <tr style="background:#f8fafc; font-weight:700;">
              <td style="padding:6px 8px; border-bottom:1px solid #e2e8f0;">Toàn Nước Úc (National)</td>
              <td style="padding:6px 8px; border-bottom:1px solid #e2e8f0; text-align:right; color:#dc2626;">-0.2%</td>
              <td style="padding:6px 8px; border-bottom:1px solid #e2e8f0; text-align:right; color:#dc2626;">-3.3% (từ T3/26)</td>
            </tr>
          </tbody>
        </table>
        <p style="font-size:11.5px; color:#64748b; margin:8px 0 0 0; line-height:1.4;">
          * Adelaide, Brisbane, Perth từng dẫn đầu sức đề kháng ở chu kỳ trước, nay đã bắt đầu chịu áp lực điều chỉnh tương tự.
        </p>
      </div>

      <!-- Lock Banner for Unregistered (Page 1 end) -->
      <div id="proptrackLockBanner" class="premium-lock-overlay" style="display:none; margin:16px 0; background:linear-gradient(135deg, #fffbeb, #fef3c7); border:2px dashed #f59e0b;">
        <div style="font-size:36px; margin-bottom:8px;">🔒</div>
        <h4 style="color:#92400e; font-size:17px; margin:0 0 6px 0; font-weight:800;">Bạn Đang Xem Trang 1 Của Báo Cáo PropTrack</h4>
        <p style="color:#78350f; max-width:600px; font-size:12.5px; line-height:1.5; margin:0 0 16px 0;">
          Nội dung đầy đủ mở tự do — <strong>Trang 2 &amp; 3</strong>: Phân tích chi tiết 4 đợt tăng lãi suất RBA, khoảng cách kỳ vọng buyer/seller, và 4 chiến lược thực chiến cho First Home Buyers, Buyers, Sellers và Investors.
        </p>
        <button type="button" onclick="document.getElementById('fullReportSection').scrollIntoView({{behavior:'smooth'}})" style="background:#d97706; color:white; border:none; padding:10px 22px; border-radius:8px; font-weight:800; font-size:13px; cursor:pointer; box-shadow:0 3px 10px rgba(217,119,6,0.3);">
          📖 Xem Toàn Bộ Trang 2 &amp; 3
        </button>
      </div>

      <!-- Trang 2: Extended Content (Hidden when not logged in) -->
      <div id="proptrackExtendedContent">
        <div style="background:white; border-radius:10px; border:1px solid #fde68a; padding:16px; margin-bottom:16px;">
          <h4 style="color:#92400e; font-size:14px; margin:0 0 10px 0;">
            📉 2. Nguyên Nhân Khiến Giá Nhà Adelaide Hạ Nhiệt
          </h4>
          <ul style="font-size:12.5px; color:#475569; margin:0; padding-left:18px; line-height:1.6;">
            <li><strong>Lãi suất RBA cao (4.60%):</strong> 4 đợt tăng lãi suất trong năm 2026 làm giảm khoảng 15% hạn mức vay tối đa của các hộ gia đình. Ngân sách $800k trước đây nay bị co hẹp còn khoảng $680k-$710k.</li>
            <li><strong>Mùa Bán Mùa Xuân (Spring Selling) hạ nhiệt:</strong> Tỷ lệ đấu giá thành công (Clearance Rate) ở mức yếu, thời gian rao bán (Days on Market) kéo dài hơn.</li>
            <li><strong>Khoảng cách kỳ vọng (Expectation Gap):</strong> Người bán vẫn neo theo giá đỉnh quý 1/2026, trong khi người mua thận trọng tính toán dòng tiền trả góp hàng tháng.</li>
            <li><strong>Phân hóa House vs Unit:</strong> Giá House toàn quốc giảm -0.3% MoM (-0.4% YoY), trong khi Units giữ giá phẳng 0.0% (+1.8% YoY) nhờ tính vừa túi tiền (affordability).</li>
          </ul>
        </div>

        <!-- Strategy Pillars for Stakeholders -->
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap:14px;">
          <div style="background:white; padding:14px; border-radius:8px; border-left:4px solid #16a34a; box-shadow:0 1px 3px rgba(0,0,0,0.05);">
            <h5 style="color:#15803d; font-size:13.5px; margin:0 0 6px 0;">🎯 First Home Buyers (Mua Nhà Lần Đầu)</h5>
            <p style="font-size:12px; color:#475569; margin:0; line-height:1.5;">
              Tận dụng gói <strong>5% Deposit Scheme</strong>, hỗ trợ <strong>$15,000 FHOG</strong> của Nam Úc và miễn Stamp Duty. Đừng chỉ nhìn vào tiền cọc, hãy dùng công cụ bên dưới kiểm tra khả năng trả nợ (Mortgage Stress threshold 30% thu nhập).
            </p>
          </div>

          <div style="background:white; padding:14px; border-radius:8px; border-left:4px solid #2563eb; box-shadow:0 1px 3px rgba(0,0,0,0.05);">
            <h5 style="color:#1d4ed8; font-size:13.5px; margin:0 0 6px 0;">🔑 Người Mua Nhà (Buyers &amp; Upgraders)</h5>
            <p style="font-size:12px; color:#475569; margin:0; line-height:1.5;">
              Cán cân đàm phán đang nghiêng về người mua: có nhiều lựa chọn hơn, thời gian xem xét kỹ hợp đồng và thẩm định công trình (building inspection), dễ mặc cả điều khoản thanh toán dài hạn.
            </p>
          </div>

          <div style="background:white; padding:14px; border-radius:8px; border-left:4px solid #ea580c; box-shadow:0 1px 3px rgba(0,0,0,0.05);">
            <h5 style="color:#c2410c; font-size:13.5px; margin:0 0 6px 0;">🏷️ Người Bán Nhà (Sellers)</h5>
            <p style="font-size:12px; color:#475569; margin:0; line-height:1.5;">
              Tránh bẫy định giá neo theo đỉnh cũ khiến nhà bị ứ đọng nhiều tháng. Cần thẩm định giá thực tế theo 30 ngày gần nhất, chỉnh trang hình ảnh và linh hoạt đón nhận các đề nghị mua có điều kiện tài chính tốt.
            </p>
          </div>

          <div style="background:white; padding:14px; border-radius:8px; border-left:4px solid #7c3aed; box-shadow:0 1px 3px rgba(0,0,0,0.05);">
            <h5 style="color:#6d28d9; font-size:13.5px; margin:0 0 6px 0;">📈 Nhà Đầu Tư (Investors)</h5>
            <p style="font-size:12px; color:#475569; margin:0; line-height:1.5;">
              Cơ hội gom bất động sản tại các suburb nội đô có trường điểm và hạ tầng mạnh (vốn trước đây bị tranh mua gay gắt). Ưu tiên dòng tiền cho thuê (Rental Yield) và tỷ lệ trống cực thấp của Adelaide (&lt;1.0%).
            </p>
          </div>
        </div>

        <div style="margin-top:16px; background:#fef3c7; border:1px solid #fde68a; border-radius:8px; padding:12px 16px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
          <div style="font-size:12.5px; color:#92400e;">
            💡 <strong>Bạn muốn tính thử khoản vay cho mức giá trung vị Adelaide $915,000 AUD?</strong>
          </div>
          <button onclick="openMortgageModal('Mẫu Giá Trung Vị Adelaide Tháng 9/2026 (PropTrack)', 915000)" style="background:#d97706; color:white; border:none; padding:8px 16px; border-radius:6px; font-weight:700; font-size:12px; cursor:pointer;">
            🧮 Mở Máy Tính Tài Chính Cho Nhà $915,000
          </button>
        </div>
      </div>
    </section>

    <!-- Academic Urban Economics Research Section -->
    
    <section id="methodologySection" class="section-box" style="background:#ffffff;">
      <h2 style="color:#0f172a; font-size:20px;">🔎 Phương Pháp, Nguồn Dữ Liệu &amp; Giới Hạn (Methodology)</h2>
      <ul style="font-size:13px; color:#334155; line-height:1.7; padding-left:18px;">
        <li><strong>Nguồn:</strong> tin rao và giao dịch tổng hợp từ các cổng công khai (Domain, realestate.com.au/Homely), đấu giá Domain, và báo cáo bên ngoài ghi rõ ở Market Snapshot (Cotality, PropTrack/REA, Domain, SA Valuer-General/REISA). Trang không sở hữu dữ liệu gốc; quyền tái phân phối thuộc về nguồn — số liệu chỉ để tham khảo.</li>
        <li><strong>Cỡ mẫu &amp; ngày:</strong> mọi chỉ số chính ghi kỳ dữ liệu, ngày cập nhật và cỡ mẫu (n). Cửa sổ 7/14/30 ngày tính lùi từ ngày bán gần nhất trong dữ liệu, không phải từ hôm nay nếu dữ liệu cũ.</li>
        <li><strong>Giá trung vị:</strong> chỉ tính trên giao dịch/tin rao có giá công bố; căn chưa công bố giá không bao giờ được tính là dưới $1.2M.</li>
        <li><strong>Phương thức bán:</strong> chỉ ghi "đấu giá" khi đối chiếu được; còn lại ghi "chưa xác minh", không suy đoán bán thỏa thuận.</li>
        <li><strong>An ninh theo suburb:</strong> ước tính theo suburb — không phải thống kê SAPOL đã xác minh; chỉ mang tính tham khảo tương đối, không phải cam kết an toàn tuyệt đối cho bất kỳ địa chỉ nào.</li>
        <li><strong>Trường học:</strong> ranh giới trường thay đổi theo địa chỉ cụ thể và năm nhập học — kiểm tra tại Department for Education SA trước khi quyết định.</li>
        <li><strong>Thuế &amp; vay:</strong> thang thuế trước bạ theo RevenueSA (kiểm tra 27/12/2026); miễn thuế first-home chỉ cho nhà mới/off-the-plan/đất xây nhà, không trần giá. Đây là ước tính, không phải tư vấn tài chính/pháp lý.</li>
      </ul>
    </section>
    <section id="economicsSection" class="section-box" style="border: 2px solid #3b82f6; background: linear-gradient(to bottom, #ffffff, #eff6ff);">
      <div class="section-head" style="border-bottom: 2px solid #bfdbfe; padding-bottom: 14px; margin-bottom: 18px;">
        <div style="display:inline-block; background:#2563eb; color:white; font-size:11px; font-weight:800; padding:4px 10px; border-radius:6px; margin-bottom:8px; text-transform:uppercase; letter-spacing:0.5px;">
          Nghiên Cứu Học Thuật &amp; Bằng Chứng RBA
        </div>
        <h2 style="color:#1e3a8a; font-size:22px;">🏛️ Vì Sao Cung Nhà Ngoại Ô Tăng Thì Giá Đất Nội Đô Lại Tăng?</h2>
        <p style="font-size:13.5px; color:#334155; font-weight:500;">
          Giải mã nghịch lý kinh tế học đô thị qua <strong>Mô hình Alonso-Muth-Mills</strong>, nghiên cứu của <strong>Ngân hàng Trung ương Úc (RBA RDP 2018-03)</strong> và thực nghiệm thị trường Sydney/Melbourne.
        </p>
      </div>

      <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px;">
        <div style="background:white; padding:18px; border-radius:10px; border:1px solid #dbeafe; box-shadow:0 2px 6px rgba(37,99,235,0.05);">
          <h4 style="color:#1d4ed8; font-size:14.5px; margin-bottom:8px;">📐 1. Mô hình Alonso–Muth–Mills &amp; Độ Dốc Địa Tô (Bid-Rent)</h4>
          <p style="font-size:12.5px; color:#475569; line-height:1.6;">
            Khi mở rộng đô thị ra xa (Riverlea 35km, Concordia 45km), bán kính đô thị tăng gấp đôi, làm thời gian và chi phí đi lại của cư dân ngoại ô tăng vọt. Theo công thức <code>R(d) = R(b) + t × (b - d)</code>, <strong>giá trị tiết kiệm thời gian (Accessibility Premium)</strong> của đất nội đô (Myrtle Bank, Burnside cách trung tâm 3-5km) bắt buộc phải tăng vọt để cân bằng trạng thái hữu dụng.
          </p>
        </div>

        <div style="background:white; padding:18px; border-radius:10px; border:1px solid #dbeafe; box-shadow:0 2px 6px rgba(37,99,235,0.05);">
          <h4 style="color:#1d4ed8; font-size:14.5px; margin-bottom:8px;">🏦 2. Nghiên cứu RBA (Kendall &amp; Tulip, 2018)</h4>
          <p style="font-size:12.5px; color:#475569; line-height:1.6;">
            Ngân hàng Trung ương Úc chứng minh: Đất ở rìa xa có thặng dư khan hiếm gần như bằng 0, trong khi tại các quận nội đô &lt; 10km, <strong>thặng dư khan hiếm quy hoạch (Zoning Shadow Price) chiếm tới 42% - 73% giá trị nhà</strong>. Càng nhiều nhà giá rẻ ở ngoại ô, tầng lớp có tích lũy tài sản càng đổ xô về tranh mua quỹ đất hữu hạn tại các quận an toàn nội đô.
          </p>
        </div>

        <div style="background:white; padding:18px; border-radius:10px; border:1px solid #dbeafe; box-shadow:0 2px 6px rgba(37,99,235,0.05);">
          <h4 style="color:#1d4ed8; font-size:14.5px; margin-bottom:8px;">🏫 3. Hàng Hóa Thay Thế Kém (Imperfect Substitutes)</h4>
          <p style="font-size:12.5px; color:#475569; line-height:1.6;">
            Suất học trường công điểm Tier 1 (Glenunga International High, Unley High) có ranh giới địa lý cố định không thể nhân bản. Người mua $1.1M tại Myrtle Bank và người mua $600k ở vùng rìa 40km thuộc hai phân khúc khách hàng hoàn toàn độc lập, không làm triệt tiêu sức cầu của nhau.
          </p>
        </div>

        <div style="background:white; padding:18px; border-radius:10px; border:1px solid #dbeafe; box-shadow:0 2px 6px rgba(37,99,235,0.05);">
          <h4 style="color:#1d4ed8; font-size:14.5px; margin-bottom:8px;">🏙️ 4. Bằng Chứng Lịch Sử Sydney &amp; Melbourne (2014-2021)</h4>
          <p style="font-size:12.5px; color:#475569; line-height:1.6;">
            Khi Tây Sydney bung hàng trăm ngàn lô đất mới, giá nhà vùng ven chỉ tăng chậm (+15% đến +25%) do dư cung. Ngược lại, giá nhà đất tại các quận nội đô và ven biển Sydney tăng vọt <strong>+80% đến +110%</strong>, nới rộng biên độ chênh lệch giá trị lên mức kỷ lục.
          </p>
        </div>
      </div>
    </section>

    <!-- Articles & Guide Section -->
    <section class="section-box">
      <div class="section-head">
        <h2>💡 Cẩm Nang Thực Chiến: Pháp Lý, Phí Strata &amp; Điện Mặt Trời Solar</h2>
        <p style="font-size:12.5px; color:var(--slate-600);">Những kiến thức thực tế bắt buộc phải biết khi mua nhà tại Nam Úc.</p>
      </div>

      <div class="article-grid">
        <div class="article-card">
          <h3>📜 Thời Hạn Sở Hữu (Torrens vs Strata)</h3>
          <p><strong>Torrens Title:</strong> Sở hữu vĩnh viễn 100% đất và công trình trọn đời (không có thời hạn 50/70 năm). Chủ nhà có toàn quyền đập đi xây lại.</p>
          <p><strong>Strata/Community Title:</strong> Sở hữu vĩnh viễn không gian bên trong; tường ngoài và mái thuộc tập thể quản lý chung.</p>
        </div>

        <div class="article-card">
          <h3>💰 Các Loại Phí Bắt Buộc Hàng Năm</h3>
          <p><strong>Council Rates:</strong> $1,600 - $2,600/năm (Burnside, Unley, Mitcham).</p>
          <p><strong>SA Water:</strong> $1,000 - $1,600/năm (Cấp thoát nước + số nước dùng).</p>
          <p><strong>Land Tax:</strong> <strong>$0 MIỄN PHÍ 100%</strong> đối với nhà ở chính (PPOR).</p>
          <p><strong>ESL (Cứu nạn cứu hỏa):</strong> $180 - $300/năm.</p>
        </div>

        <div class="article-card">
          <h3>☀️ Lắp Đặt Điện Mặt Trời Solar Tại Adelaide</h3>
          <p>Nam Úc có giá điện lưới đắt bậc nhất nước Úc (~40c/kWh). Lắp hệ thống <strong>6.6kW Solar</strong> (~$4,500-$6,500) giúp tiết kiệm <strong>$1,500 - $2,200 tiền điện/năm</strong>.</p>
          <p><strong>Thời gian hoàn vốn:</strong> Chỉ từ 2.5 - 3.5 năm. Nhà riêng lắp tự do; nhà Strata cần xin phép ban quản trị (90% được duyệt).</p>
        </div>

        <div class="article-card">
          <h3>📈 Nghiên Cứu: Tại Sao Cung Ngoại Ô Tăng Thì Giá Nội Đô Lại Tăng?</h3>
          <p><strong>Mô hình Alonso-Muth-Mills & RBA Research (Kendall & Tulip):</strong> Cung nhà ở rìa xa (Riverlea 35km, Concordia 45km) làm dãn bán kính đô thị, khiến giá trị tiết kiệm thời gian di chuyển của đất nội đô (Myrtle Bank, Burnside 3-5km) tăng vọt theo <em>Đường dốc địa tô (Bid-Rent Gradient)</em>.</p>
          <p><strong>Hàng hóa thay thế kém:</strong> Suất học trường công lập danh tiếng (GIHS, Unley High) có ranh giới cố định, không thể nhân bản ra ngoại ô. Càng nhiều nhà ngoại ô mọc lên, thặng dư khan hiếm (Zoning Scarcity Premium) tại các quận nội đô an toàn càng bị đẩy lên cao.</p>
        </div>
      </div>
    </section>

    <!-- ========================================================
         DEDICATED FULL-TEXT MARKET REPORT SECTION (10 CHAPTERS)
         ======================================================== -->
    <section id="fullReportSection" class="full-report-container">
      <div class="report-hero-head">
        <div class="report-badge-top">📖 Báo Cáo Nghiên Cứu &amp; Thẩm Định Toàn Văn</div>
        <h2>BÁO CÁO PHÂN TÍCH THỊ TRƯỜNG BẤT ĐỘNG SẢN GREATER ADELAIDE 2026</h2>
        <p>
          Khảo sát toàn diện 140+ Suburb &bull; Bổ sung phân tích chuyên sâu Unley Park, Toorak Gardens, Malvern &bull; Ước tính an ninh theo suburb (tham khảo, không phải thống kê SAPOL đã xác minh) &bull; Nghiên cứu kinh tế đô thị RBA.
        </p>
        <div class="report-meta-row">
          <div class="report-meta-item">
            <span>✍️ Tác giả:</span> <strong>TOAN NGUYEN IN OZ</strong>
          </div>
          <div class="report-meta-item">
            <span>📅 Cập nhật:</span> <strong>{now_str}</strong>
          </div>
          <div class="report-meta-item">
            <span>⏱️ Thời lượng đọc:</span> <strong>~18 phút (10 Chương)</strong>
          </div>
          <div class="report-meta-item">
            <span>🛡️ Độ tin cậy:</span> <strong>Số liệu ghi nguồn &amp; ngày</strong>
          </div>
          <div class="report-head-btns">
            <button type="button" onclick="handleDownloadRequest('modal')" class="report-action-btn report-btn-pdf" style="border:none; cursor:pointer;">
              📥 Tải 2 Báo Cáo PDF
            </button>
            <button type="button" onclick="handlePrintReport()" class="report-action-btn report-btn-print" style="border:none; cursor:pointer;">
              🖨️ In Báo Cáo
            </button>
          </div>
        </div>
      </div>

      <!-- Chapter Navigation Pill Bar -->
      <div class="chapter-nav-bar" id="chapterNavBar">
        <a href="#chuong-1-tong-quan" class="chap-nav-pill">1. Tổng Quan 140+ Suburb</a>
        <a href="#chuong-2-suburb-thuong-luu" class="chap-nav-pill">2. Unley Park &amp; Toorak Gdns</a>
        <a href="#chuong-3-loc-an-ninh-theo-suburb" class="chap-nav-pill">3. Lọc An Ninh Theo Suburb</a>
        <a href="#chuong-4-he-thong-7-bieu-do" class="chap-nav-pill">4. Bộ 11 Biểu Đồ</a>
        <a href="#chuong-5-phan-bien-kinh-te-do-thi" class="chap-nav-pill">5. Kinh Tế Đô Thị (RBA)</a>
        <a href="#chuong-6-phan-tich-6-hanh-lang" class="chap-nav-pill">6. 6 Hành Lang An Toàn</a>
        <a href="#chuong-7-so-sanh-chi-phi-house-townhouse-unit" class="chap-nav-pill">7. House vs Unit vs Townhouse</a>
        <a href="#chuong-8-huong-dan-thuc-chien-phap-ly-solar" class="chap-nav-pill">8. Pháp Lý &amp; Solar</a>
        <a href="#chuong-9-danh-gia-chien-luoc-mua-hay-doi" class="chap-nav-pill">9. Mua Ngay Hay Đợi?</a>
        <a href="#chuong-10-top-bat-dong-san-form-1" class="chap-nav-pill">10. Top BĐS &amp; Form 1</a>
      </div>

      <!-- Rendered Article Body -->
      <div class="report-article-body">
        {report_html}
        <!-- Lock Banner for Unregistered Users (Hidden when logged in) -->
        <div id="fullReportLockBanner" class="premium-lock-overlay" style="display:none; margin: 30px 0;">
          <div class="premium-lock-icon">🔒</div>
          <h3 style="color:#1e3a8a; font-size:20px; margin:0 0 8px 0;">Toàn Văn Báo Cáo — Mở Tự Do</h3>
          <p style="color:#475569; max-width:620px; font-size:13.5px; line-height:1.6; margin:0 0 20px 0;">
            Quý khách đang xem <strong>Trang 1 (Chương 1)</strong> của Báo Cáo. Toàn bộ <strong>Trang 2 – 18 (Chương 2 đến Chương 10)</strong> mở tự do, không cần đăng ký: phân tích Unley Park &amp; Toorak Gardens, ước tính an ninh theo suburb (tham khảo), kinh tế đô thị RBA, House vs Unit, Solar và Form 1.
          </p>
          <div style="display:flex; gap:12px; flex-wrap:wrap; justify-content:center;">
            <button type="button" onclick="document.getElementById('fullReportSection').scrollIntoView({{behavior:'smooth'}})" style="background:#2563eb; color:white; border:none; padding:12px 26px; border-radius:8px; font-weight:800; font-size:13.5px; cursor:pointer; box-shadow:0 4px 14px rgba(37,99,235,0.3);">
              📖 Đọc Toàn Bộ Báo Cáo
            </button>
          </div>
          <div style="margin-top:12px; font-size:12px; color:#64748b;">
            * Không cần đăng ký tài khoản.
          </div>
        </div>
      </div>
    </section>

  </main>

  <!-- Footer -->

  <div class="container" style="max-width:1200px; margin:30px auto 0 auto; padding:0 20px;">
    <div style="background: #fffbeb; border: 1.5px solid #fde68a; border-radius: 12px; padding: 20px 24px; font-size: 12.5px; color: #92400e; line-height: 1.7; box-shadow: 0 2px 8px rgba(245,158,11,0.08);">
      <div style="font-size: 14px; font-weight: 800; color: #b45309; margin-bottom: 8px; display: flex; align-items: center; gap: 8px;">
        ⚠️ TUYÊN BỐ MIỄN TRỪ TRÁCH NHIỆM PHÁP LÝ (GENERAL DISCLAIMER)
      </div>
      <p style="margin: 0 0 8px 0;">
        Toàn bộ nội dung, dữ liệu, bảng tính và báo cáo trên trang web này được tạo bởi <strong>Toan Nguyen In OZ</strong> với tư cách là một người dùng cá nhân nhằm mục đích <strong>cung cấp thông tin tham khảo, tổng hợp và nghiên cứu học tập phi thương mại</strong>, thu thập từ các nguồn dữ liệu công khai (Domain, Realestate.com.au, PropTrack, v.v.).
      </p>
      <p style="margin: 0 0 8px 0;">
        <strong>Đây hoàn toàn KHÔNG phải là lời khuyên tài chính (Financial Advice), tư vấn đầu tư bất động sản, định giá chuyên nghiệp hay dịch vụ môi giới thế chấp / tín dụng (Mortgage Broker / Real Estate Broker) theo quy định của pháp luật Úc (Australian Law / ASIC).</strong> Tác giả không sở hữu giấy phép dịch vụ tài chính Úc (AFSL) hay giấy phép môi giới tín dụng (ACL).
      </p>
      <p style="margin: 0;">
        Các số liệu tính toán chi phí, thuế trước bạ (Stamp Duty) và khoản vay chỉ mang tính chất minh họa ước tính sơ bộ. Thị trường bất động sản luôn biến động và tiềm ẩn rủi ro. Người mua và nhà đầu tư cần chủ động tự nghiên cứu kỹ lưỡng (Do Your Own Due Diligence) và tham khảo ý kiến của các chuyên gia có chứng chỉ hành nghề được cấp phép tại Úc (như Mortgage Broker, Financial Planner, Conveyancer/Solicitor) trước khi đưa ra bất kỳ quyết định tài chính nào.
      </p>
    </div>
  </div>

  <footer>
    <p>Dữ liệu tổng hợp tham khảo &copy; 2026 <strong>Toan Nguyen In OZ</strong> (toannguyenitoz@gmail.com).</p>
    <p style="margin-top:6px; opacity:0.75;">Hệ thống chạy tự động tổng hợp thông tin công khai vào lúc 06:00 AM giờ Adelaide qua GitHub Actions.</p>
  </footer>

  <!-- Floating Action Button for Mortgage Calculator -->
  <button type="button" onclick="openMortgageModal('Mẫu Dự Toán Toàn Vùng', 1100000)" class="floating-calc-btn" title="Mở Bảng Tính Vay Mua Nhà &amp; Chi Phí Ban Đầu">
    <span>🧮</span>
    <span>Bảng Tính Vay Mua Nhà</span>
  </button>

  <!-- Mortgage & Financing Calculator Modal -->
  <div id="mortgageModal" class="modal-overlay" onclick="closeMortgageModalOnBackdrop(event)">
    <div class="modal-card" onclick="event.stopPropagation()">
      <div class="modal-header">
        <div>
          <h3>🧮 Công Cụ Dự Toán Tài Chính &amp; Dòng Tiền Vay Mua Nhà</h3>
          <div id="modalPropertyContext" style="font-size:12.5px; color:#cbd5e1; margin-top:4px;">
            Đang tính cho căn nhà: <strong id="modalPropAddress" style="color:white;">Mẫu Dự Toán</strong> | Giá tham chiếu: <strong id="modalPropPrice" style="color:#38bdf8;">$1,100,000 AUD</strong>
          </div>
        </div>
        <button type="button" class="modal-close-btn" onclick="closeMortgageModal()" title="Đóng">&times;</button>
      </div>

      <div id="calcPriceNotice" role="status" style="display:none; margin:0 24px; padding:10px 14px; background:#fffbeb; border:1px solid #fcd34d; border-radius:8px; font-size:12.5px; color:#92400e; font-weight:600;">
        ⚠️ Giá của căn này chưa công bố — bảng tính đang dùng giá mẫu A$1,000,000 chỉ để minh họa, không phải giá của căn nhà. Hãy nhập giá dự kiến của bạn ở mục 1.
      </div>
      <div class="modal-body">
        <!-- LEFT COLUMN: INPUTS -->
        <div class="calc-panel">
          <h4 style="font-size:14px; font-weight:800; color:#0f172a; margin-bottom:14px; display:flex; align-items:center; gap:6px;">
            <span>⚙️</span> Thông Số Khoản Vay &amp; Vốn Tự Có
          </h4>

          <!-- Purchase Price -->
          <div class="calc-group">
            <label class="calc-label">
              <span>1. Giá mua nhà dự kiến (Purchase Price):</span>
              <span id="labelPriceFormatted" style="color:#0284c7; font-weight:800;">$1,100,000 AUD</span>
            </label>
            <div class="calc-input-wrapper">
              <span class="calc-input-prefix">$</span>
              <input type="number" id="calcPrice" class="calc-input" value="1100000" step="10000" min="100000" max="10000000" oninput="onPriceChange()">
              <span class="calc-input-suffix">AUD</span>
            </div>
            <div class="calc-quick-btns">
              <button type="button" class="calc-pill" onclick="adjustPrice(-50000)">-50k</button>
              <button type="button" class="calc-pill" onclick="adjustPrice(50000)">+50k</button>
              <button type="button" class="calc-pill" onclick="setPrice(850000)">$850k</button>
              <button type="button" class="calc-pill" onclick="setPrice(1000000)">$1.0M</button>
              <button type="button" class="calc-pill" onclick="setPrice(1100000)">$1.1M</button>
              <button type="button" class="calc-pill" onclick="setPrice(1200000)">$1.2M (Trần)</button>
              <button type="button" class="calc-pill" onclick="setPrice(1400000)">$1.4M</button>
            </div>
          </div>

          <!-- Cash / Available Deposit -->
          <div class="calc-group">
            <label class="calc-label">
              <span>2. Số tiền vốn tự có hiện có (Available Cash):</span>
              <span id="labelCashRatio" style="color:#059669; font-weight:800;">20% vốn</span>
            </label>
            <div class="calc-input-wrapper">
              <span class="calc-input-prefix">$</span>
              <input type="number" id="calcCash" class="calc-input" value="220000" step="5000" min="0" oninput="updateMortgageCalculation()">
              <span class="calc-input-suffix">AUD</span>
            </div>
            <div class="calc-quick-btns">
              <button type="button" class="calc-pill" onclick="setCashPercent(10)">10% Cọc</button>
              <button type="button" class="calc-pill" onclick="setCashPercent(15)">15% Cọc</button>
              <button type="button" class="calc-pill active" onclick="setCashPercent(20)">20% Cọc</button>
              <button type="button" class="calc-pill" onclick="setCashPercent(25)">25% Cọc</button>
              <button type="button" class="calc-pill" onclick="setCashPercent(30)">30% Cọc</button>
            </div>
          </div>

          <!-- Interest Rate -->
          <div class="calc-group">
            <label class="calc-label">
              <span>3. Lãi suất vay ngân hàng (%/năm):</span>
              <span id="labelRateDisplay" style="color:#7c3aed; font-weight:800;">5.99%/năm</span>
            </label>
            <div class="calc-input-wrapper">
              <input type="number" id="calcRate" class="calc-input" value="5.99" step="0.05" min="1.0" max="15.0" style="padding-left:14px;" oninput="updateMortgageCalculation()">
              <span class="calc-input-suffix">% / năm</span>
            </div>
            <div class="calc-quick-btns">
              <button type="button" class="calc-pill" onclick="setRate(5.85)">5.85% (Ưu đãi Big 4)</button>
              <button type="button" class="calc-pill active" onclick="setRate(5.99)">5.99% (Thị trường)</button>
              <button type="button" class="calc-pill" onclick="setRate(6.25)">6.25% (Cố định)</button>
              <button type="button" class="calc-pill" onclick="setRate(6.50)">6.50% (Biến đổi)</button>
            </div>
          </div>

          <!-- Loan Term & Repayment Type -->
          <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px;" class="calc-group">
            <div>
              <label class="calc-label">4. Thời hạn vay:</label>
              <select id="calcYears" class="calc-input" style="padding-left:12px; cursor:pointer;" onchange="updateMortgageCalculation()">
                <option value="30" selected>30 năm (Chuẩn)</option>
                <option value="25">25 năm</option>
                <option value="20">20 năm</option>
                <option value="15">15 năm</option>
              </select>
            </div>
            <div>
              <label class="calc-label">5. Hình thức trả:</label>
              <select id="calcRepayType" class="calc-input" style="padding-left:12px; cursor:pointer;" onchange="updateMortgageCalculation()">
                <option value="PI" selected>Gốc + Lãi (P&amp;I)</option>
                <option value="IO">Chỉ trả lãi (Interest Only)</option>
              </select>
            </div>
          </div>

          <!-- SA Government Upfront Costs Breakdown -->
          <div style="background:#f1f5f9; border-radius:10px; padding:14px; margin-top:14px; border:1px solid #cbd5e1;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <span style="font-size:12.5px; font-weight:800; color:#1e293b;">📋 Chi Phí Dự Kiến Mua Nhà (Nam Úc):</span>
              <strong id="labelTotalUpfront" style="color:#dc2626; font-size:13px;">$57,485 AUD</strong>
            </div>
            
            <div style="display:flex; justify-content:space-between; font-size:11.5px; color:#475569; padding:3px 0;">
              <span>• Thuế trước bạ SA (RevenueSA, thang thuế kiểm tra 27/12/2026 — đối chiếu <a href="https://www.revenuesa.sa.gov.au" target="_blank" rel="noopener noreferrer">revenuesa.sa.gov.au</a> trước khi quyết định):</span>
              <strong id="costStampDuty" style="color:#0f172a;">$48,830</strong>
            </div>
            <div style="display:flex; justify-content:space-between; font-size:11.5px; color:#475569; padding:3px 0;">
              <span>• Phí chuyển nhượng Land Services SA (Real Property (Fees) Notice 2026, áp dụng từ 01/07/2026, kiểm tra 27/12/2026 — <a href="https://www.landservices.com.au" target="_blank" rel="noopener noreferrer">landservices.com.au</a>):</span>
              <strong id="costLTO" style="color:#0f172a;">$9,365</strong>
            </div>
            <div style="display:flex; justify-content:space-between; font-size:11.5px; color:#475569; padding:3px 0;">
              <span>• Phí luật sư sang tên (Conveyancing) — Giả định (sửa được):</span>
              <input type="number" id="feeLegal" value="1600" min="0" step="50" onchange="updateMortgageCalculation()" style="width:110px; padding:4px 8px; border:1px solid #cbd5e1; border-radius:6px; font-weight:700;">
            </div>
            <div style="display:flex; justify-content:space-between; font-size:11.5px; color:#475569; padding:3px 0;">
              <span>• Thẩm định nhà &amp; mối mọt (Building &amp; Pest) — Giả định (sửa được):</span>
              <input type="number" id="feePest" value="650" min="0" step="50" onchange="updateMortgageCalculation()" style="width:110px; padding:4px 8px; border:1px solid #cbd5e1; border-radius:6px; font-weight:700;">
            </div>
            <div style="display:flex; justify-content:space-between; font-size:11.5px; color:#475569; padding:3px 0;">
              <span>• Phí hồ sơ &amp; đăng ký thế chấp ngân hàng — Giả định (sửa được):</span>
              <input type="number" id="feeBank" value="550" min="0" step="50" onchange="updateMortgageCalculation()" style="width:110px; padding:4px 8px; border:1px solid #cbd5e1; border-radius:6px; font-weight:700;">
            </div>

            <label style="display:flex; align-items:center; gap:6px; font-size:11.5px; color:#0369a1; font-weight:600; margin-top:8px; cursor:pointer;">
              <input type="checkbox" id="calcFirstHome" onchange="updateMortgageCalculation()">
              <span>First Home Buyer mua NHÀ MỚI / off-the-plan / đất trống xây nhà (miễn thuế trước bạ, không trần giá — RevenueSA, kiểm tra 27/12/2026; nhà cũ vẫn đóng đủ; điều kiện: người mua lần đầu, ở làm nhà chính, hợp đồng từ 06/06/2024 — đối chiếu <a href="https://www.revenuesa.sa.gov.au" target="_blank" rel="noopener noreferrer">revenuesa.sa.gov.au</a>)</span>
            </label>
            <p style="font-size:11px; color:#64748b; margin-top:8px;">Chi phí chưa gồm: điều chỉnh council/water/ESL, phí PEXA, bảo hiểm, lãi vay.</p>
          </div>
        </div>

        <!-- RIGHT COLUMN: RESULTS -->
        <div style="display:flex; flex-direction:column; gap:16px;">
          <!-- 1. Highlight: Repayment Schedules (Weekly, Monthly, Annual) -->
          <div style="background:linear-gradient(135deg, #065f46 0%, #047857 60%, #059669 100%); color:white; border-radius:12px; padding:20px; box-shadow:0 8px 20px rgba(5, 150, 105, 0.25);">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <span style="font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:0.5px; color:#a7f3d0;">
                💰 SỐ TIỀN PHẢI TRẢ HÀNG TUẦN (WEEKLY REPAYMENT)
              </span>
              <span id="badgeRepayType" style="background:rgba(255,255,255,0.2); padding:2px 8px; border-radius:12px; font-size:11px; font-weight:700;">
                P&amp;I 30 năm
              </span>
            </div>

            <div style="margin: 12px 0 6px 0;">
              <span id="resWeekly" style="font-size:36px; font-weight:900; letter-spacing:-0.5px; color:#ffffff; text-shadow:0 2px 4px rgba(0,0,0,0.15);">
                $1,216 AUD
              </span>
              <span style="font-size:14px; opacity:0.9; font-weight:600;">/ tuần</span>
            </div>

            <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px; margin-top:14px; padding-top:12px; border-top:1px solid rgba(255,255,255,0.2);">
              <div>
                <div style="font-size:11.5px; color:#a7f3d0;">📅 Trả Mỗi Tháng:</div>
                <strong id="resMonthly" style="font-size:17px; font-weight:800; color:white;">$5,270 AUD</strong>
              </div>
              <div>
                <div style="font-size:11.5px; color:#a7f3d0;">🗓️ Trả Mỗi Năm:</div>
                <strong id="resAnnual" style="font-size:17px; font-weight:800; color:white;">$63,245 AUD</strong>
              </div>
            </div>
          </div>

          <!-- 2. Loan Breakdown & Total Financing Card -->
          <div class="calc-panel">
            <h4 style="font-size:13.5px; font-weight:800; color:#0f172a; margin-bottom:12px; display:flex; align-items:center; justify-content:space-between;">
              <span>🏦 Cơ Cấu Vốn &amp; Khoản Vay Ngân Hàng</span>
              <span id="resLVRBadge" style="background:#e0f2fe; color:#0369a1; padding:3px 8px; border-radius:6px; font-size:11px; font-weight:700;">
                LVR: 80.0%
              </span>
            </h4>

            <div style="display:flex; justify-content:space-between; padding:5px 0; border-bottom:1px solid #f1f5f9; font-size:12.5px;">
              <span style="color:#64748b;">Tổng chi phí cần có (Giá nhà + Thuế phí):</span>
              <strong id="resTotalAcquisition" style="color:#0f172a;">$1,157,485 AUD</strong>
            </div>

            <div style="display:flex; justify-content:space-between; padding:5px 0; border-bottom:1px solid #f1f5f9; font-size:12.5px;">
              <span style="color:#64748b;">Vốn tự có (Tiền cọc + Thanh toán ban đầu):</span>
              <strong id="resCashUsed" style="color:#059669;">$220,000 AUD</strong>
            </div>

            <div style="display:flex; justify-content:space-between; padding:6px 0; border-bottom:1px solid #f1f5f9; font-size:13px;">
              <span style="font-weight:700; color:#1e293b;">Số tiền cần vay ngân hàng (Loan Amount):</span>
              <strong id="resLoanAmount" style="color:#1d4ed8; font-size:15px; font-weight:900;">$937,485 AUD</strong>
            </div>

            <div style="display:flex; justify-content:space-between; padding:5px 0; border-bottom:1px solid #f1f5f9; font-size:12.5px;">
              <span style="color:#64748b;">Tổng tiền lãi phải trả cả kỳ (Total Interest):</span>
              <strong id="resTotalInterest" style="color:#d97706;">$1,083,720 AUD</strong>
            </div>

            <div style="display:flex; justify-content:space-between; padding:5px 0; font-size:12.5px;">
              <span style="color:#64748b;">Tổng cộng gốc &amp; lãi phải trả suốt 30 năm:</span>
              <strong id="resTotalRepaid" style="color:#0f172a;">$2,021,205 AUD</strong>
            </div>

            <!-- Visual Bar: Principal vs Interest -->
            <div style="margin-top:12px;">
              <div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:4px;">
                <span style="color:#1d4ed8; font-weight:700;">Tiền Gốc: <span id="barPrincipalPct">46%</span></span>
                <span style="color:#d97706; font-weight:700;">Tiền Lãi: <span id="barInterestPct">54%</span></span>
              </div>
              <div style="height:10px; border-radius:5px; background:#f1f5f9; overflow:hidden; display:flex;">
                <div id="barPrincipal" style="width:46%; background:#2563eb;"></div>
                <div id="barInterest" style="width:54%; background:#f59e0b;"></div>
              </div>
            </div>

            <!-- LMI Warning / Safe Note -->
            <div id="resLMINote" style="margin-top:10px; font-size:11.5px; border-radius:6px; padding:8px 10px; background:#ecfdf5; color:#065f46; border:1px solid #a7f3d0;">
              ℹ️ <strong>LMI (ước tính):</strong> LVR &le; 80% thường không phải mua Lenders Mortgage Insurance (LMI), nhưng không phải mọi khoản vay LVR &le; 80% đều được miễn — ngân hàng vẫn có thể yêu cầu tùy loại vay, mục đích vay và định giá. Mọi con số LMI ở đây chỉ là ước tính minh họa.
            </div>
          </div>

          <!-- 3. Affordability & Stress Test Card -->
          <div style="background:#fff; border-radius:12px; padding:16px; border:1px solid #e2e8f0;">
            <h4 style="font-size:13px; font-weight:800; color:#0f172a; margin-bottom:8px; display:flex; align-items:center; gap:6px;">
              <span>🛡️</span> Thước Đo Khả Năng Chi Trả &amp; Quản Trị Rủi Ro
            </h4>

            <div style="font-size:12px; color:#475569; line-height:1.5;">
              • <strong>Thu nhập gia đình khuyến nghị:</strong> Khoảng <strong id="resRecIncomeYear" style="color:#059669;">$210,000 AUD/năm</strong> (trước thuế) để tiền trả góp chiếm dưới ngưỡng an toàn 30% thu nhập gia đình (tránh rủi ro Mortgage Stress theo tiêu chuẩn RBA).
            </div>

            <div style="font-size:12px; color:#475569; line-height:1.5; margin-top:6px;">
              • <strong>Kịch bản Lãi suất tăng +1.0% (Stress Test):</strong> Số tiền phải trả sẽ là <strong id="resStressWeekly" style="color:#dc2626;">$1,385 AUD/tuần</strong> (tăng thêm khoảng <span id="resStressDiff">$169/tuần</span>).
            </div>
          </div>
        </div>
      </div>

      <div class="modal-footer" style="padding:14px 24px; background:#f1f5f9; border-top:1px solid #e2e8f0; display:flex; justify-content:space-between; align-items:center; border-bottom-left-radius:16px; border-bottom-right-radius:16px;">
        <span style="font-size:11.5px; color:#64748b;">
          * Công cụ mô phỏng tham khảo cá nhân bởi Toan Nguyen In OZ. Không phải tư vấn tài chính. Thuế/phí là ước tính theo <a href="https://www.revenuesa.sa.gov.au" target="_blank" rel="noopener noreferrer">RevenueSA</a> và <a href="https://www.landservices.com.au" target="_blank" rel="noopener noreferrer">Land Services SA</a> (kiểm tra 27/12/2026); LMI chỉ là ước tính minh họa, phí thực tế do ngân hàng quyết định.
        </span>
        <button type="button" onclick="closeMortgageModal()" style="background:#0f172a; color:white; border:none; padding:8px 18px; border-radius:8px; font-weight:700; font-size:12px; cursor:pointer;">
          Đóng Bảng Tính
        </button>
      </div>
    </div>
  </div>

  <!-- Document Download Center Modal -->
  <div id="downloadModal" class="modal-overlay" onclick="closeDownloadModalOnBackdrop(event)">
    <div class="modal-card" style="max-width: 620px;" onclick="event.stopPropagation()">
      <div class="modal-header">
        <div>
          <h3>📥 Trung Tâm Tải Báo Cáo &amp; Tài Liệu PDF</h3>
          <div style="font-size:12px; color:#cbd5e1; margin-top:3px;">
            Đầy đủ 3 tài liệu nghiên cứu chuyên sâu về thị trường Greater Adelaide do Toan Nguyen In OZ phát hành
          </div>
        </div>
        <button type="button" class="modal-close-btn" onclick="closeDownloadModal()" title="Đóng">&times;</button>
      </div>

      <div style="padding: 24px;">
        <!-- Doc 1: Latest November 2026 report -->
        <div style="background:#fffbeb; border:2px solid #f59e0b; border-radius:12px; padding:18px; margin-bottom:16px; box-shadow:0 3px 10px rgba(217,119,6,0.10); display:flex; gap:16px; align-items:flex-start;">
          <div style="width:48px; height:48px; border-radius:10px; background:#fef3c7; color:#b45309; font-size:24px; display:flex; align-items:center; justify-content:center; flex-shrink:0;">🆕</div>
          <div style="flex:1;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; flex-wrap:wrap; gap:6px;">
              <h4 style="margin:0; font-size:15px; color:#92400e;">1. Báo Cáo Mới Nhất Tháng 11/2026</h4>
              <span style="background:#f59e0b; color:#111827; font-size:10.5px; font-weight:800; padding:2px 8px; border-radius:4px;">MỚI NHẤT · KIỂM TRA 29/12/2026</span>
            </div>
            <p style="font-size:12.5px; color:#475569; margin:0 0 10px 0; line-height:1.5;">
              Cotality: Adelaide trung vị $902,994, giảm 1.6% trong tháng 11 và 4.6% trong quý. PropTrack: trung vị $887,000, giảm 1.0% trong tháng. Chỉ số tháng 12/2026 chưa công bố tại ngày kiểm tra.
            </p>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <a href="reports/Bao_Cao_Adelaide_Thang_11_2026.pdf" download class="btn-pdf" style="text-decoration:none; padding:7px 14px; font-size:12px;">📥 Tải Bản Tóm Tắt T11/2026</a>
              <a href="https://discover.cotality.com/hubfs/Article-Reports/COTALITY%20HVI%20DEC%202026%20FINAL.pdf" target="_blank" rel="noopener noreferrer" class="badge" style="background:#92400e; color:white; text-decoration:none; padding:7px 14px; border-radius:6px; font-size:12px; font-weight:700;">Cotality gốc</a>
              <a href="https://cdn.rea-group.com/wp-content/uploads/2026/12/01091522/realestatecomau-Home-Price-Report-November-2026.pdf" target="_blank" rel="noopener noreferrer" class="badge" style="background:#b45309; color:white; text-decoration:none; padding:7px 14px; border-radius:6px; font-size:12px; font-weight:700;">PropTrack gốc</a>
            </div>
          </div>
        </div>

        <!-- Doc 2: Master Report -->
        <div style="background:#ffffff; border:1.5px solid #bfdbfe; border-radius:12px; padding:18px; margin-bottom:16px; box-shadow:0 3px 10px rgba(37,99,235,0.06); display:flex; gap:16px; align-items:flex-start;">
          <div style="width:48px; height:48px; border-radius:10px; background:#eff6ff; color:#1d4ed8; font-size:24px; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
            📘
          </div>
          <div style="flex:1;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; flex-wrap:wrap; gap:6px;">
              <h4 style="margin:0; font-size:15px; color:#1e3a8a;">2. Báo Cáo Thị Trường Toàn Diện (10 Chương)</h4>
              <span style="background:#dbeafe; color:#1d4ed8; font-size:10.5px; font-weight:800; padding:2px 8px; border-radius:4px;">BẢN ĐẦY ĐỦ 18 TRANG</span>
            </div>
            <p style="font-size:12.5px; color:#475569; margin:0 0 10px 0; line-height:1.5;">
              Khảo sát 140+ suburb, ước tính an ninh theo suburb, nghiên cứu kinh tế đô thị RBA, so sánh chi phí House/Townhouse/Unit, phân tích Solar và hồ sơ thẩm định Form 1.
            </p>
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
              <span style="font-size:11.5px; color:#64748b;">Dung lượng: ~8.0 MB &bull; Định dạng: PDF chuẩn A4</span>
              <button type="button" onclick="executeDownload('master')" id="modalBtnMaster" class="btn-pdf" style="border:none; cursor:pointer; padding:7px 16px; font-size:12px;">
                📥 Tải Báo Cáo Đầy Đủ
              </button>
            </div>
          </div>
        </div>

        <!-- Doc 3: October historical report -->
        <div style="background:#ffffff; border:1.5px solid #fde68a; border-radius:12px; padding:18px; box-shadow:0 3px 10px rgba(217,119,6,0.06); display:flex; gap:16px; align-items:flex-start;">
          <div style="width:48px; height:48px; border-radius:10px; background:#fffbeb; color:#b45309; font-size:24px; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
            📉
          </div>
          <div style="flex:1;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; flex-wrap:wrap; gap:6px;">
              <h4 style="margin:0; font-size:15px; color:#92400e;">3. Báo Cáo Tháng 10/2026: Giá Nhà Giảm -0.6%</h4>
              <span style="background:#fef3c7; color:#92400e; font-size:10.5px; font-weight:800; padding:2px 8px; border-radius:4px;">BẢN LỊCH SỬ T9–10/2026</span>
            </div>
            <p style="font-size:12.5px; color:#475569; margin:0 0 10px 0; line-height:1.5;">
              Dữ liệu chính thức PropTrack / realestate.com.au (Eleanor Creagh). Phân tích đợt giảm mạnh nhất trong các thủ phủ Úc (-0.6% MoM, YoY +5.6%, Median $915k AUD) và chiến lược cho người mua/bán.
            </p>
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
              <span style="font-size:11.5px; color:#64748b;">Dung lượng: ~0.5 MB &bull; Định dạng: PDF chuẩn A4</span>
              <button type="button" onclick="executeDownload('october')" id="modalBtnOctober" class="badge" style="background:#d97706; color:white; border:none; padding:7px 16px; border-radius:6px; font-size:12px; font-weight:700; cursor:pointer; box-shadow:0 2px 6px rgba(217,119,6,0.3);">
                📥 Tải Báo Cáo Tháng 10
              </button>
            </div>
          </div>
        </div>
      </div>

      <div class="modal-footer" style="padding:12px 20px; background:#f1f5f9; border-top:1px solid #e2e8f0; display:flex; justify-content:space-between; align-items:center;">
        <span style="font-size:11.5px; color:#64748b;">
          * Bản quyền báo cáo thuộc về Toan Nguyen In OZ (toannguyenitoz@gmail.com).
        </span>
        <button type="button" onclick="closeDownloadModal()" style="background:#0f172a; color:white; border:none; padding:7px 16px; border-radius:6px; font-size:12px; font-weight:700; cursor:pointer;">
          Đóng
        </button>
      </div>
    </div>
  </div>
  <!-- Client Script for Filtering & Rendering -->
  <script>
    const allProps = {properties_json_str};
    window.allProps = allProps;
    let currentRegion = 'all';

    const cacheBuster = Date.now();
    const chartMap = {{
      1: 'reports/charts/chart1_median_prices.png?v=' + cacheBuster,
      2: 'reports/charts/chart2_distance_vs_price.png?v=' + cacheBuster,
      3: 'reports/charts/chart3_housing_supply_distribution.png?v=' + cacheBuster,
      4: 'reports/charts/chart4_immigration_impact_analysis.png?v=' + cacheBuster,
      5: 'reports/charts/chart5_safety_index_comparison_v2.png?v=' + cacheBuster,
      6: 'reports/charts/chart6_regional_value_matrix.png?v=' + cacheBuster,
      7: 'reports/charts/chart7_property_type_cost_comparison.png?v=' + cacheBuster,
      8: 'reports/charts/chart8_weekly_price_trends.png?v=' + cacheBuster,
      9: 'reports/charts/chart9_2year_weekly_sales_volume_price.png?v=' + cacheBuster,
      10: 'reports/charts/chart10_sold_by_type_and_bedrooms.png?v=' + cacheBuster,
      11: 'reports/charts/chart11_sold_by_region.png?v=' + cacheBuster,
      12: 'reports/charts/chart12_weekly_sold_by_type_and_bedrooms.png?v=' + cacheBuster
    }};

    // ==========================================
    // Real Supabase Auth lives in scripts/auth.html. Content remains open;
    // login is optional. Purge the legacy fake-auth keys.
    try {{ localStorage.removeItem('adelaide_users_db'); localStorage.removeItem('adelaide_user_session'); }} catch (e) {{}}
    let currentUser = {{ name: 'Khách' }};
    function escHtml(v) {{ return String(v == null ? '' : v).replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c])); }}
    // External URLs from scraped data: http/https only, else inert '#'.
    function safeUrl(v) {{
      if (!v) return '#';
      try {{
        const u = new URL(String(v), window.location.href);
        return (u.protocol === 'http:' || u.protocol === 'https:') ? escHtml(u.href) : '#';
      }} catch (e) {{ return '#'; }}
    }}
    document.addEventListener('click', function(e) {{
      const btn = e.target.closest ? e.target.closest('.js-calc-btn') : null;
      if (!btn) return;
      const price = Number(btn.getAttribute('data-price'));
      openMortgageModal(encodeURIComponent(btn.getAttribute('data-address') || ''), price > 0 ? price : 0, btn.getAttribute('data-undisclosed') === '1');
    }});
    let soldShown = 100, propsShown = 48;
    function loadMoreSold() {{ soldShown += 100; filterSoldTable(); }}
    function loadMoreProps() {{ propsShown += 48; renderProperties(); }}

    function closeDownloadModal() {{
      const modal = document.getElementById('downloadModal');
      modal.classList.remove('active');
      document.body.style.overflow = '';
    }}

    function closeDownloadModalOnBackdrop(e) {{
      if (e.target.id === 'downloadModal') {{
        closeDownloadModal();
      }}
    }}

    function handleDownloadRequest(target) {{
      if (target === 'october') {{ executeDownload('october'); }}
      else {{
        const modal = document.getElementById('downloadModal');
        modal.classList.add('active');
        document.body.style.overflow = 'hidden';
      }}
    }}

    function handleViewMarkdownReport() {{
      window.open('reports/proptrack_september_2026_home_price_report.md', '_blank');
    }}

    function handlePrintReport() {{ window.print(); }}

    function executeDownload(docType) {{

      const fileUrl = docType === 'master' 
        ? 'reports/Bao_Cao_Bat_Dong_San_Greater_Adelaide_Toan_Nguyen_IT_OZ_v2.pdf'
        : 'reports/Bao_Cao_Adelaide_Thang_10_2026.pdf';
      const fileName = docType === 'master'
        ? 'Bao_Cao_Bat_Dong_San_Greater_Adelaide_Toan_Nguyen_IT_OZ_v2.pdf'
        : 'Bao_Cao_Adelaide_Thang_10_2026.pdf';

      const a = document.createElement('a');
      a.href = fileUrl;
      a.download = fileName;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
    }}

    function updateUserUI() {{
      document.querySelectorAll('.report-chapter-block').forEach(blk => blk.style.display = 'block');
      const lock = document.getElementById('fullReportLockBanner');
      if (lock) lock.style.display = 'none';
      const ext = document.getElementById('proptrackExtendedContent');
      if (ext) ext.style.display = 'block';
      const plock = document.getElementById('proptrackLockBanner');
      if (plock) plock.style.display = 'none';
      renderProperties(); filterSoldTable(); filterAuctionTable();
    }}

    function switchChart(id, btn) {{
      document.getElementById('activeChartImg').src = chartMap[id];
      document.querySelectorAll('.chart-tab-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }}


    // Auction Listings Data & Render
    const auctionListings = {auction_listings_json_str};

    function filterAuctionTable() {{
      const q = (document.getElementById('auctionSearch').value || '').toLowerCase().trim();
      const codeFilter = document.getElementById('auctionFilterResult').value;
      const tbody = document.getElementById('auctionTableBody');

      const filtered = auctionListings.filter(item => {{
        if (codeFilter === 'sold' && !(item.result_code === 'AUSD' || item.result_code === 'AUSP')) return false;
        else if (codeFilter !== 'all' && codeFilter !== 'sold' && item.result_code !== codeFilter) return false;
        if (q) {{
          const str = (item.address + ' ' + item.suburb + ' ' + (item.agency || '')).toLowerCase();
          if (!str.includes(q)) return false;
        }}
        return true;
      }});

      if (filtered.length === 0) {{
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:24px; color:#64748b;">Không tìm thấy kết quả đấu giá nào phù hợp.</td></tr>';
        return;
      }}

      const maxAuc = currentUser ? filtered.length : 5;
      const displayAuction = filtered.slice(0, maxAuc);

      let rowsHtml = displayAuction.map(item => {{
        let badgeClass = 'badge-aupi';
        if (item.result_code === 'AUSD') badgeClass = 'badge-ausd';
        else if (item.result_code === 'AUSP') badgeClass = 'badge-ausp';
        else if (item.result_code === 'AUW') badgeClass = 'badge-auw';

        const priceStr = item.price ? ('$' + Number(item.price).toLocaleString('en-US')) : '<span style="color:#94a3b8; font-style:italic;">Không tiết lộ</span>';
        const specStr = `${{escHtml(item.property_type || 'House')}} • ${{escHtml(item.bedrooms || '-')}}PN ${{escHtml(item.bathrooms || '-')}}WC ${{escHtml(item.carspaces || '-')}}Xe`;

        return `
          <tr>
            <td>
              <strong style="color:#0f172a;">${{escHtml(item.address)}}</strong>
            </td>
            <td style="color:#475569; font-weight:600;">${{specStr}}</td>
            <td><span class="${{badgeClass}}">${{escHtml(item.result_label)}}</span></td>
            <td style="font-weight:800; color:#1e3a8a; font-size:13.5px;">${{priceStr}}</td>
            <td style="color:#64748b; font-size:12px;">${{escHtml(item.agency || 'N/A')}}</td>
            <td style="white-space:nowrap;">
              <button type="button" class="js-calc-btn" data-address="${{escHtml(item.address)}}" data-price="${{Number(item.price) || 0}}" data-undisclosed="${{item.price ? '0' : '1'}}" style="background:#7c3aed; color:white; border:none; padding:4px 8px; border-radius:4px; font-weight:700; font-size:11px; cursor:pointer; margin-right:4px;" title="Tính toán chi phí & dòng tiền vay mua">
                🧮 Vay
              </button>
              ${{item.domain_url ? `
                <a href="${{safeUrl(item.domain_url)}}" target="_blank" rel="noopener noreferrer" style="background:#f1f5f9; border:1px solid #cbd5e1; color:#0284c7; padding:4px 8px; border-radius:4px; font-weight:700; font-size:11px; white-space:nowrap; text-decoration:none;">
                  Domain &rarr;
                </a>
              ` : '-'}}
            </td>
          </tr>
        `;
      }}).join('');


      tbody.innerHTML = rowsHtml;
    }}

    // Recently Sold Properties Data & Render
    const soldListings = []; window.soldListings = soldListings;
    // Shared anchor for the 7/14/30-day windows (item 1): the latest
    // sold_date in the dataset — the same anchor the build-time labels use.
    // Recomputed from the loaded data; the build-time value is the fallback.
    const SOLD_ANCHOR_BUILD = '{sold_ref_date}';
    window.__soldAnchorDate = SOLD_ANCHOR_BUILD;
    function soldAnchorDate() {{
      let m = '';
      for (const x of soldListings) if ((x.sold_date || '') > m) m = x.sold_date;
      return m || SOLD_ANCHOR_BUILD;
    }}
    function soldWindowStart(days) {{
      const anchor = soldAnchorDate();
      const d = new Date(anchor + 'T00:00:00Z');
      d.setUTCDate(d.getUTCDate() - (days - 1)); // inclusive window
      return d.toISOString().split('T')[0];
    }}
    // Sold-data load state, readable by the address module:
    //   window.__soldDataState: 'idle' | 'loading' | 'ready' | 'error'
    //   window.loadSoldData(forceRetry) -> Promise (cached; safe to call often)
    //   events on document: 'soldDataReady', 'soldDataError',
    //                       'soldDataStateChange' (detail: {{state}})
    window.__soldDataState = 'idle';
    let soldLoadPromise = null;
    function setSoldState(state) {{
      window.__soldDataState = state;
      document.dispatchEvent(new CustomEvent('soldDataStateChange', {{ detail: {{ state: state }} }}));
      renderSoldDataStatus();
    }}
    function soldStatusHtml() {{
      const st = window.__soldDataState;
      if (st === 'ready') return '';
      if (st === 'loading') return '<span>⏳ Đang tải dữ liệu nhà đã bán (khoảng 5,7 MB)… <span class="sold-load-pct"></span></span>'
        + '<span style="display:block; height:6px; background:#e2e8f0; border-radius:3px; margin-top:6px; overflow:hidden;"><span class="sold-load-bar" style="display:block; height:100%; width:5%; background:#059669; transition:width .2s;"></span></span>';
      if (st === 'error') return '<span style="color:#b91c1c; font-weight:700;">⚠️ Dữ liệu nhà đã bán hiện không tải được (Unavailable). Đây không phải kết quả 0 căn.</span> '
        + '<button type="button" class="js-sold-retry" style="background:#b91c1c; color:#fff; border:none; padding:6px 14px; border-radius:6px; font-weight:800; cursor:pointer;">Thử lại (Retry)</button>';
      return '<span>Dữ liệu nhà đã bán chưa được tải (tải khi bạn mở mục này để trang nhẹ hơn).</span> '
        + '<button type="button" class="js-sold-retry" style="background:#059669; color:#fff; border:none; padding:6px 14px; border-radius:6px; font-weight:800; cursor:pointer;">Tải dữ liệu</button>';
    }}
    function renderSoldDataStatus() {{
      const html = soldStatusHtml();
      ['soldDataStatus', 'addrDataStatus'].forEach(function(id) {{
        const el = document.getElementById(id);
        if (el) el.innerHTML = html;
      }});
      const btn = document.getElementById('addrBtn');
      if (btn) {{
        const ready = window.__soldDataState === 'ready';
        btn.disabled = !ready;
        btn.setAttribute('aria-disabled', ready ? 'false' : 'true');
        btn.style.opacity = ready ? '1' : '0.55';
        btn.style.cursor = ready ? 'pointer' : 'not-allowed';
        btn.title = ready ? '' : 'Đang chờ dữ liệu bán';
      }}
    }}
    document.addEventListener('click', function(e) {{
      if (e.target.closest && e.target.closest('.js-sold-retry')) loadSoldData(true);
    }});
    function loadSoldData(forceRetry) {{
      if (window.__soldDataState === 'ready') return Promise.resolve(soldListings);
      if (soldLoadPromise && !forceRetry) return soldLoadPromise;
      setSoldState('loading');
      soldLoadPromise = fetch('data/recently_sold_properties.json', {{ cache: 'default' }})
        .then(function(r) {{
          if (!r.ok) throw new Error('HTTP ' + r.status);
          const total = Number(r.headers.get('content-length')) || 0;
          if (!r.body || !r.body.getReader) return r.json();
          const reader = r.body.getReader();
          const chunks = []; let received = 0;
          function pump() {{
            return reader.read().then(function(res) {{
              if (res.done) {{
                const blob = new Blob(chunks);
                return blob.text().then(function(t) {{ return JSON.parse(t); }});
              }}
              chunks.push(res.value); received += res.value.length;
              if (total > 0) {{
                const pct = Math.min(100, Math.round(received / total * 100));
                document.querySelectorAll('.sold-load-bar').forEach(function(b) {{ b.style.width = pct + '%'; }});
                document.querySelectorAll('.sold-load-pct').forEach(function(b) {{ b.textContent = pct + '%'; }});
              }}
              return pump();
            }});
          }}
          return pump();
        }})
        .then(function(d) {{
          soldListings.length = 0;
          (d.listings || []).forEach(function(x) {{ soldListings.push(x); }});
          window.__soldAnchorDate = soldAnchorDate();
          setSoldState('ready');
          filterSoldTable();
          document.dispatchEvent(new Event('soldDataReady'));
          return soldListings;
        }})
        .catch(function(e) {{
          console.warn('Sold data load failed', e);
          soldLoadPromise = null; // allow Retry
          setSoldState('error');
          filterSoldTable();
          document.dispatchEvent(new CustomEvent('soldDataError', {{ detail: {{ error: String(e && e.message || e) }} }}));
          return soldListings;
        }});
      return soldLoadPromise;
    }}
    window.loadSoldData = loadSoldData;
    // Lazy triggers (item 3): section approaching viewport, first
    // interaction with sold/address controls, or a deep link to either.
    (function initSoldLazyLoad() {{
      renderSoldDataStatus();
      const targets = ['soldSection', 'addressReportSection']
        .map(function(id) {{ return document.getElementById(id); }}).filter(Boolean);
      if ('IntersectionObserver' in window) {{
        const io = new IntersectionObserver(function(entries) {{
          if (entries.some(function(en) {{ return en.isIntersecting; }})) {{ io.disconnect(); loadSoldData(); }}
        }}, {{ rootMargin: '400px 0px' }});
        targets.forEach(function(t) {{ io.observe(t); }});
      }}
      targets.forEach(function(t) {{
        ['focusin', 'pointerdown', 'input', 'change'].forEach(function(ev) {{
          t.addEventListener(ev, function() {{ loadSoldData(); }}, {{ once: true }});
        }});
      }});
      document.querySelectorAll('a[href="#soldSection"], a[href="#addressReportSection"]').forEach(function(a) {{
        a.addEventListener('click', function() {{ loadSoldData(); }});
      }});
      if (location.hash === '#soldSection' || location.hash === '#addressReportSection') loadSoldData();
    }})();

    function filterSoldTable() {{
      const q = (document.getElementById('soldSearch').value || '').toLowerCase().trim();
      const timeFilter = document.getElementById('soldFilterTime').value;
      const typeFilter = document.getElementById('soldFilterType').value;
      const priceFilter = document.getElementById('soldFilterPrice').value;
      const propTypeFilter = document.getElementById('soldFilterPropType') ? document.getElementById('soldFilterPropType').value : 'all';
      const bedFilter = document.getElementById('soldFilterBedrooms') ? document.getElementById('soldFilterBedrooms').value : 'all';
      const regFilter = document.getElementById('soldFilterRegion') ? document.getElementById('soldFilterRegion').value : 'all';
      const sort = document.getElementById('soldSort').value;
      const tbody = document.getElementById('soldTableBody');
      const countEl = document.getElementById('soldMatchCount');

      // Before the dataset arrives, show the load state — never a fake
      // zero / "not found" result (item 2).
      if (window.__soldDataState !== 'ready') {{
        if (countEl) countEl.innerText = '—';
        const info0 = document.getElementById('soldShowing');
        if (info0) info0.textContent = '';
        const more0 = document.getElementById('soldLoadMore');
        if (more0) more0.style.display = 'none';
        const msg = window.__soldDataState === 'error'
          ? '⚠️ Dữ liệu nhà đã bán hiện không tải được. Vui lòng bấm Thử lại (Retry) ở trên.'
          : (window.__soldDataState === 'loading'
            ? '⏳ Đang tải dữ liệu nhà đã bán…'
            : 'Dữ liệu nhà đã bán chưa được tải. Cuộn tới mục này hoặc bấm Tải dữ liệu ở trên.');
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; padding:24px; color:#64748b;">' + msg + '</td></tr>';
        return;
      }}
      // Inclusive windows anchored to the latest sold_date (item 1), so
      // 7/14/30-day counts match the build-time labels exactly.
      const anchor = soldAnchorDate();
      const d7 = soldWindowStart(7);
      const d14 = soldWindowStart(14);
      const d30 = soldWindowStart(30);

      let filtered = soldListings.filter(item => {{
        // Time filter
        if (timeFilter === '7d' && (item.sold_date < d7 || item.sold_date > anchor)) return false;
        if (timeFilter === '14d' && (item.sold_date < d14 || item.sold_date > anchor)) return false;
        if (timeFilter === '30d' && (item.sold_date < d30 || item.sold_date > anchor)) return false;

        // Sale method: only auction cross-references are verified;
        // legacy 'Private Treaty' labels are unverified -> Unknown.
        const isAuc = /auction/i.test(item.sale_type || '');
        if (typeFilter === 'Auction' && !isAuc) return false;
        if (typeFilter === 'Unknown' && isAuc) return false;

        // Price filter
        if (priceFilter === 'Disclosed' && !item.price_val) return false;
        if (priceFilter === 'Undisclosed' && item.price_val) return false;

        // Property Type filter
        if (propTypeFilter !== 'all' && (item.property_type || 'House') !== propTypeFilter) return false;

        // Bedrooms filter
        if (bedFilter !== 'all') {{
          const b = item.bedrooms; if (!b) return false; // Unknown bedrooms never assumed 3BR
          if (bedFilter === '1' && b !== 1) return false;
          if (bedFilter === '2' && b !== 2) return false;
          if (bedFilter === '3' && b !== 3) return false;
          if (bedFilter === '4' && b !== 4) return false;
          if (bedFilter === '5+' && b < 5) return false;
        }}

        // Region filter
        if (regFilter !== 'all' && item.region !== regFilter) return false;

        // Search text
        if (q) {{
          const str = (item.address + ' ' + item.suburb + ' ' + item.region + ' ' + (item.property_type || '')).toLowerCase();
          if (!str.includes(q)) return false;
        }}
        return true;
      }});

      // Sort
      if (sort === 'date_desc') {{
        filtered.sort((a, b) => (b.sold_date || '').localeCompare(a.sold_date || ''));
      }} else if (sort === 'price_asc') {{
        filtered.sort((a, b) => (a.price_val || 999999999) - (b.price_val || 999999999));
      }} else if (sort === 'price_desc') {{
        filtered.sort((a, b) => (b.price_val || 0) - (a.price_val || 0));
      }} else if (sort === 'dist') {{
        filtered.sort((a, b) => (a.distance_km_from_wilgena || 99) - (b.distance_km_from_wilgena || 99));
      }}

      if (countEl) countEl.innerText = filtered.length;

      if (filtered.length === 0) {{
        const infoE = document.getElementById('soldShowing');
        if (infoE) infoE.textContent = 'Hiển thị 0 / 0';
        const moreE = document.getElementById('soldLoadMore');
        if (moreE) moreE.style.display = 'none';
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; padding:24px; color:#64748b;">Không tìm thấy bất động sản vừa bán nào phù hợp với bộ lọc này.</td></tr>';
        return;
      }}

      const displaySold = filtered.slice(0, soldShown);
      const soldInfo = document.getElementById('soldShowing');
      if (soldInfo) soldInfo.textContent = 'Hiển thị ' + displaySold.length + ' / ' + filtered.length;
      const soldMore = document.getElementById('soldLoadMore');
      if (soldMore) soldMore.style.display = filtered.length > displaySold.length ? '' : 'none';

      let rowsHtml = displaySold.map(item => {{
        const isAuction = /auction/i.test(item.sale_type || '');
        const badgeClass = isAuction ? 'badge-auction-type' : 'badge-private-type';
        const badgeText = isAuction ? '🔨 Bán Đấu Giá' : '❓ Chưa Xác Minh';

        const pt = item.property_type || 'House';
        let ptBadge = '<span style="background:#e0e7ff; color:#3730a3; font-weight:700; font-size:10.5px; padding:2px 6px; border-radius:4px; margin-right:4px;">🏡 House</span>';
        if (pt === 'Townhouse') ptBadge = '<span style="background:#e0f2fe; color:#0369a1; font-weight:700; font-size:10.5px; padding:2px 6px; border-radius:4px; margin-right:4px;">🏘️ Townhouse</span>';
        else if (pt === 'Unit') ptBadge = '<span style="background:#ecfdf5; color:#047857; font-weight:700; font-size:10.5px; padding:2px 6px; border-radius:4px; margin-right:4px;">🏢 Unit</span>';
        else if (pt === 'Apartment') ptBadge = '<span style="background:#fef3c7; color:#92400e; font-weight:700; font-size:10.5px; padding:2px 6px; border-radius:4px; margin-right:4px;">🏙️ Apartment</span>';

        const priceHtml = item.price_val 
          ? `<strong style="color:#047857; font-size:13.5px;">$${{Number(item.price_val).toLocaleString('en-US')}} AUD</strong>`
          : `<span style="background:#f1f5f9; color:#64748b; font-size:11px; padding:3px 8px; border-radius:4px; font-weight:600;">Chờ công bố</span>`;

        const specStr = `${{ptBadge}} ${{escHtml(item.bedrooms || '-')}} PN • ${{escHtml(item.bathrooms || '-')}} WC • ${{escHtml(item.carspaces || '-')}} Xe ${{item.land_size ? '• ' + escHtml(item.land_size) : ''}}`;

        return `
          <tr>
            <td>
              <span style="display:inline-block; background:#e0f2fe; color:#0369a1; font-weight:700; font-size:11px; padding:2px 7px; border-radius:4px; margin-bottom:3px;">
                📅 ${{escHtml(item.sold_date_formatted || item.sold_date)}}
              </span>
              <br>
              <strong style="color:#0f172a; font-size:13px;">${{escHtml(item.address)}}</strong>
              <div style="font-size:11px; color:#64748b; margin-top:2px;">${{escHtml(item.region)}} &bull; Cách Wilgena Ave, Myrtle Bank ${{item.distance_km_from_wilgena == null ? 'chưa rõ' : escHtml(item.distance_km_from_wilgena) + ' km'}}</div>
            </td>
            <td style="color:#475569; font-weight:600; font-size:12px;">${{specStr}}</td>
            <td><span class="${{badgeClass}}">${{badgeText}}</span></td>
            <td>${{priceHtml}}</td>
            <td style="white-space:nowrap;">
              <button type="button" class="js-calc-btn" data-address="${{escHtml(item.address)}}" data-price="${{Number(item.price_val) || 0}}" data-undisclosed="${{item.price_val ? '0' : '1'}}" style="background:#7c3aed; color:white; border:none; padding:4px 8px; border-radius:4px; font-weight:700; font-size:11px; cursor:pointer; margin-right:4px;" title="Tính toán chi phí & dòng tiền vay mua căn nhà này">
                🧮 Vay
              </button>
              <a href="${{safeUrl(item.homely_url)}}" target="_blank" rel="noopener noreferrer" style="background:#f1f5f9; border:1px solid #cbd5e1; color:#0284c7; padding:4px 8px; border-radius:4px; font-weight:700; font-size:11px; white-space:nowrap; text-decoration:none;">
                Hồ Sơ &rarr;
              </a>
            </td>
          </tr>
        `;
      }}).join('');


      tbody.innerHTML = rowsHtml;
    }}

    function setRegion(reg, btn) {{
      currentRegion = reg;
      document.querySelectorAll('.pill-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      renderProperties();
    }}

    function renderProperties() {{
      const search = document.getElementById('searchInput').value.toLowerCase().trim();
      const type = document.getElementById('typeFilter').value;
      const sort = document.getElementById('sortFilter').value;

      let filtered = allProps.filter(p => {{
        if (p.listing_status && p.listing_status !== 'FOR SALE') return false; // SOLD/UNDER CONTRACT/UNDER OFFER excluded from available
        // Region filter
        if (currentRegion !== 'all' && p.region !== currentRegion) return false;
        // Type filter
        if (type !== 'all' && !p.property_type.toLowerCase().includes(type.toLowerCase())) return false;
        // Search text
        if (search) {{
          const str = (p.address + ' ' + p.suburb + ' ' + p.school_zone + ' ' + p.region).toLowerCase();
          if (!str.includes(search)) return false;
        }}
        return true;
      }});

      // Sort
      if (sort === 'dist') {{
        filtered.sort((a, b) => (a.distance_km_from_wilgena ?? 999) - (b.distance_km_from_wilgena ?? 999));
      }} else if (sort === 'price_asc') {{
        filtered.sort((a, b) => (a.price_min || 9999999) - (b.price_min || 9999999));
      }} else if (sort === 'price_desc') {{
        filtered.sort((a, b) => (b.price_min || 0) - (a.price_min || 0));
      }}

      document.getElementById('matchCount').innerText = filtered.length;
      const grid = document.getElementById('propertyGrid');

      if (filtered.length === 0) {{
        grid.innerHTML = '<div style="grid-column: 1/-1; text-align:center; padding: 40px; color:#64748b;">Không tìm thấy căn nhà nào phù hợp với bộ lọc này.</div>';
        return;
      }}

      const displayProps = filtered.slice(0, propsShown);
      const propsInfo = document.getElementById('propsShowing');
      if (propsInfo) propsInfo.textContent = 'Hiển thị ' + displayProps.length + ' / ' + filtered.length;
      const propsMore = document.getElementById('propsLoadMore');
      if (propsMore) propsMore.style.display = filtered.length > displayProps.length ? '' : 'none';

      let cardsHtml = displayProps.map(p => `
        <div class="property-card">
          <div class="card-head">
            <div>
              <div class="card-region">${{escHtml(p.region || 'Greater Adelaide')}}</div>
              <div class="card-address">${{escHtml(p.address)}}</div>
            </div>
            <div class="card-badge-safe">🛡️ An ninh: ước tính theo suburb (tham khảo)</div>
          </div>
          <div class="card-body">
            <div class="card-price">${{escHtml(p.price_raw)}}${{(p.price_max && p.price_max > 1200000 && p.price_min && p.price_min <= 1200000) ? ' <span style="font-size:11px;color:#b45309;font-weight:700;">(giá rao cận dưới ≤ $1.2M, khoảng giá vượt $1.2M)</span>' : ''}}</div>
            <div class="card-features">
              <span class="feat-item">🛏️ ${{escHtml(p.bedrooms ?? '-')}} PN</span>
              <span class="feat-item">🚿 ${{escHtml(p.bathrooms ?? '-')}} WC</span>
              <span class="feat-item">🚗 ${{escHtml(p.car_spaces ?? '-')}} Xe</span>
              <span class="feat-item">📐 ${{escHtml(p.land_size || '-')}}</span>
            </div>
            <div class="card-tags">
              <div class="tag-row">
                <span class="tag-label">Trường học (tham khảo, kiểm tra theo địa chỉ &amp; năm nhập học tại education.sa.gov.au):</span>
                <span style="color:var(--primary); font-weight:700;">${{escHtml(p.school_zone)}}</span>
              </div>
              <div class="tag-row">
                <span class="tag-label">Loại hình:</span>
                <span>${{escHtml(p.property_type)}}</span>
              </div>
              <div class="tag-row">
                <span class="tag-label">Năm xây dựng:</span>
                <span style="color:var(--emerald); font-weight:700;">🔨 ${{escHtml(p.year_built || 'Chưa rõ')}}</span>
              </div>
              <div class="tag-row">
                <span class="tag-label">Ngày lên web:</span>
                <span style="color:#0284c7; font-weight:700;">📅 ${{escHtml(p.listed_date || 'Chưa rõ (ngày đăng của nguồn chưa xác minh)')}}</span>
              </div>
            </div>
          </div>
          <div class="card-foot">
            <span class="card-dist">📍 Cách Wilgena Ave, Myrtle Bank: ${{p.distance_km_from_wilgena == null ? 'chưa rõ' : escHtml(p.distance_km_from_wilgena) + ' km'}}</span>
            <div class="btn-group-foot">
              <button type="button" class="btn-calc js-calc-btn" data-address="${{escHtml(p.address)}}" data-price="${{Number(p.price_min) || 0}}" data-undisclosed="${{p.price_min ? '0' : '1'}}" title="Tính toán chi phí &amp; số tiền trả mỗi tuần/năm cho căn nhà này">
                🧮 Tính Vay
              </button>
              ${{p.homely_url ? `
                <a href="${{safeUrl(p.homely_url)}}" target="_blank" rel="noopener noreferrer" class="btn-homely" title="Xem bài đăng gốc">
                  Chi Tiết &rarr;
                </a>
              ` : ''}}
              <a href="${{safeUrl(p.google_domain_url || ('https://www.google.com/search?q=' + encodeURIComponent(p.address + ' domain.com.au')))}}" target="_blank" rel="noopener noreferrer" class="btn-domain" title="Tìm bài đăng căn nhà này trên sàn Domain.com.au qua Google">
                Domain
              </a>
            </div>
          </div>
        </div>
      `).join('');


      grid.innerHTML = cardsHtml;
    }}

    // ==========================================
    // MORTGAGE & FINANCING CALCULATOR ENGINE
    // ==========================================
    // RevenueSA SA conveyance duty scale (checked 27/12/2026 against RevenueSA
    // rates as republished Dec 2026). Duty per $100 or part thereof.
    // First-home relief: eligible buyers of a NEW home / off-the-plan / vacant
    // land to build pay $0 with NO value cap (contracts from 6 Jun 2024);
    // established homes pay full standard duty. Foreign surcharge excluded.
    function calculateSAStampDuty(val, isFirstHomeNew) {{
      if (isFirstHomeNew) return 0;
      const brackets = [
        [12000, 0, 1.00], [30000, 120, 2.00], [50000, 480, 3.00],
        [100000, 1080, 3.50], [200000, 2830, 4.00], [250000, 6830, 4.25],
        [300000, 8955, 4.75], [500000, 11330, 5.00], [Infinity, 21330, 5.50]
      ];
      let lower = 0;
      for (const [upper, base, rate] of brackets) {{
        if (val <= upper) return base + Math.ceil((val - lower) / 100) * rate;
        lower = upper;
      }}
      return 0;
    }}

    // Land Services SA transfer registration fee, Real Property (Fees)
    // Notice 2026, from 1 Jul 2026 (checked 27/12/2026, landservices.com.au):
    // <=$5k $204; <=$20k $228; <=$40k $251; >$40k $353 + $105 per $10k
    // (or part) above $50k. $1m = $10,328. On price or capital value.
    function calculateLTOTransferFee(val) {{
      if (val <= 5000) return 204;
      if (val <= 20000) return 228;
      if (val <= 40000) return 251;
      if (val <= 50000) return 353;
      return 353 + Math.ceil((val - 50000) / 10000) * 105;
    }}

    function openMortgageModal(addressEncoded, price, priceUndisclosed) {{
      let addr = 'Căn nhà mẫu';
      try {{ addr = decodeURIComponent(addressEncoded || addr); }} catch (e) {{ addr = String(addressEncoded || addr); }}
      const undisclosed = !!priceUndisclosed || !(Number(price) > 0);
      const p = undisclosed ? 1000000 : Number(price);

      document.getElementById('modalPropAddress').innerText = addr;
      document.getElementById('modalPropPrice').innerText = undisclosed
        ? 'Chưa công bố (đang dùng giá mẫu A$1,000,000)'
        : '$' + p.toLocaleString('en-US') + ' AUD';
      const notice = document.getElementById('calcPriceNotice');
      if (notice) notice.style.display = undisclosed ? 'block' : 'none';
      document.getElementById('calcPrice').value = p;

      // Default deposit: 20%
      document.getElementById('calcCash').value = Math.round(p * 0.20);

      updateMortgageCalculation();

      const modal = document.getElementById('mortgageModal');
      modal.classList.add('active');
      document.body.style.overflow = 'hidden';
    }}

    function closeMortgageModal() {{
      const modal = document.getElementById('mortgageModal');
      modal.classList.remove('active');
      document.body.style.overflow = '';
    }}

    function closeMortgageModalOnBackdrop(e) {{
      if (e.target.id === 'mortgageModal') {{
        closeMortgageModal();
      }}
    }}

    document.addEventListener('keydown', function(e) {{
      if (e.key === 'Escape') {{
        closeMortgageModal();
        if (window.closeAuthModal) window.closeAuthModal();
        closeDownloadModal();
      }}
    }});

    function onPriceChange() {{
      const notice = document.getElementById('calcPriceNotice');
      if (notice) notice.style.display = 'none';
      const p = Math.max(10000, Number(document.getElementById('calcPrice').value) || 0);
      document.getElementById('modalPropPrice').innerText = '$' + p.toLocaleString('en-US') + ' AUD';
      document.getElementById('calcCash').value = Math.round(p * 0.20);
      updateMortgageCalculation();
    }}

    function adjustPrice(delta) {{
      const el = document.getElementById('calcPrice');
      let val = (Number(el.value) || 1000000) + delta;
      if (val < 100000) val = 100000;
      el.value = val;
      onPriceChange();
    }}

    function setPrice(val) {{
      document.getElementById('calcPrice').value = val;
      onPriceChange();
    }}

    function setCashPercent(pct) {{
      const p = Math.max(10000, Number(document.getElementById('calcPrice').value) || 0);
      document.getElementById('calcCash').value = Math.round(p * (pct / 100.0));
      updateMortgageCalculation();
    }}

    function setRate(val) {{
      document.getElementById('calcRate').value = val;
      updateMortgageCalculation();
    }}

    function updateMortgageCalculation() {{
      const price = Math.max(10000, Number(document.getElementById('calcPrice').value) || 0);
      const cash = Math.max(0, Number(document.getElementById('calcCash').value) || 0);
      const rate = Math.max(0.01, Number(document.getElementById('calcRate').value) || 5.99);
      const years = Number(document.getElementById('calcYears').value) || 30;
      const repayType = document.getElementById('calcRepayType').value;
      const isFirstHome = document.getElementById('calcFirstHome').checked;

      // Update price display labels
      document.getElementById('labelPriceFormatted').innerText = '$' + price.toLocaleString('en-US') + ' AUD';
      const cashPct = price > 0 ? ((cash / price) * 100).toFixed(1) : 0;
      document.getElementById('labelCashRatio').innerText = cashPct + '% giá nhà';
      document.getElementById('labelRateDisplay').innerText = rate.toFixed(2) + '%/năm';

      // 1. Upfront SA purchase costs
      const stampDuty = calculateSAStampDuty(price, isFirstHome);
      const ltoFee = calculateLTOTransferFee(price);
      const legalFee = Math.max(0, Number(document.getElementById('feeLegal').value) || 0);
      const pestFee = Math.max(0, Number(document.getElementById('feePest').value) || 0);
      const bankFee = Math.max(0, Number(document.getElementById('feeBank').value) || 0);
      const totalUpfrontFees = stampDuty + ltoFee + legalFee + pestFee + bankFee;
      const totalAcquisition = price + totalUpfrontFees;

      document.getElementById('costStampDuty').innerText = '$' + Math.round(stampDuty).toLocaleString('en-US');
      document.getElementById('costLTO').innerText = '$' + Math.round(ltoFee).toLocaleString('en-US');
      /* legal/pest/bank are editable assumption inputs */
      document.getElementById('labelTotalUpfront').innerText = '$' + Math.round(totalUpfrontFees).toLocaleString('en-US') + ' AUD';

      // 2. Financing & Loan Amount Required
      const loanAmount = Math.max(0, totalAcquisition - cash);
      const lvr = price > 0 ? (loanAmount / price) * 100 : 0;

      document.getElementById('resTotalAcquisition').innerText = '$' + Math.round(totalAcquisition).toLocaleString('en-US') + ' AUD';
      document.getElementById('resCashUsed').innerText = '$' + Math.round(cash).toLocaleString('en-US') + ' AUD';
      document.getElementById('resLoanAmount').innerText = '$' + Math.round(loanAmount).toLocaleString('en-US') + ' AUD';

      const lvrBadge = document.getElementById('resLVRBadge');
      const lmiNote = document.getElementById('resLMINote');
      lvrBadge.innerText = 'LVR: ' + lvr.toFixed(1) + '%';

      if (lvr <= 80.0) {{
        lvrBadge.style.background = '#ecfdf5';
        lvrBadge.style.color = '#047857';
        lmiNote.style.background = '#ecfdf5';
        lmiNote.style.color = '#065f46';
        lmiNote.style.borderColor = '#a7f3d0';
        lmiNote.innerHTML = 'ℹ️ <strong>LMI (ước tính, LVR &le; 80%):</strong> Thường không phải mua Lenders Mortgage Insurance (LMI), nhưng không phải mọi khoản vay LVR &le; 80% đều được miễn — ngân hàng vẫn có thể yêu cầu tùy loại vay, mục đích vay và định giá. Hãy xác nhận với ngân hàng/broker.';
      }} else {{
        lvrBadge.style.background = '#fef3c7';
        lvrBadge.style.color = '#b45309';
        lmiNote.style.background = '#fffbeb';
        lmiNote.style.color = '#92400e';
        lmiNote.style.borderColor = '#fcd34d';
        const estLMI = Math.round(loanAmount * 0.02);
        lmiNote.innerHTML = '⚠️ <strong>LMI ước tính (LVR &gt; 80%):</strong> Ngân hàng thường yêu cầu Lenders Mortgage Insurance (LMI) hoặc người bảo lãnh (Guarantor). Con số ~$' + estLMI.toLocaleString('en-US') + ' AUD ở đây chỉ là ước tính minh họa (~2% khoản vay); phí LMI thực tế do ngân hàng/đơn vị bảo hiểm quyết định và có thể khác nhiều.';
      }}

      // 3. Repayment calculations
      const r = (rate / 100.0) / 12.0;
      const n = years * 12;
      let monthly = 0;
      let annual = 0;
      let weekly = 0;
      let totalRepaid = 0;
      let totalInterest = 0;

      if (loanAmount > 0) {{
        if (repayType === 'PI') {{
          monthly = loanAmount * (r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1);
          totalRepaid = monthly * n;
          totalInterest = totalRepaid - loanAmount;
          document.getElementById('badgeRepayType').innerText = 'P&I ' + years + ' năm';
        }} else {{
          monthly = loanAmount * r;
          totalInterest = monthly * n;
          totalRepaid = loanAmount + totalInterest;
          document.getElementById('badgeRepayType').innerText = 'Interest Only ' + years + ' năm';
        }}
        annual = monthly * 12;
        weekly = annual / 52;
      }}

      document.getElementById('resWeekly').innerText = '$' + Math.round(weekly).toLocaleString('en-US') + ' AUD';
      document.getElementById('resMonthly').innerText = '$' + Math.round(monthly).toLocaleString('en-US') + ' AUD';
      document.getElementById('resAnnual').innerText = '$' + Math.round(annual).toLocaleString('en-US') + ' AUD';
      document.getElementById('resTotalInterest').innerText = '$' + Math.round(totalInterest).toLocaleString('en-US') + ' AUD';
      document.getElementById('resTotalRepaid').innerText = '$' + Math.round(totalRepaid).toLocaleString('en-US') + ' AUD';

      // Visual Breakdown
      const principalPct = totalRepaid > 0 ? Math.round((loanAmount / totalRepaid) * 100) : 50;
      const interestPct = totalRepaid > 0 ? (100 - principalPct) : 50;
      document.getElementById('barPrincipalPct').innerText = principalPct + '%';
      document.getElementById('barInterestPct').innerText = interestPct + '%';
      document.getElementById('barPrincipal').style.width = principalPct + '%';
      document.getElementById('barInterest').style.width = interestPct + '%';

      // Affordability & Stress Test
      const recIncome = annual > 0 ? Math.round(annual / 0.30) : 0;
      document.getElementById('resRecIncomeYear').innerText = '$' + recIncome.toLocaleString('en-US') + ' AUD/năm';

      const rateStress = rate + 1.0;
      const rStress = (rateStress / 100.0) / 12.0;
      let monthlyStress = 0;
      if (loanAmount > 0) {{
        if (repayType === 'PI') {{
          monthlyStress = loanAmount * (rStress * Math.pow(1 + rStress, n)) / (Math.pow(1 + rStress, n) - 1);
        }} else {{
          monthlyStress = loanAmount * rStress;
        }}
      }}
      const weeklyStress = (monthlyStress * 12) / 52;
      const diffWeekly = weeklyStress - weekly;
      document.getElementById('resStressWeekly').innerText = '$' + Math.round(weeklyStress).toLocaleString('en-US') + ' AUD/tuần';
      document.getElementById('resStressDiff').innerText = '+$' + Math.round(diffWeekly).toLocaleString('en-US') + '/tuần';
    }}

    // Initial render
    updateUserUI();
    renderProperties();
    filterSoldTable();
    filterAuctionTable();
    updateMortgageCalculation();
  </script>
</body>
</html>
"""
    addr_path = BASE_DIR / 'scripts' / 'address_report.html'
    if addr_path.exists() and '__addrChoose' not in html_content:
        html_content = html_content.replace('</body>', addr_path.read_text(encoding='utf-8') + '\n</body>', 1)
    # Inject bilingual VI/EN toggle (dictionary-based, see scripts/i18n_toggle.html)
    i18n_path = BASE_DIR / 'scripts' / 'i18n_toggle.html'
    if i18n_path.exists():
        snippet = i18n_path.read_text(encoding='utf-8')
        if 'id="langToggle"' not in html_content:
            html_content = html_content.replace('</body>', snippet + '\n</body>', 1)

    # Inject real Supabase Auth (optional login; content stays open).
    # scripts/auth_config.json holds only the public project URL and
    # anon/publishable key. Never add a service-role key.
    auth_path = BASE_DIR / 'scripts' / 'auth.html'
    auth_config_path = BASE_DIR / 'scripts' / 'auth_config.json'
    if auth_path.exists() and auth_config_path.exists() and 'id="authModal"' not in html_content:
        try:
            auth_config = json.load(open(auth_config_path, encoding='utf-8'))
            auth_snippet = auth_path.read_text(encoding='utf-8')
            auth_snippet = auth_snippet.replace('__SUPABASE_URL__', str(auth_config.get('supabase_url', '')))
            auth_snippet = auth_snippet.replace('__SUPABASE_ANON_KEY__', str(auth_config.get('supabase_anon_key', '')))
            html_content = html_content.replace('</body>', auth_snippet + '\n</body>', 1)
        except Exception:
            pass

    # Inject Amplitude analytics (anonymous page-view counting only,
    # see scripts/amplitude_analytics.html)
    amp_path = BASE_DIR / 'scripts' / 'amplitude_analytics.html'
    if amp_path.exists() and 'cdn.amplitude.com' not in html_content:
        html_content = html_content.replace(
            '</body>', amp_path.read_text(encoding='utf-8') + '\n</body>', 1)

    with open(OUTPUT_INDEX, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"Interactive website successfully built at: {OUTPUT_INDEX}")

if __name__ == '__main__':
    build()
