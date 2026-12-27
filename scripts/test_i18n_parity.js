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
  'Hệ thống tự động tổng hợp 377 tin rao (trong đó 196 căn có giá kiểm chứng ≤ $1.2M AUD, 174 căn chưa công bố giá), đối soát ranh giới trường công lập và chỉ số an ninh SAPOL (chỉ mang tính tham khảo, không phải cam kết an toàn tuyệt đối).',
  'Tin Rao Đang Chào Bán (196 giá ≤ $1.2M · 174 chưa công bố giá)',
  'Giá Rao Trung Vị (chỉ 196 căn giá kiểm chứng ≤ $1.2M)',
  'Vừa Bán (247 căn/30 ngày tới 2026-12-25 • Trung vị giá công bố 30 ngày $938k, n=102)',
  '🏡 Tìm Nhà (377)',
  '14 ngày: 82 căn • 30 ngày: 247 căn',
  'Chiếm 0.2% tổng bản ghi mọi năm',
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
console.log(fail ? fail + ' FAILURES' : 'All parity checks passed');
process.exit(fail ? 1 : 0);
