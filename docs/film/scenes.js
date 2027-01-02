// Tesseract film: the scenes, animated. Each entry: D (its seconds; with pace, D / pace in the film), captions (beats: at = second inside the scene, Turkish and English,
// "\n" = line break in the film's caption band), the fact behind it, and parts(s, opts) which returns { bg, stage }:
// the inside of a 1920x1080 SVG at second s of the scene. bg fills the frame and never moves; stage is what a transition may slide or zoom.
// opts: { lang: "tr" | "en", chips: true | false (the small words inside the picture), hold: true (a still for paper: effects stay, nothing pops) }
// start/end are worked out from D below. draw(t, opts) (t = 0..1) and `still` serve the storyboard and the summary.
// One second always gives the same picture: everything is a plain function of s. No randomness, no clock, nothing kept between calls.
// The picture keeps y > 880 free: the film's caption band goes there.
(function (root) {
  "use strict";
  const T = root.TS || (typeof require !== "undefined" ? require("./characters.js") : null);
  const { PAL, lerp, clamp, g, text, chip, mix } = T, sm = T.ease;
  const W = 1920, H = 1080, GY = 800, FY = 805; // ground line, where feet stand
  const r1 = v => Math.round(v * 10) / 10;

  // ---------- time ----------
  const tw = (s, a, d) => clamp((s - a) / d);                 // 0..1: how far a move that starts at second a and lasts d has come
  const eo = u => 1 - Math.pow(1 - u, 3);                     // fast, then settle
  const back = u => { const v = u - 1; return 1 + 2.7 * v * v * v + 1.7 * v * v; }; // a small overshoot, then settle
  const bump = (s, at, d = 0.3) => { const v = (s - at) / d; return v > 0 && v < 1 ? Math.sin(v * Math.PI) : 0; }; // up and back
  const hash = i => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };            // a fixed "any" number for i
  const blink = (s, seed = 0) => { const p = 3.1 + hash(seed) * 1.9, u = (((s + hash(seed + 9) * p) % p) + p) % p; return u < 0.15 ? Math.sin(u / 0.15 * Math.PI) : 0; };
  const breathe = (s, seed = 0) => Math.sin(s * 2.3 + seed * 1.7) * 0.07;
  const live = (o, s, seed) => Object.assign({}, o, { blink: o.blink != null ? o.blink : blink(s, seed), squash: (o.squash || 0) + breathe(s, seed) });
  const BE = (o, s, seed = 0) => T.being(live(o, s, seed));
  const CA = (who, o, s, seed = 0) => T.cast(who, live(o, s, seed));
  // something arrives: it grows from a little smaller, overshoots a little, settles
  const pop = (inner, x, y, s, t0, d = 0.35) => { const u = tw(s, t0, d); return u <= 0 ? "" : g(inner, { x, y, scale: r1((0.55 + 0.45 * back(u)) * 100) / 100, opacity: Math.min(1, u * 3) }); };
  const kit = (s, o) => ({
    P: (inner, x, y, t0, d) => o.hold ? g(inner, { x, y }) : pop(inner, x, y, s, t0, d),
    C: (x, y, txt, op, t0) => o.chips === false ? "" : o.hold ? chip(x, y, txt, op) : pop(chip(0, 0, txt, op), x, y, s, t0),
  });
  const pick = (o, lang) => o[lang] || o.tr;
  const DAY = { anchor: "start", size: 48, kind: "day" };

  // ---------- the later stages: a red evening, a night, a room, the world on a screen, a mirror ----------
  let _n = 0; const uid = p => p + (_n = (_n + 1) % 1e6);
  const grad = (top, bot) => { const id = uid("gr"); return `<linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${top}"/><stop offset="1" stop-color="${bot}"/></linearGradient><rect width="${W}" height="${H}" fill="url(#${id})"/>`; };
  const redSky = u => grad(mix(PAL.skyCalmTop, "#8a2f3f", clamp(u)), mix(PAL.skyCalmBot, "#f59a62", clamp(u)));
  const night = s => { let d = grad(PAL.night, "#2b3d5e"); for (let i = 0; i < 46; i++) d += `<circle cx="${r1(hash(i * 3 + 1) * W)}" cy="${r1(hash(i * 3 + 2) * 600)}" r="${r1(2 + hash(i) * 3)}" fill="${PAL.cream}" opacity="${r1((0.45 + 0.35 * Math.sin(s * 1.7 + i * 2.1)) * 100) / 100}"/>`; return d; };
  const ROOM = `<rect width="${W}" height="${H}" fill="#efe7d3"/><rect y="800" width="${W}" height="280" fill="#d9cdb1"/><path d="M0 800H1920" stroke="${PAL.ink}" stroke-width="5" opacity=".5"/>`;
  // the small world as the computer that runs it shows it: 980 x 600, times k
  const world = (s, o, k = 1) => g(T.sky({ w: 980, h: 600 }) + T.fractal({ x: 10, y: 40, w: 330, res: 120 }) + T.ground({ w: 980, y: 440, h: 200 }) + T.hive({ x: 600, y: 452, w: 250, h: 170 }) +
    BE({ x: 200, y: 462, size: 96, gen: 3, pose: "study", look: [0, 1], halo: false, flip: o.hold ? 0 : tw(s % 2.6, 1.2, 0.6) }, s, 70) + BE({ x: 400, y: 466, size: 112, gen: 7, pose: "wave", wv: o.hold ? 0 : Math.sin(s * 7), expr: "happy", halo: false }, s, 71) + BE({ x: 770, y: 464, size: 86, gen: 11, pose: "stand", look: [o.hold ? -1 : Math.sin(s * 0.9) > 0 ? -1 : 0.6, 0], halo: false }, s, 72), { scale: k });
  // a mirror with who looks into it (dir: which way the one in the glass looks)
  const mirror = (who, s, o, dir = -1) => `<ellipse rx="74" ry="108" fill="#d6eef2" stroke="${PAL.ink}" stroke-width="7"/><path d="M0 108V134M-44 136H44" stroke="${PAL.ink}" stroke-width="7" stroke-linecap="round"/><path d="M-40 -60q14 -26 40 -32" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" opacity=".8"/>` + T.cast(who, { x: 0, y: 66, size: 80, look: [dir, 0], expr: "curious", badge: false, arms: false, halo: false, label: false, blink: o.hold ? 0 : blink(s, 80) });

  // ---------- the world ----------
  const sky = m => T.sky({ mixT: clamp(m) });
  // the ground: the same line in every scene, and it meets itself after one frame's width, so the camera can travel along it
  const FLOORD = (() => { let d = ""; for (let x = -W; x <= 2 * W; x += 48) d += (d ? "L" : "M") + x + " " + r1(GY - 12 + 12 * Math.cos(x / W * 2 * Math.PI) + 6 * Math.sin(x / W * 4 * Math.PI + 0.8)); return d; })();
  const floor = m => `<path d="${FLOORD}V2600H${-W}Z" fill="${mix(PAL.groundCalm, PAL.groundStorm, clamp(m))}"/><path d="${FLOORD}" fill="none" stroke="${PAL.ink}" stroke-width="6" opacity=".5"/>`;
  // rain that falls: n streaks between x0 and x1, from y0 to the ground; amount 0..1 = how many of them
  function rain(s, x0, x1, y0, o = {}) {
    const { amount = 1, seed = 0, n = 22 } = o; let d = "";
    for (let i = 0; i < n; i++) {
      if (hash(i * 5 + seed + 3) >= amount) continue;
      const sp = 0.85 + hash(i + seed) * 0.35, u = (s * sp + hash(i * 13 + seed + 1)) % 1, yy = y0 + u * (GY - y0 + 30), x = lerp(x0, x1, (i + hash(i + seed + 7) * 0.8) / n);
      d += `M${r1(x - (yy - y0) * 0.37)} ${r1(yy)}l-14 38`;
    }
    return d ? `<path d="${d}" stroke="#8fa3bd" stroke-width="6" stroke-linecap="round" opacity=".6"/>` : "";
  }
  const cloud = (s, x, y, w, seed = 0, o = {}) => T.stormCloud(Object.assign({ x: x + Math.sin(s * 0.5 + seed) * 14, y: y + Math.sin(s * 0.8 + seed * 2) * 5, w }, o));
  const sunAt = (s, x, y, r, opacity = 1) => g(T.sun({ r }), { x, y, rot: s * 6, opacity });
  // a point on a dome of radius r standing at (x, y), at an angle in degrees (0 = right, 90 = top)
  const onDome = (x, y, r, deg) => [x + r * Math.cos(deg * Math.PI / 180), y - r * Math.sin(deg * Math.PI / 180)];
  // a shelter that rises around a being from second t0
  const dome = (s, x, y, r, t0, o = {}, hold) => { const u = hold ? 1 : tw(s, t0, 0.55); return u <= 0 ? "" : g(T.shelter(Object.assign({ r }, o)), { x, y, scale: r1(Math.max(0.02, back(u)) * 1000) / 1000, opacity: Math.min(1, u * 3) }); };

  // an attack that flies and lands at second `at`. result "in": a burst, then it fades. "out": a ring where it struck, and it springs away.
  function strike(s, o) {
    const { x1, y1, x2, y2, w = 30, at, fly = 0.42, result = null, hold = false, c = null } = o;
    if (hold) return s >= at ? T.attack({ x1, y1, x2, y2, w, p: 1, result }) : "";
    const u = (s - (at - fly)) / fly; if (u <= 0) return "";
    const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy), len = Math.min(L * 0.8, 290), ux = dx / L, uy = dy / L;
    if (u < 1) { const p = u * u * 0.55 + u * 0.45, hx = x1 + dx * p, hy = y1 + dy * p; return T.attack({ x1: hx - ux * len, y1: hy - uy * len, x2: hx, y2: hy, w, p: 1, opacity: Math.min(1, u * 5) }); }
    const v = s - at;
    if (result === "in") { const op = 1 - sm(tw(v, 0.5, 0.4)); return op <= 0 ? "" : T.attack({ x1: x2 - ux * len, y1: y2 - uy * len, x2, y2, w, p: 1, result: "in", opacity: r1(op * 100) / 100 }); }
    const e = tw(v, 0, 0.6); if (e >= 1) return "";
    // it springs back, away from the dome
    let nx = -ux, ny = -uy; if (c) { const l = Math.hypot(x2 - c[0], y2 - c[1]) || 1; nx = (x2 - c[0]) / l; ny = (y2 - c[1]) / l; }
    const dot = ux * nx + uy * ny, rx = ux - 2 * dot * nx, ry = uy - 2 * dot * ny, far = 40 + 250 * eo(e), tx = x2 + rx * far, ty = y2 + ry * far - 30 * e;
    const op = r1((1 - e) * 100) / 100, rr = w * (0.85 + 0.9 * e);
    let out = `<circle cx="${r1(x2)}" cy="${r1(y2)}" r="${r1(rr)}" fill="none" stroke="${PAL.cream}" stroke-width="${r1(w * 0.2)}" opacity="${op}"/>`;
    out += [-1, 0, 1].map(i => { const a = Math.atan2(ny, nx) + i * 0.6; return `<path d="M${r1(x2 + Math.cos(a) * (rr + w * 0.5))} ${r1(y2 + Math.sin(a) * (rr + w * 0.5))}L${r1(x2 + Math.cos(a) * (rr + w * 1.3))} ${r1(y2 + Math.sin(a) * (rr + w * 1.3))}" stroke="${PAL.cream}" stroke-width="${r1(w * 0.2)}" stroke-linecap="round" opacity="${op}"/>`; }).join("");
    return out + T.attack({ x1: tx + rx * len * 0.7, y1: ty + ry * len * 0.7, x2: tx, y2: ty, w, p: 1, opacity: op });
  }
  // what a hit does to a being: it is knocked back, rocks, and stays a little bent
  const knock = (s, at, side = 1) => { const v = s - at; if (v < 0) return { tilt: 0, dx: 0, sq: 0 }; const d = Math.exp(-5 * v); return { tilt: -side * (5 * (1 - d) + 15 * d * Math.cos(12 * v)), dx: -side * 20 * d * Math.cos(8 * v), sq: 0.9 * d * Math.cos(15 * v) }; };

  const SCENES = [
    // ------------------------------------------------------------------ 1
    {
      id: "what", D: 11.8, pace: 1.06, still: 0.93,
      captions: [
        { at: 0, tr: "Tesseract küçük bir dünya.\nİçinde küçük beyinli programlar var.", en: "Tesseract is a small world.\nIn it are programs with little brains." },
        { at: 4.9, tr: "Besinleri kıvrımlı bir şeklin kıyısından gelir.", en: "Their food comes from the edge of a curly shape." },
        { at: 8.5, tr: "Çocukları onlardan biraz farklıdır.", en: "Their children differ a little." },
      ],
      fact: "Tesseract in one breath: small programs, each with a little brain; food from the edge of the Mandelbrot set; they eat by answering questions; children differ a little.",
      parts(s, o = {}) {
        const L = pick({ tr: { fr: "fraktal: sonsuz kıvrımlı bir şekil", food: "besin = soru", brain: "küçük beyin", prog: "program", child: "çocuk: biraz farklı" }, en: { fr: "a fractal: a shape with endless curls", food: "food = questions", brain: "little brain", prog: "a program", child: "child: a bit different" } }, o.lang);
        const { P, C } = kit(s, o);
        let st = sunAt(s, 1780, 130, 50, 0.9);
        // the name, on the very first picture; it lifts away when the telling starts
        const tOut = o.hold ? 1 : tw(s, 1.25, 0.5);
        if (tOut < 1) st += g(text(0, 0, "Tesseract", { size: 220, weight: 800, stroke: PAL.cream, strokeW: 18 }), { x: 960, y: 360 - 70 * tOut * tOut, opacity: r1((1 - tOut) * 100) / 100 });
        // the fractal arrives with its words
        const fIn = o.hold ? 1 : sm(tw(s, 4.9, 0.7));
        if (fIn > 0) st += g(T.fractal({ x: -395, y: -343, w: 790 }), { x: 415, y: 439, scale: r1((0.92 + 0.08 * fIn) * 1000) / 1000, opacity: r1(fIn * 100) / 100 });
        st += floor(0);
        // two more of them, on the first picture; they walk off as the telling starts
        const off = o.hold ? 1 : sm(tw(s, 1.35, 1.6));
        if (off < 1) {
          st += BE({ x: lerp(600, -170, off), y: FY, size: 150, gen: 1, variant: 0.5, expr: "happy", look: [off > 0 ? -1 : 0.4, 0], walk: off > 0 ? s * 13 : null, lift: off > 0 ? Math.abs(Math.sin(s * 13)) * 5 : 0 }, s, 3);
          st += BE({ x: lerp(1330, 2100, off), y: FY, size: 150, gen: 1, variant: 0.2, pose: off > 0 ? "stand" : "wave", side: 1, wv: Math.sin(s * 9), expr: "happy", look: [off > 0 ? 1 : -0.4, 0], walk: off > 0 ? s * 13 + 1 : null, lift: off > 0 ? Math.abs(Math.sin(s * 13 + 1)) * 5 : 0 }, s, 5);
        }
        // food: questions drift from the edge to the being, one after another
        const A = [730, 330], Cc = [1000, 150], B = [1160, 640], arrive = [];
        for (let k = 0; k < 14; k++) {
          const e0 = 5.7 + k * 1.2, u = (s - e0) / 2.4; arrive.push(e0 + 2.4);
          if (u <= 0 || u >= 1) continue;
          const x = (1 - u) * (1 - u) * A[0] + 2 * u * (1 - u) * Cc[0] + u * u * B[0], y = (1 - u) * (1 - u) * A[1] + 2 * u * (1 - u) * Cc[1] + u * u * B[1];
          st += T.question({ x, y, s: lerp(48, 74, u) * (u > 0.93 ? (1 - u) / 0.07 : 1), answered: u > 0.86, rot: Math.sin(k * 2 + s * 1.6) * 10, opacity: Math.min(1, u * 8) });
        }
        if (o.hold) for (let i = 0; i < 5; i++) { const u = (i + 0.5) / 5, x = (1 - u) * (1 - u) * A[0] + 2 * u * (1 - u) * Cc[0] + u * u * B[0], y = (1 - u) * (1 - u) * A[1] + 2 * u * (1 - u) * Cc[1] + u * u * B[1]; st += T.question({ x, y, s: lerp(48, 74, u), answered: u > 0.86 }); }
        // its little brain
        const go = o.hold ? 1 : sm(tw(s, 4.3, 1.0)), bx = lerp(960, 1270, go), moving = go > 0 && go < 1, eating = s >= 5.6 || o.hold, born = o.hold ? 1 : tw(s, 8.8, 0.5);
        st += P(`<circle r="98" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="6"/>` + g(T.brain({ s: 120 }), { rot: Math.sin(s * 1.3) * 3 }), bx, 330, 2.9);
        st += `<path d="M${r1(bx)} 432V490" stroke="${PAL.ink}" stroke-width="6" stroke-dasharray="4 12" stroke-linecap="round" opacity="${o.hold ? 1 : tw(s, 3.0, 0.3)}"/>`;
        // the being itself
        let chomp = 0; for (const a of arrive) chomp += bump(s, a - 0.08, 0.3);
        const lookX = born > 0 && s < 10.3 && !o.hold ? 1 : eating ? -1 : 0;
        st += BE({ x: bx, y: FY, size: 230, gen: 1, pose: s < 1.35 && !o.hold ? "wave" : eating ? "eat" : "stand", side: eating ? -1 : 1, wv: Math.sin(s * 9), expr: "happy", look: [lookX, eating ? -0.2 : 0], walk: moving ? s * 12 : null, lift: moving ? Math.abs(Math.sin(s * 12)) * 5 : 0, squash: chomp * 1.0 + bump(s, 1.2, 0.3) * 0.7 + bump(s, 8.5, 0.35) * 0.9 }, s, 1);
        // its child, a little different
        st += T.arrow({ x1: 1420, y1: 700, x2: 1520, y2: 700, bend: -0.25, opacity: o.hold ? 1 : sm(tw(s, 8.6, 0.3)) });
        if (born > 0) st += BE({ x: lerp(1440, 1640, eo(born)), y: FY, size: Math.max(8, 160 * (0.3 + 0.7 * back(born))), gen: 2, variant: 1, pose: "wave", side: 1, wv: s > 9.3 ? Math.sin(s * 8) : 0, expr: "happy", look: [-1, 0], opacity: Math.min(1, born * 3), lift: bump(s, 9.3, 0.4) * 22 }, s, 2);
        st += C(bx, 848, L.prog, { size: 40, kind: "day" }, 2.2) + C(bx, 178, L.brain, { size: 42 }, 3.2) + C(415, 56, L.fr, { size: 40 }, 5.4) + C(900, 150, L.food, { size: 42 }, 6.4) + C(1640, 520, L.child, { size: 40 }, 9.5);
        return { bg: sky(0), stage: st };
      },
    },
    // ------------------------------------------------------------------ 2
    {
      id: "storm", D: 7.6, still: 0.8, enter: { kind: "pan" },
      captions: [
        { at: 0, tr: "Fırtına gelince içgüdü “nöbet tut” der.", en: "When a storm comes, instinct says: stand guard." },
        { at: 3.4, tr: "Ama bu kovanda nöbet tutmak işe yaramaz.", en: "But in this hive, standing guard does nothing." },
      ],
      fact: "First storms (days 24-25, 33-37, 48-51): nobody studies, some stand guard for nothing, 208 of 245 attacks get through. 65 beings on day 33, 37 on day 60. Guarding does nothing in this hive.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "24.–51. gün", a: "245 saldırıdan 208’i geçti", b: "33. gün: 65 varlık  →  60. gün: 37" }, en: { day: "days 24–51", a: "208 of 245 attacks got through", b: "day 33: 65 beings  →  day 60: 37" } }, o.lang);
        const { P, C } = kit(s, o), m = o.hold ? 1 : sm(tw(s, 0.1, 1.5));
        // the clouds roll in, then the rain
        const c1 = o.hold ? 1 : eo(tw(s, 0.2, 2.0)), c2 = o.hold ? 1 : eo(tw(s, 0.4, 2.0));
        let st = cloud(s, lerp(2500, 520, c1) + s * 4, 120, 760, 1) + rain(s, 1100, 1800, 250, { amount: o.hold ? 1 : tw(s, 1.9, 1.2), seed: 2 }) + cloud(s, lerp(3300, 1380, c2) - s * 3, 130, 900, 2);
        st += T.hive({ x: 300, y: GY, w: 560, h: 380, opacity: 0.9 }) + floor(m);
        const xs = [640, 915, 1190, 1465, 1740], cfg = [{ hit: 3.9, gen: 1 }, { hit: null, gen: 2 }, { hit: 4.7, gen: 2 }, { hit: null, gen: 1 }, { hit: 5.5, gen: 2 }];
        let darts = "";
        cfg.forEach((c, i) => {
          const x = xs[i], done = c.hit != null && s >= c.hit, k = c.hit != null && !o.hold ? knock(s, c.hit, 1) : { tilt: done ? -5 : 0, dx: 0, sq: 0 };
          const tr = 1.9 + i * 0.22, up = o.hold ? 1 : tw(s, tr, 0.4), afraid = s > 0.9 || o.hold;
          // those not hit duck when one falls next to them
          const duck = c.hit == null && !o.hold ? bump(s, 3.9, 0.5) + bump(s, 4.7, 0.5) + bump(s, 5.5, 0.5) : 0;
          st += BE({ x: x + k.dx, y: FY, size: 165, gen: c.gen, pose: up > 0 ? "guard" : "stand", raise: back(up), side: 1, hurt: done, shieldBroken: done, expr: done ? "hurt" : afraid ? "worried" : "neutral", look: [0.4, afraid ? -1 : 0], tilt: k.tilt, squash: k.sq + duck * 1.2 + bump(s, tr - 0.12, 0.3) * 0.7 }, s, i + 10);
          if (c.hit != null) darts += strike(s, { x1: x + 120, y1: 270, x2: x + 50, y2: 596, w: 30, at: c.hit, result: "in", hold: o.hold });
        });
        st += darts;
        // what instinct says
        st += P(T.thought({ w: 210, h: 130, tail: [10, 100], inner: T.shield({ x: -30, y: 0, h: 88 }) + text(48, 30, "!", { size: 96, weight: 800 }) }), 890, 440, 1.3);
        st += C(50, 62, L.day, DAY, 0.7) + C(50, 150, L.a, { anchor: "start", size: 44, kind: "bad" }, 6.0) + C(50, 236, L.b, { anchor: "start", size: 40 }, 6.6);
        return { bg: sky(m), stage: st };
      },
    },
    // ------------------------------------------------------------------ 3
    {
      id: "secret", D: 7.6, still: 0.9, enter: { kind: "match", a: [915, FY], b: [470, FY], k: 220 / 165 },
      captions: [
        { at: 0, tr: "Oysa burada ders çalışan üç gün korunur.", en: "Yet here, a being that has studied\nis sheltered for three days." },
        { at: 4.5, tr: "Bunu onlara kimse söylemez.", en: "Nobody tells them." },
      ],
      fact: "In this hive a being that has studied is sheltered for three days (nine attacks in ten are kept out); guarding does nothing. Nobody tells the beings which.",
      parts(s, o = {}) {
        const L = pick({ tr: { l: "Nöbet tutan korunmaz", r: "Ders çalışan 3 gün korunur", n: "10 saldırıdan 9’u giremez" }, en: { l: "Guarding does not shelter", r: "Studying shelters for 3 days", n: "9 attacks in 10 are kept out" } }, o.lang);
        const { P, C } = kit(s, o), h1 = 0.95, h2 = 1.4, dm = [1440, FY, 360];
        let st = floor(1) + `<path d="M960 130V${r1(130 + 720 * (o.hold ? 1 : eo(tw(s, 0.45, 0.5))))}" stroke="${PAL.cream}" stroke-width="6" stroke-dasharray="6 22" stroke-linecap="round" opacity=".7"/>`;
        // left: the guard. Two attacks, both get through.
        const done = s >= h1, k1 = o.hold ? { tilt: 0, dx: 0, sq: 0 } : knock(s, h1, 1), k2 = o.hold ? { tilt: 0, dx: 0, sq: 0 } : knock(s, h2, -1);
        const seeR = !o.hold && s > 5.6 && s < 6.9;
        st += BE({ x: 470 + k1.dx + k2.dx, y: FY, size: 220, gen: 2, pose: "guard", side: 1, hurt: done, shieldBroken: done, expr: done ? "hurt" : "worried", look: [seeR ? 1 : 0.5, seeR ? 0 : -1], tilt: (k1.tilt + k2.tilt) * (o.hold ? 0 : 0.6), squash: k1.sq + k2.sq }, s, 20);
        st += strike(s, { x1: 700, y1: 190, x2: 536, y2: 528, w: 38, at: h1, result: "in", hold: o.hold }) + strike(s, { x1: 250, y1: 200, x2: 408, y2: 532, w: 38, at: h2, result: "in", hold: o.hold });
        st += P(T.mark(0, 0, 64, false), 800, 560, 1.65);
        // right: the one that has studied. Its shelter rises; two attacks spring off it.
        const rIn = o.hold ? 1 : tw(s, 1.9, 0.4), q1 = 3.2, q2 = 3.7, a = onDome(...dm, 128), b = onDome(...dm, 52);
        st += dome(s, dm[0], dm[1], dm[2], 2.2, { icon: true, flash: o.hold ? 0 : bump(s, q1, 0.3) + bump(s, q2, 0.3) }, o.hold);
        if (rIn > 0) st += BE({ x: 1440, y: FY, size: 220, gen: 2, pose: "study", expr: "neutral", look: [0, 1], opacity: Math.min(1, rIn * 2), lift: (1 - eo(rIn)) * 30, flip: o.hold ? 0 : tw(s, 6.0, 0.7) }, s, 21);
        st += strike(s, { x1: 1040, y1: 300, x2: a[0], y2: a[1], w: 36, at: q1, result: "out", hold: o.hold, c: dm }) + strike(s, { x1: 1800, y1: 290, x2: b[0], y2: b[1], w: 36, at: q2, result: "out", hold: o.hold, c: dm });
        st += P(T.mark(0, 0, 64, true), 1836, 500, 4.0);
        st += C(480, 66, L.l, { size: 46, kind: "bad" }, 1.75) + C(1440, 66, L.r, { size: 46, kind: "ok" }, 2.7);
        if (o.chips !== false) { for (let i = 0; i < 10; i++) st += P(T.attackIcon({ s: 50, kept: i < 9 }), 1440 + (i - 4.5) * 80, 160, 4.6 + i * 0.09, 0.25); st += C(1440, 248, L.n, { size: 40 }, 5.6); }
        return { bg: sky(1), stage: st };
      },
    },
    // ------------------------------------------------------------------ 4
    {
      id: "pelin", D: 9.4, still: 0.9, enter: { kind: "pan" },
      captions: [
        { at: 0, tr: "Pelin meraklıdır. Fırtınanın ortasında ders çalışır;\nkorunmak için değil, meraktan.", en: "Pelin is curious. Mid-storm it studies:\nnot for safety, out of curiosity." },
        { at: 5.8, tr: "Beş saldırı gelir, hiçbiri giremez.", en: "Five attacks come. Not one gets in." },
      ],
      fact: "Pelin, 2nd generation: studies on days 67, 69, 71 in the middle of a storm (days 68-75), for curiosity, not for safety. Attacked on days 68, 69, 71, 72, 73: five times, not one gets in.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "67.–73. gün", n: "5 saldırı: hiçbiri giremedi" }, en: { day: "days 67–73", n: "5 attacks: not one got in" } }, o.lang);
        const { P, C } = kit(s, o), dm = [860, FY, 380], sit = 2.0, gh = 4.3, hitT = [6.1, 6.6, 7.1, 7.6, 8.1];
        let st = rain(s, 520, 1500, 200, { seed: 4, n: 26 }) + cloud(s, 860, 100, 1100, 3) + floor(1);
        // two that stand guard: one already hurt, one is hit now
        const gk = o.hold ? { tilt: 0, dx: 0, sq: 0 } : knock(s, gh, 1), gdone = s >= gh;
        st += BE({ x: 110, y: FY, size: 122, gen: 1, pose: "guard", side: 1, hurt: true, shieldBroken: true, expr: "hurt" }, s, 30);
        st += BE({ x: 330 + gk.dx, y: FY + 4, size: 122, gen: 2, pose: "guard", side: 1, hurt: gdone, shieldBroken: gdone, expr: gdone ? "hurt" : "worried", look: [0, -1], tilt: gk.tilt * 0.6, squash: gk.sq }, s, 31);
        st += strike(s, { x1: 300, y1: 330, x2: 362, y2: 650, w: 26, at: gh, result: "in", hold: o.hold });
        // Pelin sits down with its book; the shelter rises around it and it does not know
        const studying = s >= sit || o.hold; let flash = 0; if (!o.hold) for (const h of hitT) flash += bump(s, h, 0.3);
        st += dome(s, dm[0], dm[1], dm[2], 2.6, { flash }, o.hold);
        const flip = o.hold ? 0 : tw(s, 3.5, 0.6) < 1 ? tw(s, 3.5, 0.6) : tw(s, 5.0, 0.6) < 1 ? tw(s, 5.0, 0.6) : tw(s, 7.3, 0.6);
        st += CA("pelin", { x: 860, y: FY, size: 235, pose: studying ? "study" : "carry", side: 1, expr: "curious", look: studying ? [0, 1] : [0.5, 0.4], labelSize: o.print ? 30 : 22, flip, squash: o.hold ? 0 : bump(s, sit - 0.15, 0.45) * 0.9 }, s, 32);
        const a = onDome(...dm, 122), b = onDome(...dm, 58);
        if (o.hold) st += T.attack({ x1: 490, y1: 230, x2: a[0], y2: a[1], p: 1, w: 36, result: "out" }) + T.attack({ x1: 1230, y1: 230, x2: b[0], y2: b[1], p: 1, w: 36, result: "out" });
        else hitT.forEach((h, i) => { st += i % 2 ? strike(s, { x1: 490, y1: 230, x2: a[0], y2: a[1], w: 36, at: h, result: "out", c: dm }) : strike(s, { x1: 1230, y1: 230, x2: b[0], y2: b[1], w: 36, at: h, result: "out", c: dm }); });
        // why it studies: it wants to know
        st += P(T.thought({ w: 250, h: 150, tail: [-190, 110], inner: T.question({ x: -58, y: 0, s: 86, rot: o.hold ? 0 : Math.sin(s * 2) * 6 }) + T.book({ x: 56, y: 2, w: 92 }) }), 1500, 400, 1.0);
        st += C(50, 62, L.day, DAY, 0.6);
        if (o.chips !== false) {
          const shown = o.hold ? 1 : sm(tw(s, 5.7, 0.3));
          for (let i = 0; i < 5; i++) { const on = o.hold || s >= hitT[i]; st += g(T.attackIcon({ s: 60, kept: true }), { x: 1440 + i * 92, y: 600, opacity: (on ? 1 : 0.25) * shown, scale: o.hold ? 1 : r1((1 + bump(s, hitT[i], 0.3) * 0.3) * 100) / 100 }); }
          st += C(1624, 700, L.n, { size: 40, kind: "ok" }, 8.3);
        }
        return { bg: sky(1), stage: st };
      },
    },
    // ------------------------------------------------------------------ 5
    {
      id: "alarm", D: 10.0, still: 0.84, enter: { kind: "match", a: [860, FY], b: [280, FY], k: 165 / 235 },
      captions: [
        { at: 0, tr: "Pelin her saldırıda alarm verir.", en: "Each time, Pelin raises an alarm." },
        { at: 3.0, tr: "Alarm, ne yaptığını bütün kovana anlatır.", en: "The alarm tells the whole hive what it had done." },
        { at: 6.4, tr: "Güneş duyar, her seferinde biraz daha inanır.", en: "Güneş hears, and believes a little more each time." },
      ],
      fact: "Each alarm tells the hive what Pelin had done (studied) and that the attack was kept out. Güneş: hurt on day 69, repairs itself on day 70, hears the alarms and believes a little more each time; day 77: studies for safety for the first time.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "68.–77. gün", a: "69. gün yaralandı, 70. gün kendini onardı", b: "77. gün: ilk kez korunmak için ders çalışır" }, en: { day: "days 68–77", a: "hurt on day 69, repaired itself on day 70", b: "day 77: studies for safety for the first time" } }, o.lang);
        const { P, C } = kit(s, o), pd = [280, FY, 262], hits = [1.0, 6.5, 7.3], fill = [5.1, 7.0, 7.8], tStudy = 8.5;
        const study = !o.hold && s >= tStudy, steps = o.hold ? 3 : fill.filter(f => s >= f).length;
        let st = rain(s, 180, 800, 180, { seed: 6, n: 18 }) + cloud(s, 420, 90, 800, 5) + floor(1);
        // the alarm: waves that travel out from Pelin
        if (o.hold) st += T.alarm({ x: 300, y: 640, r: 760, dir: 1, did: "book", kept: true, p: 0.95, bubble: false });
        else for (let j = 0; j < 16; j++) {
          const age = s - 1.1 - j * 0.62; if (age <= 0) continue; const rr = age * 300; if (rr > 800) continue;
          const an = 0.62, op = Math.min(1, rr / 90) * (1 - rr / 800) * 0.9;
          st += `<path d="M${r1(300 + rr * Math.cos(an))} ${r1(640 - rr * Math.sin(an))}A${r1(rr)} ${r1(rr)} 0 0 1 ${r1(300 + rr * Math.cos(an))} ${r1(640 + rr * Math.sin(an))}" fill="none" stroke="${PAL.cream}" stroke-width="22" stroke-linecap="round" opacity="${r1(op * 100) / 100}"/>`;
        }
        // Pelin, still at its book; each attack springs off
        let flash = 0; if (!o.hold) for (const h of hits) flash += bump(s, h, 0.3);
        st += T.shelter({ x: pd[0], y: pd[1], r: pd[2], flash }) + CA("pelin", { x: 280, y: FY, size: 165, pose: "study", expr: "curious", look: [0.4, 0.6], labelSize: o.print ? 42 : 27, flip: o.hold ? 0 : tw(s, 4.0, 0.6) }, s, 32);
        const pa = onDome(...pd, 62);
        if (!o.hold) for (const h of hits) st += strike(s, { x1: 640, y1: 170, x2: pa[0], y2: pa[1], w: 28, at: h, result: "out", c: pd });
        // Güneş: first it only stands there, then it listens, at last it sits down to study
        if (study) st += dome(s, 1420, FY, 470, tStudy + 0.2, {}, false);
        const hear = o.hold || s >= 4.3;
        st += CA("gunes", { x: 1420, y: FY, size: 250, pose: study ? "study" : hear ? "listen" : "stand", side: -1, patched: true, belief: study, expr: study ? "set" : steps > 1 ? "curious" : "worried", look: study ? [0, 1] : [-1, hear ? 0 : -0.5], labelSize: o.print ? 28 : 20, squash: o.hold ? 0 : bump(s, tStudy - 0.15, 0.45) * 0.9 + bump(s, 4.2, 0.3) * 0.5, tilt: hear && !study ? -4 : 0 }, s, 40);
        // the picture the alarm carries: what Pelin had done, and what became of the attack
        const cu = o.hold ? 1 : sm(tw(s, 3.1, 1.4));
        if (cu > 0) st += g(T.alarmPicture({ s: 319, did: "book", kept: true }), { x: lerp(420, 832, cu), y: 640 + (o.hold ? 0 : Math.sin(s * 2.6) * 7), scale: r1((lerp(0.2, 1, cu) * (1 + (o.hold ? 0 : (bump(s, 6.9, 0.35) + bump(s, 7.7, 0.35)) * 0.07))) * 1000) / 1000, opacity: Math.min(1, cu * 6) });
        // what Güneş believes: the card fills a little with every alarm
        let meter = T.beliefCard({ x: -150, y: 0, w: 86 });
        for (let i = 0; i < 5; i++) { const on = i < steps, sc = o.hold || !on ? 1 : 1 + bump(s, fill[i], 0.35) * 0.35; meter += g(`<rect x="-20" y="-30" width="40" height="60" rx="10" fill="${on ? PAL.ok : "none"}" stroke="${PAL.ink}" stroke-width="5"/>`, { x: -60 + i * 50, y: 0.01, scale: r1(sc * 100) / 100 }); }
        { const th = P(T.thought({ w: 480, h: 150, tail: [-30, 118], inner: meter }), 1440, 250, 4.7); st += study ? g(th, { opacity: r1((1 - sm(tw(s, tStudy + 0.1, 0.4))) * 100) / 100 }) : th; }
        st += C(50, 62, L.day, DAY, 0.6) + C(1870, 62, L.a, { anchor: "end", size: 38 }, 2.0) + (study ? C(1870, 142, L.b, { anchor: "end", size: 38, kind: "ok" }, tStudy + 0.5) : "");
        return { bg: sky(1), stage: st };
      },
    },
    // ------------------------------------------------------------------ 6
    {
      id: "line", D: 9.1, still: 0.82, enter: { kind: "match", a: [1420, FY], b: [128, FY], k: 116 / 250 },
      captions: [
        { at: 0, tr: "Bilgi çocuktan çocuğa geçer: on kuşak boyunca.", en: "The knowledge goes from child to child,\nthrough ten generations." },
        { at: 4.6, tr: "Yıldız hiç fırtına görmedi.\nYine de bilgiyi çocuğuna verdi.", en: "Yıldız never saw a storm.\nIt still handed the knowledge down." },
      ],
      fact: "The line: Güneş, Asya, Beren, another Pelin, Zuhal, Eser, Su, Yıldız, Sima, Nehir (generations 2 to 11). Yıldız, 9th generation, born day 307, died day 348: no storm in its whole life; it still handed the knowledge down.",
      parts(s, o = {}) {
        const L = pick({ tr: { head: "2. kuşaktan 11. kuşağa", y: "Yıldız (307.–348. gün): hayatında hiç fırtına yok", other: "başka bir Pelin" }, en: { head: "from the 2nd generation to the 11th", y: "Yıldız (days 307–348): no storm in its whole life", other: "another Pelin" } }, o.lang);
        const { C } = kit(s, o), yi = 7;
        if (o.finale) return { bg: "", stage: finale(o, L) };
        const X = i => 128 + i * 185;
        // when each hand-over starts (k: from being k to k+1), and how long it takes
        const h0 = [0.9, 1.5, 2.1, 2.7, 3.3, 3.9, 4.75, 7.0, 7.75], hd = [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.65, 0.65, 0.65];
        let at = 0; if (o.hold) at = 7; else for (let k = 0; k < 9; k++) at += sm(tw(s, h0[k], hd[k]));
        const arr = i => i === 0 ? -9 : h0[i - 1] + hd[i - 1];
        // the storm leaves, the sun stands over Yıldız, the storm comes back over Nehir
        const m = o.hold ? 0 : 0.3 + 0.7 * (1 - sm(tw(s, 0, 0.6))) - 0.3 * sm(tw(s, 1.2, 3.4)) + 0.55 * sm(tw(s, 7.3, 1.6));
        const gone = o.hold ? 0 : sm(tw(s, 1.6, 3.2)), back2 = o.hold ? 1 : eo(tw(s, 7.2, 1.5)), sunU = o.hold ? 1 : sm(tw(s, 4.3, 1.0)) * (1 - 0.5 * sm(tw(s, 7.6, 1.2)));
        let st = rain(s, 120 - 620 * gone, 420 - 620 * gone, 370, { seed: 10, n: 8, amount: 1 - gone }) + cloud(s, 250 - 620 * gone, 300, 400, 9);
        st += rain(s, lerp(2300, 1730, back2), lerp(2480, 1910, back2), 395, { seed: 12, n: 6, amount: back2 }) + cloud(s, lerp(2380, 1810, back2), 330, o.hold ? 250 : 320, 11);
        if (sunU > 0) st += sunAt(s, X(yi), 300 + (1 - sunU) * 30, 56, r1(sunU * 100) / 100);
        st += floor(m) + `<ellipse cx="${X(yi)}" cy="${FY + 2}" rx="120" ry="24" fill="${PAL.cream}" opacity="${r1(0.55 * sunU * 100) / 100}"/>`;
        T.LINE.forEach((who, i) => {
          const big = i === yi, size = big ? 150 : 116, lit = o.hold ? (at >= i - 0.05 ? 1 : 0) : sm(tw(s, arr(i) - 0.12, 0.3)), top = FY - size * 1.36 - (T.CAST[who].ornament ? size * 0.32 : 0);
          const giving = !o.hold && i < 9 && s >= h0[i] - 0.1 && s < h0[i] + hd[i] + 0.15, gotIt = o.hold ? lit > 0 : s >= arr(i);
          st += CA(who, { x: X(i), y: FY, size, belief: gotIt, labelSize: big ? 27 : 30, expr: big ? "calm" : lit > 0.5 && !o.hold && s < arr(i) + 1.2 ? "happy" : "neutral", look: [giving || i < 9 ? 0.6 : 0, 0], pose: (o.hold ? Math.floor(at) === i && i < 9 : giving) ? "give" : "stand", giveCard: false, opacity: r1(lerp(0.45, 1, lit) * 100) / 100, lift: o.hold ? 0 : bump(s, arr(i), 0.35) * 16 }, s, 50 + i);
          if (i < 9) { const nt = FY - (i + 1 === yi ? 150 : 116) * 1.36 - (T.CAST[T.LINE[i + 1]].ornament ? 30 : 0); st += T.arrow({ x1: X(i) + 30, y1: Math.min(top, 640) - 6, x2: X(i + 1) - 34, y2: Math.min(nt, 640) - 8, bend: -0.42, w: 6, head: 16, dash: "3 12", opacity: r1(lerp(0.3, 1, o.hold ? (at >= i + 1 ? 1 : 0) : sm(tw(s, h0[i], hd[i]))) * 100) / 100 }); }
        });
        // the card itself, from hand to hand
        const k = Math.min(8, Math.floor(at)), f = at >= 9 ? 1 : at - k, cy = i => i === yi ? 500 : 560;
        st += T.beliefCard({ x: lerp(X(k), X(k + 1), f), y: lerp(cy(k), cy(k + 1), f) - Math.sin(f * Math.PI) * 50 + (o.hold ? 0 : Math.sin(s * 3) * 4), w: 74, glow: true });
        st += text(X(3), FY + 88, L.other, { size: 28, weight: 700, fill: PAL.cream, opacity: o.hold ? 1 : r1(sm(tw(s, arr(3) - 0.1, 0.4)) * 100) / 100 });
        st += C(50, 62, L.head, DAY, 0.5) + C(1230, 150, L.y, { size: 42 }, 5.5);
        return { bg: sky(m), stage: st };
      },
    },
    // ------------------------------------------------------------------ 7
    {
      id: "nehir", D: 9.9, still: 0.93, enter: { kind: "match", a: [1793, FY], b: [860, FY], k: 235 / 116 },
      captions: [
        { at: 0, tr: "Nehir 11. kuşaktandır.\nDaha hiç saldırıya uğramamıştır.", en: "Nehir is from the 11th generation.\nIt has never been attacked." },
        { at: 4.4, tr: "İlk fırtınasında doğruca ders çalışır.\nİlk saldırı gelir, giremez.", en: "In its first storm it goes straight to study.\nThe first attack does not get in." },
      ],
      fact: "Nehir, 11th generation, born day 349. Day 361: the first storm of its life begins. Day 362: never attacked, it goes straight to study; the first attack of its life comes that day and does not get in. 13 attacks in its life: first 10 kept out, last three got through.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "361.–362. gün", n0: "hayatı boyunca 13 saldırı", n1: "ilk 10’u giremedi", n2: "son 3’ü geçti" }, en: { day: "days 361–362", n0: "13 attacks in its life", n1: "the first 10 were kept out", n2: "the last 3 got through" } }, o.lang);
        const { P, C } = kit(s, o), sit = 4.6, hit = 6.3, dm = [860, FY, 405];
        const m = o.hold ? 1 : lerp(0.55, 1, sm(tw(s, 0.1, 1.5))), cin = o.hold ? 1 : eo(tw(s, 0.1, 1.9)), study = o.hold || s >= sit;
        let st = rain(s, 520, 1560, 210, { seed: 14, n: 26, amount: o.hold ? 1 : tw(s, 1.5, 1.2) }) + cloud(s, lerp(2500, 900, cin), 100, 1150, 13) + floor(m);
        st += T.shelter({ x: 170, y: FY, r: 165 }) + BE({ x: 170, y: FY, size: 120, gen: 10, pose: "study", belief: true, look: [0, 1], flip: o.hold ? 0 : tw(s, 3.2, 0.6) }, s, 60);
        st += dome(s, dm[0], dm[1], dm[2], sit + 0.3, { flash: o.hold ? 0 : bump(s, hit, 0.3) }, o.hold);
        const lookUp = !o.hold && s > 0.6 && s < 2.4;
        st += CA("nehir", { x: 860, y: FY, size: 235, pose: study ? "study" : "carry", side: 1, belief: true, expr: study ? "calm" : "set", look: [0, study ? 1 : lookUp ? -1 : -0.2], labelSize: 22, squash: o.hold ? 0 : bump(s, sit - 0.15, 0.45) * 0.9, flip: o.hold ? 0 : tw(s, 8.0, 0.6) }, s, 61);
        const b = onDome(...dm, 58);
        st += strike(s, { x1: 1240, y1: 230, x2: b[0], y2: b[1], w: 36, at: hit, result: "out", hold: o.hold, c: dm });
        // what it holds, though it never had to find out
        st += P(T.thought({ w: 210, h: 190, tail: [150, 140], inner: T.beliefCard({ w: 104 }) }), 330, 330, 2.5);
        st += C(50, 62, L.day, DAY, 0.7);
        if (o.chips !== false) {
          st += C(1890, 520, L.n0, { size: 38, anchor: "end" }, 6.9);
          for (let i = 0; i < 13; i++) st += P(T.attackIcon({ s: 36, kept: i < 10 }), 1306 + i * 46.5, 600, 7.1 + i * 0.055, 0.25);
          st += C(1890, 682, L.n1, { size: 38, anchor: "end", kind: "ok" }, 7.9) + C(1890, 752, L.n2, { size: 38, anchor: "end", kind: "bad" }, 8.4);
        }
        return { bg: sky(m), stage: st };
      },
    },
    // ================================================================== what came after the first story
    // ------------------------------------------------------------------ 8
    {
      id: "lie", D: 9.4, still: 0.97, enter: { kind: "fade" },
      captions: [
        { at: 0, tr: "Başka bir kovan. Nil’e gizlice bir yalan yerleştirilir:\n“Ders çalışmak dinlendirir.”", en: "Another hive. A lie is quietly put into Nil:\n“Studying rests you.”" },
        { at: 5.7, tr: "Aynı gün çocuğu Elif doğar. Yalan ona da geçer.", en: "That day its child Elif is born, with the lie." },
      ],
      fact: "Hive 3003 of the study of evolve-7 (arm whole), docs/EVOLVE7.md, 'A parent and a child'; lived again and checked. Day 105: Nil (4th generation) is made to believe that studying takes its tiredness away (the world of the experiment does this to a being now and then; nobody tells it) and on the same day has a child, Elif, who is born with the lie. 6 beings are alive that day.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "başka bir kovan · 105. gün", lie: "yalan: “ders çalışmak dinlendirir”", who: "bunu deney yapar; Nil’e kimse söylemez", n: "kovanda 6 varlık var" }, en: { day: "another hive · day 105", lie: "the lie: “studying rests you”", who: "the experiment does this; nobody tells Nil", n: "6 beings in the hive" } }, o.lang);
        const { C } = kit(s, o), t0 = 1.3, t1 = 3.1, tb = 6.0, tg = 6.8, tg1 = 8.0, nx = 760, ex = 1330;
        const fall = o.hold ? 0.45 : sm(tw(s, t0, t1 - t0)), got = o.hold || s >= t1, born = o.hold ? 1 : tw(s, tb, 0.6), give = o.hold ? 1 : sm(tw(s, tg, tg1 - tg)), got2 = o.hold || s >= tg1;
        let st = sunAt(s, 1760, 140, 50, 0.9) + T.hive({ x: 250, y: GY, w: 420, h: 280, opacity: 0.9 }) + floor(0);
        // the lie comes down on a dotted line, out of nowhere: nothing in the hive sends it
        if (o.hold || (s >= t0 && !got)) st += `<path d="M${nx} 30V${r1(50 + 330 * fall)}" stroke="${PAL.lieInk}" stroke-width="6" stroke-dasharray="4 16" stroke-linecap="round" opacity=".7"/>` + g(T.lieCard({ w: 120, rot: o.hold ? 0 : Math.sin(s * 3) * 5 }), { x: nx, y: 110 + 330 * fall, opacity: o.hold ? 1 : Math.min(1, tw(s, t0, 0.3) * 3) });
        st += CA("nil", { x: nx, y: FY, size: 235, lie: got, expr: got && !o.hold && s < t1 + 1.3 ? "surprised" : "neutral", look: [born > 0 ? 0.8 : 0, got ? 0 : -0.9], labelSize: 22, squash: o.hold ? 0 : bump(s, t1, 0.35) * 0.9 + bump(s, tb - 0.3, 0.4) * 0.8 }, s, 90);
        // Elif is born, and the lie goes over to it as every belief does
        const rays = o.hold ? 0.5 : 0.7 * sm(tw(s, tb, 0.4)) * (1 - 0.6 * sm(tw(s, tb + 1.2, 1.2)));
        for (let i = 0; i < 8; i++) { const an = i / 8 * Math.PI * 2 + (o.hold ? 0 : s * 0.25); st += `<path d="M${r1(ex + Math.cos(an) * 150)} ${r1(690 + Math.sin(an) * 150)}L${r1(ex + Math.cos(an) * 185)} ${r1(690 + Math.sin(an) * 185)}" stroke="${PAL.cream}" stroke-width="8" stroke-linecap="round" opacity="${r1(rays * 100) / 100}"/>`; }
        if (born > 0) st += T.arrow({ x1: nx + 150, y1: 590, x2: ex - 130, y2: 610, bend: -0.25, color: PAL.lieInk, dash: "4 16", w: 7, opacity: o.hold ? 1 : sm(tw(s, tg - 0.2, 0.3)) * (1 - sm(tw(s, tg1, 0.5))) });
        if (born > 0) st += CA("elif", { x: ex, y: FY, size: Math.max(8, 160 * (0.3 + 0.7 * back(born))), lie: got2, expr: "happy", look: [-1, -0.4], labelSize: 30, opacity: Math.min(1, born * 3), lift: o.hold ? 0 : bump(s, tg1, 0.4) * 18 }, s, 91);
        if (!o.hold && s >= tg && s < tg1 + 0.3) st += g(T.lieCard({ w: 90, rot: -6 + give * 12 }), { x: lerp(nx + 130, ex - 30, give), y: lerp(600, 660, give) - Math.sin(give * Math.PI) * 90, scale: r1(Math.max(0.05, 1 - 0.85 * tw(s, tg1, 0.3)) * 100) / 100 });
        st += C(50, 62, L.day, DAY, 0.5) + C(250, 470, L.n, { size: 36 }, 0.9) + C(1610, 250, L.lie, { anchor: "end", size: 42 }, 2.0) + C(1610, 334, L.who, { anchor: "end", size: 38 }, 3.5);
        return { bg: sky(0), stage: st };
      },
    },
    // ------------------------------------------------------------------ 9
    {
      id: "doubt", D: 15.1, still: 0.98, enter: { kind: "match", a: [760, FY], b: [470, FY], k: 210 / 235 },
      captions: [
        { at: 0, tr: "İkisi de yoruldukça ders çalışır. Yorgunluk geçmez.", en: "Both study when tired. The tiredness does not pass." },
        { at: 3.7, tr: "Nil kendine bakar, kendisinin olmayan inancı bulup atar.", en: "Nil looks at itself, finds the belief\nthat is not its own, and throws it out." },
        { at: 8.8, tr: "Elif bulamaz: yalanla doğmuştur.\nVerilen bütün inançları bırakır, baştan başlar.", en: "Elif finds nothing: it was born with the lie.\nIt drops all it was given, and begins again." },
      ],
      fact: "Hive 3003 (docs/EVOLVE7.md, 'A parent and a child'; lived again and checked). Nil studies on days 107-111, its tiredness (a number the program keeps, 0 to 1) rising from 0.3 to 1; day 112 it looks at itself, finds the belief that is not its own and throws it out; days 113-114 it rests. Elif studies on days 108-111 and 114; day 115 it looks at itself, finds nothing foreign (it was born with the lie), puts aside what it was given and begins again; day 116 it rests. The diary's 'I am tired' words that number; nothing is felt. (The study of 200 fresh hives is told in the summary, not in the film.)",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "107.–116. gün", num: "yorgunluk: programın tuttuğu bir sayı", t: "yorgunluk", d1: "112. gün", d2: "115. gün" }, en: { day: "days 107–116", num: "tiredness: a number the program keeps", t: "tiredness", d1: "day 112", d2: "day 115" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, nx = 470, ex = 1450, tN = 3.9, tOut = 5.6, tNr = 7.0, tE = 9.0, tDrop = 10.9, tNew = 11.8, tEr = 12.7;
        let st = sunAt(s, 1760, 140, 50, 0.9) + floor(0);
        const tired = (x, v, t0) => P(text(0, -40, L.t, { size: 40, weight: 800, stroke: PAL.cream, strokeW: 8 }) + T.meter({ v, w: 210, h: 46 }), x, 600, t0, 0.3);
        // Nil: studies and grows more tired; looks; throws the foreign belief out; rests
        const nLook = H0 || s >= tN, nRest = H0 || s >= tNr, vN = H0 ? 0.3 : s < tNr ? lerp(0.3, 1, tw(s, 0.3, 3.2)) : lerp(1, 0.3, sm(tw(s, tNr + 0.2, 1.4)));
        st += CA("nil", { x: nx, y: FY, size: 210, lie: !H0 && s < tOut, pose: nRest ? "sleep" : nLook ? "stand" : "study", expr: nRest ? "asleep" : nLook ? "curious" : "worried", look: nLook ? [1, 0] : [0, 1], labelSize: 24, flip: H0 ? 0 : tw(s % 1.6, 0.6, 0.6), squash: H0 ? 0 : bump(s, tN, 0.35) * 0.7 }, s, 90);
        st += tired(nx - 250, vN, 0.5);
        if (nLook) st += P(mirror("nil", s, o), nx + 240, 640, tN, 0.35);
        {
          // what Nil sees of itself: what it found out (its own) and what was put into it (not its own)
          const fly = H0 ? 1 : sm(tw(s, tOut, 0.8)), ring = H0 ? 0 : sm(tw(s, tN + 1.0, 0.3)) * (1 - fly);
          let inner = T.beliefCard({ x: -82, w: 112 });
          if (fly < 1) inner += g(T.lieCard({ w: 112 }), { x: 82 + 300 * fly, y: 0.01 + 250 * fly * fly - 60 * Math.sin(fly * Math.PI), rot: fly * 140, opacity: 1 - fly }) + `<circle cx="82" cy="0" r="84" fill="none" stroke="${PAL.bad}" stroke-width="8" stroke-dasharray="14 10" opacity="${r1(ring * 100) / 100}"/>`;
          st += P(T.thought({ w: 400, h: 200, tail: [-40, 140], inner }), nx + 50, 214, tN + 0.5) + C(nx + 50, 70, L.d1, { size: 36, kind: "day" }, tN + 0.3);
        }
        // Elif: studies and grows more tired; looks and finds nothing foreign; puts all aside and begins again; rests
        const eLook = H0 || s >= tE, eRest = H0 || s >= tEr, vE = H0 ? 0.65 : s < tEr ? lerp(0.3, 1, tw(s, 0.6, 3.2)) : lerp(1, 0.65, sm(tw(s, tEr + 0.2, 1.2)));
        st += CA("elif", { x: ex, y: FY, size: 210, lie: !H0 && s < tDrop, pose: eRest ? "sleep" : eLook ? "stand" : "study", expr: eRest ? "asleep" : eLook ? "curious" : "worried", look: eLook ? [-1, 0] : [0, 1], labelSize: 24, flip: H0 ? 0 : tw((s + 0.5) % 1.6, 0.6, 0.6), squash: H0 ? 0 : bump(s, tE, 0.35) * 0.7 + bump(s, tNew, 0.4) * 0.8 }, s, 91);
        st += tired(ex + 250, vE, 0.8);
        if (eLook) st += P(mirror("elif", s, o, 1), ex - 240, 640, tE, 0.35);
        {
          // what Elif sees: everything looks like its own. All of it falls; a blank card is left to begin with
          const fall = H0 ? 1 : sm(tw(s, tDrop, 0.8)), blank = H0 ? 1 : back(tw(s, tNew, 0.4));
          let inner = "";
          if (fall < 1) inner += g(T.beliefCard({ x: -82, w: 112 }) + T.lieCard({ x: 82, w: 112, plain: true }), { y: 0.01 + 240 * fall * fall, opacity: 1 - fall }) + (H0 || s < tDrop ? text(0, 36, "?", { size: 100, weight: 800, fill: PAL.bad, stroke: PAL.cream, strokeW: 8, opacity: r1(sm(tw(s, tE + 1.0, 0.3)) * 100) / 100 }) : "");
          if (H0 || s >= tNew) inner += g(`<rect x="-56" y="-58" width="112" height="116" rx="16" fill="#fff" stroke="${PAL.ink}" stroke-width="6" stroke-dasharray="12 9"/><path d="M0 26V-2M0 -2q-16 -14 -22 2q14 8 22 -2zM0 -2q16 -14 22 2q-14 8 -22 -2z" fill="#9fd98a" stroke="${PAL.ink}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>`, { scale: r1(Math.max(0.05, blank) * 100) / 100 });
          st += P(T.thought({ w: 400, h: 200, tail: [40, 140], inner }), ex - 50, 214, tE + 0.5) + C(ex - 50, 70, L.d2, { size: 36, kind: "day" }, tE + 0.3);
        }
        st += C(50, 62, L.day, DAY, 0.4) + C(960, 404, L.num, { size: 36 }, 1.2);
        return { bg: sky(0), stage: st };
      },
    },
    // ------------------------------------------------------------------ 10
    {
      id: "tan", D: 9.8, still: 0.97, enter: { kind: "pan" },
      captions: [
        { at: 0, tr: "Üçüncü bir kovan. Büyük bir açlıktan sonra Tan sayar:\nnöbet tutan 11 varlığın 11’i de sağ.", en: "A third hive. After a great hunger Tan counts:\nof 11 that stood guard, all 11 are alive." },
        { at: 6.1, tr: "Ölmeden önce gençlere anlatır: “nöbet tutun.”", en: "Before it dies it tells the young: “stand guard.”" },
      ],
      fact: "Hive 6045 of the study of evolve-8 (arm tellers, the world that changes), docs/MEMORY.md, 'From mouth to mouth'; lived again and checked. The first great hunger, days 91-114. Day 115, Tan (4th generation): alive are 10 of 11 who stored food, 6 of 7 who studied, 11 of 11 who stood guard (leaving out who died of old age or in a storm); what it takes from it: stand guard. Day 129: Tan gathers the young, five listen, among them a Su. Day 143: Tan dies of old age. Day 179, its last day: that Su gathers the young, ten listen, among them İpek. What gets a hive through is different from hive to hive: here it is standing guard.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "üçüncü kovan · 115. gün", h: "91.–114. gün: büyük açlık", here: "burada nöbet tutmak işe yarıyor", rows: ["yiyecek biriktiren", "ders çalışan", "nöbet tutan"], alive: "sağ kalan", d2: "129. gün: Tan gençleri toplar", d3: "143. gün: Tan yaşlılıktan ölür", d4: "179. gün: Su da anlatır; dinleyenlerden biri İpek" }, en: { day: "a third hive · day 115", h: "days 91–114: the great hunger", here: "here standing guard does help", rows: ["stored food", "studied", "stood guard"], alive: "alive", d2: "day 129: Tan gathers the young", d3: "day 143: Tan dies of old age", d4: "day 179: Su tells too; İpek is among the listeners" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, tB = 6.1, tell = H0 || s >= tB, gone = H0 ? 1 : sm(tw(s, 8.3, 0.8));
        let st = floor(0.15);
        // the count Tan takes after the hunger: who had done what in the red evenings, and who is alive
        if (!tell || s < tB + 0.5) {
          const rows = [[T.jar({ s: 64 }), 11, 10], [T.book({ w: 70 }), 7, 6], [T.shield({ h: 70 }), 11, 11]];
          let inner = `<rect x="-420" y="-210" width="840" height="420" rx="40" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="6"/>`;
          rows.forEach(([icon, n, a], i) => {
            const y = -120 + i * 120, t0 = 1.2 + i * 0.9, best = i === 2;
            let row = (best ? `<rect x="-404" y="${y - 56}" width="808" height="112" rx="28" fill="${PAL.mid}" opacity=".55"/>` : "") + g(icon, { x: -340, y }) + text(-285, y - 10, L.rows[i], { size: 36, weight: 700, anchor: "start" });
            for (let k = 0; k < n; k++) row += `<circle cx="${-270 + k * 39}" cy="${y + 26}" r="15" fill="${k < a ? PAL.ok : "none"}" stroke="${PAL.ink}" stroke-width="4"${k < a ? "" : ` stroke-dasharray="6 5"`}/>`;
            row += text(376, y + 22, a + " / " + n, { size: 60, weight: 800, anchor: "end" });
            inner += H0 ? row : g(row, { opacity: r1(sm(tw(s, t0, 0.4)) * 100) / 100 });
          });
          st += g(P(inner, 1180, 400, 0.7, 0.4), { opacity: tell ? r1((1 - tw(s, tB, 0.4)) * 100) / 100 : 1 });
        }
        st += CA("tan", { x: 420, y: FY, size: 230, pose: tell ? "give" : "stand", giveCard: false, side: 1, expr: tell ? "happy" : "set", look: [1, tell ? 0 : -0.6], labelSize: 22, opacity: r1(lerp(1, 0.35, gone) * 100) / 100 }, s, 92);
        if (tell) {
          // the young gather; what Tan tells is a small picture: stand guard
          st += g(P(T.speech({ w: 250, h: 150, dir: -1, inner: T.shield({ x: -40, y: 0, h: 100 }) + text(52, 36, "!", { size: 110, weight: 800 }) }), 660, 370, tB + 0.3), { opacity: r1(lerp(1, 0.35, gone) * 100) / 100 });
          [870, 1075, 1290, 1505, 1710].forEach((x, i) => {
            const su = i === 2, t0 = tB + 0.2 + i * 0.12, y0 = FY + (i % 2) * 6, o2 = { x: 0, y: 0, size: su ? 180 : 150, pose: su && (H0 || s >= 8.9) ? "give" : "listen", giveCard: false, side: su && (H0 || s >= 8.9) ? 1 : -1, look: [su && (H0 || s >= 8.9) ? 1 : -1, 0], expr: "curious", labelSize: 30 };
            st += P(su ? CA("su4", o2, s, 93) : BE(Object.assign(o2, { gen: 5, variant: i / 4 }), s, 94 + i), x, y0, t0, 0.35);
          });
          st += P(T.speech({ w: 150, h: 96, dir: 1, inner: T.shield({ x: 0, y: 0, h: 62 }) }), 1410, 440, 8.9);
        }
        st += C(50, 62, L.day, DAY, 0.5) + C(50, 150, L.h, { anchor: "start", size: 38 }, 0.8) + C(50, 236, L.here, { anchor: "start", size: 38, kind: "ok" }, 4.2);
        if (tell) st += C(1870, 62, L.d2, { anchor: "end", size: 36 }, tB + 0.4) + C(1870, 138, L.d3, { anchor: "end", size: 36 }, 8.1) + C(1870, 214, L.d4, { anchor: "end", size: 36 }, 8.8);
        return { bg: sky(0.15), stage: st };
      },
    },
    // ------------------------------------------------------------------ 11
    {
      id: "ipek", D: 8.6, still: 0.96, enter: { kind: "pan" },
      captions: [
        { at: 0, tr: "Gökyüzü kızarır: açlık geri geliyor.\nÖncekini gören kimse kalmadı.", en: "The sky turns red: the hunger is coming back.\nNobody alive has seen one." },
        { at: 5.3, tr: "İpek’e anlatılmıştı. Nöbet tutar, sağ kalır.", en: "İpek was told. It stands guard, and lives." },
      ],
      fact: "Hive 6045 (docs/MEMORY.md, 'From mouth to mouth'; lived again and checked). Day 210: the evenings turn red, the sign of the hunger; nobody who lived through the last one is alive. İpek (7th generation), who has never lived it and was told 'stand guard', sets its mind on standing guard. Day 241, after the second hunger: alive are 14 of 14 who stood guard; İpek is one of them.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "210. gün", none: "bir önceki açlığı gören: 0", told: "ona anlatıldı", ok: "241. gün: nöbet tutan 14 varlığın 14’ü sağ" }, en: { day: "day 210", none: "alive who saw the last hunger: 0", told: "it was told", ok: "day 241: of 14 that stood guard, 14 are alive" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, u = H0 ? 1 : sm(tw(s, 0.2, 2.2)), tG = 5.9, guard = H0 || s >= tG;
        let st = g(T.sun({ r: 70 }), { x: 1500, y: 700 + 60 * u, opacity: 0.85 }) + T.hive({ x: 250, y: GY, w: 420, h: 280, opacity: 0.9 }) + floor(0.35 * u);
        [[1240, 6, 0.2], [1420, 7, 0.7], [1600, 6, 0.4], [1780, 8, 0.9]].forEach(([x, gen, v], i) => { const up = H0 ? 1 : tw(s, tG + 0.25 + i * 0.15, 0.4); st += BE({ x, y: FY + (i % 2) * 5, size: 124, gen, variant: v, pose: up > 0 ? "guard" : "stand", raise: back(up), side: 1, expr: guard ? "set" : u > 0.4 ? "worried" : "neutral", look: [0, guard ? 0 : -1] }, s, 100 + i); });
        const up = H0 ? 1 : tw(s, tG, 0.4);
        st += CA("ipek", { x: 820, y: FY, size: 235, pose: up > 0 ? "guard" : "stand", raise: back(up), side: 1, expr: guard ? "set" : u > 0.4 ? "worried" : "neutral", look: [guard ? 0.4 : 0, guard ? 0 : -1], labelSize: 22, squash: H0 ? 0 : bump(s, tG - 0.12, 0.3) * 0.7 }, s, 99);
        // what it holds is not its own day: it was told
        st += P(T.thought({ w: 300, h: 170, tail: [120, 130], inner: T.speech({ x: 0, y: -8, w: 170, h: 104, dir: -1, inner: T.shield({ x: 0, y: 0, h: 70 }) }) }), 560, 330, 3.4) + C(560, 208, L.told, { size: 34 }, 3.8);
        st += C(50, 62, L.day, DAY, 0.5) + C(1870, 62, L.none, { anchor: "end", size: 38 }, 2.6) + C(1870, 146, L.ok, { anchor: "end", size: 38, kind: "ok" }, 7.0);
        return { bg: redSky(u), stage: st };
      },
    },
    // ------------------------------------------------------------------ 12
    {
      id: "changed", D: 10.7, still: 0.97, enter: { kind: "pan" },
      captions: [
        { at: 0, tr: "Sonra dünya değişir, kimse bilmez.\nNöbet tutan 12 varlıktan yalnızca 1’i sağ kalır.", en: "Then the world changes, and nobody knows.\nOf 12 that stood guard, only 1 stays alive." },
        { at: 5.6, tr: "Asya şans eseri yiyecek biriktirmeyi dener.\nYeni hikâye ondan çıkar.", en: "By chance Asya tries storing food instead.\nThe new story comes from it." },
      ],
      fact: "Hive 6045 (docs/MEMORY.md, 'From mouth to mouth'; lived again and checked). Day 335: the evenings turn red; the world has changed (storing food helps now) and nobody knows. Emir was told 'stand guard' and does; another Asya (11th generation) was told the same and tries storing food all the same: by chance (the beings mostly set their minds on what they believe, not always). Day 366: alive are 1 of 1 who stored food, 1 of 12 who stood guard; of the 20 who saw the hunger begin, Asya and Emir are the two who are alive. Asya takes from it: store food. Day 511, after the fourth hunger: alive are 23 of 23 who stored food. (The study of 300 fresh hives is told in the summary, not in the film.)",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "335. gün", bad: "366. gün: nöbet tutan 12 varlıktan 1’i sağ", other: "Asya (başka biri)", one: "yiyecek biriktiren 1 varlıktan 1’i sağ", ok: "511. gün: yiyecek biriktiren 23 varlığın 23’ü sağ" }, en: { day: "day 335", bad: "day 366: of 12 that stood guard, 1 is alive", other: "Asya (another one)", one: "of 1 that stored food, 1 is alive", ok: "day 511: of 23 that stored food, 23 are alive" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, tF = 2.6, tA = 5.6, ax = 1640;
        let st = g(T.sun({ r: 70 }), { x: 1400, y: 760, opacity: 0.85 }) + floor(0.35), fr = "";
        // twelve stand guard as they were told. It no longer helps: eleven are gone, Emir is left
        for (let i = 0; i < 12; i++) {
          const em = i === 7, front = i % 2 === 1, x = 100 + i * 100, f = em ? 0 : H0 ? 1 : sm(tw(s, tF + (i * 5 % 12) * 0.13, 0.5)), o2 = { x, y: front ? FY + 42 : FY - 4, size: em ? 138 : front ? 124 : 112, pose: "guard", side: 1, hurt: f > 0.3, shieldBroken: f > 0.3, expr: f > 0.3 ? "hurt" : "set", look: [0.3, 0], opacity: r1(lerp(1, 0.25, f) * 100) / 100, labelSize: 0 };
          const one = em ? CA("emir", Object.assign(o2, { label: false }), s, 110 + i) : BE(Object.assign(o2, { gen: 9 + i % 3, variant: (i * 3 % 7) / 7 }), s, 110 + i);
          if (front) fr += one; else st += one;
        }
        st += fr + P(chip(0, 0, T.CAST.emir.name, { size: o.print ? 52 : 40 }), 800, 556, 0.8);
        // Asya was told the same and stores food all the same
        const found = H0 || s >= tA + 2.0;
        st += CA("asya11", { x: ax, y: FY, size: 215, name: L.other, pose: "give", reach: 1, giveCard: false, side: -1, expr: found ? "happy" : "set", look: [-1, 0], labelSize: 19, lift: H0 ? 0 : bump(s, tA + 2.0, 0.4) * 18 }, s, 125) + T.jar({ x: ax - 186, y: 618, s: 96 });
        st += P(T.thought({ w: 380, h: 170, tail: [60, 128], inner: T.speech({ x: -100, y: -6, w: 130, h: 92, dir: -1, inner: T.shield({ x: 0, y: 0, h: 60 }) }) + T.arrow({ x1: -16, y1: 0, x2: 44, y2: 0, w: 8, head: 18 }) + T.jar({ x: 110, y: 0, s: 84 }) }), ax - 110, 350, tA + 0.2);
        if (found) st += P(T.mark(0, 0, 44, true), ax + 70, 270, tA + 2.0);
        st += C(50, 62, L.day, DAY, 0.5) + C(50, 150, L.bad, { anchor: "start", size: 38, kind: "bad" }, 4.3) + C(1870, 150, L.one, { anchor: "end", size: 36, kind: "ok" }, tA + 2.3) + C(50, 234, L.ok, { anchor: "start", size: 38, kind: "ok" }, 8.2);
        return { bg: redSky(1), stage: st };
      },
    },
    // ------------------------------------------------------------------ 13
    {
      id: "talk", D: 8.5, still: 0.97, enter: { kind: "rise" },
      captions: [
        { at: 0, tr: "Bir kovan, sahibinin bilgisayarında yaşayabilir.", en: "A hive can live on its owner’s own computer." },
        { at: 3.9, tr: "Sahibi sorar, varlık neyi neden yaptığını söyler.\n(Örnek bir yazışma.)", en: "The owner asks; a being says why it did it.\n(A made-up example.)" },
      ],
      fact: "docs/TALK.md: one hive lives on its owner's computer; the owner can call a being by its name and ask it why. Its sentences are made from its own record by written rules, in Turkish (no language model speaks for it); 'I was tired' names a need the program measures, nothing says that it is felt. The chat drawn here is made up, as the caption says: no real owner's chat is shown, and the name in it is only an example.",
      parts(s, o = {}) {
        const L = pick({ tr: { pc: "sahibinin bilgisayarı", hive: "kovan", ex: "ÖRNEK", q: ["Defne, bugün neden", "dinlendin?"], a: ["Yorgundum.", "O yüzden dinlendim."], rec: "kendi kaydından söyler", num: "“yorgundum” = ölçülen bir sayı", lang: "" }, en: { pc: "the owner’s computer", hive: "the hive", ex: "EXAMPLE", q: ["Defne, why did you", "rest today?"], a: ["I was tired.", "So I rested."], rec: "it speaks from its own record", num: "“tired” = a measured number", lang: "they answer in Turkish" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, tQ = 4.1, tA = 5.4;
        let st = T.screen({ x: 100, y: 352, w: 588, h: 360, inner: world(s, o, 0.6) });
        st += T.person({ x: 1650, y: 800, s: 330 });
        let chat = "";
        if (H0 || s >= tQ) chat += P(T.bubble({ x: 0, y: 0, lines: L.q, side: 1, size: 42 }), 478, 118, tQ, 0.3);
        if (H0 || s >= tA) chat += P(T.bubble({ x: 0, y: 0, lines: L.a, side: -1, size: 42 }) + T.being({ x: 40, y: -10, size: 64, gen: 6, expr: "calm", badge: false, halo: false }), 24, 370, tA, 0.3);
        if (!H0 && s >= tQ + 0.5 && s < tA) chat += [0, 1, 2].map(i => `<circle cx="${60 + i * 36}" cy="${330 - bump((s * 2 + i * 0.25) % 1, 0, 0.6) * 12}" r="10" fill="#9aa7ad"/>`).join("");
        st += T.phone({ x: 770, y: 150, w: 500, h: 590, inner: `<path d="M0 84H500V18A18 18 0 0 0 482 0H18A18 18 0 0 0 0 18Z" fill="${PAL.teal}"/>` + T.hiveIcon({ x: 52, y: 42, s: 44 }) + text(92, 58, L.hive, { size: 42, weight: 800, anchor: "start", fill: PAL.cream }) + chat });
        st += C(394, 270, L.pc, { size: 40, kind: "day" }, 0.8) + P(chip(0, 0, L.ex, { size: o.print ? 60 : 42, kind: "bad", weight: 800, pad: 0.8 }), 1276, 112, tQ - 0.1) + C(1896, 230, L.rec, { anchor: "end", size: 38 }, 6.2) + C(1896, 310, L.num, { anchor: "end", size: 38 }, 6.7) + (L.lang ? C(1896, 390, L.lang, { anchor: "end", size: 38 }, 7.1) : "");
        return { bg: ROOM, stage: st };
      },
    },
    // ------------------------------------------------------------------ 14
    {
      id: "back", D: 9.9, still: 0.97, enter: { kind: "match", a: [394, 532], b: [394, 532], k: 1 },
      captions: [
        { at: 0, tr: "Silinse de geri gelir: küçük, kilitli bir dosyadan\naynı hayatı baştan yaşar.", en: "Deleted, it comes back: from one small locked file\nit lives the very same life again." },
        { at: 6.3, tr: "Başka bilgisayarda da. Kilidi yalnız sahibi açar.", en: "On another computer too. Only its owner has the key." },
      ],
      fact: "docs/AGAIN.md: the file does not hold the hive, it holds what a hive is lived by (some 150 KB; the hive itself is 5 to 9 MB), and out of that the hive lives its whole life again, to the last digit. Six hives lived a year each (two with some 1,580 deeds of a played owner) and came out the same on every day on two other arithmetics: not one of 6,352 marks failed. On Linux a hive that had lived 64 days on a Mac is brought back from its file. The key is seven words that the program draws; only the owner has them.",
      parts(s, o = {}) {
        const L = pick({ tr: { del: "silindi", file: "küçük, kilitli dosya", key: "anahtar: 7 kelime, yalnızca sahibinde", other: "başka bir bilgisayar", same: "son basamağına kadar aynı", tried: "denendi: 6 kovan, birer yıl; her gün aynı çıktı" }, en: { del: "deleted", file: "a small locked file", key: "the key: 7 words, only the owner has them", other: "another computer", same: "the same to the last digit", tried: "tried: 6 hives, a year each; the same on every day" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, tD = 1.0, tF = 1.9, tK = 2.8, tO = 3.8, tB = 4.2;
        const off = H0 ? 1 : sm(tw(s, tD, 0.6)), open = H0 || s >= tO, grow = H0 ? 1 : sm(tw(s, tB, 1.4)), kin = H0 ? 1 : sm(tw(s, tK + 0.3, 0.6));
        let st = T.screen({ x: 100, y: 352, w: 588, h: 360, inner: g(world(s, o, 0.6), { opacity: 1 - 0.92 * off }) });
        st += T.screen({ x: 1232, y: 352, w: 588, h: 360, bg: "#1d2a44", inner: g(world(s, o, 0.6), { opacity: grow }) });
        st += P(T.fileLock({ s: 190, open }), 960, 500, tF) + T.arrow({ x1: 1075, y1: 500, x2: 1185, y2: 500, w: 9, head: 22, opacity: H0 ? 1 : sm(tw(s, tO + 0.1, 0.3)) });
        // the owner's key comes to the lock
        if (H0 || s >= tK) st += g(T.key({ s: 130, rot: H0 ? 90 : lerp(0, 90, kin) }), { x: lerp(960, 960, kin), y: lerp(170, 330, kin), opacity: H0 ? 1 : Math.min(1, tw(s, tK, 0.3) * 3) });
        st += C(394, 270, L.del, { size: 44, kind: "bad" }, tD + 0.2) + C(960, 660, L.file, { size: 36 }, tF + 0.3) + C(1526, 270, L.other, { size: 40, kind: "day" }, tB + 0.3) + P(T.mark(0, 0, 40, true), 1850, 330, 5.6) + C(1526, 848, L.same, { size: 36, kind: "ok" }, 5.6) + C(960, 110, L.key, { size: 36 }, 6.6) + C(394, 848, L.tried, { size: 32 }, 7.6);
        return { bg: ROOM, stage: st };
      },
    },
    // ------------------------------------------------------------------ 15
    {
      id: "riddles", D: 14.3, still: 0.97, enter: { kind: "pan" },
      captions: [
        { at: 0, tr: "Geceleri bilmece çözerek\nküçük programlar yazmayı öğrenir.", en: "At night it learns to write small programs,\nby solving riddles." },
        { at: 4.5, tr: "4 9 2 → 9,   7 3 → 7.   Arada ne oldu?", en: "4 9 2 gives 9,  7 3 gives 7.  What happens in between?" },
        { at: 8.3, tr: "“Sırala, ters çevir, ilkini al.”", en: "“Put in order, turn round, take the first.”" },
        { at: 11.5, tr: "Sahibi de bilmece sorabilir.", en: "Its owner can ask riddles too." },
      ],
      fact: "docs/CODE.md: at night the hive's leader learns to find small programs by riddles (this went in, that came out: what lies between?), 354 of them; more than 400 million programs are looked at in a bench night. 'The largest number' is one of the riddles and `x order turn first` (put them in order, turn them round, take the first) stands in the book of each of the three bench hives; it was run on 4 9 2 and on 7 3. An owner can ask riddles too (60 tried: 46 answered rightly, 7 wrongly, for 7 nothing at once). What a night finds changes no day of the living hive until its owner says yes (CODE.md, 'What else was asked'; docs/BETTER.md: sentences are tried at night on copies of the hive, and only the owner's yes brings one into the hive that lives).",
      parts(s, o = {}) {
        const L = pick({ tr: { n: "bir gecede 400 milyondan çok deneme", w: ["sırala", "ters çevir", "ilkini al"], yes: "evet", own: "sahibi “evet” demeden hiçbir buluş kovana girmez" }, en: { n: "more than 400 million tries in a night", w: ["put in order", "turn round", "take the first"], yes: "yes", own: "no find enters the hive before its owner says yes" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, tS = 8.1, tO = 11.3, solved = H0 || s >= tS;
        let st = T.moon({ x: 300, y: 150, r: 64 }) + T.hive({ x: 230, y: GY, w: 380, h: 250, opacity: 0.9 }) + floor(1);
        st += text(300, 500, "z", { size: 46, weight: 800, fill: PAL.cream, opacity: 0.8 }) + text(340, 456 + (H0 ? 0 : Math.sin(s * 2) * 4), "z", { size: 60, weight: 800, fill: PAL.cream, opacity: 0.8 });
        st += BE({ x: 560, y: FY, size: 170, gen: 9, pose: "study", expr: solved ? "happy" : "curious", look: [0, 1], flip: H0 ? 0 : tw(s % 1.8, 0.7, 0.6) }, s, 130);
        // the board: two rows of a riddle, and what was found for the step between
        let bd = `<rect x="-400" y="-300" width="800" height="600" rx="36" fill="${PAL.paper}" stroke="${PAL.ink}" stroke-width="7"/>`;
        [[[4, 9, 2], [9]], [[7, 3], [7]]].forEach(([a, b], i) => {
          const y = -196 + i * 124, pulse = H0 || solved ? 1 : 1 + 0.12 * bump((s + i * 0.3) % 1.2, 0.2, 0.5) * (s > 4.5 ? 1 : 0.4);
          bd += P(T.tiles({ nums: a, s: 92 }) + T.arrow({ x1: 172, y1: 0, x2: 226, y2: 0, w: 9, head: 20 }) + g(T.question({ s: 92, answered: solved }), { x: 292, y: 0.01, scale: r1(pulse * 100) / 100 }) + T.arrow({ x1: 358, y1: 0, x2: 412, y2: 0, w: 9, head: 20 }) + T.tiles({ x: 492, nums: b, s: 92, fill: PAL.gold }), -220, y, 1.0 + i * 0.7);
        });
        if (!solved) bd += text(0, 220, "?", { size: 260, weight: 800, fill: PAL.mid, opacity: r1((0.5 + 0.3 * Math.sin(s * 2.4)) * sm(tw(s, 2.4, 0.5)) * 100) / 100 });
        const ws = o.lang === "en" ? 36 : 44, ww = L.w.map(w => T.textW(w, ws) + ws * 1.1), all = ww[0] + ww[1] + ww[2] + 48; let wx = -all / 2;
        L.w.forEach((w, i) => { bd += P(chip(0, 0, w, { size: ws, kind: "ok" }), wx + ww[i] / 2, 78, tS + i * 0.55); wx += ww[i] + 24; });
        // the found program at work on the first row: 4 9 2, put in order, turned round, its first
        const steps = [[4, 9, 2], [2, 4, 9], [9, 4, 2], [9]], k = H0 ? 3 : s < tS + 0.2 ? 0 : Math.min(3, 1 + Math.floor((s - tS - 0.2) / 0.55));
        if (solved) steps.forEach((row, i) => { if (i <= k) bd += g(T.tiles({ nums: row, s: 54, fill: i === 3 ? PAL.gold : PAL.cream }), { x: [-266, -43, 180, 341][i], y: 206, scale: H0 ? 1 : r1((1 + bump(s, tS + 0.2 + Math.max(0, i - 1) * 0.55, 0.3) * 0.15) * 100) / 100 }) + (i > 0 ? T.arrow({ x1: [0, -172, 51, 274][i], y1: 206, x2: [0, -140, 83, 306][i], y2: 206, w: 6, head: 12 }) : ""); });
        st += g(bd, { x: 1090, y: 410 });
        // the owner: may ask a riddle of their own, and says yes before anything found comes into the living hive
        if (H0 || s >= tO) {
          st += P(T.person({ s: 250 }), 1740, 800, tO, 0.35) + P(T.speech({ w: 230, h: 110, dir: 1, inner: T.tiles({ x: -44, nums: [5, 1], s: 54 }) + text(66, 24, "→ ?", { size: 52, weight: 800 }) }), 1700, 440, tO + 0.5);
          st += P(T.speech({ w: 210, h: 96, dir: 1, inner: text(-26, 20, L.yes, { size: 54, weight: 800 }) + T.mark(66, 0, 26, true) }), 1700, 270, tO + 1.3);
          st += T.arrow({ x1: 700, y1: 760, x2: 420, y2: 760, w: 9, head: 22, dash: "6 16", opacity: H0 ? 1 : sm(tw(s, tO + 1.6, 0.4)) }) + C(600, 848, L.own, { size: 36 }, tO + 1.5);
        }
        st += C(350, 300, L.n, { size: 32 }, 2.6);
        return { bg: night(s), stage: st };
      },
    },
    // ------------------------------------------------------------------ 16
    {
      id: "machine", D: 5.3, still: 0.95, enter: { kind: "rise" },
      captions: [
        { at: 0, tr: "Bilgisayarının ne zaman sakin olduğunu bilir;\nişini o saatlerde yapar.", en: "It knows when its computer is calm,\nand does its work in those hours." },
      ],
      fact: "docs/MACHINE.md: the hive's house reads five numbers of the machine a minute, says beforehand what each hour will be, and works in the hours that are expected to be calm; it sees how busy the machine is, and not who sits at it. On recorded series of eight servers its work fell into the quietest third of the hours of a day in 85 of 100 hours, where fixed nights came to 75. The bars drawn here are a drawing, not a record.",
      parts(s, o = {}) {
        const L = pick({ tr: { a: "8 sunucunun kaydında denendi:", a2: "çalıştığı 100 saatin 85’i, günün en sakin saatlerindeydi", b: "kimin oturduğunu görmez: yalnızca sayılar", day: "bir gün", busy: "yoğun", calm: "sakin: kovan çalışır" }, en: { a: "tried on the records of 8 servers:", a2: "85 of 100 of its working hours were among the day’s calmest", b: "it does not see who sits there: numbers only", day: "one day", busy: "busy", calm: "calm: the hive works" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold;
        // one day of a computer, hour by hour: how busy it is (a drawing)
        let inner = "";
        for (let i = 0; i < 24; i++) {
          const v = i >= 8 && i <= 18 ? 0.55 + 0.4 * hash(i + 40) : i >= 19 && i <= 22 ? 0.3 + 0.25 * hash(i + 40) : 0.08 + 0.12 * hash(i + 40), calm = v < 0.24, x = 34 + i * 26.5, h = 250 * v, on = H0 ? 1 : tw(s, 0.5 + i * 0.05, 0.3);
          inner += `<rect x="${r1(x)}" y="${r1(330 - h * on)}" width="19" height="${r1(h * on)}" rx="5" fill="${calm ? PAL.mid : "#e0735f"}"/>`;
          if (calm) inner += g(T.hiveIcon({ s: 24 }), { x: x + 9.5, y: 330 - h - 22 - (H0 ? 0 : bump((s * 1.4 + i * 0.13) % 1, 0.2, 0.5) * 5), opacity: H0 ? 1 : r1(sm(tw(s, 1.8 + i * 0.06, 0.3)) * 100) / 100 });
        }
        inner += `<path d="M26 334H680" stroke="${PAL.cream}" stroke-width="4" stroke-linecap="round"/>` + g(T.moon({ r: 16 }), { x: 60, y: 44 }) + g(T.sun({ r: 14 }), { x: 390, y: 44 }) + g(T.moon({ r: 16 }), { x: 640, y: 44 });
        let st = T.screen({ x: 170, y: 300, w: 700, h: 380, inner });
        st += T.hive({ x: 1450, y: 800, w: 400, h: 270 }) + BE({ x: 1210, y: FY - 5, size: 130, gen: 12, pose: "study", look: [0, 1], halo: false, flip: H0 ? 0 : tw(s % 1.8, 0.7, 0.6) }, s, 140);
        st += C(960, 66, L.a, { size: 38 }, 1.3) + C(960, 140, L.a2, { size: 38 }, 1.5) + C(1440, 330, L.calm, { size: 38, kind: "ok" }, 0.9) + C(1440, 410, L.b, { size: 36 }, 2.4);
        return { bg: ROOM, stage: st };
      },
    },
    // ------------------------------------------------------------------ 17
    {
      id: "notworked", D: 11.2, still: 0.4, enter: { kind: "rise" },
      captions: [
        { at: 0, tr: "Tutmayanlar da oldu: kendi kelimelerini ve kendi\nbilmecelerini üretmek, öğrenilmiş bir “sezgi”.", en: "Some things did not work: making words and riddles\nof its own, a learned “sense”." },
        { at: 6.3, tr: "Çözdüklerinin çoğu aramaktan gelir;\nöğrendiği, buna %15–27 ekler.", en: "Most of what it solves comes from searching;\nlearning adds 15 to 27%." },
      ],
      fact: "docs/CODE.md. Riddles of the hive's own making: in twelve exams at equal effort not one riddle more ('What was tried last, and not built', with its numbers in data/benches/). Words of the hive's own making: 3.5 riddles more in one hive and none in the other two, so they were left out ('A language that grows'). A learned sense of where to look: a search led by it solved 32 of 48 riddles, today's search 33 ('Thinking back from the answer'). What is learned: in an exam of 117 riddles with the same effort one who has learned nothing solves 61 and 62, the hive with its book 71 and 71; in the three bench hives the book is worth 15, 27 and 15 % more than nothing, where a fifth had been asked for.",
      parts(s, o = {}) {
        const L = pick({
          tr: { t1: "Denendi, tutmadı", c: [["kendi bilmeceleri", "12 sınavda bir bilmece", "bile fazla değil"], ["kendi kelimeleri", "bir kovanda 3,5 bilmece fazla,", "öbür ikisinde hiç"], ["öğrenilmiş “sezgi”", "48 bilmecede sezgiyle 32,", "sezgisiz 33"]], t2: "117 bilmecelik bir sınav", s2: "aynı emekle, bir kovanda", r: ["hiç öğrenmemiş", "kovan, kitabıyla"], v: ["61–62", "71"], big: "üç kovanda: %15, %27, %15 daha çok", s3: "çoğu aramaktan gelir; öğrenilen, sarı parçadır" },
          en: { t1: "Tried, and did not work", c: [["its own riddles", "twelve exams,", "not one riddle more"], ["words of its own", "3.5 riddles more in one hive,", "none in the other two"], ["a learned “sense”", "on 48 riddles: 32 with it,", "33 without"]], t2: "An exam of 117 riddles", s2: "with the same effort, in one hive", r: ["learned nothing", "the hive, with its book"], v: ["61–62", "71"], big: "in three hives: 15%, 27%, 15% more", s3: "most comes from searching; what is learned is the yellow part" },
        }, o.lang);
        const { P } = kit(s, o), H0 = o.hold, E = H0 ? (o.second ? 1 : 0) : sm(tw(s, 6.15, 0.55)), paper = `<rect width="${W}" height="${H}" fill="${PAL.paper}"/>`;
        // first sheet: three things that were tried and brought nothing
        let A = text(960, 110, L.t1, { size: 72, weight: 800 });
        const icons = [
          g(T.tiles({ nums: [2, 5], s: 62 }), { x: -50, y: -4, rot: -6 }) + T.question({ x: 68, y: 6, s: 70, rot: 8 }),
          chip(0, 0, "abc", { size: 58, kind: "ok", weight: 800 }),
          `<circle r="58" fill="${PAL.cream}" stroke="${PAL.ink}" stroke-width="6"/><path d="M0 -40L14 0L0 40L-14 0Z" fill="${PAL.gold}" stroke="${PAL.ink}" stroke-width="4" stroke-linejoin="round" transform="rotate(${H0 ? 30 : r1(30 + Math.sin(s * 2.2) * 40)})"/><circle r="6" fill="${PAL.ink}"/>`,
        ];
        L.c.forEach((c, i) => {
          const card = `<rect x="-280" y="-260" width="560" height="520" rx="36" fill="#fff" stroke="${PAL.ink}" stroke-width="6"/>` + g(icons[i], { y: -120, scale: 1.5 }) + text(0, 42, c[0], { size: 56, weight: 800 }) + text(0, 130, c[1], { size: 36, weight: 600 }) + text(0, 180, c[2], { size: 36, weight: 600 });
          A += P(card, 360 + i * 600, 510, 0.5 + i * 0.5, 0.35) + P(T.mark(0, 0, 56, false), 360 + i * 600 + 250, 270, 1.9 + i * 1.1, 0.3);
        });
        // second sheet: how much of an exam is searching, and how much is what was learned
        let B = text(960, 110, L.t2, { size: 72, weight: 800 }) + text(960, 176, L.s2, { size: 42, weight: 600 });
        const x0 = 560, full = 1170, sc = full / 117, grow = H0 ? 1 : eo(tw(s, 7.0, 0.9)), grow2 = H0 ? 1 : eo(tw(s, 8.0, 0.7));
        [[61.5, 0], [71, 61.5]].forEach(([v, base], i) => {
          const y = 320 + i * 150;
          B += `<rect x="${x0}" y="${y - 44}" width="${full}" height="88" rx="16" fill="none" stroke="${PAL.ink}" stroke-width="4" stroke-dasharray="10 9" opacity=".5"/>` + text(x0 - 26, y + 14, L.r[i], { size: 40, weight: 700, anchor: "end" });
          B += `<rect x="${x0}" y="${y - 44}" width="${r1((i ? 61.5 : v) * sc * grow)}" height="88" rx="16" fill="${PAL.mid}" stroke="${PAL.ink}" stroke-width="5"/>`;
          if (i && grow2 > 0) B += `<rect x="${r1(x0 + base * sc)}" y="${y - 44}" width="${r1((v - base) * sc * grow2)}" height="88" rx="10" fill="${PAL.gold}" stroke="${PAL.ink}" stroke-width="5"/>`;
          B += P(text(0, 0, L.v[i], { size: 56, weight: 800, anchor: "start" }), x0 + v * sc + 24, y + 20, i ? 8.6 : 7.7, 0.3);
        });
        B += text(x0 + full, 566, "117", { size: 40, weight: 700, anchor: "end", opacity: 0.7 }) + P(text(0, 0, L.big, { size: 76, weight: 800, fill: PAL.ok }), 960, 690, 9.0) + P(text(0, 0, L.s3, { size: 44, weight: 600 }), 960, 770, 9.6);
        const stage = paper + (E < 1 ? g(A, { x: -W * E }) : "") + (E > 0 ? g(B, { x: W * (1 - E) + 0.01 }) : "");
        return { bg: paper, stage };
      },
    },
    // ------------------------------------------------------------------ 18
    {
      id: "end", D: 10.2, still: 1, enter: { kind: "match", a: [960, 540], b: [960, 396], k: 0.51, still: true },
      captions: [
        { at: 0, tr: "Canlı değiller, hiçbir şey hissetmezler.\n“Yorgunluk” yalnızca bir sayıdır.", en: "They are not alive and feel nothing.\n“Tiredness” is only a number." },
        { at: 5.5, tr: "Hikâye burada bitiyor. Nasıl çalıştığı burada:\ngithub.com/myaslioglu/tesseract", en: "The story ends here. How it works:\ngithub.com/myaslioglu/tesseract" },
      ],
      fact: "The beings are programs in a simulation: not alive, feel nothing; where a diary or a being says 'I am tired' it words a number that the program keeps ('Nothing here is conscious, or is said to be', in every report). The world was built so that there is something to learn. Nothing is promised of what comes next. Repository github.com/myaslioglu/tesseract, all rights reserved. Author: Muhsin Murat Yaşlıoğlu, Istanbul University, School of Business.",
      parts(s, o = {}) {
        const L = pick({ tr: { a: "program", b: "canlı değil", c: "kurulmuş bir dünya", d: "“yorgunum” = bir sayı", au: "Muhsin Murat Yaşlıoğlu · İstanbul Üniversitesi İşletme Fakültesi", lic: "Tüm hakları saklıdır" }, en: { a: "a program", b: "not alive", c: "a built world", d: "“tired” = a number", au: "Muhsin Murat Yaşlıoğlu · Istanbul University, School of Business", lic: "All rights reserved" } }, o.lang);
        const { P, C } = kit(s, o), H0 = o.hold, E = H0 ? 1 : sm(tw(s, 5.2, 0.7)), grid = H0 ? 1 : sm(tw(s, 2.6, 1.2));
        let A = "";
        if (E < 1 || o.first) {
          // the world on the computer that runs it; the lines it is built on come up
          let lines = ""; for (let x = 70; x < 980; x += 70) lines += `M${x} 0V600`; for (let y = 70; y < 600; y += 70) lines += `M0 ${y}H980`;
          let inner = world(s, o, 1) + `<path d="${lines}" stroke="${PAL.ink}" stroke-width="2.5" opacity="${r1(0.38 * grid * 100) / 100}"/>`;
          inner += `<rect x="820" width="160" height="600" fill="${PAL.ink}" opacity=".92"/>` + [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => { const u = H0 ? 1 : eo(tw(s, 0.5 + i * 0.24, 0.3)); return u <= 0 ? "" : `<rect x="${838 + (i % 3) * 12}" y="${40 + i * 54}" width="${r1([90, 60, 110, 70, 96, 50, 100, 80, 64, 104][i] * u)}" height="16" rx="8" fill="${[PAL.gold, PAL.mid, PAL.cream][i % 3]}"/>`; }).join("");
          A = ROOM + T.screen({ x: 470, y: 96, w: 980, h: 600, inner });
          if (o.chips !== false) A += C(210, 300, L.a, { size: 54, kind: "day" }, 0.8) + T.arrow({ x1: 330, y1: 330, x2: 640, y2: 440, bend: 0.2, w: 8, opacity: H0 ? 1 : sm(tw(s, 1.1, 0.35)) }) + C(1700, 300, L.b, { size: 54, kind: "day" }, 1.8) + C(1700, 420, L.d, { size: 38 }, 2.6) + C(1700, 520, L.c, { size: 42 }, 3.4);
          if (o.first) return { bg: ROOM, stage: A };
        }
        // the last picture: all who were named, and where everything is. It stands still to the end
        let B = sky(0) + sunAt(s, 1760, 140, 50, 0.9) + floor(0);
        B += text(960, 250, "Tesseract", { size: 190, weight: 800, stroke: PAL.cream, strokeW: 16 });
        const e2 = H0 ? 1 : sm(tw(s, 6.6, 0.4)), e3 = H0 ? 1 : sm(tw(s, 6.9, 0.4));
        B += P(chip(0, 0, "github.com/myaslioglu/tesseract", { size: 66, kind: "day", weight: 800 }), 960, 400, 6.1, 0.3) + text(960, 500, L.au, { size: 38, weight: 700, opacity: e2 }) + text(960, 548, "DOI 10.5281/zenodo.23831806 · " + L.lic, { size: 32, weight: 600, opacity: e3 });
        ["pelin", "gunes", "yildiz", "nehir", "nil", "elif", "tan", "ipek", "asya11"].forEach((who, i) => {
          const wave = i % 2 === 0;
          B += CA(who, { x: 176 + i * 196, y: FY + (i % 2) * 6, size: 118, pose: wave ? "wave" : "stand", wv: H0 ? 0 : Math.sin(s * 7 + i), side: i < 5 ? 1 : -1, expr: "happy", labelSize: 30, look: [i < 4 ? 0.6 : i > 4 ? -0.6 : 0, 0], lift: H0 || wave ? 0 : bump((s + i * 0.3) % 2.4, 1.0, 0.4) * 12 }, s, 150 + i);
        });
        return { bg: E < 1 ? ROOM : sky(0), stage: (E < 1 ? A : "") + g(B, { opacity: r1(E * 100) / 100 }) };
      },
    },
  ];

  // The line of ten as one picture for paper (the summary's fifth picture): two rows of five, large, the card going along them.
  // Drawn for the viewBox "0 0 1920 890".
  function finale(o, L) {
    const yi = 7, R1 = 350, R2 = 790, P1 = i => [250 + (i % 5) * 355, i < 5 ? R1 : R2], size = 180;
    let st = T.sky({ w: W, h: 890 }) + `<rect y="${R1 - 16}" width="${W}" height="112" fill="${PAL.groundCalm}"/><rect y="${R2 - 16}" width="${W}" height="120" fill="${PAL.groundCalm}"/>`;
    st += T.stormCloud({ x: 70, y: 40, w: 250, rain: true }) + T.stormCloud({ x: 1800, y: 478, w: 230, rain: false });
    st += g(T.sun({ r: 110 }), { x: 960, y: R2 - 140, opacity: 0.55 });
    // from the end of the first row to the start of the second
    st += `<path d="M${1670 + 118} ${R1 - 110}Q1900 ${R1 - 100} 1890 ${R1 + 60}Q1880 465 1700 465H190Q90 465 96 ${R2 - 190}" fill="none" stroke="${PAL.ink}" stroke-width="8" stroke-linecap="round" stroke-dasharray="4 15"/><path d="M78 ${R2 - 212}L97 ${R2 - 186}L120 ${R2 - 210}" fill="none" stroke="${PAL.ink}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>`;
    T.LINE.forEach((who, i) => {
      const [x, y] = P1(i), last = i === 9;
      if (i === yi) st += `<ellipse cx="${x}" cy="${y + 2}" rx="160" ry="26" fill="${PAL.cream}" opacity=".6"/>`;
      if (last) { const dr = 225, an = 62 * Math.PI / 180; st += T.shelter({ x, y, r: dr, color: PAL.ink }) + T.attack({ x1: x + 215, y1: y - 330, x2: x + dr * Math.cos(an), y2: y - dr * Math.sin(an), w: 30, result: "out" }); }
      st += T.cast(who, { x, y, size, name: i === 3 ? L.other : T.CAST[who].name, belief: true, labelSize: 30, expr: i === yi ? "calm" : "neutral", look: [last ? 0 : 0.6, last ? 1 : 0], pose: last ? "study" : "give", giveCard: false });
      if (!last && i !== 4) st += T.arrow({ x1: x + 122, y1: y - 215, x2: x + 232, y2: y - 215, bend: -0.35, w: 8, head: 20, dash: "4 15" }) + T.beliefCard({ x: x + 178, y: y - 282, w: 70 });
    });
    st += T.beliefCard({ x: 1838, y: R1 - 120, w: 70 });
    return st;
  }

  // start and end of every scene, from its seconds
  for (const sc of SCENES) if (sc.pace) { const own = sc.parts, k = sc.pace; sc.parts = function (s, o) { return own.call(this, s * k, o); }; sc.D = sc.D / k; for (const c of sc.captions) c.at = c.at / k; }
  let clock = 0; for (const sc of SCENES) { sc.start = r1(clock); clock += sc.D; sc.end = r1(clock); sc.draw = function (t, o = {}) { const p = this.parts((t == null ? this.still : t) * this.D, o); return p.bg + p.stage; }; }
  const SECONDS = r1(clock);

  // ---------- the film: one frame for one second ----------
  const TD = 0.5; // a transition's length, at the start of the scene that comes in
  function picture(sec, o = {}) {
    const s0 = clamp(sec, 0, SECONDS - 1e-6), i = SCENES.findIndex(x => s0 >= x.start && s0 < x.end), sc = SCENES[i], s = s0 - sc.start, b = sc.parts(s, o), tr = sc.enter;
    if (!tr || i === 0 || s >= TD) return b.bg + b.stage;
    const prev = SCENES[i - 1], a = prev.parts(prev.D + s, o), e = s / TD, E = sm(e), op = v => r1(v * 100) / 100;
    if (tr.kind === "pan") return a.bg + `<g opacity="${op(E)}">${b.bg}</g>` + g(a.stage, { x: -W * E - 0.01 }) + g(b.stage, { x: W * (1 - E) + 0.01 });   // the camera travels along the ground
    if (tr.kind === "fade") return a.bg + a.stage + `<g opacity="${op(E)}">${b.bg}${b.stage}</g>`;                                                                // what was there goes, what comes is there
    if (tr.kind === "rise") return a.bg + a.stage + g(b.bg + b.stage, { y: H * (1 - eo(e)) + 0.01 });                                                      // a sheet of paper comes up
    // match: the camera moves in or out on something both scenes share
    const ks = Math.pow(tr.k, E), px = lerp(tr.a[0], tr.b[0], E), py = lerp(tr.a[1], tr.b[1], E), ki = tr.still ? 1 : ks / tr.k;   // still: what comes in does not move
    const oa = 1 - sm(tw(e, 0.45, 0.55)), ob = sm(tw(e, 0.05, 0.6));
    return a.bg + `<g opacity="${op(E)}">${b.bg}</g>` +
      `<g transform="translate(${r1(px - ks * tr.a[0])} ${r1(py - ks * tr.a[1])}) scale(${ks.toFixed(4)})" opacity="${op(oa)}">${a.stage}</g>` +
      `<g transform="translate(${tr.still ? 0 : r1(px - ki * tr.b[0])} ${tr.still ? 0 : r1(py - ki * tr.b[1])}) scale(${ki.toFixed(4)})" opacity="${op(ob)}">${b.stage}</g>`;
  }
  // the caption band: its own dark strip under the picture, large cream letters (74 px type: capitals 44 px high on 1080)
  const CAP = { y: 900, size: 74, gap: 82, fade: 0.2 };
  function caption(sec, lang) {
    const s0 = clamp(sec, 0, SECONDS - 1e-6), i = SCENES.findIndex(x => s0 >= x.start && s0 < x.end), sc = SCENES[i], s = s0 - sc.start;
    let k = 0; sc.captions.forEach((c, j) => { if (s >= c.at) k = j; });
    const c = sc.captions[k], until = k + 1 < sc.captions.length ? sc.captions[k + 1].at : sc.D, first = i === 0 && k === 0, last = i === SCENES.length - 1 && k === sc.captions.length - 1;
    const op = Math.min(first ? 1 : tw(s, c.at, CAP.fade), last ? 1 : tw(until - s, 0, 0.14)), lines = String(c[lang] || c.tr).split("\n"), mid = CAP.y + (H - CAP.y) / 2 + CAP.size * 0.3;
    return `<rect y="${CAP.y}" width="${W}" height="${H - CAP.y}" fill="${PAL.ink}"/><rect y="${CAP.y}" width="${W}" height="5" fill="${PAL.gold}"/>` +
      `<g opacity="${r1(sm(op) * 100) / 100}">${lines.map((ln, j) => text(W / 2, mid + (j - (lines.length - 1) / 2) * CAP.gap, ln, { size: CAP.size, weight: 700, fill: PAL.cream })).join("")}</g>`;
  }
  const frame = (sec, o = {}) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}">${picture(sec, o)}${caption(sec, o.lang || "tr")}</svg>`;

  const svg = (scene, t, o = {}) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${o.crop ? 880 : H}" ${o.attrs || ""}>${scene.draw(t == null ? scene.still : t, Object.assign({ hold: true }, o))}</svg>`;
  const FILM = { W, H, SCENES, SECONDS, svg, frame, picture, caption, byId: id => SCENES.find(s => s.id === id) };
  if (typeof module !== "undefined" && module.exports) module.exports = FILM; else root.FILM = FILM;
})(typeof window !== "undefined" ? window : globalThis);
