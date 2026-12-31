// The scene of a theme. It fills the whole window, behind the text: a still picture painted once, and what moves on it.
// It moves only while the window is in use. Behind Roblox it stands still and costs nothing.
"use strict";
(() => {
  const dark = matchMedia("(prefers-color-scheme: dark)"), calm = matchMedia("(prefers-reduced-motion: reduce)");
  let host, art, base, sky, b, g, w = 0, h = 0, sw = 0, D = true, t = 0, S = {}, timer = 0, last = 0, live = true;
  const at = { x: -999, y: -999, on: false, px: 0, py: 0, sx: 0, sy: 0 };
  const TAU = Math.PI * 2, { sin, cos, min, max, abs, hypot, exp } = Math;
  const rnd = (a, z) => a + Math.random() * (z - a);
  const seeded = (s) => () => { s = (s + 0x6d2b79f5) | 0; let q = Math.imul(s ^ (s >>> 15), 1 | s); q = (q + Math.imul(q ^ (q >>> 7), 61 | q)) ^ q; return ((q ^ (q >>> 14)) >>> 0) / 4294967296; };
  const col = (c, a) => `rgb(${c} / ${max(0, min(1, a)).toFixed(3)})`;
  const pick = (d, l) => (D ? d : l);
  const quiet = (x, y) => (x < sw && y > 56 && y < 345 ? .3 : 1);          // fainter behind the menu
  const dot = (c, x, y, r) => { c.beginPath(); c.arc(x, y, r, 0, TAU); c.fill(); };
  function glow(c, x, y, r, ink, a) { const q = c.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, col(ink, a)); q.addColorStop(.3, col(ink, a * .4)); q.addColorStop(1, col(ink, 0)); c.fillStyle = q; dot(c, x, y, r); }
  function fadeDown(c, y0, y1, ink, a0, a1) { const q = c.createLinearGradient(0, y0, 0, y1); q.addColorStop(0, col(ink, a0)); q.addColorStop(1, col(ink, a1)); c.fillStyle = q; c.fillRect(0, y0, w, y1 - y0); }

  function layer(c, a, paint) {               // painted as one, then faded as one
    const cv = Object.assign(document.createElement("canvas"), { width: base.width, height: base.height }), q = cv.getContext("2d"), d = base.width / w;
    q.scale(d, d); paint(q); c.globalAlpha = a; c.drawImage(cv, 0, 0, w, h); c.globalAlpha = 1;
  }

  // ------------------------------------------------------------------ parts that several scenes share
  function ridge(c, y, amp, seed, fill, sharp) {
    const r = seeded(seed), p = [0, 1, 2, 3].map(() => r() * TAU);
    const tri = (v) => 1 - 2 * abs(((v / Math.PI) % 2 + 2) % 2 - 1), f = sharp ? tri : sin;
    const top = (x) => y - amp * (f(x * .0052 + p[0]) * .52 + f(x * .0121 + p[1]) * .29 + f(x * .029 + p[2]) * .13 + sin(x * .071 + p[3]) * .05);
    c.beginPath(); c.moveTo(-9, h + 9); for (let x = -9; x <= w + 9; x += 5) c.lineTo(x, top(x)); c.lineTo(w + 9, h + 9); c.fillStyle = fill; c.fill();
    return top;
  }
  function fir(c, x, y, s, fill) {
    c.fillStyle = fill; c.beginPath();
    for (let i = 0; i < 4; i += 1) { const y0 = y - s + s * .21 * i, half = s * (.12 + .055 * i); c.moveTo(x, y0); c.lineTo(x + half, y0 + s * .35); c.lineTo(x - half, y0 + s * .35); c.closePath(); }
    c.fill(); c.fillRect(x - s * .02, y - s * .06, s * .04, s * .12);
  }
  function flower(c, x, y, r, rot, ink, heart, a = 1) {
    c.save(); c.translate(x, y); c.rotate(rot); c.fillStyle = col(ink, a);
    for (let i = 0; i < 5; i += 1) { c.beginPath(); c.moveTo(0, 0); c.bezierCurveTo(-r * .66, -r * .35, -r * .5, -r, -r * .12, -r * .97); c.lineTo(0, -r * .84); c.lineTo(r * .12, -r * .97); c.bezierCurveTo(r * .5, -r, r * .66, -r * .35, 0, 0); c.fill(); c.rotate(TAU / 5); }
    c.fillStyle = col(heart, a); for (let i = 0; i < 5; i += 1) { dot(c, 0, -r * .33, r * .06); c.rotate(TAU / 5); }
    c.restore();
  }
  function bough(c, [x0, y0, x1, y1, x2, y2], thick, wood, ink, heart, seed, size) {
    const r = seeded(seed), P = (u) => [(1 - u) ** 2 * x0 + 2 * u * (1 - u) * x1 + u * u * x2, (1 - u) ** 2 * y0 + 2 * u * (1 - u) * y1 + u * u * y2], buds = [];
    c.lineCap = "round"; c.strokeStyle = wood;
    for (let i = 0; i < 40; i += 1) { const [ax, ay] = P(i / 40), [bx, by] = P((i + 1) / 40); c.lineWidth = thick * (1 - i / 46); c.beginPath(); c.moveTo(ax, ay + sin(i * .9) * thick * .14); c.lineTo(bx, by + sin(i * .9 + .9) * thick * .14); c.stroke(); }
    const n = Math.round(hypot(x2 - x0, y2 - y0) / (size * 3.1));
    for (let i = 1; i <= n; i += 1) {
      const u = i / n, [x, y] = P(u), way = i % 2 ? -1 : 1, len = size * (1.6 + r() * 3.4) * (1.15 - u * .5), a = Math.atan2(y2 - y0, x2 - x0) + way * (.55 + r() * .6), ex = x + cos(a) * len, ey = y + sin(a) * len;
      c.lineWidth = max(1, thick * .3 * (1.1 - u)); c.beginPath(); c.moveTo(x, y); c.quadraticCurveTo(x + cos(a - way * .5) * len * .6, y + sin(a - way * .5) * len * .6, ex, ey); c.stroke();
      buds.push([ex, ey, size * (.75 + r() * .4)]); if (r() < .62) buds.push([x + (r() - .5) * size, y + (r() - .5) * size, size * (.6 + r() * .4)]); if (r() < .4) buds.push([ex + cos(a) * size * 1.2, ey + sin(a) * size * 1.1, size * .42]);
    }
    for (const [x, y, q] of buds) flower(c, x, y, q, r() * TAU, ink, heart, .82 + r() * .18);
  }

  // many small things in the air. fall: down (or up) per second; push: away from the pointer, or towards it when negative
  function swarm(n, { fall, sway = 11, wind = 0, push = 150, shape }) {
    const born = (x, y) => ({ x, y, z: rnd(.6, 1.3), p: rnd(0, TAU), a: rnd(0, TAU), s: rnd(.6, 1.5), vx: 0, vy: 0, age: 0, life: 0 });
    const all = Array.from({ length: n }, () => born(rnd(0, w), rnd(0, h))); let more = [];
    return {
      step(dt) {
        for (const p of [...all, ...more]) {
          const dx = p.x - at.x, dy = p.y - at.y, q = dx * dx + dy * dy, far = push > 0 ? 4200 : 26000;
          if (at.on && q < far) { const f = push * dt / Math.sqrt(q + 30); p.vx += dx * f; p.vy += dy * f; }
          p.vx *= 1 - 1.5 * dt; p.vy *= 1 - 1.5 * dt; p.a += dt * p.s * .8; p.age += dt;
          p.x += (p.vx + sin(t * .7 * p.s + p.p) * sway + wind * p.z) * dt; p.y += (p.vy + fall * p.s * p.z) * dt;
          if (p.life) continue;
          if (p.y > h + 20) { p.y = -20; p.x = rnd(0, w * 1.1); } else if (p.y < -30) { p.y = h + 20; p.x = rnd(0, w); }
          if (p.x < -20) p.x = w + 18; else if (p.x > w + 60) p.x = -18;
        }
        more = more.filter((p) => p.age < p.life);
      },
      draw(c) { for (const p of [...all, ...more]) shape(c, p, quiet(p.x, p.y) * (p.life ? min(1, (p.life - p.age) * 1.3) : 1)); },
      burst(x, y, k = 9, v = 95) { for (let i = 0; i < k; i += 1) { const a = rnd(0, TAU), q = rnd(v * .3, v), p = born(x, y); p.vx = cos(a) * q; p.vy = sin(a) * q; p.life = rnd(2.2, 4); more.push(p); } },
    };
  }
  function stars(n, ink, low = 1) {
    const all = Array.from({ length: Math.round(n * w * h / 780000) }, () => ({ x: rnd(0, w), y: rnd(0, h * low), r: .35 + Math.random() ** 4 * 1.6, p: rnd(0, TAU), s: rnd(.5, 1.6), warm: Math.random() < .07 }));
    return { all, draw(c) {
      for (const p of all) {
        const lit = at.on ? max(0, 1 - hypot(p.x - at.x, p.y - at.y) / 90) : 0;
        c.fillStyle = col(p.warm && D ? "255 226 190" : ink, ((.36 + .3 * sin(t * p.s + p.p)) * (.6 + p.r * .35) + .2 + lit * .5) * quiet(p.x, p.y)); dot(c, p.x, p.y, p.r + lit * .7);
      }
    } };
  }
  function comets(ink, gap = [3.5, 9], size = [.7, 1.35], place = () => [rnd(w * .25, w * 1.1), rnd(h * .03, h * .5)]) {
    let all = [], wait = gap[0] * .7;
    const add = (x, y, k = 1, late = 0) => all.push({ x, y, k, age: -late, life: rnd(1.7, 2.4), v: rnd(130, 190), bits: Array.from({ length: 8 }, () => [rnd(6, 34), rnd(-3, 3), rnd(2, 8)]) });
    return { add, step(dt) { wait -= dt; if (wait < 0) { add(...place(), rnd(...size)); wait = rnd(...gap); } for (const c of all) { c.age += dt; if (c.age < 0) continue; c.x -= c.v * dt; c.y += c.v * .4 * dt; } all = all.filter((c) => c.age < c.life); },
      draw(c) {
        c.lineCap = "round";
        for (const m of all) {
          if (m.age <= 0) continue;
          const a = min(1, m.age * 4) * min(1, (m.life - m.age) * 1.6), L = 150 * m.k * min(1, m.age * 1.6 + .15), q = c.createLinearGradient(m.x, m.y, m.x + L, m.y - L * .4);
          q.addColorStop(0, col(ink, .95 * a)); q.addColorStop(.2, col(ink, .4 * a)); q.addColorStop(1, col(ink, 0));
          c.strokeStyle = q; c.lineWidth = 2 * m.k; c.beginPath(); c.moveTo(m.x, m.y); c.lineTo(m.x + L, m.y - L * .4); c.stroke();
          c.lineWidth = 1.1; c.strokeStyle = col(ink, .55 * a); for (const [far, off, len] of m.bits) { const x = m.x + far * m.k + off * .4, y = m.y - far * .4 * m.k + off; c.beginPath(); c.moveTo(x, y); c.lineTo(x + len, y - len * .4); c.stroke(); }
          glow(c, m.x, m.y, 15 * m.k, ink, .65 * a);
        }
      } };
  }
  function ripples(ink, flat) {
    let all = [];
    return { add: (x, y, k = 1) => all.push({ x, y, k, age: 0 }), step(dt) { for (const r of all) r.age += dt; all = all.filter((r) => r.age < 2.6); },
      draw(c) { for (const r of all) for (const k of [0, .26, .52]) { const u = r.age / 2.6 - k * .5; if (u <= 0) continue; c.strokeStyle = col(ink, .7 * (1 - r.age / 2.6) * (1 - k)); c.lineWidth = 1.4; c.beginPath(); c.ellipse(r.x, r.y, u * 120 * r.k, u * 120 * r.k * flat, 0, 0, TAU); c.stroke(); } } };
  }
  function birds(n, ink) {
    const all = []; const add = (x, y, up = 0) => all.push({ x, y, z: rnd(.6, 1.15), p: rnd(0, TAU), v: rnd(16, 30), up, age: 0 });
    for (let i = 0; i < n; i += 1) add(w * .3 + i * 23 + rnd(-6, 6), h * .4 + abs(i - n / 2) * 11 + rnd(-6, 6));
    return { add, step(dt) { for (const q of all) { q.age += dt; q.x += (q.v + q.up * 40) * dt; q.y += (sin(t * .5 + q.p) * 4 - q.up * 46) * dt; q.up *= 1 - .5 * dt; if (at.on && hypot(q.x - at.x, q.y - at.y) < 60) q.up = max(q.up, .8); if (q.x > w + 30 || q.y < -40) { q.x = -30 - rnd(0, 90); q.y = rnd(h * .2, h * .55); q.up = 0; } } if (all.length > 26) all.splice(n, all.length - 26); },
      draw(c) { c.lineCap = "round"; for (const q of all) { const f = sin(t * (4 + q.up * 7) + q.p) * .5 + .35, s = 8 * q.z; c.strokeStyle = col(ink, .85 * quiet(q.x, q.y)); c.lineWidth = 1.5 * q.z; c.beginPath(); c.moveTo(q.x - s, q.y - s * f); c.quadraticCurveTo(q.x - s * .4, q.y - s * f * .9, q.x, q.y); c.quadraticCurveTo(q.x + s * .4, q.y - s * f * .9, q.x + s, q.y - s * f); c.stroke(); } } };
  }
  const petal = (ink, k = 2.9) => (c, p, a) => { const s = p.z * k; c.save(); c.translate(p.x, p.y); c.rotate(p.a); c.scale(s, s * (.4 + .6 * abs(sin(p.a * 1.3 + p.p)))); c.fillStyle = col(ink, .85 * a); c.beginPath(); c.moveTo(0, 1.3); c.bezierCurveTo(-1.4, .4, -1.1, -1.1, -.2, -1.2); c.lineTo(0, -.9); c.lineTo(.2, -1.2); c.bezierCurveTo(1.1, -1.1, 1.4, .4, 0, 1.3); c.fill(); c.restore(); };


  // What the party left in the flowers: [path, fill, line, width], 216 by 300. Frieren's staff leans on the edge of the sidebar, Stark's axe
  // on the edge of the window. Her suitcase and grimoires, Fern's staff, Heiter's wine. Himmel's sword is stuck in the ground further off. Our own drawings.
  const KEEPSAKES = [
    ["M41 206C41 192 69 192 69 206", null, "#3f251b", 5.4],
    ["M41 206C41 192 69 192 69 206", null, "#9a6644", 2.8],
    ["M16 204L94 204Q100 204 100 210L100 256Q100 262 94 262L16 262Q10 262 10 256L10 210Q10 204 16 204Z", "#a26c48", "#4d3024", 1.3],
    ["M10.700 235L99.300 235L99.300 256Q99.300 261.300 94 261.300L16 261.300Q10.700 261.300 10.700 256Z", "#8a593b", null, 0],
    ["M16 206L94 206", null, "#c99468", 1.2],
    ["M10.500 234.500L99.500 234.500", null, "#4d3024", 1.4],
    ["M10 221L10 210Q10 204 16 204L27 204Q25 219 10 221Z", "#6b4430", "#4d3024", 1],
    ["M100 221L100 210Q100 204 94 204L83 204Q85 219 100 221Z", "#6b4430", "#4d3024", 1],
    ["M10 246L10 256Q10 262 16 262L26 262Q24 248 10 246Z", "#6b4430", "#4d3024", 1],
    ["M100 246L100 256Q100 262 94 262L84 262Q86 248 100 246Z", "#6b4430", "#4d3024", 1],
    ["M13.2 208.5A1.3 1.3 0 1 0 15.8 208.5A1.3 1.3 0 1 0 13.2 208.5Z", "#d9b25c", null, 0],
    ["M94.2 208.5A1.3 1.3 0 1 0 96.8 208.5A1.3 1.3 0 1 0 94.2 208.5Z", "#d9b25c", null, 0],
    ["M13.2 257A1.3 1.3 0 1 0 15.8 257A1.3 1.3 0 1 0 13.2 257Z", "#d9b25c", null, 0],
    ["M94.2 257A1.3 1.3 0 1 0 96.8 257A1.3 1.3 0 1 0 94.2 257Z", "#d9b25c", null, 0],
    ["M30 204L39 204L39 262L30 262Z", "#5a3727", "#3f251b", 0.9],
    ["M30.0 226L39.0 226Q40.5 226 40.5 227.5L40.5 233.5Q40.5 235 39.0 235L30.0 235Q28.5 235 28.5 233.5L28.5 227.5Q28.5 226 30.0 226Z", null, "#d9b25c", 2.2],
    ["M34.5 226L34.5 240", null, "#d9b25c", 1.4],
    ["M71 204L80 204L80 262L71 262Z", "#5a3727", "#3f251b", 0.9],
    ["M71.0 226L80.0 226Q81.5 226 81.5 227.5L81.5 233.5Q81.5 235 80.0 235L71.0 235Q69.5 235 69.5 233.5L69.5 227.5Q69.5 226 71.0 226Z", null, "#d9b25c", 2.2],
    ["M75.5 226L75.5 240", null, "#d9b25c", 1.4],
    ["M52 228L58 228Q60 228 60 230L60 239Q60 241 58 241L52 241Q50 241 50 239L50 230Q50 228 52 228Z", "#d9b25c", "#6e5222", 1],
    ["M53.5 233A1.5 1.5 0 1 0 56.5 233A1.5 1.5 0 1 0 53.5 233Z", "#4a3416", null, 0],
    ["M55 233L55 237", null, "#4a3416", 1.4],
    ["M17 237L17 228L22 228L22 237C26 240 26.5 242 26.5 246L26.5 264L12.5 264L12.5 246C12.5 242 13 240 17 237Z", "#2f5a45", "#173226", 1.1],
    ["M15.3 244L15.3 262", null, "#6fa386", 1.4],
    ["M17 223.5L22 223.5L22 229L17 229Z", "#c9a06a", "#6b4d2a", 0.9],
    ["M16.3 230.5L22.7 230.5", null, "#8a2f3e", 2.6],
    ["M15 247.5L24 247.5Q25 247.5 25 248.5L25 257.5Q25 258.5 24 258.5L15 258.5Q14 258.5 14 257.5L14 248.5Q14 247.5 15 247.5Z", "#f1e6cf", "#b7a27c", 0.7],
    ["M16.55 252A1.05 1.05 0 1 0 18.65 252A1.05 1.05 0 1 0 16.55 252ZM18.45 252A1.05 1.05 0 1 0 20.55 252A1.05 1.05 0 1 0 18.45 252ZM20.35 252A1.05 1.05 0 1 0 22.45 252A1.05 1.05 0 1 0 20.35 252ZM17.5 253.8A1.05 1.05 0 1 0 19.6 253.8A1.05 1.05 0 1 0 17.5 253.8ZM19.4 253.8A1.05 1.05 0 1 0 21.5 253.8A1.05 1.05 0 1 0 19.4 253.8ZM18.45 255.6A1.05 1.05 0 1 0 20.55 255.6A1.05 1.05 0 1 0 18.45 255.6Z", "#6d3f86", null, 0],
    ["M19.5 251L20.4 249.2", null, "#4f8064", 0.9],
    ["M108.6 251L165.4 251Q168 251 168 253.6L168 259.9Q168 262.5 165.4 262.5L108.6 262.5Q106 262.5 106 259.9L106 253.6Q106 251 108.6 251Z", "#8a2f3e", "#4b1722", 1.1],
    ["M109 252.8L165 252.8", null, "#a94a58", 1.2],
    ["M113 251.8L113 261.7M116.5 251.8L116.5 261.7M157.5 251.8L157.5 261.7M161 251.8L161 261.7", null, "#d9b25c", 1.2],
    ["M133.0 256.75L137.0 253.75L141.0 256.75L137.0 259.75Z", "#d9b25c", null, 0],
    ["M113.6 240.5L160.4 240.5Q163 240.5 163 243.1L163 248.4Q163 251.0 160.4 251.0L113.6 251.0Q111 251.0 111 248.4L111 243.1Q111 240.5 113.6 240.5Z", "#35508f", "#1b2b55", 1.1],
    ["M114 242.3L160 242.3", null, "#4c6ab0", 1.2],
    ["M118 241.3L118 250.2M121.5 241.3L121.5 250.2M152.5 241.3L152.5 250.2M156 241.3L156 250.2", null, "#d9b25c", 1.2],
    ["M133.0 245.75L137.0 242.75L141.0 245.75L137.0 248.75Z", "#d9b25c", null, 0],
    ["M109.6 230.5L155.4 230.5Q158 230.5 158 233.1L158 237.9Q158 240.5 155.4 240.5L109.6 240.5Q107 240.5 107 237.9L107 233.1Q107 230.5 109.6 230.5Z", "#3d6c58", "#1d3a30", 1.1],
    ["M110 232.3L155 232.3", null, "#548a72", 1.2],
    ["M114 231.3L114 239.7M117.5 231.3L117.5 239.7M147.5 231.3L147.5 239.7M151 231.3L151 239.7", null, "#d9b25c", 1.2],
    ["M128.5 235.5L132.5 232.5L136.5 235.5L132.5 238.5Z", "#d9b25c", null, 0],
    ["M96.4 109.38L87.55 113.01L82.69 122.31L90.11 133.66L100.54 128.48Z", "#80634a", "#3f2e22", 1.06],
    ["M96.4 109.38L87.55 113.01L82.69 122.31L90.23 116.94Z", "#c79f7f", "#3f2e22", 0.85],
    ["M94.35 117.93L95.85 127.54M90.17 122.28L92.65 130.17", null, "#5b4431", 0.95],
    ["M99.84 127.15L89.98 132.28L93.11 152.87L103.32 151.43L104.93 138.27Z", "#6d4bab", "#38255f", 1.06],
    ["M101.75 132.08L90.95 136.37M103.29 136.11L91.63 140.48M104.35 147.14L92.76 149.2", null, "#38255f", 0.95],
    ["M105.77 140.98L90.56 144.3L91.16 147.49L106.36 144.17Z", "#cbd0dc", "#50566a", 1.06],
    ["M103.32 151.43L93.68 152.81L93.83 166.27L88.75 173.26L102.12 174.76L109.6 162.89Z", "#80634a", "#3f2e22", 1.06],
    ["M100.17 154.51L102.59 161.71M96.8 155.3L97.29 166.4", null, "#5b4431", 0.95],
    ["M99.8 174.51L88.22 173.78L86.17 182.33L92.41 193.34L102.09 192.41L99.45 182.91Z", "#80634a", "#3f2e22", 1.06],
    ["M105.75 170.69L88.88 168.6L87.65 173.83L104.58 176.38Z", "#cbd0dc", "#50566a", 1.06],
    ["M105.16 173.54L88.26 171.22", null, "#50566a", 0.85],
    ["M103.67 190.86L91.13 192.07L91.71 198.05L104.25 196.84Z", "#cbd0dc", "#50566a", 1.06],
    ["M103.96 193.85L91.42 195.05", null, "#50566a", 0.85],
    ["M106.41 213.34L95.58 214.39L97.74 224.86L106.77 223.06Z", "#80634a", "#3f2e22", 1.06],
    ["M107.09 196.57L90.57 198.16L90.84 206.95L92.78 215.12L108.16 213.64L108.51 205.25Z", "#b4bac9", "#50566a", 1.17],
    ["M104.47 199.14L94.84 212.6M93.64 200.19L105.66 211.56M98.97 198.74L100.34 213M107.34 205.13L91.96 206.61", null, "#747b90", 0.95],
    ["M106.73 222.6L97.7 224.39L98.45 232.22L104.83 256.68L114.03 292.47L120.16 290.49L113.38 255.85Z", "#6d4bab", "#38255f", 1.06],
    ["M108.49 228.94L98.5 232.68M109.76 236.23L100.1 240.41M111.09 244L102 248.13M112.41 251.77L103.89 255.84M113.78 259.99L106.07 263.52M115.38 267.74L108 271.7M117.04 275.93L110.22 279.84M118.64 283.67L112.07 287.09", null, "#38255f", 0.95],
    ["M120.16 290.49L114.03 292.47L116.36 304.79L120.87 297.85Z", "#80634a", "#3f2e22", 1.06],
    ["M102.91 149.51L107.47 149.51C109.28 160.34 105.47 168.51 107.85 180.19L103.29 179.34C101.67 168.51 104.53 160.34 102.91 149.51Z", "#6d4bab", "#38255f", 0.85],
    ["M105.57 179.81L105.57 183.81", null, "#d9b25c", 1.14],
    ["M105.57 182.95L107.47 186.56L105.76 191.98L103.77 186.56Z", "#c92c38", "#6d1522", 0.76],
    ["M195.45 107.34L200.25 107.34C202.15 119.34 198.15 128.34 200.65 141.34L195.85 140.34C194.15 128.34 197.15 119.34 195.45 107.34Z", "#b5303a", "#5c141d", 0.9],
    ["M198.25 140.84L198.25 145.34", null, "#d9b25c", 1.2],
    ["M198.25 144.34L200.25 148.34L198.45 154.34L196.35 148.34Z", "#c92c38", "#6d1522", 0.8],
    ["M184.97 127.27L148.33 315.74", null, "#3d1a26", 7.2],
    ["M184.97 127.27L148.33 315.74", null, "#8a333c", 5],
    ["M183.31 128.98L147.44 313.53", null, "#b9676b", 1.1],
    ["M194.7 77.2L195.84 71.31M203.4 90.1L209.29 91.24M190.5 98.8L189.36 104.69", null, "#5e4a24", 3.2],
    ["M194.7 77.2L195.84 71.31M203.4 90.1L209.29 91.24M190.5 98.8L189.36 104.69", null, "#d9b25c", 1.7],
    ["M192.48 65.56L195.5 61.57L198.42 58.06L199.82 62.41L201.12 67.24Z", "#d9b25c", "#5e4a24", 1.1],
    ["M181.72 107.28L195.46 109.95L190.8 118.21L182.95 116.69Z", "#d9b25c", "#5e4a24", 1.2],
    ["M181.98 71.64A19.5 19.5 0 1 1 177.02 99.73", null, "#5e4a24", 8],
    ["M181.98 71.64A19.5 19.5 0 1 1 177.02 99.73", null, "#d9b25c", 5.6],
    ["M183.25 69.65A20.6 20.6 0 0 1 211.56 96.05", null, "#f1dfa6", 1.1],
    ["M183.15 117.74L190.22 119.12L188.1 126.86L182.21 125.71Z", "#d9b25c", "#5e4a24", 1.1],
    ["M182.37 117.59L191 119.27M180.55 125.9L189.58 127.65", null, "#5e4a24", 4.2],
    ["M182.37 117.59L191 119.27M180.55 125.9L189.58 127.65", null, "#d9b25c", 2.6],
    ["M209.31 98.04A19.5 19.5 0 0 1 196.99 107", null, "#5c141d", 8.4],
    ["M209.31 98.04A19.5 19.5 0 0 1 196.99 107", null, "#b5303a", 6.6],
    ["M204.74 99.32L210.95 100.85M203.05 100.9L208.99 103.28M201.15 102.23L206.7 105.41M199.08 103.28L204.14 107.2M196.9 104.03L201.36 108.62", null, "#5c141d", 0.9],
    ["M181.41 85.82A11.4 11.4 0 1 0 203.79 90.18A11.4 11.4 0 1 0 181.41 85.82Z", "#d9b25c", "#5e4a24", 1.2],
    ["M183.96 86.32A8.8 8.8 0 1 0 201.24 89.68A8.8 8.8 0 1 0 183.96 86.32Z", "#c92c38", "#6d1522", 1.1],
    ["M187.6 87.54A5 5 0 1 0 197.41 89.44A5 5 0 1 0 187.6 87.54Z", "#7a121e", null, 0],
    ["M185.84 89.74C186.85 94.01 194.02 96.43 197.73 93.07C194.32 97.5 186.56 95.49 185.84 89.74Z", "#ee6b70", null, 0],
    ["M194.73 83.83A2 2 0 1 0 198.66 84.59A2 2 0 1 0 194.73 83.83Z", "#ffb3b0", null, 0],
  ];
  const AXE = [
    ["M63.9 208L76 256.5", null, "rgb(38 22 14 / .34)", 7],
    ["M34.72 110.84L84.24 309.46", null, "#3b2620", 6.67],
    ["M34.72 110.84L84.24 309.46", null, "#8d5c45", 4.14],
    ["M46.07 150.68L85.02 306.9", null, "#b98668", 1.15],
    ["M39.46 110.84C50.9 104.44 62.06 92.17 67.65 76.56C80.19 93.58 87.98 124.82 84.34 148.25C73.19 136.81 58.41 129.82 44.47 130.93Z", "#cdd3e2", "#4b5068", 1.38],
    ["M41.27 113.36C50.62 108.06 57.88 99.14 63.18 89.52C70.7 103.05 75.71 123.14 74.59 137.64C64.55 130.66 55.35 127.03 44.89 127.86Z", "#2d2e3e", null, 0.0],
    ["M30.81 114.19C20.21 114.46 9.62 109.99 0.42 101.62C-2.38 118.91 3.18 141.22 14.05 156.29C18.24 144.58 25.5 135.66 35.26 132.04Z", "#cdd3e2", "#4b5068", 1.38],
    ["M30.31 116.92C22.02 116.97 15.19 113.34 8.78 109.01C7.66 121.14 11.27 135.65 17.82 145.28C21.31 137.89 26.06 133.15 33.59 130.09Z", "#2d2e3e", null, 0.0],
    ["M29.76 106.15L29.99 91.87L36.9 104.37Z", "#cdd3e2", "#4b5068", 1.15],
    ["M29.98 106.1L36.67 104.43Q39.46 103.73 40.16 106.52L47.11 134.42Q47.81 137.21 45.02 137.9L38.33 139.57Q35.54 140.27 34.84 137.48L27.89 109.58Q27.19 106.79 29.98 106.1Z", "#e3e7f1", "#4b5068", 1.26],
    ["M40.29 121.3A3.45 3.45 0 1 0 46.98 119.64A3.45 3.45 0 1 0 40.29 121.3Z", "#e3e7f1", "#4b5068", 1.15],
    ["M28.02 124.36A3.45 3.45 0 1 0 34.71 122.7A3.45 3.45 0 1 0 28.02 124.36Z", "#e3e7f1", "#4b5068", 1.15],
    ["M31.09 110.56L37.79 108.89M37.21 135.11L43.91 133.44", null, "#9aa2b8", 1.15],
    ["M38.88 139.43L44.46 138.04Q46.69 137.49 47.25 139.72L49.48 148.64Q50.03 150.88 47.8 151.43L42.22 152.82Q39.99 153.38 39.43 151.15L37.21 142.22Q36.65 139.99 38.88 139.43Z", "#c3cada", "#4b5068", 1.15],
    ["M38.32 144.31L47.25 142.09M39.44 148.78L48.36 146.55", null, "#8d95ab", 1.03],
  ];
  const SWORD = [
    ["M-5.500 6L5.500 6L5.500 100L-5.500 100Z", "#a9bdd6", "#3c4a66", 1.1],
    ["M0 6L5 6L5 100L0 100Z", "#8299ba", null, 0],
    ["M0 8L0 66", null, "#d9b25c", 1.8],
    ["M0 -5L0 -30", null, "#18244c", 6.4],
    ["M0 -5L0 -30", null, "#34509a", 4.4],
    ["M-2 -26L2 -24M-2 -20.500L2 -18.500M-2 -15L2 -13M-2 -9.500L2 -7.500", null, "#8fa6e0", 1],
    ["M-3.8 -33A3.8 3.8 0 1 0 3.8 -33A3.8 3.8 0 1 0 -3.8 -33Z", "#d9b25c", "#6e5222", 1],
    ["M-19 -9C-16 -3 -9 -4 -5 -6L5 -6C9 -4 16 -3 19 -9C19 1 13 6 7 6.500L0 14L-7 6.500C-13 6 -19 1 -19 -9Z", "#d9b25c", "#6e5222", 1.1],
    ["M-15.500 -3.500C-11 -.5 -7 -1.500 -4 -3M15.500 -3.500C11 -.5 7 -1.500 4 -3", null, "#f6e2a6", 1.1],
    ["M-3.3 1A3.3 3.3 0 1 0 3.3 1A3.3 3.3 0 1 0 -3.3 1Z", "#3f74d8", "#1f3b80", 1],
    ["M-1.9 0A0.9 0.9 0 1 0 -0.09999999999999998 0A0.9 0.9 0 1 0 -1.9 0Z", "#cfe0ff", null, 0],
  ];

  // ------------------------------------------------------------------ the scenes
  const SCENES = {
    // the swell is alive, and lifts towards the pointer. A click splashes.
    ocean() {
      const inks = pick(["66 140 184", "52 122 174", "42 104 160", "32 86 144", "24 68 124"], ["150 206 232", "122 186 222", "96 166 212", "74 146 200", "56 126 186"]);
      const rip = ripples(pick("214 238 250", "255 255 255"), .34), spray = [];
      const top = (i, x) => h * (.55 + .098 * i) + sin(x * .0072 * (1 + .13 * i) + t * (.34 + .08 * i) + i * 1.7) * (15 - i * 1.4) + sin(x * .019 + t * .62 + i * 2.3) * 4 - 20 * exp(-(((x - at.sx) / 110) ** 2)) * at.k * exp(-(((h * (.55 + .098 * i) - at.sy) / 150) ** 2));
      return { step(dt) { rip.step(dt); for (const p of spray) { p.age += dt; p.vy += 260 * dt; p.x += p.vx * dt; p.y += p.vy * dt; } while (spray.length && spray[0].age > 1.4) spray.shift(); },
        draw(c) { for (let i = 0; i < 5; i += 1) { c.beginPath(); c.moveTo(-9, h + 9); for (let x = -9; x <= w + 12; x += 12) c.lineTo(x, top(i, x)); c.lineTo(w + 12, h + 9); c.fillStyle = col(inks[i], .34 + .07 * i); c.fill(); c.beginPath(); for (let x = -9; x <= w + 12; x += 12) c.lineTo(x, top(i, x)); c.strokeStyle = col("255 255 255", pick(.13, .5)); c.lineWidth = 1.2; c.stroke(); }
          rip.draw(c); c.fillStyle = col("255 255 255", .7); for (const p of spray) dot(c, p.x, p.y, p.r * max(0, 1 - p.age / 1.4)); },
        click(x, y) { rip.add(x, y); for (let i = 0; i < 16; i += 1) spray.push({ x, y, vx: rnd(-70, 70), vy: rnd(-190, -70), r: rnd(.9, 2.4), age: 0 }); } };
    },
    // the sea washes up and back. A click on the sand leaves a footprint until the water takes it.
    beach() {
      const sea = h * .66, shore = (x) => h * .845 + sin(x * .0062 + 1) * 13 + sin(x * .017) * 4 + sin(t * .55) * 11, prints = [], rip = ripples("255 255 255", .3), sun = [w * .74, sea - 8], glit = Array.from({ length: 34 }, () => [rnd(-1, 1), Math.random(), rnd(0, TAU)]);
      return { still(c) { glow(c, ...sun, h * .46, pick("255 190 120", "255 214 150"), pick(.34, .7)); c.fillStyle = col(pick("255 206 142", "255 222 164"), pick(.62, .9)); dot(c, ...sun, h * .085); fadeDown(c, sea, h, pick("38 122 134", "126 208 208"), pick(.72, .85), pick(.55, .7)); },
        step(dt) { rip.step(dt); for (const p of prints) p.age += dt * (p.y < shore(p.x) + 30 ? 2.4 : 1); while (prints.length && prints[0].age > 7) prints.shift(); },
        draw(c) {
          c.lineCap = "round"; c.lineWidth = 1.8; for (const [u, v, p] of glit) { const y = sea + 5 + v * h * .15, x = sun[0] + u * h * (.05 + v * .15); c.strokeStyle = col("255 226 176", (.2 + .55 * max(0, sin(t * 1.5 + p))) * (1 - v * .5)); c.beginPath(); c.moveTo(x - 7 - v * 8, y); c.lineTo(x + 7 + v * 8, y); c.stroke(); }
          for (const [off, ink, a] of [[-13, "255 255 255", pick(.2, .5)], [-3, "255 255 255", pick(.6, .92)], [4, pick("150 116 80", "214 182 134"), .95], [11, pick("176 140 98", "236 208 162"), 1]]) { c.beginPath(); c.moveTo(-9, h + 9); for (let x = -9; x <= w + 12; x += 12) c.lineTo(x, shore(x) + off); c.lineTo(w + 12, h + 9); c.fillStyle = col(ink, a); c.fill(); }
          for (const p of prints) { c.save(); c.translate(p.x, p.y); c.rotate(p.a); c.fillStyle = col(pick("96 70 48", "176 140 92"), .6 * (1 - p.age / 7)); c.beginPath(); c.ellipse(0, 0, 4.6, 7, 0, 0, TAU); c.ellipse(.6, 11, 3.6, 4.6, 0, 0, TAU); c.fill(); for (let i = 0; i < 5; i += 1) dot(c, -4.4 + i * 2.2, -9.5 + abs(i - 1.2) * .9, 1.35 - i * .1); c.restore(); } rip.draw(c); },
        click(x, y) { if (y > shore(x) + 6) prints.push({ x, y, a: rnd(-.5, .5), age: 0 }); else rip.add(x, y); } };
    },
    // petals fall and make way for the pointer. A click shakes the branch.
    blossom() {
      const ink = pick("246 184 204", "242 160 188"), air = swarm(Math.round(w / 26), { fall: 17, wind: -9, shape: petal(ink) });
      return { still(c) { ridge(c, h * .8, 70, 3, col(pick("120 70 100", "246 206 220"), pick(.28, .55))); ridge(c, h * .9, 50, 8, col(pick("84 48 78", "240 188 208"), pick(.4, .5)));
        const wood = pick("#6d5054", "#8d6a68"), heart = pick("190 76 112", "200 84 120");
        layer(c, pick(.5, .6), (q) => { bough(q, [w + 30, h * .6, w * .62, h * .7, w * .3, h * .86], 13, wood, ink, heart, 7, 17); bough(q, [w + 20, h * .78, w * .8, h * .93, w * .6, h * .95], 8, wood, ink, heart, 21, 15); });
         bough(c, [-20, h * .7, sw * .5, h * .74, sw * .92, h * .88], 8, wood, ink, heart, 5, 15); },
        step: air.step, draw: air.draw, click: (x, y) => air.burst(x, y, 14, 130) };
    },
    // fireflies drift to the pointer
    forest() {
      const air = swarm(Math.round(w / 24), { fall: -4, sway: 16, push: -46, shape: (c, p, a) => glow(c, p.x, p.y, p.z * 9, pick("222 242 140", "166 190 60"), (.25 + .65 * max(0, sin(t * p.s * 1.2 + p.p))) * a) });
      return { still(c) { const r = seeded(4), L = pick([["70 128 104", .3], ["48 104 80", .46], ["32 80 60", .68], ["18 54 42", .9]], [["170 210 184", .5], ["128 184 150", .6], ["88 152 116", .74], ["54 116 84", .88]]);
        L.forEach(([ink, a], i) => { const top = ridge(c, h * (.6 + .12 * i), 62 - i * 9, 11 + i * 5, col(ink, a)); for (let x = -10; x < w + 20; x += 13 + i * 9 + r() * 12) { const s = (24 + i * 24) * (.75 + r() * .5); fir(c, x, top(x) + s * .16, s, col(ink, a)); } fadeDown(c, h * (.66 + .12 * i), h * (.8 + .12 * i), pick("150 210 180", "255 255 255"), 0, pick(.07, .2)); }); },
        step: air.step, draw: air.draw, click: (x, y) => air.burst(x, y, 12, 80) };
    },
    // the stars near the pointer join up. Clicks place stars of your own, joined into a constellation.
    midnight() {
      const ink = pick("208 218 255", "92 108 196"), st = stars(230, ink), mine = [];
      return { still(c) { const r = seeded(9); c.fillStyle = col(ink, .3); for (let i = 0; i < w * 1.1; i += 1) { const u = r(), off = (r() + r() + r() - 1.5) * h * .24; dot(c, u * w, h * .74 - u * h * .56 + off, .3 + r() * .55); } ridge(c, h * .93, 46, 14, col(pick("24 32 84", "170 178 232"), .6)); ridge(c, h * .98, 40, 25, col(pick("12 18 54", "146 156 220"), .75)); },
        draw(c) { st.draw(c); c.lineWidth = .8;
          if (at.on) { const near = st.all.map((p) => [p, 1 - hypot(p.x - at.x, p.y - at.y) / 95]).filter((q) => q[1] > 0).sort((p, q) => p[0].x - q[0].x); near.slice(1, 11).forEach(([p, l], i) => { const [q, m] = near[i]; c.strokeStyle = col(ink, min(l, m) * .7 + .08); c.beginPath(); c.moveTo(p.x, p.y); c.lineTo(q.x, q.y); c.stroke(); }); }
          mine.forEach((p, i) => { if (i) { c.strokeStyle = col(ink, .45); c.beginPath(); c.moveTo(mine[i - 1].x, mine[i - 1].y); c.lineTo(p.x, p.y); c.stroke(); } glow(c, p.x, p.y, 11 + sin(t * 1.4 + i) * 2, ink, .7); c.fillStyle = col(pick("255 255 255", ink), .95); dot(c, p.x, p.y, 1.7); }); },
        click(x, y) { mine.push({ x, y }); if (mine.length > 9) mine.shift(); } };
    },
    // the night of the comets, over the field of blue flowers. A click in the sky raises the shield, a click in the field casts the flower spell. Mind the chest.
    frieren() {
      const ink = pick("222 230 255", "98 98 194"), st = stars(300, ink, .9), co = comets(pick("208 240 255", "74 108 216"), [1.1, 2.7], [.9, 1.7], () => sw && Math.random() < .4 ? [rnd(sw * .9, sw * 2), rnd(h * .34, h * .5)] : [rnd(w * .3, w * 1.12), rnd(-10, h * .5)]), far = h - min(118, h * .3), hill = (x) => far + 9 * sin(x * .0042 + .6) + 4 * sin(x * .011), k = sw ? sw / 216 : .62, ox = sw ? 0 : w - 216 * .62, oy = h - 300 * k + (sw ? 1 : 2);
      const shields = [], bloom = [], rings = [], cx = w - 62; let bite = 9, rain = 14;
      if (sw) co.add(sw * 1.05, h * .46, 1.2, -.5); else co.add(w * .5, h * .16, .8, -.7); co.add(w * .72, h * .3, 1.1, -.6);
      const BLUE = ["104 146 238", "132 170 246", "88 126 224", "156 190 250"], air = swarm(sw ? 20 : 5, { fall: 7, wind: -16, sway: 14, shape: petal("150 184 250", 2.7) });
      // a wide, five-petalled blue flower, white in the middle, seen a little from above
      const bell = (c, x, y, r, a, tone, alpha) => { c.save(); c.translate(x, y); c.scale(1, .68); c.rotate(a); if (r < 2.6) { c.fillStyle = col(tone, alpha); dot(c, 0, 0, r); c.restore(); return; }
        for (let i = 0; i < 5; i += 1) { c.fillStyle = col(tone, alpha); c.beginPath(); c.moveTo(0, 0); c.bezierCurveTo(-r * .95, -r * .3, -r * .72, -r * 1.12, 0, -r * .98); c.bezierCurveTo(r * .72, -r * 1.12, r * .95, -r * .3, 0, 0); c.fill(); if (r > 5) { c.strokeStyle = col("40 60 140", .28 * alpha); c.lineWidth = .6; c.stroke(); } c.rotate(TAU / 5); }
        const q = c.createRadialGradient(0, 0, 0, 0, 0, r * .62); q.addColorStop(0, col("250 252 255", .95 * alpha)); q.addColorStop(1, col("230 240 255", 0)); c.fillStyle = q; dot(c, 0, 0, r * .62); c.fillStyle = col("60 74 130", .8 * alpha); for (let i = 0; i < 5; i += 1) { dot(c, 0, -r * .22, r * .06); c.rotate(TAU / 5); } c.restore(); };
      const size = (y) => 1.1 + 10.5 * max(0, min(1, (y - far) / (h - far))) ** 1.35;
      const plant = (x, y, late) => bloom.push({ x, y, age: -late, r: size(y) * rnd(1.15, 1.6), a: rnd(0, TAU), ink: ["170 204 255", "148 186 252", "198 220 255"][Math.floor(rnd(0, 3))], life: rnd(9, 14) });
      const field = (c, r, y0, y1, n, skip) => { const all = Array.from({ length: n }, () => { const v = r() ** .8; return [r() * (w + 20) - 10, y0 + (y1 - y0) * v, r(), r() * TAU, BLUE[Math.floor(r() * 4)]]; }).sort((p, q) => p[1] - q[1]); for (const [x, y, z, a, tone] of all) { if (y < hill(x) || (skip && skip(x, y))) continue; bell(c, x, y, size(y) * (.8 + z * .45), a, tone, .92); } };
      const front = document.createElement("canvas");      // her things and the nearest flowers: the comets pass behind them
      const crown = (c, x, y, rx, ry) => { c.strokeStyle = "#4f8064"; c.lineWidth = 3; c.beginPath(); c.ellipse(x, y, rx, ry, 0, 0, TAU); c.stroke(); const r = seeded(8), n = 13;
        Array.from({ length: n }, (_, i) => i * TAU / n + .2).sort((a, b) => sin(a) - sin(b)).forEach((a, i) => { const fx = x + cos(a) * rx, fy = y + sin(a) * ry; c.fillStyle = "#6fa583"; c.beginPath(); c.ellipse(fx + 5, fy + 2, 4, 1.7, r() * TAU, 0, TAU); c.fill(); bell(c, fx, fy, 5.2 + sin(a) * .9 + r(), r() * TAU, BLUE[i % 4], 1); }); };
      const paint = (c, list) => { for (const [p, fill, line, lw] of list) { const q = new Path2D(p); if (fill) { c.fillStyle = fill; c.fill(q); } if (line) { c.strokeStyle = line; c.lineWidth = lw; c.stroke(q); } } };
      // the butterflies rest on Fern's staff, the crown and the suitcase, and trail after the pointer when it moves
      const flies = [[99, 103, 1, "#d9d3f4", "#a894dc", "#7d66bd"], [149, 217, .82, "#e6edfb", "#a9bfe8", "#6f8fce"], [21, 199, .66, "#f1dcef", "#cf9fd0", "#a56fae"]].map(([hx, hy, z, up, low, spot], n) => ({ hx, hy, z, up, low, spot, n, x: ox + hx * k, y: oy + hy * k, vx: 0, vy: 0, beat: n * 1.7, open: .8 })), eye = { seen: 9, x: at.x, y: at.y };
      const flit = (dt) => { eye.seen += dt; if (at.x !== eye.x || at.y !== eye.y) { eye.x = at.x; eye.y = at.y; eye.seen = 0; }
        for (const f of flies) { const out = at.on && eye.seen < 6 + f.n * 1.1, lead = f.n ? flies[f.n - 1] : null, hx = ox + f.hx * k, hy = oy + f.hy * k, gx = !out ? hx : lead ? lead.x - 20 + cos(t * 1.7 + f.n * 2) * 15 : at.x + 24 + cos(t * 1.3) * 16, gy = !out ? hy : lead ? lead.y + 12 + sin(t * 2.3 + f.n * 2) * 13 : at.y - 20 + sin(t * 2.1) * 12, d = hypot(gx - f.x, gy - f.y);
          if (!out && d < 3) { f.x += (hx - f.x) * .2; f.y += (hy - f.y) * .2; f.vx = f.vy = 0; f.beat += dt * 1.1; f.open = .74 + .24 * sin(f.beat); continue; }
          const top = max(1, d / 150), pull = 5 - f.n * .7; f.vx += ((gx - f.x) / top * pull - f.vx * 3.2) * dt; f.vy += ((gy - f.y) / top * pull - f.vy * 3.2 + sin(t * 9 + f.n * 2) * min(260, d * 6)) * dt; f.x += f.vx * dt; f.y += f.vy * dt; f.beat += dt * (17 + f.n * 2); f.open = .2 + .8 * abs(cos(f.beat)); } };
      const butterflies = (c) => { for (const f of flies) { const z = f.z * (sw ? 1 : .8); glow(c, f.x, f.y, 17 * z, pick("206 190 255", "150 120 220"), .3); c.save(); c.translate(f.x, f.y); c.rotate(max(-.5, min(.5, f.vx * .004)) + (f.n % 2 ? -.2 : .22)); c.scale(z, z); c.lineJoin = "round";
        for (const m of [-1, 1]) { c.save(); c.scale(m * f.open, 1); c.strokeStyle = "#5d4a94"; c.lineWidth = .9; for (const [tone, pth] of [[f.low, "M0 1C5 1 10 5 8.500 9.500C6 12 1.500 7 0 2Z"], [f.up, "M0 1C2 -8 9 -13 13 -10C14.500 -5 9 2 0 2Z"]]) { const q = new Path2D(pth); c.fillStyle = tone; c.fill(q); c.stroke(q); } c.fillStyle = f.spot; dot(c, 9.500, -7, 1.5); dot(c, 5.500, 6.500, 1); c.restore(); }
        c.strokeStyle = "#3a2d63"; c.lineCap = "round"; c.lineWidth = 1.8; c.beginPath(); c.moveTo(0, -3); c.lineTo(0, 6); c.stroke(); c.lineWidth = .7; c.beginPath(); c.moveTo(0, -3); c.quadraticCurveTo(-1, -7, -3.5, -8.5); c.moveTo(0, -3); c.quadraticCurveTo(1, -7, 3.5, -8.5); c.stroke(); c.restore(); } };
      const things = (c) => { c.save(); c.translate(ox, oy); c.scale(k, k); c.lineCap = "round"; c.lineJoin = "round"; paint(c, KEEPSAKES); crown(c, 134, 227, 20, 6.500); c.translate(-ox / k, 0); paint(c, sw ? AXE : AXE.slice(1)); c.restore(); if (sw) { c.save(); c.translate(sw + 28 + (w - sw - 60) * .447, h - 92); c.rotate(.07); c.lineCap = "round"; c.lineJoin = "round"; paint(c, SWORD); c.restore(); } };
      return { still(c) { const r = seeded(6);
        fadeDown(c, h * .4, far + 10, pick("214 140 150", "255 190 160"), 0, pick(.34, .5)); ridge(c, far + 4, 22, 31, col(pick("58 52 108", "160 150 206"), .6));
        c.beginPath(); c.moveTo(-9, h + 9); for (let x = -9; x <= w + 9; x += 9) c.lineTo(x, hill(x)); c.lineTo(w + 9, h + 9); const q = c.createLinearGradient(0, far, 0, h); q.addColorStop(0, pick("#4a5a96", "#a8baE6")); q.addColorStop(.35, pick("#2f4a6e", "#86a8c4")); q.addColorStop(1, pick("#1b3340", "#6f9c94")); c.fillStyle = q; c.fill();
        c.lineCap = "round"; for (let i = 0; i < w * .7; i += 1) { const x = r() * w, y = far + 14 + (h - far) * r(), up = size(y) * (.8 + r()); if (y < hill(x) + 6) continue; c.strokeStyle = col(pick(["58 110 100", "40 84 84"][i % 2], ["110 168 140", "86 146 126"][i % 2]), .6); c.lineWidth = .7 + size(y) * .08; c.beginPath(); c.moveTo(x, y); c.quadraticCurveTo(x, y - up * .7, x + (r() - .5) * up, y - up * 1.3); c.stroke(); }
        field(c, r, far, h + 8, Math.round(w * h / 1300)); { front.width = base.width; front.height = base.height; const f = front.getContext("2d"), d = base.width / w; f.scale(d, d); things(f); field(f, seeded(15), h - 40, h + 8, Math.round(w / 9)); } },
        step(dt) { co.step(dt); flit(dt); rain -= dt; if (rain < 0) { rain = rnd(24, 40); for (let i = 0; i < 9; i += 1) co.add(rnd(w * .2, w * 1.15), rnd(-20, h * .42), rnd(.7, 1.6), i * .22); } air.step(dt); bite += dt; for (const q of [...shields, ...bloom, ...rings]) q.age += dt; while (rings.length && rings[0].age > 2.6) rings.shift(); while (shields.length && shields[0].age > 1.9) shields.shift(); for (let i = bloom.length - 1; i >= 0; i -= 1) if (bloom[i].age > bloom[i].life) bloom.splice(i, 1); },
        draw(c) { st.draw(c); co.draw(c);
          if (sw) { const y = h - 15, o = bite < 1.1 ? abs(sin(min(1, bite / 1.1) * Math.PI * 3)) * .75 : .06 + .05 * max(0, sin(t * .5)) ** 8 * 6, box = pick("#7a4e36", "#9a6a48"), trim = "#cfa152";     // the chest
            c.save(); c.translate(cx, y); c.fillStyle = "#2a1220"; c.fillRect(-20, -26 - o * 8, 40, 14 + o * 8); if (o > .1) { c.fillStyle = "#c8405a"; c.beginPath(); c.ellipse(2, -15, 9, 4 + o * 3, 0, 0, TAU); c.fill(); }
            c.fillStyle = "#f7f0e2"; for (let i = 0; i < 6; i += 1) { c.beginPath(); c.moveTo(-19 + i * 6.6, -15); c.lineTo(-16 + i * 6.6, -15 - 5 - o * 2); c.lineTo(-13 + i * 6.6, -15); c.fill(); }
            c.fillStyle = box; c.beginPath(); c.roundRect(-22, -16, 44, 18, 2); c.fill(); c.fillStyle = trim; c.fillRect(-22, -16, 44, 3); c.fillRect(-16, -16, 4, 18); c.fillRect(12, -16, 4, 18);
            c.translate(-22, -19); c.rotate(-o * .55); c.fillStyle = "#f7f0e2"; for (let i = 0; i < 6; i += 1) { c.beginPath(); c.moveTo(4 + i * 6.6, 0); c.lineTo(7 + i * 6.6, 3.4 + o * 3); c.lineTo(10 + i * 6.6, 0); c.fill(); } c.fillStyle = box; c.beginPath(); c.moveTo(0, 1); c.lineTo(0, -5); c.quadraticCurveTo(2, -16, 22, -16); c.quadraticCurveTo(42, -16, 44, -5); c.lineTo(44, 1); c.fill(); c.fillStyle = trim; c.fillRect(0, -2, 44, 3); c.fillRect(6, -13, 4, 14); c.fillRect(34, -13, 4, 14); c.beginPath(); c.roundRect(18, -6, 8, 9, 2); c.fill(); c.restore(); }
          glow(c, ox + 192.6 * k, oy + 88 * k, 40 * k, "255 96 104", .34 + .14 * sin(t * 1.3) + (shields.length || rings.length ? .4 : 0));
          c.drawImage(front, 0, 0, w, h);
          for (const q of rings) { const a = min(1, q.age * 4) * min(1, (2.6 - q.age) * 1.2) * .8, R = 92 * (1 - (1 - min(1, q.age * 1.8)) ** 3); if (a <= 0) continue; c.save(); c.translate(q.x, q.y); c.scale(1, .42); c.rotate(q.age * .5); c.strokeStyle = col(pick("226 236 255", "92 104 214"), a); c.lineWidth = 1.8;     // the spell that makes a field of flowers
            for (const m of [1, .9, .5]) { c.beginPath(); c.arc(0, 0, R * m, 0, TAU); c.stroke(); } for (const o of [0, Math.PI]) { c.beginPath(); for (let n = 0; n < 3; n += 1) c.lineTo(cos(o + n * TAU / 3) * R * .9, sin(o + n * TAU / 3) * R * .9); c.closePath(); c.stroke(); }
            for (let n = 0; n < 24; n += 1) { const v = n * TAU / 24; c.beginPath(); c.moveTo(cos(v) * R * .92, sin(v) * R * .92); c.lineTo(cos(v) * R * (n % 2 ? .95 : .98), sin(v) * R * (n % 2 ? .95 : .98)); c.stroke(); } c.restore(); }
          for (const q of bloom) if (q.age > 0) { const u = 1 - (1 - min(1, q.age / .7)) ** 3, a = min(1, (q.life - q.age) * .8); if (q.age < 1) glow(c, q.x, q.y, q.r * 3.4, "190 214 255", .5 * (1 - q.age)); bell(c, q.x, q.y, q.r * u, q.a + (1 - u) * 1.4, q.ink, a); }
          air.draw(c); butterflies(c);
          for (const q of shields) { const R = 21, a0 = min(1, q.age * 7) * min(1, (1.9 - q.age) * 1.6); c.lineWidth = 1.3; for (let i = -5; i <= 5; i += 1) for (let j = -5; j <= 5; j += 1) { const x = q.x + R * 1.5 * i, y = q.y + R * 1.732 * (j + (i % 2 ? .5 : 0)), d = hypot(x - q.x, y - q.y); if (d > 118) continue; const a = a0 * max(0, min(1, (q.age * 420 - d) / 40)) * (1 - d / 135); if (a <= .01) continue; c.beginPath(); for (let n = 0; n < 6; n += 1) c.lineTo(x + cos(n * TAU / 6) * (R - 1.2), y + sin(n * TAU / 6) * (R - 1.2)); c.closePath(); c.fillStyle = col(pick("150 170 255", "120 120 230"), a * (.16 + .2 * exp(-(((q.age * 260 - d) / 26) ** 2)))); c.fill(); c.strokeStyle = col(pick("214 224 255", "96 96 214"), a * .85); c.stroke(); } } },
        click(x, y) { if (sw && abs(x - cx) < 26 && y > h - 54) bite = 0; else if (y > far - 4) { rings.push({ x, y, age: 0 }); if (rings.length > 4) rings.shift(); for (let i = 0; i < 34; i += 1) { const a = rnd(0, TAU), d = Math.sqrt(Math.random()) * 92, fx = x + cos(a) * d, fy = y + sin(a) * d * .42; if (fy > hill(fx) + 2) plant(fx, fy, .25 + d * .009); } bloom.sort((p, q) => p.y - q.y); air.burst(x, y - 6, 10, 90); } else { shields.push({ x, y, age: 0 }); if (shields.length > 4) shields.shift(); } },
        cheer() { for (let i = 0; i < 150; i += 1) { const x = rnd(0, w), y = rnd(far, h); if (y > hill(x) + 2) plant(x, y, x / w * 1.6); } bloom.sort((p, q) => p.y - q.y); for (let i = 0; i < 7; i += 1) co.add(rnd(w * .35, w * 1.15), rnd(-10, h * .34), rnd(.8, 1.7), i * .16); } };
    },
    // fine lines that bend round the pointer. A click sends a wave through them.
    graphite() {
      const pulse = [], ink = pick("210 214 224", "70 74 86");
      return { step(dt) { for (const p of pulse) p.age += dt; while (pulse.length && pulse[0].age > 3) pulse.shift(); },
        draw(c) { c.lineWidth = 1; for (let y0 = h * .34, i = 0; y0 < h + 30; y0 += 15, i += 1) { c.beginPath(); for (let x = -9; x <= w + 12; x += 11) { let y = y0 + sin(x * .006 + t * .22 + i * .16) * 13 + sin(x * .015 - t * .17 + i * .3) * 5; const dx = x - at.sx, dy = y - at.sy; y += dy * .85 * at.k * exp(-(dx * dx + dy * dy) / 9000); for (const p of pulse) { const d = hypot(x - p.x, y - p.y) - p.age * 330; y -= 15 * exp(-(d * d) / 1500) * (1 - p.age / 3); } c.lineTo(x, y); } c.strokeStyle = col(ink, .05 + .24 * (y0 - h * .3) / (h * .7)); c.stroke(); } },
        click: (x, y) => pulse.push({ x, y, age: 0 }) };
    },
    // a circle in one brush stroke, painted when the theme opens. Clicks drop ink.
    kanji() {
      const ink = pick("206 206 212", "44 44 50"), r = seeded(12), cx = w * .66, cy = h * .6, R = min(w, h) * .3, hairs = Array.from({ length: 74 }, () => [(r() + r() - 1) * 24, r() * .16, r() * r() * 1.1, .6 + r() * 2.2, .05 + r() * .17]), blots = [], t0 = t;
      return { step(dt) { for (const p of blots) p.age += dt; while (blots.length && blots[0].age > 6) blots.shift(); },
        draw(c) { const u = still() ? 1 : min(1, (t - t0) / 1.9), e = 1 - (1 - u) ** 3; c.lineCap = "round"; for (const [off, a, z, lw, al] of hairs) { c.strokeStyle = col(ink, al * .5); c.lineWidth = lw; c.beginPath(); for (let k = 0, n = 60; k <= n * e; k += 1) { const v = k / n, an = -2.3 + a + v * (6 - z), q = R + off * (1.15 - v * .75) + sin(an * 2) * 5; c.lineTo(cx + cos(an) * q, cy + sin(an) * q * .97); } c.stroke(); }
          for (const p of blots) { const k = 1 - exp(-p.age * 1.8), a = .55 * min(1, (6 - p.age) / 2.5); for (const [m, q] of [[1, .35], [.72, .55], [.45, .8]]) { c.fillStyle = col(ink, a * q); c.beginPath(); for (let i = 0; i <= 40; i += 1) { const an = i / 40 * TAU, rr = p.r * k * m * (1 + .16 * sin(an * 3 + p.s) + .1 * sin(an * 7 + p.s * 2) + .05 * sin(an * 13 + p.s)); c.lineTo(p.x + cos(an) * rr, p.y + sin(an) * rr); } c.fill(); } for (const [an, d, q] of p.drops) { c.fillStyle = col(ink, a * .8); dot(c, p.x + cos(an) * d * k, p.y + sin(an) * d * k, q); } } },
        click: (x, y) => blots.push({ x, y, r: rnd(24, 44), s: rnd(0, 9), age: 0, drops: Array.from({ length: 7 }, () => [rnd(0, TAU), rnd(44, 82), rnd(.8, 2.8)]) }) };
    },
    // maple leaves, dark peaks, and a click is a cut
    samurai() {
      const leaf = pick("204 66 52", "196 58 48"), cuts = [];
      const air = swarm(Math.round(w / 40), { fall: 19, wind: -14, shape(c, p, a) { const s = p.z * 5.6; c.save(); c.translate(p.x, p.y); c.rotate(p.a); c.scale(s, s * (.45 + .55 * abs(sin(p.a + p.p)))); c.fillStyle = col(leaf, .88 * a); c.beginPath(); for (let i = 0; i <= 14; i += 1) { const an = -Math.PI / 2 + (i - 7) * .38, q = i % 2 ? 1.15 - abs(i - 7) * .07 : .44; c.lineTo(cos(an) * q, sin(an) * q); } c.closePath(); c.fill(); c.restore(); } });
      return { still(c) { const sx = w * .7, sy = h * .72; glow(c, sx, sy, h * .55, "196 48 40", pick(.3, .3)); c.fillStyle = col(pick("172 42 38", "208 74 62"), pick(.72, .62)); dot(c, sx, sy, h * .2); ridge(c, h * .78, 92, 41, col(pick("54 24 32", "186 150 150"), .62), true); ridge(c, h * .88, 74, 52, col(pick("34 18 26", "146 112 116"), .78), true); ridge(c, h * .97, 46, 63, col(pick("16 11 16", "104 80 86"), .88), true);
        for (const [x, s] of [[w * .47, 1]]) { c.fillStyle = pick("#120c11", "#5b4149"); const y = h * .93; c.beginPath(); c.moveTo(x - 42 * s, y - 72); c.quadraticCurveTo(x, y - 62, x + 42 * s, y - 72); c.lineTo(x + 39 * s, y - 62); c.quadraticCurveTo(x, y - 54, x - 39 * s, y - 62); c.fill(); c.fillRect(x - 31, y - 49, 62, 5); c.fillRect(x - 26, y - 62, 6, 70); c.fillRect(x + 20, y - 62, 6, 70); c.fillRect(x - 3, y - 58, 6, 11); } },
        step(dt) { air.step(dt); for (const q of cuts) q.age += dt; while (cuts.length && cuts[0].age > .75) cuts.shift(); },
        draw(c) { air.draw(c); for (const q of cuts) { const u = min(1, q.age / .13), a = q.age < .13 ? 1 : 1 - (q.age - .13) / .62, L = 270, x0 = q.x - cos(q.a) * L, y0 = q.y - sin(q.a) * L, x1 = x0 + cos(q.a) * L * 2 * u, y1 = y0 + sin(q.a) * L * 2 * u, nx = -sin(q.a), ny = cos(q.a); for (const [z, ink, al] of [[11, "226 60 48", .3], [3.2, pick("255 246 240", "150 20 18"), 1]]) { c.fillStyle = col(ink, al * a); c.beginPath(); c.moveTo(x0, y0); c.quadraticCurveTo((x0 + x1) / 2 + nx * z, (y0 + y1) / 2 + ny * z, x1, y1); c.quadraticCurveTo((x0 + x1) / 2 - nx * z, (y0 + y1) / 2 - ny * z, x0, y0); c.fill(); } } },
        click(x, y) { cuts.push({ x, y, a: rnd(-.85, -.35) * (Math.random() < .5 ? 1 : -1), age: 0 }); air.burst(x, y, 7, 150); } };
    },
    // bands of cloud drift by, feathers come down
    crane() {
      const r = seeded(17), clouds = Array.from({ length: 9 }, (_, i) => ({ x: r() * w * 1.3, y: h * (.2 + .085 * i), s: .7 + r() * .8, v: 3 + r() * 6, rows: Array.from({ length: 3 }, () => [r() * 70 - 35, 90 + r() * 130]) }));
      const air = swarm(9, { fall: 13, sway: 26, shape(c, p, a) { const s = p.z * 10; c.save(); c.translate(p.x, p.y); c.rotate(sin(t * .7 * p.s + p.p) * .7 + 1.2); c.fillStyle = col("255 253 248", .8 * a); c.beginPath(); c.moveTo(-s, 0); c.quadraticCurveTo(-s * .2, -s * .42, s, 0); c.quadraticCurveTo(-s * .1, s * .3, -s, 0); c.fill(); c.strokeStyle = col("90 100 140", .5 * a); c.lineWidth = .7; c.beginPath(); c.moveTo(-s * 1.25, 0); c.lineTo(s * .8, 0); c.stroke(); c.restore(); } });
      return { still(c) { glow(c, w * .8, h * .9, h * .6, "214 84 72", pick(.2, .26)); ridge(c, h * .9, 40, 71, col(pick("30 58 66", "150 186 176"), .55)); ridge(c, h * .97, 30, 77, col(pick("24 64 56", "104 156 138"), .7)); },
        step(dt) { air.step(dt); for (const q of clouds) { q.x += q.v * dt; if (q.x - 220 > w) q.x = -240; } },
        draw(c) { for (const q of clouds) { q.rows.forEach(([o, len], i) => { const H = 11 * q.s, x = q.x + o - len / 2, y = q.y + i * H; c.fillStyle = col(pick("214 222 248", "255 255 255"), pick(.1, .62) * quiet(q.x, y)); c.beginPath(); c.roundRect(x, y, len, H, H / 2); c.fill(); }); const [o, len] = q.rows[0]; c.strokeStyle = col(pick("222 184 112", "206 164 92"), .42 * quiet(q.x, q.y)); c.lineWidth = 1; c.beginPath(); c.roundRect(q.x + o - len / 2, q.y, len, 11 * q.s, 5.5 * q.s); c.stroke(); } air.draw(c); },
        click: (x, y) => air.burst(x, y, 4, 70) };
    },
    // three koi swim to the pointer, or to where you drop food
    koi() {
      const rip = ripples(pick("170 212 240", "90 150 196"), 1), food = [], K = 13;
      const fish = [["247 239 226", "226 104 47", "241 201 160"], ["227 174 76", "184 119 42", "240 205 134"], ["244 242 238", "54 60 82", "214 220 232"]].map(([body, patch, fin], i) => { const x = w * (.13 + .3 * i), y = h * (.8 - .12 * i); return { body, patch, fin, L: (116 - i * 10) * min(1, max(.5, w / 800)), a: rnd(0, TAU), v: 34, go: [x, y], wait: 0, p: Array.from({ length: K }, (_, k) => [x - k * 8, y]) }; });
      function swim(f, i, dt) {
        const [hx, hy] = f.p[0]; f.wait -= dt; let [gx, gy] = f.go, fast = 0;
        const bite = food[0]; if (bite) { [gx, gy] = [bite.x, bite.y]; fast = 1; if (hypot(hx - gx, hy - gy) < 12) { food.shift(); rip.add(gx, gy, .5); } } else if (at.on) { gx = at.x + cos(i * 2.1 + t * .5) * 70; gy = at.y + sin(i * 2.1 + t * .5) * 70; } else if (f.wait < 0 || hypot(hx - gx, hy - gy) < 40) { f.go = [rnd(30, w - 30), rnd(h * .35, h - 30)]; f.wait = rnd(5, 11); }
        let d = Math.atan2(gy - hy, gx - hx) - f.a; d = Math.atan2(sin(d), cos(d)); f.a += max(-1.5, min(1.5, d * 1.6)) * dt * (1 + fast); f.v += ((fast ? 92 : hypot(gx - hx, gy - hy) < 60 ? 20 : 42) - f.v) * min(1, dt * 2);
        const a = f.a + sin(t * (3 + f.v * .05) + i * 2) * .24; f.p[0] = [hx + cos(a) * f.v * dt, hy + sin(a) * f.v * dt];
        const seg = f.L / K; for (let k = 1; k < K; k += 1) { const [ax, ay] = f.p[k - 1], [bx, by] = f.p[k], q = hypot(bx - ax, by - ay) || 1; f.p[k] = [ax + (bx - ax) / q * seg, ay + (by - ay) / q * seg]; }
      }
      const WIDE = [.42, .74, .95, 1, .98, .92, .82, .7, .56, .43, .31, .22, .15];
      function paint(c, f) {
        const n = f.p.map((_, k) => { const [ax, ay] = f.p[max(0, k - 1)], [bx, by] = f.p[min(K - 1, k + 1)], q = hypot(bx - ax, by - ay) || 1; return [-(by - ay) / q, (bx - ax) / q]; }), W = f.L * .105;
        const side = (k, m) => [f.p[k][0] + n[k][0] * W * WIDE[k] * m, f.p[k][1] + n[k][1] * W * WIDE[k] * m], [hx, hy] = f.p[0], fx = -n[0][1], fy = n[0][0];     // (towards the tail)
        const fin = (k, m, len, back) => { const [x, y] = side(k, m * .8), [x2, y2] = side(k + 2, m * .7), bx = f.p[k + 2][0] - f.p[k][0], by = f.p[k + 2][1] - f.p[k][1], q = hypot(bx, by) || 1, tx = x + n[k][0] * m * len + bx / q * back, ty = y + n[k][1] * m * len + by / q * back; c.beginPath(); c.moveTo(x, y); c.quadraticCurveTo(x + n[k][0] * m * len, y + n[k][1] * m * len, tx, ty); c.quadraticCurveTo((tx + x2) / 2 - n[k][0] * m * 3, (ty + y2) / 2 - n[k][1] * m * 3, x2, y2); c.fill(); };
        const body = () => { c.beginPath(); c.moveTo(...side(0, 1)); for (let k = 1; k < K; k += 1) { const p = side(k - 1, 1), q = side(k, 1); c.quadraticCurveTo(...p, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2); } c.lineTo(...side(K - 1, 1)); c.lineTo(...side(K - 1, -1)); for (let k = K - 1; k > 0; k -= 1) { const p = side(k, -1), q = side(k - 1, -1); c.quadraticCurveTo(...p, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2); } c.lineTo(...side(0, -1)); c.quadraticCurveTo(hx - fx * W * .75, hy - fy * W * .75, ...side(0, 1)); c.closePath(); };
        c.save(); c.translate(7, 13); c.fillStyle = col(pick("0 8 24", "40 80 110"), pick(.3, .14)); body(); c.fill(); c.restore();
        c.fillStyle = col(f.fin, .72); const fl = 1 + sin(t * 3 + f.L) * .12; fin(3, 1, W * 1.7 * fl, W * 1.5); fin(3, -1, W * 1.7 * fl, W * 1.5); fin(7, 1, W * .9, W * 1.1); fin(7, -1, W * .9, W * 1.1);
        const [ex, ey] = f.p[K - 1], [ux, uy] = f.p[K - 3], q = hypot(ex - ux, ey - uy) || 1, dx = (ex - ux) / q, dy = (ey - uy) / q, T = f.L * .3; for (const m of [1, -1]) { c.beginPath(); c.moveTo(ex - dx * 3, ey - dy * 3); c.quadraticCurveTo(ex + dx * T * .5 - dy * m * T * .12, ey + dy * T * .5 + dx * m * T * .12, ex + dx * T - dy * m * T * .42, ey + dy * T + dx * m * T * .42); c.quadraticCurveTo(ex + dx * T * .6 + dy * m * 1, ey + dy * T * .6 - dx * m * 1, ex + dx * 5, ey + dy * 5); c.fill(); }
        c.fillStyle = col(f.body, 1); body(); c.fill(); c.save(); body(); c.clip(); c.fillStyle = col(f.patch, 1); for (const [k, m, r1] of [[1, .1, .8], [4, -.45, 1], [7, .35, .8], [9, -.2, .55]]) { const [x, y] = side(k, m); c.beginPath(); c.ellipse(x, y, W * r1 * 1.15, W * r1 * .85, Math.atan2(fy, fx), 0, TAU); c.fill(); }
        c.strokeStyle = col("255 255 255", .3); c.lineWidth = .8; for (let k = 3; k < 10; k += 1) for (const m of k % 2 ? [-.5, .5] : [-.85, 0, .85]) { const [x, y] = side(k, m); c.beginPath(); c.arc(x, y, 2.6, Math.atan2(fy, fx) - 1.1, Math.atan2(fy, fx) + 1.1); c.stroke(); } c.restore();
        c.fillStyle = "#1a2030"; for (const m of [.82, -.82]) dot(c, ...side(1, m), 1.35);
      }
      for (let i = 0; i < 260; i += 1) fish.forEach((f, k) => swim(f, k, 1 / 30));
      return { still(c) { const r = seeded(23); for (const [x, y, s] of [[w * .93, h * .86, 58], [w * .8, h * .97, 44], [w * .985, h * .66, 34], [sw * .16, h * .97, 46], [w * .4, h * .99, 38], [sw * .9, h * .55, 20]]) { const a = r() * TAU; c.save(); c.translate(x, y); c.rotate(a); c.fillStyle = col(pick("0 14 30", "50 100 120"), .2); c.beginPath(); c.arc(5, 9, s, .16, TAU - .16); c.lineTo(5, 9); c.fill(); c.fillStyle = col(pick("52 116 92", "128 188 146"), .92); c.beginPath(); c.arc(0, 0, s, .16, TAU - .16); c.lineTo(0, 0); c.fill(); c.strokeStyle = col(pick("110 170 134", "186 222 186"), .5); c.lineWidth = 1; for (let i = 0; i < 9; i += 1) { const q = .45 + i * .66; c.beginPath(); c.moveTo(0, 0); c.lineTo(cos(q) * s * .86, sin(q) * s * .86); c.stroke(); } c.restore(); if (s > 50 || s === 46) { flower(c, x - s * .3, y - s * .4, s * .36, 0, "246 206 220", "240 190 90"); flower(c, x - s * .3, y - s * .4, s * .22, .6, "255 232 238", "240 190 90"); } } },
        step(dt) { rip.step(dt); fish.forEach((f, i) => swim(f, i, dt)); },
        draw(c) { fish.forEach((f) => paint(c, f)); c.fillStyle = col("236 190 110", .95); for (const p of food) dot(c, p.x, p.y, 2.4); rip.draw(c); },
        click(x, y) { rip.add(x, y); food.push({ x, y }); if (food.length > 5) food.shift(); } };
    },
    // one ink on cloth: the mountain, a low moon, birds
    fuji() {
      const ink = pick("236 180 192", "196 92 114"), fl = birds(7, ink), my = h - 176, mx = sw * .54, water = Array.from({ length: 60 }, () => [Math.random(), Math.random(), rnd(14, 90), rnd(0, TAU)]);
      return { still(c) {
        const px = w * .66, py = h * .47, by = h * .87, half = min(w * .36, 420), slope = (u) => py + (by - py) * (1 - (1 - u) ** 1.75);
        c.beginPath(); c.moveTo(px - half, by); for (let u = 1; u >= .07; u -= .03) c.lineTo(px - half * u, slope(u)); c.lineTo(px - half * .035, py + 5); c.lineTo(px + half * .02, py + 2); c.lineTo(px + half * .06, py + 7); for (let u = .1; u <= 1; u += .03) c.lineTo(px + half * u, slope(u)); c.closePath(); c.fillStyle = col(ink, pick(.13, .16)); c.fill(); c.strokeStyle = col(ink, .8); c.lineWidth = 1.5; c.stroke();
        c.save(); c.clip(); c.fillStyle = col(ink, pick(.52, .46)); c.beginPath(); c.moveTo(px - half, py - 9); for (let i = 0; i <= 22; i += 1) { const x = px - half * .36 + half * .72 * i / 22, q = abs(i - 11) / 11; c.lineTo(x, py + (by - py) * (i % 2 ? .47 - q * .06 : .25 + q * .2)); } c.lineTo(px + half, py - 9); c.fill(); c.restore();
        c.save(); c.beginPath(); c.arc(mx, my, 50, 0, TAU); c.clip(); c.fillStyle = col(ink, .88); c.fillRect(mx - 60, my - 60, 120, 66); for (let i = 0; i < 6; i += 1) c.fillRect(mx - 60, my + 10 + i * 8, 120, 5.4 - i * .7); c.restore();
        ridge(c, by + 1, 10, 80, col(ink, pick(.12, .16))); },
        step: fl.step, draw(c) { c.lineCap = "round"; for (const [u, v, len, p] of water) { const x = u * w + sin(t * .35 + p) * 7, y = h * .885 + v * h * .11; c.strokeStyle = col(ink, (.24 + .3 * max(0, sin(t * .8 + p))) * (1 - v * .3)); c.lineWidth = 1.5; c.beginPath(); c.moveTo(x - len / 2, y); c.lineTo(x + len / 2, y); c.stroke(); } fl.draw(c); },
        click(x, y) { for (let i = 0; i < 5; i += 1) fl.add(x + rnd(-14, 14), y + rnd(-10, 10), rnd(.7, 1.3)); } };
    },
    // paper lanterns go up into the dusk. A click lets one go.
    china() {
      const lamp = (c, p, a) => { const s = p.z * 8.5, x = p.x, y = p.y, f = .82 + .18 * sin(t * 5 * p.s + p.p); glow(c, x, y, s * 3.8, "255 164 70", pick(.42, .34) * a * f); c.fillStyle = col(pick("250 178 88", "240 132 66"), .95 * a); c.beginPath(); c.moveTo(x - s * .62, y - s); c.quadraticCurveTo(x, y - s * 1.3, x + s * .62, y - s); c.quadraticCurveTo(x + s * .95, y, x + s * .55, y + s * .85); c.lineTo(x - s * .55, y + s * .85); c.quadraticCurveTo(x - s * .95, y, x - s * .62, y - s); c.fill(); c.fillStyle = col("255 238 190", .9 * a * f); c.beginPath(); c.ellipse(x, y + s * .5, s * .32, s * .4, 0, 0, TAU); c.fill(); };
      const air = swarm(Math.round(w / 85), { fall: -11, sway: 7, push: 60, shape: lamp });
      return { still(c) { [["150 58 50", .32, .62, 96, 91], ["122 44 44", .46, .74, 84, 97], ["88 30 36", .64, .85, 66, 103], ["54 20 26", .82, .95, 44, 109]].forEach(([d, a, y, amp, s], i) => { ridge(c, h * y, amp, s, col(pick(d, ["240 186 160", "232 162 138", "216 136 116", "192 108 94"][i]), pick(a, a * .8)), true); fadeDown(c, h * y, h * (y + .1), pick("240 180 110", "255 246 230"), 0, pick(.05, .16)); });
        c.strokeStyle = col(pick("217 165 78", "200 140 60"), .5); c.lineWidth = 1.8; c.lineCap = "round"; for (const [x, y, s] of [[w * .36, h * .8, 1.1], [w * .9, h * .7, 1.3], [w * .64, h * .92, 1.5]]) { c.save(); c.translate(x, y); c.scale(s, s); c.beginPath(); c.moveTo(-14, 0); c.lineTo(74, 0); c.moveTo(12, 0); c.arc(14, -10, 10, 1.7, 5); c.arc(36, -20, 15, 3.6, 6); c.arc(56, -10, 11, 5, 1.6); c.stroke(); c.beginPath(); c.arc(36, -12, 6, .4, 5.6); c.stroke(); c.restore(); } },
        step: air.step, draw: air.draw, click: (x, y) => air.burst(x, y, 1, 6), cheer() { for (let i = 0; i < 6; i += 1) air.burst(rnd(sw, w), rnd(h * .7, h), 1, 10); } };
    },
    // first snow in the mountains
    korea() {
      const air = swarm(Math.round(w / 9), { fall: 20, sway: 9, wind: 5, push: 120, shape(c, p, a) { c.fillStyle = col(pick("240 246 252", "255 255 255"), (.45 + .4 * p.z) * a); dot(c, p.x, p.y, p.z * 1.7); } });
      return { still(c) { [["92 142 156", .3, .62, 100, 121], ["70 118 134", .42, .73, 92, 127], ["48 92 108", .58, .84, 70, 133], ["30 66 82", .78, .94, 44, 139]].forEach(([d, a, y, amp, s], i) => { const top = ridge(c, h * y, amp, s, col(pick(d, ["176 208 212", "146 186 194", "116 162 174", "90 138 152"][i]), a)); c.strokeStyle = col("255 255 255", pick(.16, .5)); c.lineWidth = 1.6; c.beginPath(); for (let x = -9; x < w + 9; x += 5) c.lineTo(x, top(x)); c.stroke(); fadeDown(c, h * y, h * (y + .11), "226 240 246", 0, pick(.06, .2)); });
        const r = seeded(3); for (let i = 0; i < 15; i += 1) { const x = sw + 14 + r() * (w - sw); fir(c, x, h + 8 - r() * 14, 44 + r() * 46, col(pick("18 52 60", "66 116 124"), .85)); } },
        step: air.step, draw: air.draw, click: (x, y) => air.burst(x, y, 22, 140) };
    },
    // white thread on indigo. The stitches light up under the pointer; a click runs through the cloth.
    sashiko() {
      const R = 26, ink = pick("206 220 246", "255 255 255"), all = [], waves = []; for (let j = -1; j <= h / R + 1; j += 1) for (let i = -1; i <= w / R + 1; i += 1) if ((i + j) % 2 === 0) all.push([i * R, h - j * R]);
      const ring = (c, x, y, a) => { c.strokeStyle = col(ink, a); c.beginPath(); c.arc(x, y, R, 0, TAU); c.stroke(); }, set = (c) => { c.setLineDash([4.4, 2.4]); c.lineCap = "round"; };
      return { still(c) { set(c); c.lineWidth = 1.2; for (const [x, y] of all) ring(c, x, y, pick(.07, .16) + pick(.3, .5) * max(0, y / h - .25) ** 1.4); c.setLineDash([]); },
        step(dt) { for (const p of waves) p.age += dt; while (waves.length && waves[0].age > 3) waves.shift(); },
        draw(c) { set(c); c.lineWidth = 1.7; for (const [x, y] of all) { let a = at.on ? .85 * max(0, 1 - hypot(x - at.sx, y - at.sy) / 130) : 0; for (const p of waves) { const d = hypot(x - p.x, y - p.y) - p.age * 380; a = max(a, exp(-(d * d) / 1400) * (1 - p.age / 3)); } if (a > .03) ring(c, x, y, a * quiet(x, y)); } c.setLineDash([]); },
        click: (x, y) => waves.push({ x, y, age: 0 }) };
    },
    // looking straight down: water, a pier, the tops of the trees. A small drone follows the pointer; a click takes a photo.
    overlook() {
      const shore = (x) => h * (.985 - .5 * (max(0, x / w - .1) / .9) ** 1.15) + sin(x * .013) * 13 + sin(x * .031 + 1) * 6, glit = Array.from({ length: Math.round(w * h / 5200) }, () => { const x = rnd(0, w); return [x, rnd(0, max(20, shore(x) - 40)), rnd(0, TAU), rnd(2, 6)]; }), shots = [], fly = { x: sw * .55, y: h * .72, vx: 0, vy: 0 };
      return { still(c) { const r = seeded(33); fadeDown(c, 0, h, pick("54 116 92", "150 196 170"), pick(.12, .1), pick(.5, .6));
        const line = (off) => { c.beginPath(); c.moveTo(w + 20, h + 20); c.lineTo(-20, h + 20); for (let x = -20; x <= w + 20; x += 8) c.lineTo(x, shore(x) + off); c.closePath(); };
        line(-26); c.fillStyle = col(pick("120 150 110", "206 214 176"), .35); c.fill(); line(-12); c.fillStyle = pick("#7d6f4d", "#dccfa8"); c.fill(); line(8); c.fillStyle = pick("#1f3a26", "#6f9a68"); c.fill();
        const greens = pick(["38 72 44", "50 92 54", "66 110 62", "30 58 38"], ["112 158 98", "132 176 112", "152 192 126", "96 142 88"]), tops = Array.from({ length: Math.round(w * h / 620) }, () => [r() * (w + 40) - 20, r() * h * 1.05, 7 + r() * 14, greens[Math.floor(r() * 4)]]).filter(([x, y, q]) => y > shore(x) + q * .7).sort((p, q) => p[1] - q[1]);
        for (const [x, y, q, ink] of tops) { c.fillStyle = col("8 22 12", pick(.4, .16)); dot(c, x + q * .3, y + q * .38, q); c.fillStyle = col(ink, 1); dot(c, x, y, q); c.fillStyle = col("235 246 190", pick(.09, .22)); dot(c, x - q * .28, y - q * .3, q * .55); }
        const x0 = w * .56, y0 = shore(w * .56) + 6; c.save(); c.translate(x0, y0); c.rotate(-2.55); c.fillStyle = col("0 20 14", .25); c.fillRect(0, 2, 176, 10); c.fillStyle = pick("#a59c88", "#efe8d8"); c.fillRect(0, -5, 170, 10); c.beginPath(); for (let i = 0; i < 8; i += 1) c.lineTo(186 + cos(i * TAU / 8 + .39) * 27, sin(i * TAU / 8 + .39) * 27); c.closePath(); c.fill(); c.strokeStyle = col("60 50 38", .35); c.lineWidth = 1; for (let x = 6; x < 160; x += 7) { c.beginPath(); c.moveTo(x, -5); c.lineTo(x, 5); c.stroke(); } c.stroke(); c.restore(); },
        step(dt) { const gx = at.on ? at.x + 44 : sw * .52 + sin(t * .23) * sw * .3, gy = at.on ? at.y + 40 : h * .7 + sin(t * .31) * h * .1; fly.vx += ((gx - fly.x) * 2.2 - fly.vx * 2.4) * dt; fly.vy += ((gy - fly.y) * 2.2 - fly.vy * 2.4) * dt; fly.x += fly.vx * dt; fly.y += fly.vy * dt; for (const s of shots) s.age += dt; while (shots.length && shots[0].age > 1) shots.shift(); },
        draw(c) {
          c.lineCap = "round"; c.lineWidth = 1.2; for (const [x, y, p, len] of glit) { const a = sin(t * 1.3 * (1 + len * .08) + p); if (a < .35) continue; c.strokeStyle = col("246 255 240", (a - .35) * pick(.62, 1.1) * quiet(x, y)); c.beginPath(); c.moveTo(x - len / 2, y); c.lineTo(x + len / 2, y); c.stroke(); }
          for (const s of shots) { const a = 1 - s.age, k = 62 + 26 * exp(-s.age * 9); glow(c, s.x, s.y, 130, "255 255 250", .5 * max(0, 1 - s.age * 4)); c.strokeStyle = col(pick("255 255 255", "50 70 56"), a); c.lineWidth = 1.8; for (const [i, j] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { c.beginPath(); c.moveTo(s.x + i * k, s.y + j * (k * .66 - 13)); c.lineTo(s.x + i * k, s.y + j * k * .66); c.lineTo(s.x + i * (k - 13), s.y + j * k * .66); c.stroke(); } }
          const drone = (x, y, s, a, body) => { c.save(); c.translate(x, y); c.rotate(max(-.5, min(.5, fly.vx * .003))); c.scale(s, s); c.strokeStyle = col(body, a); c.lineWidth = 3.4; for (const [i, j] of [[1, 1], [-1, 1]]) { c.beginPath(); c.moveTo(-12 * i, -11 * j); c.lineTo(12 * i, 11 * j); c.stroke(); } c.fillStyle = col(body, a); c.beginPath(); c.roundRect(-6, -10, 12, 20, 5); c.fill(); for (const i of [1, -1]) for (const j of [1, -1]) { c.fillStyle = col(body, a * .3); dot(c, 13 * i, 12 * j, 8.6); c.save(); c.translate(13 * i, 12 * j); c.rotate(t * 21 * i * j); c.lineWidth = 1.5; c.beginPath(); c.moveTo(-8, 0); c.lineTo(8, 0); c.stroke(); c.restore(); } c.restore(); };
          drone(fly.x + 20, fly.y + 30, .84, .2, "0 14 8"); drone(fly.x, fly.y, 1, 1, "236 238 236"); c.fillStyle = "#30363a"; dot(c, fly.x, fly.y - 6, 2.5); c.fillStyle = col(sin(t * 5) > .4 ? "255 90 70" : "120 240 140", .95); dot(c, fly.x, fly.y + 6, 1.5); },
        click: (x, y) => shots.push({ x, y, age: 0 }) };
    },
  };

  // ------------------------------------------------------------------ painting, 30 pictures a second at most
  const awake = () => live && !document.hidden && document.hasFocus() && !calm.matches && !document.documentElement.classList.contains("no-motion");
  const still = () => !timer;
  function step(dt) {
    t += dt; at.k += ((at.on ? 1 : 0) - at.k) * min(1, dt * 5); at.sx += (at.x - at.sx) * min(1, dt * 9); at.sy += (at.y - at.sy) * min(1, dt * 9);
    at.px += ((at.on ? at.x / w - .5 : 0) - at.px) * min(1, dt * 3); at.py += ((at.on ? at.y / h - .5 : 0) - at.py) * min(1, dt * 3);
    if (art) art.style.translate = `${(-at.px * 11).toFixed(2)}px ${(-at.py * 7).toFixed(2)}px`;
    base.style.translate = `${(-at.px * 6).toFixed(2)}px ${(-at.py * 4).toFixed(2)}px`;       // the picture is a little behind: depth
    if (S.step) S.step(dt);
  }
  function draw() { if (!w) return; g.clearRect(0, 0, w, h); if (S.draw) S.draw(g); }
  function build() {
    const r = host.getBoundingClientRect(), d = window.devicePixelRatio || 1, side = document.querySelector(".sidebar"); if (!r.width) return;
    w = r.width; h = r.height; sw = side ? side.getBoundingClientRect().width : 0; D = !side || dark.matches;
    for (const [cv, c] of [[base, b], [sky, g]]) { cv.width = Math.round(w * d); cv.height = Math.round(h * d); c.setTransform(d, 0, 0, d, 0, 0); }
    S = (SCENES[document.body.dataset.theme] || SCENES.ocean)(); if (S.still) S.still(b); draw();
  }
  function tick(now) {
    if (!awake()) { timer = 0; draw(); return; }
    if (now - last > 30) { step(min(.05, (now - last) / 1000)); draw(); last = now; }
    timer = requestAnimationFrame(tick);
  }
  function wake() { if (!timer && awake()) { last = performance.now(); timer = requestAnimationFrame(tick); } }

  const poke = (x, y) => { if (S.click) S.click(x, y); };
  const cheer = () => { if (awake()) (S.cheer || (() => poke(rnd(sw * .3, sw * .8), h * .72)))(); };        // food delivered, troop bought

  // a new theme spreads out from where it was picked
  function change(theme, x, y) {
    const put = () => { document.body.dataset.theme = theme; };
    if (!document.startViewTransition || calm.matches || theme === document.body.dataset.theme) return put();
    const v = document.startViewTransition(put), R = hypot(max(x, innerWidth - x), max(y, innerHeight - y));
    v.ready.then(() => document.documentElement.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${R}px at ${x}px ${y}px)`] }, { duration: 700, easing: "cubic-bezier(.3, .7, .2, 1)", pseudoElement: "::view-transition-new(root)" })).catch(() => {});
  }

  function start(el, moves) {
    host = el; live = moves; art = document.querySelector(".sidebar #art"); at.k = 0;
    base = Object.assign(document.createElement("canvas"), { className: "scene" }); sky = Object.assign(document.createElement("canvas"), { className: "scene" }); host.prepend(base, sky);
    b = base.getContext("2d"); g = sky.getContext("2d"); let seen = "";
    build();
    new ResizeObserver(() => { const r = host.getBoundingClientRect(); if (r.width !== w || r.height !== h) build(); }).observe(host);
    new MutationObserver(() => { if (seen !== document.body.dataset.theme) { seen = document.body.dataset.theme; build(); wake(); } }).observe(document.body, { attributes: true, attributeFilter: ["data-theme"] });
    seen = document.body.dataset.theme;
    if (!moves) return;
    dark.addEventListener("change", build);
    document.addEventListener("pointermove", (e) => { if (!at.on) { at.sx = e.clientX; at.sy = e.clientY; } at.x = e.clientX; at.y = e.clientY; at.on = true; wake(); }, { passive: true });
    document.documentElement.addEventListener("pointerleave", () => { at.on = false; });
    document.addEventListener("click", (e) => { if (!e.target.closest("button, a, input, select, textarea, kbd, label, .sheet, .toast, .logbox")) poke(e.clientX, e.clientY); });
    for (const ev of ["focus", "blur"]) window.addEventListener(ev, wake);
    document.addEventListener("visibilitychange", wake);
    wake();
  }
  window.SW.scene = { start, poke, cheer, change, at, names: Object.keys(SCENES), run(s) { for (let i = 0; i < s * 30; i += 1) step(1 / 30); draw(); } };
})();
