// Tesseract film + summary: every drawing, as plain SVG strings. No libraries.
// Works in the browser (global TS) and in node (module.exports).
// Every piece takes one options object; all numbers are parameters with defaults.
(function (root) {
  "use strict";

  // ---------- palette (teal = early generations, gold = late ones) ----------
  const PAL = {
    teal: "#149c9a", mid: "#86c2a0", gold: "#f6b83a",
    ink: "#0d2530", cream: "#fff6df", paper: "#fbf6ea",
    skyCalmTop: "#bfe6e4", skyCalmBot: "#fdf1d2",
    skyStormTop: "#1c2b3a", skyStormBot: "#41506a",
    groundCalm: "#2f7f78", groundStorm: "#234850",
    cloud: "#566173", cloudDark: "#2c3444",
    attack: "#ff5a52", ok: "#12857f", bad: "#d8362f",
    hive: "#c9ab86", hiveDark: "#8c7151", grey: "#9aa7ad",
    lie: "#ead6f5", lieInk: "#7a3fa0", night: "#0e1a2b",
  };
  const FONT = "'Baloo 2', 'Nunito', 'Arial Rounded MT Bold', sans-serif";

  // ---------- small helpers ----------
  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const ph = (t, a, b) => clamp((t - a) / (b - a)); // part of the scene's time, 0..1
  const ease = t => t * t * (3 - 2 * t);
  const r1 = v => Math.round(v * 10) / 10;
  const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const hex = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
  const mix = (c1, c2, t) => { const a = hex(c1), b = hex(c2); return "#" + a.map((v, i) => Math.round(lerp(v, b[i], t)).toString(16).padStart(2, "0")).join(""); };
  let _uid = 0; const uid = p => p + (++_uid);

  // colour of a generation: 1 = teal ... maxGen = gold
  function genColor(gen, maxGen = 13) {
    const t = clamp((gen - 1) / (maxGen - 1));
    return t < 0.5 ? mix(PAL.teal, PAL.mid, t * 2) : mix(PAL.mid, PAL.gold, (t - 0.5) * 2);
  }

  function g(inner, o = {}) {
    const tr = [];
    if (o.x || o.y) tr.push(`translate(${r1(o.x || 0)} ${r1(o.y || 0)})`);
    if (o.rot) tr.push(`rotate(${r1(o.rot)})`);
    if (o.scale != null && o.scale !== 1) tr.push(`scale(${o.scale})`);
    return `<g${tr.length ? ` transform="${tr.join(" ")}"` : ""}${o.opacity != null && o.opacity < 1 ? ` opacity="${r1(o.opacity * 100) / 100}"` : ""}>${inner}</g>`;
  }

  function text(x, y, s, o = {}) {
    const { size = 40, weight = 700, fill = PAL.ink, anchor = "middle", opacity = 1, stroke = null, strokeW = 0 } = o;
    return `<text x="${r1(x)}" y="${r1(y)}" font-family="${FONT}" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}"${opacity < 1 ? ` opacity="${opacity}"` : ""}${stroke ? ` stroke="${stroke}" stroke-width="${strokeW}" paint-order="stroke" stroke-linejoin="round"` : ""}>${esc(s)}</text>`;
  }
  const textW = (s, size, k = 0.48) => String(s).length * size * k;

  // a pill with words in it. kind: "fact" (cream), "day" (dark), "bad", "ok"
  function chip(x, y, s, o = {}) {
    const { size = 46, kind = "fact", anchor = "middle", weight = 700, pad = 0.55, opacity = 1 } = o;
    const w = textW(s, size) + size * pad * 2, h = size * 1.5;
    const x0 = anchor === "middle" ? x - w / 2 : anchor === "end" ? x - w : x;
    const bg = { fact: PAL.cream, day: PAL.ink, bad: PAL.bad, ok: PAL.ok }[kind];
    const fg = kind === "fact" ? PAL.ink : PAL.cream;
    return g(`<rect x="${r1(x0)}" y="${r1(y - h / 2)}" width="${r1(w)}" height="${r1(h)}" rx="${r1(h / 2)}" fill="${bg}" stroke="${PAL.ink}" stroke-width="${r1(size * 0.08)}"/>` +
      text(x0 + w / 2, y + size * 0.34, s, { size, weight, fill: fg }), { opacity });
  }

  // check or cross in a disc: the shape tells, not the colour
  function mark(x, y, r, ok) {
    const s = r * 0.5, w = r * 0.3;
    const p = ok ? `M${-s} ${s * 0.05}L${-s * 0.2} ${s * 0.75}L${s} ${-s * 0.7}` : `M${-s * 0.8} ${-s * 0.8}L${s * 0.8} ${s * 0.8}M${s * 0.8} ${-s * 0.8}L${-s * 0.8} ${s * 0.8}`;
    return g(`<circle r="${r}" fill="${ok ? PAL.ok : PAL.bad}" stroke="${PAL.cream}" stroke-width="${r1(r * 0.14)}"/><path d="${p}" fill="none" stroke="${PAL.cream}" stroke-width="${r1(w)}" stroke-linecap="round" stroke-linejoin="round"/>`, { x, y });
  }

  // ---------- props ----------
  // an open book (what "study" looks like). w = width
  function book(o = {}) {
    const { x = 0, y = 0, w = 70, rot = 0, closed = false, opacity = 1, flip = 0 } = o, h = w * 0.5, k = w / 70;
    if (closed) return g(`<rect x="${-w * 0.3}" y="${-h * 0.75}" width="${w * 0.6}" height="${h * 1.5}" rx="${4 * k}" fill="#e2574c" stroke="${PAL.ink}" stroke-width="${4 * k}"/><path d="M${-w * 0.16} ${-h * 0.75}V${h * 0.75}" stroke="${PAL.ink}" stroke-width="${3 * k}"/><rect x="${-w * 0.06}" y="${-h * 0.4}" width="${w * 0.26}" height="${h * 0.3}" rx="${2 * k}" fill="${PAL.cream}"/>`, { x, y, rot, opacity });
    const page = s => `<path d="M0 ${-h * 0.42}Q${s * w * 0.25} ${-h * 0.72} ${s * w * 0.5} ${-h * 0.5}V${h * 0.42}Q${s * w * 0.25} ${h * 0.2} 0 ${h * 0.5}Z" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="${4 * k}" stroke-linejoin="round"/>` +
      [0.1, 0.42].map(f => `<path d="M${s * w * 0.1} ${r1(-h * 0.3 + h * f)}Q${s * w * 0.25} ${r1(-h * 0.5 + h * f)} ${s * w * 0.4} ${r1(-h * 0.34 + h * f)}" fill="none" stroke="${PAL.ink}" stroke-width="${2.5 * k}" stroke-linecap="round" opacity=".55"/>`).join("");
    return g(`<path d="M${-w * 0.54} ${-h * 0.4}V${h * 0.56}H${w * 0.54}V${-h * 0.4}" fill="#e2574c" stroke="${PAL.ink}" stroke-width="${4 * k}" stroke-linejoin="round"/>` + page(-1) + page(1) +
      (flip > 0.02 && flip < 0.98 ? (() => { const tx = Math.cos(Math.PI * flip) * w * 0.47, ty = -h * 0.5 - Math.sin(Math.PI * flip) * h * 0.42; return `<path d="M0 ${-h * 0.42}Q${r1(tx * 0.5)} ${r1(ty - h * 0.12)} ${r1(tx)} ${r1(ty)}V${r1(ty + h * 0.9)}Q${r1(tx * 0.5)} ${r1(h * 0.34)} 0 ${h * 0.5}Z" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="${3.5 * k}" stroke-linejoin="round"/>`; })() : ""), { x, y, rot, opacity });
  }

  // a shield (what "stand guard" looks like)
  function shield(o = {}) {
    const { x = 0, y = 0, h = 70, rot = 0, broken = false, opacity = 1 } = o, w = h * 0.8, k = h / 70;
    return g(`<path d="M0 ${-h / 2}L${w / 2} ${-h * 0.36}V${h * 0.05}Q${w / 2} ${h * 0.36} 0 ${h / 2}Q${-w / 2} ${h * 0.36} ${-w / 2} ${h * 0.05}V${-h * 0.36}Z" fill="#b9c4cc" stroke="${PAL.ink}" stroke-width="${5 * k}" stroke-linejoin="round"/>` +
      `<path d="M0 ${-h * 0.36}V${h * 0.36}M${-w * 0.36} ${-h * 0.08}H${w * 0.36}" stroke="${PAL.ink}" stroke-width="${4 * k}" stroke-linecap="round" opacity=".6"/>` +
      (broken ? `<path d="M${-w * 0.1} ${-h * 0.46}l${w * 0.14} ${h * 0.22}l${-w * 0.2} ${h * 0.18}l${w * 0.18} ${h * 0.2}l${-w * 0.1} ${h * 0.3}" fill="none" stroke="${PAL.ink}" stroke-width="${4.5 * k}" stroke-linejoin="round"/>` : ""), { x, y, rot, opacity });
  }

  // the belief that is handed down: a small card that says "book = shelter"
  function beliefCard(o = {}) {
    const { x = 0, y = 0, w = 60, rot = 0, glow = false, opacity = 1 } = o, h = w * 1.05, k = w / 60;
    return g((glow ? `<circle r="${w * 0.95}" fill="${PAL.cream}" opacity=".28"/><circle r="${w * 0.72}" fill="${PAL.cream}" opacity=".3"/>` : "") +
      `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="${9 * k}" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="${4.5 * k}"/>` +
      `<path d="M${-w * 0.36} ${h * 0.3}A${w * 0.36} ${w * 0.4} 0 0 1 ${w * 0.36} ${h * 0.3}" fill="none" stroke="${PAL.ok}" stroke-width="${4.5 * k}" stroke-linecap="round" stroke-dasharray="${7 * k} ${5 * k}"/>` +
      book({ y: h * 0.14, w: w * 0.5 }), { x, y, rot, opacity });
  }

  // the shelter a studied being has for three days. days = how many are left (dots)
  function shelter(o = {}) {
    const { x = 0, y = 0, r = 150, days = 3, color = PAL.cream, opacity = 1, icon = false, flash = 0 } = o, k = r / 150;
    let s = `<path d="M${-r} 0A${r} ${r} 0 0 1 ${r} 0Z" fill="${color}" opacity="${0.14 + flash * 0.25}"/>` +
      `<path d="M${-r} 0A${r} ${r} 0 0 1 ${r} 0" fill="none" stroke="${color}" stroke-width="${9 * k}" stroke-linecap="round"/>` +
      `<path d="M${-r * 0.8} 0A${r * 0.8} ${r * 0.8} 0 0 1 ${r * 0.8} 0" fill="none" stroke="${color}" stroke-width="${3.5 * k}" stroke-dasharray="${4 * k} ${14 * k}" stroke-linecap="round" opacity=".8"/>`;
    if (icon) s += g(`<circle r="${30 * k}" fill="${color}" stroke="${PAL.ink}" stroke-width="${4 * k}"/>` + book({ w: 36 * k, y: 1 * k }), { y: -r });
    // three beads: the days of shelter that are left (on the arc; under the sign when there is one)
    for (let i = 0; i < 3 && days != null; i++) {
      const an = (90 + (i - 1) * 10) * Math.PI / 180, bx = icon ? (i - 1) * 30 * k : Math.cos(an) * r, by = icon ? -r + 54 * k : -Math.sin(an) * r;
      s += `<circle cx="${r1(bx)}" cy="${r1(by)}" r="${(icon ? 9 : 7.5) * k}" fill="${i < days ? color : PAL.ink}" stroke="${PAL.ink}" stroke-width="${3.5 * k}"/>`;
    }
    return g(s, { x, y, opacity });
  }

  // an attack: a jagged dart from (x1,y1) towards (x2,y2). p = how far it has flown (0..1).
  // result: "in" (gets through: a burst at the end) or "out" (kept out: it bends away, a small ring where it struck)
  function attack(o = {}) {
    const { x1 = 0, y1 = 0, x2 = 100, y2 = 100, p = 1, w = 26, result = null, opacity = 1 } = o;
    const ex = lerp(x1, x2, p), ey = lerp(y1, y2, p), dx = ex - x1, dy = ey - y1, L = Math.hypot(dx, dy) || 1, ux = dx / L, uy = dy / L, nx = -uy, ny = ux;
    const P = (a, b) => `${r1(x1 + ux * a * L + nx * b * w)} ${r1(y1 + uy * a * L + ny * b * w)}`;
    let s = `<path d="M${P(0, -0.35)}L${P(0.5, -0.7)}L${P(0.44, 0.15)}L${P(1, 0)}L${P(0.5, 0.75)}L${P(0.56, -0.1)}L${P(0, 0.35)}Z" fill="${PAL.attack}" stroke="${PAL.ink}" stroke-width="${r1(w * 0.2)}" stroke-linejoin="round"/>`;
    if (p >= 1 && result === "in") {
      const pts = []; for (let i = 0; i < 14; i++) { const a = i / 14 * Math.PI * 2, rr = (i % 2 ? 0.75 : 1.6) * w; pts.push(`${r1(x2 + Math.cos(a) * rr)},${r1(y2 + Math.sin(a) * rr)}`); }
      s += `<polygon points="${pts.join(" ")}" fill="${PAL.cream}" stroke="${PAL.attack}" stroke-width="${r1(w * 0.22)}" stroke-linejoin="round"/>`;
    }
    if (p >= 1 && result === "out") {
      s += `<circle cx="${r1(x2)}" cy="${r1(y2)}" r="${r1(w * 0.85)}" fill="none" stroke="${PAL.cream}" stroke-width="${r1(w * 0.2)}"/>` +
        [-1, 0, 1].map(i => { const a = Math.atan2(-uy, -ux) + i * 0.6; return `<path d="M${r1(x2 + Math.cos(a) * w * 1.3)} ${r1(y2 + Math.sin(a) * w * 1.3)}L${r1(x2 + Math.cos(a) * w * 2.1)} ${r1(y2 + Math.sin(a) * w * 2.1)}" stroke="${PAL.cream}" stroke-width="${r1(w * 0.2)}" stroke-linecap="round"/>`; }).join("");
    }
    return g(s, { opacity });
  }
  // a small attack sign for counting rows: kept out (struck through, with a ring) or got through (solid)
  function attackIcon(o = {}) {
    const { x = 0, y = 0, s = 40, kept = true } = o;
    const d = attack({ x1: -s * 0.3, y1: -s * 0.45, x2: s * 0.3, y2: s * 0.45, w: s * 0.42 });
    const burst = []; for (let i = 0; i < 12; i++) { const an = i / 12 * Math.PI * 2, rr = (i % 2 ? 0.42 : 0.64) * s; burst.push(`${r1(Math.cos(an) * rr)},${r1(Math.sin(an) * rr)}`); }
    if (!kept) return g(`<polygon points="${burst.join(" ")}" fill="${PAL.cream}" stroke="${PAL.attack}" stroke-width="${s * 0.08}" stroke-linejoin="round"/>` + d, { x, y });
    return g(kept ? g(d, { opacity: 0.45 }) + `<circle r="${s * 0.56}" fill="none" stroke="${PAL.cream}" stroke-width="${s * 0.1}"/><path d="M${-s * 0.4} ${s * 0.4}L${s * 0.4} ${-s * 0.4}" stroke="${PAL.cream}" stroke-width="${s * 0.1}" stroke-linecap="round"/>` : d, { x, y });
  }

  // a storm cloud. w = width
  function stormCloud(o = {}) {
    const { x = 0, y = 0, w = 500, opacity = 1, dark = true, rain = false } = o, k = w / 500;
    const c = dark ? PAL.cloud : "#ffffff", st = dark ? PAL.cloudDark : "#9fc9cc";
    const blobs = [[-170, 10, 80], [-80, -40, 100], [30, -60, 110], [140, -20, 90], [200, 20, 62], [0, 20, 100], [-110, 30, 70], [110, 34, 72]];
    let s = blobs.map(b => `<circle cx="${b[0] * k}" cy="${b[1] * k}" r="${(b[2] + 7) * k}" fill="${st}"/>`).join("") + blobs.map(b => `<circle cx="${b[0] * k}" cy="${b[1] * k}" r="${b[2] * k}" fill="${c}"/>`).join("");
    if (dark) s += `<path d="M${-120 * k} ${-30 * k}q${50 * k} ${-50 * k} ${110 * k} ${-28 * k}M${60 * k} ${-78 * k}q${46 * k} ${-24 * k} ${86 * k} ${12 * k}" fill="none" stroke="#7b8799" stroke-width="${9 * k}" stroke-linecap="round"/>`;
    if (rain) for (let i = 0; i < 9; i++) s += `<path d="M${(-200 + i * 50) * k} ${(110 + (i % 3) * 22) * k}l${-14 * k} ${38 * k}" stroke="#8fa3bd" stroke-width="${6 * k}" stroke-linecap="round" opacity=".7"/>`;
    return g(s, { x, y, opacity });
  }
  function sun(o = {}) {
    const { x = 0, y = 0, r = 60, opacity = 1 } = o; let s = "";
    for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2; s += `<path d="M${r1(Math.cos(a) * r * 1.3)} ${r1(Math.sin(a) * r * 1.3)}L${r1(Math.cos(a) * r * 1.7)} ${r1(Math.sin(a) * r * 1.7)}" stroke="#f2a51f" stroke-width="${r * 0.16}" stroke-linecap="round"/>`; }
    return g(s + `<circle r="${r}" fill="#ffd45e" stroke="#f2a51f" stroke-width="${r * 0.1}"/>`, { x, y, opacity });
  }

  // the alarm of an attacked being: waves, and in them a small picture of what it had done
  // did: "book" | "shield"; kept: was the attack kept out; dir: 1 right, -1 left, 0 both; p = how far the waves have gone
  function alarm(o = {}) {
    const { x = 0, y = 0, r = 300, dir = 1, did = "book", kept = true, p = 1, waves = 4, color = PAL.cream, bubble = true, bubbleAt = 0.62, opacity = 1 } = o;
    let s = "";
    const sides = dir === 0 ? [1, -1] : [dir];
    for (const sd of sides) for (let i = 1; i <= waves; i++) {
      const rr = r * (i / waves) * clamp(p * 1.15); if (rr < 8) continue; const a = 0.62;
      s += `<path d="M${r1(sd * rr * Math.cos(a))} ${r1(-rr * Math.sin(a))}A${r1(rr)} ${r1(rr)} 0 0 ${sd > 0 ? 1 : 0} ${r1(sd * rr * Math.cos(a))} ${r1(rr * Math.sin(a))}" fill="none" stroke="${color}" stroke-width="${r1(r * 0.03)}" stroke-linecap="round" opacity="${r1((1 - i / (waves + 1.5)) * 10) / 10}"/>`;
    }
    if (bubble) for (const sd of sides) s += alarmPicture({ x: sd * r * bubbleAt * clamp(p * 1.15), y: 0, s: r * 0.42, did, kept });
    return g(s, { x, y, opacity });
  }
  // the small picture an alarm carries: what it had done + what happened to the attack
  function alarmPicture(o = {}) {
    const { x = 0, y = 0, s = 120, did = "book", kept = true } = o, w = s * 1.9, h = s;
    return g(`<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="${h * 0.28}" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="${s * 0.05}"/>` +
      (did === "book" ? book({ x: -w * 0.24, y: 0, w: s * 0.62 }) : shield({ x: -w * 0.24, y: 0, h: s * 0.66 })) +
      `<path d="M${-w * 0.03} ${-h * 0.3}V${h * 0.3}" stroke="${PAL.ink}" stroke-width="${s * 0.03}" opacity=".3"/>` +
      g(attack({ x1: -s * 0.2, y1: -s * 0.28, x2: s * 0.16, y2: s * 0.26, w: s * 0.26 }), { x: w * 0.16, opacity: kept ? 0.55 : 1 }) +
      mark(w * 0.33, h * 0.14, s * 0.2, kept), { x, y });
  }

  // food: a question; answered = eaten
  function question(o = {}) {
    const { x = 0, y = 0, s = 60, answered = false, opacity = 1, rot = 0 } = o;
    return g(`<circle r="${s / 2}" fill="${answered ? PAL.ok : PAL.cream}" stroke="${PAL.ink}" stroke-width="${s * 0.08}"/>` +
      (answered ? `<path d="M${-s * 0.2} ${s * 0.02}L${-s * 0.05} ${s * 0.18}L${s * 0.22} ${-s * 0.16}" fill="none" stroke="${PAL.cream}" stroke-width="${s * 0.12}" stroke-linecap="round" stroke-linejoin="round"/>` : text(0, s * 0.26, "?", { size: s * 0.74, weight: 800 })), { x, y, rot, opacity });
  }

  // the hive (a mound of six-sided cells) and the ground
  function hive(o = {}) {
    const { x = 0, y = 0, w = 600, h = 380, opacity = 1, fill = PAL.hive, line = PAL.hiveDark, door = true } = o, id = uid("hv");
    let cells = ""; const R = w / 15, dx = R * 1.5, dy = R * Math.sqrt(3);
    for (let i = -6; i <= 6; i++) for (let j = 0; j < Math.ceil(h / dy) + 1; j++) {
      const cx = i * dx, cy = -j * dy - (i % 2 ? dy / 2 : 0); const pts = [];
      for (let a = 0; a < 6; a++) pts.push(`${r1(cx + R * 0.86 * Math.cos(a * Math.PI / 3))},${r1(cy + R * 0.86 * Math.sin(a * Math.PI / 3))}`);
      cells += `<polygon points="${pts.join(" ")}"/>`;
    }
    const mound = `M${-w / 2} 0C${-w / 2} ${-h * 0.75} ${-w * 0.3} ${-h} 0 ${-h}C${w * 0.3} ${-h} ${w / 2} ${-h * 0.75} ${w / 2} 0Z`;
    return g(`<clipPath id="${id}"><path d="${mound}"/></clipPath><path d="${mound}" fill="${fill}" stroke="${PAL.ink}" stroke-width="${r1(w * 0.012)}"/>` +
      `<g clip-path="url(#${id})" fill="none" stroke="${line}" stroke-width="${r1(w * 0.007)}" opacity=".55">${cells}</g>` +
      (door ? `<path d="M${-w * 0.09} 0V${-h * 0.2}A${w * 0.09} ${w * 0.09} 0 0 1 ${w * 0.09} ${-h * 0.2}V0Z" fill="${PAL.ink}" opacity=".85"/>` : ""), { x, y, opacity });
  }
  function hiveIcon(o = {}) { // a very small hive for counting
    const { x = 0, y = 0, s = 40, on = true } = o;
    return g(`<path d="M${-s / 2} ${s * 0.4}C${-s / 2} ${-s * 0.3} ${-s * 0.25} ${-s * 0.5} 0 ${-s * 0.5}C${s * 0.25} ${-s * 0.5} ${s / 2} ${-s * 0.3} ${s / 2} ${s * 0.4}Z" fill="${on ? PAL.gold : "none"}" stroke="${PAL.ink}" stroke-width="${s * 0.09}" ${on ? "" : `stroke-dasharray="${s * 0.12} ${s * 0.1}"`}/>` +
      (on ? `<path d="M${-s * 0.2} ${s * 0.02}L${-s * 0.04} ${s * 0.2}L${s * 0.22} ${-s * 0.14}" fill="none" stroke="${PAL.ink}" stroke-width="${s * 0.1}" stroke-linecap="round" stroke-linejoin="round"/>` : ""), { x, y });
  }
  function sky(o = {}) {
    const { w = 1920, h = 1080, storm = false, mixT = null } = o, id = uid("sk");
    const top = mixT == null ? (storm ? PAL.skyStormTop : PAL.skyCalmTop) : mix(PAL.skyCalmTop, PAL.skyStormTop, mixT);
    const bot = mixT == null ? (storm ? PAL.skyStormBot : PAL.skyCalmBot) : mix(PAL.skyCalmBot, PAL.skyStormBot, mixT);
    return `<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${top}"/><stop offset="1" stop-color="${bot}"/></linearGradient><rect width="${w}" height="${h}" fill="url(#${id})"/>`;
  }
  function ground(o = {}) {
    const { w = 1920, y = 860, h = 220, storm = false, color = null } = o, c = color || (storm ? PAL.groundStorm : PAL.groundCalm);
    return `<path d="M0 ${y + 24}Q${w * 0.25} ${y - 16} ${w * 0.5} ${y + 6}T${w} ${y}V${y + h}H0Z" fill="${c}"/><path d="M0 ${y + 24}Q${w * 0.25} ${y - 16} ${w * 0.5} ${y + 6}T${w} ${y}" fill="none" stroke="${PAL.ink}" stroke-width="6" opacity=".5"/>`;
  }

  // the fractal (the real Mandelbrot set, computed here) with its glowing edge. w = width on the picture
  const _mb = {};
  function fractal(o = {}) {
    const { x = 0, y = 0, w = 700, res = 200, opacity = 1, inside = PAL.ink, bands = ["#bfe3dc", PAL.teal, PAL.mid, PAL.gold], thresholds = [4, 7, 11, 18] } = o;
    const X0 = -2.1, X1 = 0.62, Y0 = -1.18, Y1 = 1.18, cols = res, rows = Math.round(res * (Y1 - Y0) / (X1 - X0)), MAX = 90;
    if (typeof document !== "undefined") {
      const ikey = "img|" + thresholds.join(",") + bands.join(",") + inside;
      if (!_mb[ikey]) {
        const IW = 1000, IH = Math.round(IW * (Y1 - Y0) / (X1 - X0)), SS = 3, cv = document.createElement("canvas"); cv.width = IW; cv.height = IH;
        const cx2 = cv.getContext("2d"), im = cx2.createImageData(IW, IH), px = im.data, cols2 = [...bands, inside].map(hex), ths = [...thresholds, MAX];
        for (let j = 0; j < IH; j++) for (let i = 0; i < IW; i++) {
          let r = 0, gg = 0, b = 0, a = 0;
          for (let v = 0; v < SS; v++) for (let u = 0; u < SS; u++) {
            const cr = X0 + (i + (u + 0.5) / SS) / IW * (X1 - X0), ci = Y0 + (j + (v + 0.5) / SS) / IH * (Y1 - Y0);
            let n = 0; const qq = (cr - 0.25) * (cr - 0.25) + ci * ci;
            if (qq * (qq + cr - 0.25) < 0.25 * ci * ci || (cr + 1) * (cr + 1) + ci * ci < 0.0625) n = MAX;
            else { let zr = 0, zi = 0; while (n < MAX && zr * zr + zi * zi < 4) { const t = zr * zr - zi * zi + cr; zi = 2 * zr * zi + ci; zr = t; n++; } }
            let k = -1; for (let q = 0; q < ths.length; q++) if (n >= ths[q]) k = q;
            if (k >= 0) { r += cols2[k][0]; gg += cols2[k][1]; b += cols2[k][2]; a++; }
          }
          const o4 = (j * IW + i) * 4; if (a) { px[o4] = r / a; px[o4 + 1] = gg / a; px[o4 + 2] = b / a; px[o4 + 3] = 255 * a / (SS * SS); }
        }
        cx2.putImageData(im, 0, 0); _mb[ikey] = cv.toDataURL("image/png");
      }
      return `<image href="${_mb[ikey]}" x="${r1(x)}" y="${r1(y)}" width="${r1(w)}" height="${r1(w * (Y1 - Y0) / (X1 - X0))}" preserveAspectRatio="none"${opacity < 1 ? ` opacity="${opacity}"` : ""}/>`;
    }
    const key = res + "|" + thresholds.join(",");
    if (!_mb[key]) {
      const paths = thresholds.map(() => "").concat([""]);
      for (let j = 0; j < rows; j++) {
        const ci = Y0 + (j + 0.5) / rows * (Y1 - Y0), it = new Array(cols);
        for (let i = 0; i < cols; i++) { const cr = X0 + (i + 0.5) / cols * (X1 - X0); let zr = 0, zi = 0, n = 0; while (n < MAX && zr * zr + zi * zi < 4) { const t = zr * zr - zi * zi + cr; zi = 2 * zr * zi + ci; zr = t; n++; } it[i] = n; }
        [...thresholds, MAX].forEach((th, k) => { let s = -1; for (let i = 0; i <= cols; i++) { const inn = i < cols && it[i] >= th; if (inn && s < 0) s = i; if (!inn && s >= 0) { paths[k] += `M${s} ${j}h${i - s}v1h${s - i}z`; s = -1; } } });
      }
      _mb[key] = { paths, rows };
    }
    const { paths, rows: R } = _mb[key], cell = w / cols;
    return g(g(paths.map((d, k) => `<path d="${d}" fill="${k < bands.length ? bands[k] : inside}"/>`).join(""), { scale: r1(cell * 1000) / 1000 }), { x, y, opacity }) + `<!-- fractal h=${r1(R * cell)} -->`;
  }
  const fractalHeight = (w, res = 200) => Math.round(res * 2.36 / 2.72) * (w / res);

  // ---------- a being ----------
  // x,y = where it stands (middle of its feet). size = side of its body in picture units.
  function being(o = {}) {
    o = Object.assign({
      x: 0, y: 0, size: 160, gen: 1, maxGen: 13, name: "", label: true, labelSize: 27, badge: true, belief: false,
      pose: "stand",      // stand | study | guard | carry | listen | give | wave | eat | sleep
      side: 1,            // which side the acting arm is on: 1 right, -1 left
      expr: "neutral",    // neutral | happy | curious | worried | hurt | calm | set | asleep | surprised
      look: [0, 0],       // where the eyes go, -1..1 each way
      hurt: false,        // the seal (the outer cube) is broken
      patched: false,     // repaired: a patch where the break was
      ornament: null,     // glasses | sun | star | wave | sprout
      variant: 0,         // 0..1: children differ a little (shape of the inner cube)
      blink: 0,           // 0 open ... 1 shut
      walk: null,         // a number = the phase of its steps
      raise: 1,           // guard: how far the shield is up (0 at its side ... 1 in front)
      reach: 1,           // give: how far the arm is out
      wv: 0,              // wave: the hand's swing, -1..1
      flip: 0,            // study: a page on its way over, 0..1
      lie: false,         // it holds a false belief about itself (a dashed lilac badge)
      tilt: 0, squash: 0, lift: 0, arms: true, legs: true, opacity: 1, color: null, shieldBroken: false, giveCard: true, halo: true,
    }, o);
    const u = o.size / 100, c = o.color || genColor(o.gen, o.maxGen), light = mix(c, "#ffffff", 0.74), ink = PAL.ink;
    const sd = o.side >= 0 ? 1 : -1;
    let s = "";
    // legs and feet
    const hl = o.halo ? PAL.cream : null;
    const wk = k => o.walk == null ? [0, 0] : [Math.sin(o.walk + (k > 0 ? Math.PI : 0)) * 11, Math.max(0, Math.cos(o.walk + (k > 0 ? Math.PI : 0))) * 8];
    if (o.legs && o.walk != null) s += [-1, 1].map(k => { const [dx, up] = wk(k), fx = r1(k * 24 + dx), lx2 = r1(k * 20 + dx), fy = r1(-4 - up); return (hl ? `<path d="M${k * 20} -32L${lx2} ${fy - 1}" stroke="${hl}" stroke-width="13" stroke-linecap="round" opacity=".55"/><ellipse cx="${fx}" cy="${fy}" rx="16" ry="10" fill="${hl}" opacity=".55"/>` : "") + `<path d="M${k * 20} -32L${lx2} ${fy - 1}" stroke="${ink}" stroke-width="8" stroke-linecap="round"/><ellipse cx="${fx}" cy="${fy}" rx="13" ry="7" fill="${ink}"/>`; }).join("");
    else if (o.legs) s += [-1, 1].map(k => (hl ? `<path d="M${k * 20} -32V-5" stroke="${hl}" stroke-width="13" stroke-linecap="round" opacity=".55"/><ellipse cx="${k * 24}" cy="-4" rx="16" ry="10" fill="${hl}" opacity=".55"/>` : "") + `<path d="M${k * 20} -32V-5" stroke="${ink}" stroke-width="8" stroke-linecap="round"/><ellipse cx="${k * 24}" cy="-4" rx="13" ry="7" fill="${ink}"/>`).join("");
    let body = "";
    // arms behind the body for some poses
    const arm = (k, hx, hy) => `<path d="M${k * 48} -76Q${r1((k * 48 + hx) / 2 + k * 6)} ${r1((-76 + hy) / 2 + 8)} ${r1(hx)} ${r1(hy)}" fill="none" stroke="${ink}" stroke-width="8" stroke-linecap="round"/><circle cx="${r1(hx)}" cy="${r1(hy)}" r="8.5" fill="${c}" stroke="${ink}" stroke-width="4"/>`;
    const hands = { stand: [[-66, -50], [66, -50]], study: [[-36, -30], [36, -30]], guard: null, carry: null, listen: null, give: null, wave: null, eat: null, sleep: [[-62, -44], [62, -44]] }[o.pose];
    let armsBack = "", armsFront = "", prop = "";
    const A = (k, p) => arm(k, p[0], p[1]);
    if (o.arms) {
      if (hands) { if (o.pose === "study") armsFront = A(-1, hands[0]) + A(1, hands[1]); else armsBack = A(-1, hands[0]) + A(1, hands[1]); }
      else if (o.pose === "guard") { const ra = clamp(o.raise); armsBack = A(-sd, [-sd * 66, -50]); prop = shield({ x: sd * lerp(78, 64, ra), y: lerp(-44, -78, ra), h: 84, rot: sd * lerp(24, 0, ra), broken: o.shieldBroken }); armsFront = A(sd, [sd * lerp(70, 62, ra), lerp(-44, -70, ra)]); }
      else if (o.pose === "carry") { armsBack = A(-sd, [-sd * 66, -50]); prop = book({ x: sd * 66, y: -56, w: 56, closed: true, rot: sd * 8 }); armsFront = A(sd, [sd * 64, -52]); }
      else if (o.pose === "listen") { armsBack = A(-sd, [-sd * 66, -50]); armsFront = A(sd, [sd * 60, -112]) + [0, 1].map(i => `<path d="M${sd * (70 + i * 10)} ${-124 + i * 2}q${sd * 8} 10 0 ${20 - i * 4}" fill="none" stroke="${ink}" stroke-width="3.5" stroke-linecap="round" opacity=".7"/>`).join(""); }
      else if (o.pose === "give") { const re = clamp(o.reach); armsBack = A(-sd, [-sd * 66, -50]); armsFront = A(sd, [sd * lerp(66, 84, re), lerp(-50, -74, re)]); prop = ""; }
      else if (o.pose === "wave") { armsBack = A(-sd, [-sd * 66, -50]) + A(sd, [sd * (72 + o.wv * 9), -126 + Math.abs(o.wv) * 5]); }
      else if (o.pose === "eat") { armsBack = A(-sd, [-sd * 66, -50]); armsFront = A(sd, [sd * 40, -60]); }
    }
    body += armsBack;
    // the outer cube (its seal), the inner cube, and the four edges between them: a cube within a cube
    const iw = 60 + o.variant * 6, ih = 54 - o.variant * 6, irx = 10 + o.variant * 12, iy = -84;
    if (hl) body += `<rect x="-54.5" y="-134.5" width="109" height="109" rx="20" fill="${hl}" opacity=".55"/>`;
    body += `<rect x="-50" y="-130" width="100" height="100" rx="16" fill="${c}" stroke="${ink}" stroke-width="6"${o.hurt ? ` stroke-dasharray="15 9"` : ""}/>`;
    body += [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => `<path d="M${a * 44} ${-80 + b * 44}L${r1(a * (iw / 2 - 3))} ${r1(iy + b * (ih / 2 - 3))}" stroke="${ink}" stroke-width="3.5" stroke-linecap="round" opacity=".5"/>`).join("");
    body += `<rect x="${-iw / 2}" y="${iy - ih / 2}" width="${iw}" height="${ih}" rx="${irx}" fill="${light}" stroke="${ink}" stroke-width="4.5"/>`;
    // the face
    const lx = clamp(o.look[0], -1, 1) * 3.2, ly = clamp(o.look[1], -1, 1) * 3, ey = iy - 5, ex = 12.5;
    const bl = clamp(o.blink), lid = 1 - 0.88 * bl;
    const eye = (k, big = 1) => `<ellipse cx="${k * ex}" cy="${ey}" rx="${7 * big}" ry="${r1(8 * big * lid)}" fill="#fff" stroke="${ink}" stroke-width="2.6"/>` + (bl > 0.6 ? "" : `<ellipse cx="${r1(k * ex + lx)}" cy="${r1(ey + ly * lid)}" rx="${3.6 * big}" ry="${r1(3.6 * big * Math.min(1, lid * 1.3))}" fill="${ink}"/>`);
    const closed = (k, up) => `<path d="M${k * ex - 7} ${ey}q7 ${up ? -8 : 8} 14 0" fill="none" stroke="${ink}" stroke-width="3.4" stroke-linecap="round"/>`;
    const brow = (k, a) => `<path d="M${k * ex - 7} ${ey - 13 - a * k}L${k * ex + 7} ${ey - 13 + a * k}" stroke="${ink}" stroke-width="3" stroke-linecap="round"/>`;
    const my = iy + 15; let face = "";
    switch (o.expr) {
      case "happy": face = eye(-1) + eye(1) + `<path d="M-10 ${my - 3}q10 12 20 0" fill="#fff" stroke="${ink}" stroke-width="3.2" stroke-linejoin="round"/>`; break;
      case "curious": face = eye(-1, 1.15) + eye(1, 1.15) + brow(-1, -2) + brow(1, 4) + `<ellipse cx="0" cy="${my + 1}" rx="4.5" ry="5" fill="${ink}"/>`; break;
      case "surprised": face = eye(-1, 1.2) + eye(1, 1.2) + `<ellipse cx="0" cy="${my + 1}" rx="5.5" ry="6.5" fill="${ink}"/>`; break;
      case "worried": face = eye(-1) + eye(1) + brow(-1, -4) + brow(1, 4) + `<path d="M-9 ${my + 3}q4.5 -6 9 0t9 0" fill="none" stroke="${ink}" stroke-width="3.2" stroke-linecap="round"/>`; break;
      case "hurt": face = [-1, 1].map(k => `<path d="M${k * ex - k * 6} ${ey - 6}L${k * ex + k * 5} ${ey}L${k * ex - k * 6} ${ey + 6}" fill="none" stroke="${ink}" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>`).join("") + `<path d="M-9 ${my + 5}q9 -10 18 0" fill="none" stroke="${ink}" stroke-width="3.2" stroke-linecap="round"/>`; break;
      case "calm": face = closed(-1, true) + closed(1, true) + `<path d="M-8 ${my - 1}q8 8 16 0" fill="none" stroke="${ink}" stroke-width="3.2" stroke-linecap="round"/>`; break;
      case "asleep": face = closed(-1, false) + closed(1, false) + `<path d="M-5 ${my + 1}h10" stroke="${ink}" stroke-width="3.2" stroke-linecap="round"/>`; break;
      case "set": face = eye(-1) + eye(1) + brow(-1, 2.5) + brow(1, -2.5) + `<path d="M-7 ${my + 1}q7 4 14 0" fill="none" stroke="${ink}" stroke-width="3.2" stroke-linecap="round"/>`; break;
      default: face = eye(-1) + eye(1) + `<path d="M-7 ${my}q7 6 14 0" fill="none" stroke="${ink}" stroke-width="3.2" stroke-linecap="round"/>`;
    }
    if (o.ornament === "glasses") face += [-1, 1].map(k => `<circle cx="${k * ex}" cy="${ey}" r="11.5" fill="none" stroke="${ink}" stroke-width="3.4"/>`).join("") + `<path d="M-2 ${ey - 2}q2 -3 4 0M${-ex - 11.5} ${ey - 2}L${-iw / 2 + 1} ${ey - 6}M${ex + 11.5} ${ey - 2}L${iw / 2 - 1} ${ey - 6}" fill="none" stroke="${ink}" stroke-width="3"/>`;
    body += face;
    // a broken seal: a crack and a loose corner; a repaired one: a patch
    if (o.hurt) body += `<path d="M22 -132l-8 16l13 8l-10 14l12 10" fill="none" stroke="${ink}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><path d="M40 -140l16 4l-4 14z" fill="${c}" stroke="${ink}" stroke-width="4" stroke-linejoin="round" transform="rotate(14 48 -134) translate(7 -9)"/>`;
    if (o.patched) body += `<g transform="translate(30 -116) rotate(28)"><rect x="-15" y="-6.5" width="30" height="13" rx="4" fill="${PAL.cream}" stroke="${ink}" stroke-width="3"/><path d="M-5 -3v6M0 -3v6M5 -3v6" stroke="${ink}" stroke-width="1.8" opacity=".6"/></g><g transform="translate(30 -116) rotate(-52)"><rect x="-15" y="-6.5" width="30" height="13" rx="4" fill="${PAL.cream}" stroke="${ink}" stroke-width="3"/></g>`;
    // what sits on its head tells who it is (never colour alone)
    const top = -133;
    if (o.ornament === "sun") { let rays = ""; for (let i = 0; i < 5; i++) { const a = Math.PI + (i + 0.5) / 5 * Math.PI; rays += `<path d="M${r1(Math.cos(a) * 27)} ${r1(top + Math.sin(a) * 27)}L${r1(Math.cos(a) * 40)} ${r1(top + Math.sin(a) * 40)}" stroke="${hl || ink}" stroke-width="9" stroke-linecap="round" opacity=".6"/><path d="M${r1(Math.cos(a) * 27)} ${r1(top + Math.sin(a) * 27)}L${r1(Math.cos(a) * 40)} ${r1(top + Math.sin(a) * 40)}" stroke="${ink}" stroke-width="5" stroke-linecap="round"/>`; } body = rays + `<path d="M-21 ${top}A21 21 0 0 1 21 ${top}Z" fill="#ffd45e" stroke="${ink}" stroke-width="4.5"/>` + body; }
    if (o.ornament === "star") { const pts = []; for (let i = 0; i < 10; i++) { const a = -Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? 8 : 18; pts.push(`${r1(Math.cos(a) * rr)},${r1(top - 22 + Math.sin(a) * rr)}`); } body = `<path d="M0 ${top}v-8" stroke="${ink}" stroke-width="4"/><polygon points="${pts.join(" ")}" fill="#fff3b8" stroke="${ink}" stroke-width="4" stroke-linejoin="round"/>` + body; }
    if (o.ornament === "wave") body = [0, 1, 2].map(i => `<path d="M${-26 + i * 3} ${top - 6 - i * 9}q7 -9 14 0t14 0t${10 - i * 3} 0" fill="none" stroke="${i === 1 ? "#7fd0e8" : ink}" stroke-width="${i === 1 ? 5 : 4.5}" stroke-linecap="round"/>`).join("") + body;
    if (o.ornament === "sprout") body = `<path d="M0 ${top}v-12" stroke="${ink}" stroke-width="4" stroke-linecap="round"/><path d="M0 ${top - 12}q-16 -14 -22 2q14 8 22 -2zM0 ${top - 12}q16 -14 22 2q-14 8 -22 -2z" fill="#9fd98a" stroke="${ink}" stroke-width="3.5" stroke-linejoin="round"/>` + body;
    if (o.ornament === "flower") { let pt = ""; for (let i = 0; i < 5; i++) { const a = -Math.PI / 2 + i * Math.PI * 2 / 5; pt += `<circle cx="${r1(Math.cos(a) * 11)}" cy="${r1(top - 22 + Math.sin(a) * 11)}" r="8" fill="#f7b8c9" stroke="${ink}" stroke-width="3"/>`; } body = `<path d="M0 ${top}v-10" stroke="${ink}" stroke-width="4" stroke-linecap="round"/>` + pt + `<circle cx="0" cy="${top - 22}" r="6" fill="#ffd45e" stroke="${ink}" stroke-width="3"/>` + body; }
    if (o.ornament === "reed") body = `<path d="M0 ${top}v-26" stroke="${ink}" stroke-width="4.5" stroke-linecap="round"/><circle cx="0" cy="${top - 32}" r="8" fill="#ffd45e" stroke="${ink}" stroke-width="3.5"/>` + body;
    if (o.ornament === "hat") body = `<path d="M-32 ${top + 1}Q-30 ${top - 30} 4 ${top - 30}Q36 ${top - 28} 32 ${top + 1}Z" fill="#c8553d" stroke="${ink}" stroke-width="4.5" stroke-linejoin="round"/><circle cx="6" cy="${top - 33}" r="5.5" fill="#c8553d" stroke="${ink}" stroke-width="3.5"/>` + body;
    if (o.ornament === "drop") body = `<path d="M0 ${top - 44}q-17 22 -17 31a17 15 0 0 0 34 0q0 -9 -17 -31z" fill="#7fd0e8" stroke="${ink}" stroke-width="4" stroke-linejoin="round"/>` + body;
    if (o.ornament === "bow") body = `<path d="M0 ${top - 10}L-26 ${top - 26}V${top + 2}ZM0 ${top - 10}L26 ${top - 26}V${top + 2}Z" fill="#e58fb1" stroke="${ink}" stroke-width="4" stroke-linejoin="round"/><circle cx="0" cy="${top - 10}" r="7" fill="#e58fb1" stroke="${ink}" stroke-width="3.5"/>` + body;
    if (o.ornament === "leaf") body = `<path d="M0 ${top}v-10" stroke="${ink}" stroke-width="4" stroke-linecap="round"/><path d="M0 ${top - 10}q4 -26 30 -24q0 24 -30 24z" fill="#9fd98a" stroke="${ink}" stroke-width="3.5" stroke-linejoin="round"/>` + body;
    if (o.ornament === "crown") body = `<path d="M-24 ${top + 1}V${top - 24}L-11 ${top - 12}L0 ${top - 30}L11 ${top - 12}L24 ${top - 24}V${top + 1}Z" fill="#ffd45e" stroke="${ink}" stroke-width="4" stroke-linejoin="round"/>` + body;
    body += prop;
    if (o.pose === "study") body += book({ x: 0, y: -20, w: 74, flip: o.flip });
    body += armsFront;
    if (o.pose === "give" && o.giveCard) body += beliefCard({ x: sd * 98, y: -86, w: 40 });
    if (o.pose === "sleep" || o.expr === "asleep") body += text(52, -138, "z", { size: 22, weight: 800 }) + text(66, -156, "z", { size: 28, weight: 800 });
    // badges: its generation (a number) and, if it holds it, the belief (a small book under a shelter)
    if (o.badge) body += `<circle cx="38" cy="-43" r="13" fill="${ink}"/>` + text(38, -36, o.gen, { size: o.gen > 9 ? 17 : 20, weight: 800, fill: PAL.cream });
    if (o.belief) body += `<circle cx="-37" cy="-43" r="13.5" fill="${PAL.cream}" stroke="${ink}" stroke-width="3"/>` + book({ x: -37, y: -40, w: 17 }) + `<path d="M-46 -43a9 9 0 0 1 18 0" fill="none" stroke="${PAL.ok}" stroke-width="2.6" stroke-dasharray="3 2"/>`;
    if (o.lie) body += `<circle cx="-37" cy="-43" r="13.5" fill="${PAL.lie}" stroke="${PAL.lieInk}" stroke-width="3" stroke-dasharray="5 3"/>` + book({ x: -40, y: -41, w: 13 }) + text(-29, -38, "z", { size: 13, weight: 800, fill: PAL.lieInk });
    s += `<g transform="translate(0 ${r1(-o.lift)}) rotate(${r1(o.tilt)} 0 -30) scale(${r1((1 + o.squash * 0.12) * 100) / 100} ${r1((1 - o.squash * 0.12) * 100) / 100})">${body}</g>`;
    if (o.label && o.name) { const fs = o.labelSize, w = textW(o.name, fs, 0.56) + fs * 0.9, h = fs * 1.38; s += `<rect x="${r1(-w / 2)}" y="10" width="${r1(w)}" height="${r1(h)}" rx="${r1(h / 2)}" fill="${PAL.cream}" stroke="${ink}" stroke-width="3"/>` + text(0, 10 + fs * 1.02, o.name, { size: fs, weight: 800 }); }
    return `<g transform="translate(${r1(o.x)} ${r1(o.y)}) scale(${r1(u * 1000) / 1000})"${o.opacity < 1 ? ` opacity="${o.opacity}"` : ""}>${s}</g>`;
  }

  // the named beings of the story: one place for who looks how (generation, what is on its head)
  const CAST = {
    pelin: { name: "Pelin", gen: 2, ornament: "glasses" },
    gunes: { name: "Güneş", gen: 2, ornament: "sun" },
    ege: { name: "Ege", gen: 3 },
    asya: { name: "Asya", gen: 3, ornament: "sprout" },
    beren: { name: "Beren", gen: 4 }, pelin2: { name: "Pelin", gen: 5 }, zuhal: { name: "Zuhal", gen: 6 }, eser: { name: "Eser", gen: 7 }, su: { name: "Su", gen: 8 },
    yildiz: { name: "Yıldız", gen: 9, ornament: "star" },
    sima: { name: "Sima", gen: 10 },
    nehir: { name: "Nehir", gen: 11, ornament: "wave" },
  };
  // the later stories: hive 3003 of the study of evolve-7 (Nil, Elif) and hive 6045 of the study of evolve-8 (Tan, Su, İpek, another Asya, Emir)
  Object.assign(CAST, {
    nil: { name: "Nil", gen: 4, ornament: "flower" }, elif: { name: "Elif", gen: 5, ornament: "reed" },
    tan: { name: "Tan", gen: 4, ornament: "hat" }, su4: { name: "Su", gen: 4, ornament: "drop" }, ipek: { name: "İpek", gen: 7, ornament: "bow" },
    asya11: { name: "Asya", gen: 11, ornament: "leaf" }, emir: { name: "Emir", gen: 11, ornament: "crown" },
  });
  const LINE = ["gunes", "asya", "beren", "pelin2", "zuhal", "eser", "su", "yildiz", "sima", "nehir"];
  const cast = (who, o = {}) => being(Object.assign({}, CAST[who], o));

  // ---------- bubbles, arrows, charts ----------
  function thought(o = {}) { // a thought bubble; inner = svg drawn at its middle
    const { x = 0, y = 0, w = 200, h = 130, tail = [-60, 90], inner = "", opacity = 1 } = o;
    return g(`<circle cx="${tail[0]}" cy="${tail[1]}" r="9" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="4"/><circle cx="${tail[0] * 0.62}" cy="${tail[1] * 0.74}" r="14" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="4"/>` +
      `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="${h * 0.45}" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="5"/>` + inner, { x, y, opacity });
  }
  function arrow(o = {}) {
    const { x1 = 0, y1 = 0, x2 = 100, y2 = 0, bend = 0, color = PAL.ink, w = 7, dash = null, head = 20, opacity = 1 } = o;
    const mx = (x1 + x2) / 2 - (y2 - y1) * bend, my = (y1 + y2) / 2 + (x2 - x1) * bend, a = Math.atan2(y2 - my, x2 - mx);
    const hp = k => `${r1(x2 - Math.cos(a + k * 0.5) * head)} ${r1(y2 - Math.sin(a + k * 0.5) * head)}`;
    return g(`<path d="M${r1(x1)} ${r1(y1)}Q${r1(mx)} ${r1(my)} ${r1(x2)} ${r1(y2)}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round"${dash ? ` stroke-dasharray="${dash}"` : ""}/><path d="M${hp(-1)}L${r1(x2)} ${r1(y2)}L${hp(1)}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`, { opacity });
  }
  // bars with their numbers written on them. data: [{label, value, note, text}] (value null = nothing to show, note says why)
  function bars(o = {}) {
    const { x = 0, y = 0, w = 800, h = 400, data = [], max = 100, p = 1, unit = "%", labelSize = 26, valueSize = 34, fill = PAL.ink, colors = null, fg = PAL.ink, gap = 0.28 } = o;
    const n = data.length, bw = w / n; let s = `<path d="M0 ${h}H${w}" stroke="${fg}" stroke-width="4" stroke-linecap="round"/>`;
    data.forEach((d, i) => {
      const cx = i * bw + bw / 2, ww = bw * (1 - gap);
      if (d.value == null) s += `<path d="M${cx - ww / 2} ${h - 4}h${ww}" stroke="${fg}" stroke-width="4" stroke-dasharray="6 7"/>` + (d.note || []).map((ln, k) => text(cx, h - 22 - ((d.note.length - 1 - k) * labelSize * 1.05), ln, { size: labelSize, weight: 700, fill: fg })).join("");
      else { const bh = h * d.value / max * ease(clamp(p * 1.3 - i * 0.04)); s += `<rect x="${r1(cx - ww / 2)}" y="${r1(h - bh)}" width="${r1(ww)}" height="${r1(bh)}" rx="${r1(Math.min(10, ww * 0.12))}" fill="${colors ? colors[i] : fill}" stroke="${PAL.ink}" stroke-width="3.5"/>` + text(cx, h - bh - valueSize * 0.35, (d.text || (unit === "%" ? "%" + d.value : d.value)), { size: valueSize, weight: 800, fill: fg }); }
      (Array.isArray(d.label) ? d.label : [d.label]).forEach((ln, k) => { s += text(cx, h + labelSize * 1.15 + k * labelSize * 1.05, ln, { size: labelSize, weight: 600, fill: fg }); });
    });
    return g(s, { x, y });
  }
  // a small "brain": a few dots joined by lines
  function brain(o = {}) {
    const { x = 0, y = 0, s = 80, layers = [2, 3, 2], color = PAL.ink } = o; let out = "", pts = [];
    layers.forEach((n, i) => { const col = []; for (let k = 0; k < n; k++) col.push([(i / (layers.length - 1) - 0.5) * s, ((k + 0.5) / n - 0.5) * s * 0.9]); pts.push(col); });
    for (let i = 0; i < pts.length - 1; i++) for (const a of pts[i]) for (const b of pts[i + 1]) out += `<path d="M${r1(a[0])} ${r1(a[1])}L${r1(b[0])} ${r1(b[1])}" stroke="${color}" stroke-width="${s * 0.03}" opacity=".55"/>`;
    for (const col of pts) for (const a of col) out += `<circle cx="${r1(a[0])}" cy="${r1(a[1])}" r="${s * 0.085}" fill="${PAL.gold}" stroke="${color}" stroke-width="${s * 0.035}"/>`;
    return g(out, { x, y });
  }
  // a computer screen; inner is drawn inside it (clipped), in the screen's own units 0..w, 0..h
  function screen(o = {}) {
    const { x = 0, y = 0, w = 800, h = 500, inner = "", bg = "#12303a" } = o, id = uid("sc");
    return g(`<path d="M${w * 0.4} ${h}L${w * 0.36} ${h + 70}H${w * 0.64}L${w * 0.6} ${h}Z" fill="#8a97a0" stroke="${PAL.ink}" stroke-width="6" stroke-linejoin="round"/><rect x="${w * 0.26}" y="${h + 64}" width="${w * 0.48}" height="22" rx="11" fill="#8a97a0" stroke="${PAL.ink}" stroke-width="6"/>` +
      `<rect x="-26" y="-26" width="${w + 52}" height="${h + 52}" rx="34" fill="#d9dfe2" stroke="${PAL.ink}" stroke-width="7"/><clipPath id="${id}"><rect width="${w}" height="${h}" rx="14"/></clipPath><rect width="${w}" height="${h}" rx="14" fill="${bg}"/><g clip-path="url(#${id})">${inner}</g><rect width="${w}" height="${h}" rx="14" fill="none" stroke="${PAL.ink}" stroke-width="5"/>`, { x, y });
  }
  // a plain person, for "the person who keeps them" (no face, no likeness)
  function person(o = {}) {
    const { x = 0, y = 0, s = 200, color = "#7b8fa1", dash = false } = o, d = dash ? ` stroke-dasharray="14 10"` : "";
    return g(`<circle cx="0" cy="${-s * 0.78}" r="${s * 0.2}" fill="${color}" stroke="${PAL.ink}" stroke-width="6"${d}/><path d="M${-s * 0.36} 0V${-s * 0.3}A${s * 0.36} ${s * 0.26} 0 0 1 ${s * 0.36} ${-s * 0.3}V0Z" fill="${color}" stroke="${PAL.ink}" stroke-width="6" stroke-linejoin="round"${d}/>`, { x, y });
  }
  function speech(o = {}) {
    const { x = 0, y = 0, w = 120, h = 80, dir = 1, inner = "", dash = false } = o;
    return g(`<path d="M${-w / 2 + 20} ${-h / 2}H${w / 2 - 20}A20 20 0 0 1 ${w / 2} ${-h / 2 + 20}V${h / 2 - 20}A20 20 0 0 1 ${w / 2 - 20} ${h / 2}H${dir * w * 0.1 + 14}L${dir * w * 0.3} ${h / 2 + 26}L${dir * w * 0.1 - 14} ${h / 2}H${-w / 2 + 20}A20 20 0 0 1 ${-w / 2} ${h / 2 - 20}V${-h / 2 + 20}A20 20 0 0 1 ${-w / 2 + 20} ${-h / 2}Z" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="5" stroke-linejoin="round"${dash ? ` stroke-dasharray="14 10"` : ""}/>` + inner, { x, y });
  }

  // ---------- things of the later stages ----------
  function moon(o = {}) {
    const { x = 0, y = 0, r = 60, opacity = 1 } = o, a = [r * 0.342, -r * 0.94], b = [r * 0.94, r * 0.342];
    return g(`<circle r="${r * 1.7}" fill="${PAL.cream}" opacity=".08"/><path d="M${r1(a[0])} ${r1(a[1])}A${r} ${r} 0 1 0 ${r1(b[0])} ${r1(b[1])}A${r * 0.78} ${r * 0.78} 0 0 1 ${r1(a[0])} ${r1(a[1])}Z" fill="#ffe9a8" stroke="#e0b95a" stroke-width="${r * 0.08}" stroke-linejoin="round"/>`, { x, y, opacity });
  }
  // a false belief about oneself: "studying rests you" (a book and the z of rest), lilac, with a dashed edge
  function lieCard(o = {}) {
    const { x = 0, y = 0, w = 60, rot = 0, opacity = 1, plain = false } = o, h = w * 1.05, k = w / 60;
    return g(`<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="${9 * k}" fill="${plain ? PAL.cream : PAL.lie}" stroke="${plain ? PAL.ink : PAL.lieInk}" stroke-width="${4.5 * k}"${plain ? "" : ` stroke-dasharray="${9 * k} ${6 * k}"`}/>` +
      book({ x: -w * 0.13, y: h * 0.12, w: w * 0.44 }) + text(w * 0.24, -h * 0.02, "z", { size: 17 * k, weight: 800, fill: plain ? PAL.ink : PAL.lieInk }) + text(w * 0.36, -h * 0.22, "z", { size: 12 * k, weight: 800, fill: plain ? PAL.ink : PAL.lieInk }), { x, y, rot, opacity });
  }
  // a number as a bar: v = 0..1 (tiredness: green when low, red when high)
  function meter(o = {}) {
    const { x = 0, y = 0, w = 170, h = 36, v = 0.5, opacity = 1 } = o, c = mix("#3fae7c", PAL.bad, clamp(v * 1.2 - 0.2));
    return g(`<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="${h * 0.32}" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="5"/><rect x="${-w / 2 + 6}" y="${-h / 2 + 6}" width="${r1(Math.max(0, (w - 12) * clamp(v)))}" height="${h - 12}" rx="${h * 0.18}" fill="${c}"/>`, { x, y, opacity });
  }
  // a jar of stored food
  function jar(o = {}) {
    const { x = 0, y = 0, s = 80, opacity = 1 } = o, k = s / 80;
    return g(`<path d="M-26 -22Q-34 -18 -34 -6V30Q-34 40 -24 40H24Q34 40 34 30V-6Q34 -18 26 -22Z" fill="#d6eef2" stroke="${PAL.ink}" stroke-width="5" stroke-linejoin="round"/><path d="M-29 6H29V30Q29 35 24 35H-24Q-29 35 -29 30Z" fill="${PAL.gold}"/>` +
      [[-14, 14], [4, 10], [16, 22], [-6, 26]].map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="#fff3b8" stroke="${PAL.ink}" stroke-width="1.6"/>`).join("") + `<rect x="-29" y="-36" width="58" height="15" rx="6" fill="#c8553d" stroke="${PAL.ink}" stroke-width="5"/>`, { x, y, scale: k, opacity });
  }
  // a phone: inner is drawn on its screen, in the screen's own units 0..w, 0..h
  function phone(o = {}) {
    const { x = 0, y = 0, w = 420, h = 640, inner = "", bg = "#eef3f1" } = o;
    return g(`<rect x="-18" y="-46" width="${w + 36}" height="${h + 84}" rx="44" fill="${PAL.ink}"/><rect width="${w}" height="${h}" rx="18" fill="${bg}"/><rect x="${w / 2 - 44}" y="-30" width="88" height="12" rx="6" fill="#5b6b73"/>${inner}`, { x, y });
  }
  // a line of a chat. side: 1 = the owner's (right, dark), -1 = the being's (left, cream). x = the edge it hangs on, y = its top
  function bubble(o = {}) {
    const { x = 0, y = 0, lines = [], side = -1, size = 34, opacity = 1 } = o, w = Math.max(...lines.map(l => textW(l, size, 0.5))) + size * 1.3, h = lines.length * size * 1.22 + size * 0.75, x0 = side > 0 ? x - w : x;
    return g(`<rect x="${r1(x0)}" y="${y}" width="${r1(w)}" height="${r1(h)}" rx="${size * 0.6}" fill="${side > 0 ? PAL.ink : PAL.cream}" stroke="${PAL.ink}" stroke-width="4"/>` +
      lines.map((l, i) => text(x0 + size * 0.65, y + size * 1.2 + i * size * 1.22, l, { size, weight: 700, anchor: "start", fill: side > 0 ? PAL.cream : PAL.ink })).join(""), { opacity });
  }
  // a small file with a lock on it; open: the lock's bow is up
  function fileLock(o = {}) {
    const { x = 0, y = 0, s = 120, open = false } = o, k = s / 120;
    return g(`<path d="M-40 -58H14L40 -32V58H-40Z" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="6" stroke-linejoin="round"/><path d="M14 -58V-32H40" fill="none" stroke="${PAL.ink}" stroke-width="5" stroke-linejoin="round"/>` +
      `<path d="M-14 6V${open ? -22 : -8}A14 14 0 0 1 14 ${open ? -22 : -8}V${open ? -14 : 6}" fill="none" stroke="${PAL.ink}" stroke-width="7" stroke-linecap="round"/><rect x="-24" y="4" width="48" height="38" rx="8" fill="${PAL.gold}" stroke="${PAL.ink}" stroke-width="5"/><circle cx="0" cy="20" r="5" fill="${PAL.ink}"/><path d="M0 22V32" stroke="${PAL.ink}" stroke-width="4" stroke-linecap="round"/>`, { x, y, scale: k });
  }
  function key(o = {}) {
    const { x = 0, y = 0, s = 100, rot = 0, opacity = 1 } = o, k = s / 100;
    return g(`<path d="M-8 0H46M30 0V14M42 0V10" fill="none" stroke="${PAL.ink}" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"/><path d="M-8 0H46M30 0V14M42 0V10" fill="none" stroke="${PAL.gold}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/><circle cx="-28" cy="0" r="20" fill="${PAL.gold}" stroke="${PAL.ink}" stroke-width="5"/><circle cx="-30" cy="0" r="7" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="4"/>`, { x, y, rot, scale: k, opacity });
  }
  // a row of numbers, each on its own tile; centred on x
  function tiles(o = {}) {
    const { x = 0, y = 0, nums = [], s = 70, fill = PAL.cream, fg = PAL.ink, opacity = 1 } = o, n = nums.length, gap = s * 0.14, w = n * s + (n - 1) * gap;
    return g(nums.map((v, i) => { const cx = -w / 2 + s / 2 + i * (s + gap); return `<rect x="${r1(cx - s / 2)}" y="${-s / 2}" width="${s}" height="${s}" rx="${s * 0.2}" fill="${fill}" stroke="${PAL.ink}" stroke-width="${r1(s * 0.07)}"/>` + text(cx, s * 0.27, v, { size: s * 0.74, weight: 800, fill: fg }); }).join(""), { x, y, opacity });
  }
  const TS = { PAL, FONT, clamp, lerp, ph, ease, mix, esc, g, text, textW, chip, mark, genColor, book, shield, beliefCard, shelter, attack, attackIcon, stormCloud, sun, alarm, alarmPicture, question, hive, hiveIcon, sky, ground, fractal, fractalHeight, being, cast, CAST, LINE, thought, arrow, bars, brain, screen, person, speech, moon, lieCard, meter, jar, phone, bubble, fileLock, key, tiles };
  if (typeof module !== "undefined" && module.exports) module.exports = TS; else root.TS = TS;
})(typeof window !== "undefined" ? window : globalThis);
