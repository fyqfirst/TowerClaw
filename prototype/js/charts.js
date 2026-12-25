/* TowerClaw V1.1 · SVG charts (synthetic / mock data) */
function ma(closes, period) { const out = []; let sum = 0; for (let i = 0; i < closes.length; i++) { sum += closes[i]; if (i >= period) sum -= closes[i - period]; out.push(i >= period - 1 ? sum / period : null); } return out; }
function buildChart(key, n, endPrice, bias) {
  const r = rngFor(key), c = []; let p = endPrice * (0.9 + r() * 0.05);
  for (let i = 0; i < n; i++) {
    const o = p, range = endPrice * (0.004 + r() * 0.012), ch = (r() - 0.5) * 2 * range + p * (bias > 0 ? 0.0016 : -0.0016), cl = o + ch;
    const hi = Math.max(o, cl) + r() * range * 0.7, lo = Math.min(o, cl) - r() * range * 0.7;
    c.push({ o, h: hi, l: lo, c: cl, v: Math.round((0.35 + r() * 0.9) * 1000) }); p = cl;
  }
  const scale = endPrice / c[c.length - 1].c; c.forEach((k) => { k.o *= scale; k.h *= scale; k.l *= scale; k.c *= scale; });
  return c;
}
function candlestickSVG(v, tf) {
  const cfg = tf === '60分' ? { n: 48, k: '60' } : tf === '周线' ? { n: 40, k: 'w' } : { n: 64, k: 'd' };
  const n = cfg.n, bias = v.dir === 'long' ? 1 : -1, c = buildChart(v.code + '|' + cfg.k, n, v.price, bias);
  const closes = c.map((x) => x.c), m5 = ma(closes, 5), m10 = ma(closes, 10), m20 = ma(closes, 20);
  const W = 820, H = 320, padL = 6, padR = 56, top = 10, pBot = 214, vTop = 236, vBot = 286, xLabelY = 306, plotW = W - padL - padR;
  let lo = Infinity, hi = -Infinity;
  c.forEach((x) => { lo = Math.min(lo, x.l); hi = Math.max(hi, x.h); });
  [m5, m10, m20].forEach((arr) => arr.forEach((val) => { if (val != null) { lo = Math.min(lo, val); hi = Math.max(hi, val); } }));
  const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
  const yOf = (p) => top + (hi - p) / (hi - lo) * (pBot - top), step = plotW / n, bw = Math.max(2, step * 0.62), maxV = Math.max(...c.map((x) => x.v));
  let g = '';
  for (let gi = 0; gi <= 4; gi++) { const val = hi - (hi - lo) * gi / 4, y = yOf(val); g += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="#1a2433" stroke-width="1"/><text x="${W - padR + 6}" y="${(y + 3.5).toFixed(1)}" fill="#61708a" font-size="10">${fmt(val, priceDigits(v.price))}</text>`; }
  g += `<line x1="${padL}" y1="${vBot}" x2="${W - padR}" y2="${vBot}" stroke="#1a2433" stroke-width="1"/>`;
  let cs = '', vs = '';
  c.forEach((x, i) => {
    const xc = padL + step * (i + 0.5), up = x.c >= x.o, col = up ? '#ef5350' : '#22b573';
    const yO = yOf(x.o), yC = yOf(x.c), yH = yOf(x.h), yL = yOf(x.l), yTop = Math.min(yO, yC), h = Math.max(1, Math.abs(yC - yO));
    cs += `<line x1="${xc.toFixed(1)}" y1="${yH.toFixed(1)}" x2="${xc.toFixed(1)}" y2="${yL.toFixed(1)}" stroke="${col}" stroke-width="1"/><rect x="${(xc - bw / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${col}" rx="0.5"/>`;
    const vh = (x.v / maxV) * (vBot - vTop);
    vs += `<rect x="${(xc - bw / 2).toFixed(1)}" y="${(vBot - vh).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, vh).toFixed(1)}" fill="${col}" opacity="0.55"/>`;
  });
  function line(arr, col) { let d = '', started = false; arr.forEach((val, i) => { if (val == null) return; const xc = padL + step * (i + 0.5), y = yOf(val); d += (started ? 'L' : 'M') + xc.toFixed(1) + ' ' + y.toFixed(1) + ' '; started = true; }); return d ? `<path d="${d}" fill="none" stroke="${col}" stroke-width="1.2" opacity="0.9"/>` : ''; }
  const maSvg = line(m5, '#e0b15b') + line(m10, '#4d8dff') + line(m20, '#8b7bf0');
  let xl = '';
  for (let k = 0; k <= 4; k++) { const i = Math.round((n - 1) * k / 4), xc = padL + step * (i + 0.5), d = new Date(2026, 11, 25); d.setDate(d.getDate() - (n - 1 - i) * (tf === '周线' ? 7 : 1)); xl += `<text x="${xc.toFixed(1)}" y="${xLabelY}" fill="#61708a" font-size="10" text-anchor="middle">${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}</text>`; }
  return `<svg viewBox="0 0 ${W} ${H}" class="chart-svg">${g}${vs}${cs}${maSvg}${xl}</svg>`;
}
function equitySVG(pts, W, H) {
  pts = pts || EQUITY_PTS; W = W || 760; H = H || 220;
  const padL = 6, padR = 54, top = 12, bot = 190;
  const mn = Math.min(...pts), mx = Math.max(...pts), pd = (mx - mn) * 0.1 || 1, lo = mn - pd, hi = mx + pd;
  const xOf = (i) => padL + (W - padL - padR) * (i / (pts.length - 1)), yOf = (v) => top + (hi - v) / (hi - lo) * (bot - top);
  let d = ''; pts.forEach((v, i) => { d += (i ? 'L' : 'M') + xOf(i).toFixed(1) + ' ' + yOf(v).toFixed(1) + ' '; });
  const area = d + `L${xOf(pts.length - 1).toFixed(1)} ${bot} L${padL} ${bot} Z`;
  let g = ''; for (let k = 0; k <= 4; k++) { const val = hi - (hi - lo) * k / 4, y = yOf(val); g += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="#1a2433"/><text x="${W - padR + 6}" y="${(y + 3).toFixed(1)}" fill="#61708a" font-size="10">${(val / 1000).toFixed(1)}k</text>`; }
  const gid = 'eqg' + Math.random().toString(36).slice(2, 7);
  return `<svg viewBox="0 0 ${W} ${H}" class="chart-svg"><defs><linearGradient id="${gid}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#4d8dff" stop-opacity="0.28"/><stop offset="1" stop-color="#4d8dff" stop-opacity="0"/></linearGradient></defs>${g}<path d="${area}" fill="url(#${gid})"/><path d="${d}" fill="none" stroke="#4d8dff" stroke-width="1.8"/></svg>`;
}
function oiSVG(v) {
  const r = rngFor(v.code + '|oi'), n = 24, bars = []; let val = 100;
  for (let i = 0; i < n; i++) { val += (r() - 0.5) * 16 + (v.dir === 'long' ? 0.9 : -0.9); bars.push(Math.max(45, val)); }
  const W = 520, H = 120, padL = 4, padB = 16, padT = 8, mx = Math.max(...bars), mn = Math.min(...bars), step = (W - padL - 6) / n;
  let s = ''; bars.forEach((b, i) => { const h = (b - mn * 0.85) / (mx - mn * 0.85) * (H - padB - padT), x = padL + step * i, y = H - padB - h, up = i === 0 ? true : bars[i] >= bars[i - 1]; s += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(step * 0.62).toFixed(1)}" height="${h.toFixed(1)}" fill="${up ? '#ef5350' : '#22b573'}" opacity="0.7" rx="1"/>`; });
  return `<svg viewBox="0 0 ${W} ${H}" class="chart-svg">${s}</svg>`;
}
