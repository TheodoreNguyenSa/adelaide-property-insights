/* VI/EN number-parity test for scripts/i18n_toggle.html pattern rules.
   Run: node scripts/test_i18n_parity.js  (exit 1 on mismatch) */
const fs = require('fs');
const src = fs.readFileSync(__dirname + '/i18n_toggle.html', 'utf8');
const m = src.match(/var PATTERNS = \[([\s\S]*?)\n\];/);
if (!m) { console.error('PATTERNS not found'); process.exit(1); }
const PATTERNS = eval('[' + m[1] + ']');
function translate(t) {
  for (const [re, rep] of PATTERNS) {
    if (re.test(t)) return t.replace(re, function () {
      const args = arguments;
      return rep.replace(/\$\$|\$(\d{1,2})/g, (mm, g) => mm === '$$' ? '$' : (args[+g] || ''));
    });
  }
  return t;
}
function numbers(s) { return (s.match(/[\d][\d,]*\.?\d*/g) || []).map(x => x.replace(/,/g, '')); }
const samples = [
  // Round-5: live hero string incl. 59 excluded SOLD/UNDER CONTRACT/UNDER OFFER
  'Hệ thống tự động tổng hợp 315 tin rao (trong đó 186 căn giá rao cận dưới ≤ $1.2M AUD (trong đó 12 căn khoảng giá vượt $1.2M), 129 căn chưa công bố giá; đã loại 59 tin SOLD/UNDER CONTRACT/UNDER OFFER khỏi danh sách đang bán), trường học và an ninh chỉ ước tính theo suburb (tham khảo, kiểm tra theo địa chỉ cụ thể và năm nhập học; không phải số liệu SAPOL đã xác minh cho từng địa chỉ, không phải cam kết an toàn tuyệt đối).',
  'Tin Rao Đang Chào Bán (196 giá ≤ $1.2M · 174 chưa công bố giá)',
  'Giá Rao Trung Vị (chỉ 196 căn giá kiểm chứng ≤ $1.2M)',
  'Vừa Bán (247 căn/30 ngày tới 2026-12-25 • Trung vị giá công bố 30 ngày $938k, n=102)',
  '🏡 Tìm Nhà (377)',
  '14 ngày: 82 căn • 30 ngày: 247 căn',
  'Chiếm 0.2% tổng bản ghi mọi năm',
  // Round-3: anchored time-filter labels (anchor = latest sold_date)
  '30 ngày tới 2026-12-25 (247 căn)',
  '14 ngày tới 2026-12-25 (82 căn)',
  '7 ngày tới 2026-12-25 (23 căn)',
  // Round-3: data-status bar + stale warning
  'dữ liệu bán cập nhật 2026-12-27 · ngày bán gần nhất 2026-12-25 · nguồn: giao dịch tổng hợp từ các cổng công khai (Domain, realestate.com.au/Homely) và đấu giá Domain.',
  '⚠️ Dữ liệu bán đã cũ 9 ngày so với ngày dựng trang — cửa sổ 7/14/30 ngày tính lùi từ 2026-12-25, không phải từ hôm nay.',
  // Round-3: dynamic LMI estimate note
  'Ngân hàng thường yêu cầu Lenders Mortgage Insurance (LMI) hoặc người bảo lãnh (Guarantor). Con số ~$18,750 AUD ở đây chỉ là ước tính minh họa (~2% khoản vay); phí LMI thực tế do ngân hàng/đơn vị bảo hiểm quyết định và có thể khác nhiều.',
];
let fail = 0;
for (const vi of samples) {
  const en = translate(vi);
  const a = numbers(vi), b = numbers(en);
  // EN may add the literal 1.2 from $1.2M already present in VI; compare multisets
  const ok = JSON.stringify(a.slice().sort()) === JSON.stringify(b.slice().sort());
  console.log((ok ? 'OK  ' : 'FAIL') + ' VI: ' + vi.slice(0, 60) + '... -> EN: ' + en.slice(0, 80));
  if (!ok) { console.log('  numbers VI', a, 'EN', b); fail++; }
  if (/\$\d{2,}/.test(en.replace(/\$[\d,]+/g, ''))) { /* noop */ }
  if (en.includes('377.2M') || en.includes('$196.2M')) { console.log('  CAPTURE-GROUP BUG'); fail++; }
}
// Round-3 structural checks: nav label must be exact-match EN (phrase
// fallback previously produced "Report Theo Địa Chỉ"), and language
// switches must dispatch 'langchange' for the address-report module.
const structural = [
  ['"🏠 Báo Cáo Theo Địa Chỉ":"🏠 Address Report"', 'nav Address Report exact EN entry'],
  ["new CustomEvent('langchange',{detail:{lang:lang}})", 'langchange event dispatch'],
  ['window.__currentLang = lang', '__currentLang global'],
  ['"20% Cọc":"20% Deposit"', '20% deposit pill (no LMI-exempt claim)'],
];
for (const [needle, label] of structural) {
  const ok = src.includes(needle);
  console.log((ok ? 'OK  ' : 'FAIL') + ' structural: ' + label);
  if (!ok) fail++;
}
if (src.includes('20% Chuẩn (Miễn LMI)')) { console.log('FAIL structural: stale LMI-exempt pill text remains'); fail++; }
console.log(fail ? fail + ' FAILURES' : 'All parity checks passed');
process.exit(fail ? 1 : 0);
