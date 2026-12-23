// Tesseract film: the scenes, animated. Each entry: D (its seconds), captions (beats: at = second inside the scene, Turkish and English,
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
      id: "what", D: 11.8, still: 0.93,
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
      id: "asya", D: 7.7, still: 0.72, enter: { kind: "match", a: [1420, FY], b: [640, FY], k: 240 / 250 },
      captions: [
        { at: 0, tr: "94. gün, fırtına sürerken\nGüneş’in tek çocuğu doğar: Asya.", en: "Day 94, the storm still on:\nGüneş’s only child, Asya, is born." },
        { at: 4.5, tr: "Asya, Güneş’in inandığına inanarak doğar.", en: "Asya is born believing what Güneş believed." },
      ],
      fact: "Day 94, in the middle of another storm, Güneş's only child Asya is born, believing exactly what Güneş believed that day. 18 beings in the hive then (15 on day 92). Güneş was attacked on days 90 and 93, kept out both times.",
      parts(s, o = {}) {
        const L = pick({ tr: { day: "94. gün", n: "kovanda 18 varlık var" }, en: { day: "day 94", n: "18 beings in the hive" } }, o.lang);
        const { C } = kit(s, o), tb = 1.3, tg = 4.5, t0 = 5.0, t1 = 6.3;
        const born = o.hold ? 1 : tw(s, tb, 0.6), give = o.hold ? 0.5 : sm(tw(s, t0, t1 - t0)), giving = o.hold || s >= tg, got = !o.hold && s >= t1;
        let st = rain(s, 900, 1700, 210, { seed: 8, n: 24 }) + cloud(s, 1250, 110, 1000, 7) + T.hive({ x: 1690, y: GY, w: 400, h: 270, opacity: 0.9 }) + floor(1);
        // no shelter and no attack are drawn here: the record gives none for Güneş on day 94 itself
        st += CA("gunes", { x: 640, y: FY, size: 240, pose: giving && (o.hold || s < t1 + 1.0) ? "give" : "stand", reach: o.hold ? 1 : back(tw(s, tg, 0.35)) * (1 - sm(tw(s, t1 + 0.6, 0.4))), giveCard: false, side: 1, patched: true, belief: true, expr: "happy", look: [1, 0.3], labelSize: 20, squash: o.hold ? 0 : bump(s, tb - 0.3, 0.4) * 0.8 }, s, 40);
        const ax = 1260, from = [850, 610], to = [ax - 10, 630];
        // Asya is born: rays, and it grows up out of nothing
        const rays = o.hold ? 0.7 : 0.7 * sm(tw(s, tb, 0.4)) * (1 - 0.6 * sm(tw(s, tb + 1.2, 1.2)));
        for (let i = 0; i < 8; i++) { const an = i / 8 * Math.PI * 2 + (o.hold ? 0 : s * 0.25); st += `<path d="M${r1(ax + Math.cos(an) * 150)} ${r1(690 + Math.sin(an) * 150)}L${r1(ax + Math.cos(an) * 185)} ${r1(690 + Math.sin(an) * 185)}" stroke="${PAL.cream}" stroke-width="8" stroke-linecap="round" opacity="${r1(rays * 100) / 100}"/>`; }
        if (giving) st += T.arrow({ x1: from[0], y1: from[1] - 10, x2: to[0] - 40, y2: to[1] - 30, bend: -0.28, color: PAL.cream, dash: "4 16", w: 7, opacity: o.hold ? 1 : sm(tw(s, tg + 0.2, 0.3)) * (1 - sm(tw(s, t1, 0.5))) });
        if (born > 0) st += CA("asya", { x: ax, y: FY, size: Math.max(8, 150 * (0.3 + 0.7 * back(born))), expr: "happy", look: [-1, -0.5], belief: got && s >= t1 + 0.3, labelSize: 30, opacity: Math.min(1, born * 3), lift: o.hold ? 0 : bump(s, t1 + 0.3, 0.4) * 24 + bump(s, t1 + 0.8, 0.35) * 12, pose: got && s >= t1 + 0.8 ? "wave" : "stand", side: -1, wv: Math.sin(s * 8) }, s, 41);
        // the belief, handed over: it leaves Güneş's hand and comes down to Asya
        if (giving && !(got && s >= t1 + 0.35)) {
          const grow = o.hold ? 1 : back(tw(s, tg + 0.1, 0.35)), into = o.hold ? 0 : tw(s, t1, 0.35);
          const cx = lerp(from[0], to[0], give) + into * -18, cy = lerp(from[1], to[1], give) - Math.sin(give * Math.PI) * 90 + into * 70;
          st += g(T.beliefCard({ w: 120, glow: true, rot: -6 + give * 12 }), { x: cx, y: cy, scale: r1(Math.max(0.05, grow * (1 - 0.8 * into)) * 1000) / 1000 });
        }
        st += C(50, 62, L.day, DAY, 0.5) + C(1690, 470, L.n, { size: 40 }, 2.6);
        return { bg: sky(1), stage: st };
      },
    },
    // ------------------------------------------------------------------ 7
    {
      id: "line", D: 9.1, still: 0.82, enter: { kind: "match", a: [1260, FY], b: [313, FY], k: 116 / 150 },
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
    // ------------------------------------------------------------------ 8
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
    // ------------------------------------------------------------------ 9
    {
      id: "found", D: 9.9, still: 0.45, enter: { kind: "rise" },
      captions: [
        { at: 0, tr: "Kovan öğrendi: başta 100 saldırıdan 86’sı\ngeçiyordu, sonda 41’i.", en: "The hive learned: at first 86 of 100 attacks\ngot through, at the end 41." },
        { at: 5.0, tr: "100 yeni kovanda da denendi:\nöğrenen kovanlar daha çok gün yaşadı.", en: "Tried in 100 fresh hives too:\nhives that learn had more days of life." },
      ],
      fact: "The hive learns: attacks that got through fall from 86 % (days 1-50) to 41 % (days 351-400); no storm days 301-350. The study: 100 fresh hives; where instinct is wrong, hives that learn had 29 % more days of life than the same beings by instinct alone, in 49 of 50 hives.",
      parts(s, o = {}) {
        const L = pick({
          tr: { t1: "Bu kovanda geçen saldırılar", s1: "her 100 saldırıdan kaçı geçti", none: ["fırtına", "yok"], days: "günler", t2: "İçgüdünün yanıldığı 50 kovan", big: "%29 daha çok yaşam günü", s2: "yalnız içgüdüyle yaşayan aynı varlıklara göre", s3: "50 kovanın 49’unda", h2: "100 yeni kovanın yarısı" },
          en: { t1: "Attacks that got through", s1: "in this hive, out of every 100 attacks", none: ["no", "storm"], days: "days", t2: "50 hives where instinct is wrong", big: "29% more days of life", s2: "than the same beings by instinct alone", s3: "in 49 of 50 hives", h2: "half of the 100 fresh hives" },
        }, o.lang);
        const { P } = kit(s, o), E = o.hold ? 0 : sm(tw(s, 4.85, 0.55));
        const vals = [86, 72, 61, 58, 65, 47, null, 41], labs = ["1–50", "51–100", "101–150", "151–200", "201–250", "251–300", "301–350", "351–400"];
        const paper = `<rect width="${W}" height="${H}" fill="${PAL.paper}"/>`;
        // first sheet: the hive of the story, in blocks of fifty days; the bars grow one after another
        let A = text(960, 96, L.t1, { size: 68, weight: 800 }) + text(960, 158, L.s1, { size: 42, weight: 600 });
        const bx = 250, bw = 1420 / 8, by = 716, bh = 470;
        A += `<path d="M${bx - 10} ${by}H${bx + 1430}" stroke="${PAL.ink}" stroke-width="5" stroke-linecap="round"/>`;
        vals.forEach((v, i) => {
          const cx = bx + i * bw + bw / 2, ww = bw * 0.7, t0 = 0.8 + i * 0.38, u = o.hold ? 1 : eo(tw(s, t0, 0.55));
          if (v == null) A += `<path d="M${cx - ww / 2} ${by - 5}h${ww}" stroke="${PAL.ink}" stroke-width="5" stroke-dasharray="7 8" opacity="${u}"/>` + L.none.map((ln, k) => text(cx, by - 30 - (1 - k) * 38, ln, { size: 36, weight: 700, opacity: r1(u * 100) / 100 })).join("");
          else if (u > 0) { const hh = bh * v / 100 * u; A += `<rect x="${r1(cx - ww / 2)}" y="${r1(by - hh)}" width="${r1(ww)}" height="${r1(hh)}" rx="12" fill="${T.genColor(1 + i * 12 / 7)}" stroke="${PAL.ink}" stroke-width="4.5"/>` + text(cx, by - hh - 18, String(Math.round(v * u)), { size: i === 0 || i === 7 ? 74 : 58, weight: 800 }); }
          A += text(cx, by + 46, labs[i], { size: 34, weight: 600 });
        });
        A += text(960, by + 108, L.days + "  →", { size: 40, weight: 700 });
        // second sheet: the fifty fresh hives where instinct is wrong
        let B = text(960, 96, L.t2, { size: 68, weight: 800 }) + text(960, 158, L.h2, { size: 42, weight: 600 });
        for (let i = 0; i < 50; i++) B += P(T.hiveIcon({ s: 64, on: i < 49 }), 960 + (i % 10 - 4.5) * 104, 236 + Math.floor(i / 10) * 82, 5.6 + i * 0.036, 0.22);
        B += P(text(0, 0, L.big, { size: 92, weight: 800, fill: PAL.ok }), 960, 690, 7.6) + P(text(0, 0, L.s2, { size: 46, weight: 600 }), 960, 760, 8.1) + P(text(0, 0, L.s3, { size: 58, weight: 800 }), 960, 838, 8.6);
        const stage = paper + (E < 1 ? g(A, { x: -W * E }) : "") + (E > 0 ? g(B, { x: W * (1 - E) + 0.01 }) : "");
        return { bg: paper, stage };
      },
    },
    // ------------------------------------------------------------------ 10
    {
      id: "limits", D: 7.0, still: 0.8, enter: { kind: "match", a: [960, 540], b: [960, 396], k: 0.51, still: true },
      captions: [
        { at: 0, tr: "Canlı değiller, hiçbir şey hissetmezler.", en: "They are not alive and feel nothing." },
        { at: 3.0, tr: "Bu dünya, öğrenilecek bir şey olsun diye kuruldu.", en: "This world was built\nso that there is something to learn." },
      ],
      fact: "The beings are programs in a simulation: not alive, feel nothing, live only on the computer that runs them. Honest limit: the world was built so that there is something to learn.",
      parts(s, o = {}) {
        const L = pick({ tr: { a: "program", b: "canlı değil", c: "kurulmuş bir dünya" }, en: { a: "a program", b: "not alive", c: "a built world" } }, o.lang);
        const { C } = kit(s, o), grid = o.hold ? 1 : sm(tw(s, 3.1, 1.2));
        let inner = T.sky({ w: 980, h: 600 }) + T.fractal({ x: 10, y: 40, w: 330, res: 120 }) + T.ground({ w: 980, y: 440, h: 200 }) + T.hive({ x: 600, y: 452, w: 250, h: 170 });
        inner += BE({ x: 200, y: 462, size: 96, gen: 3, pose: "study", look: [0, 1], halo: false, flip: o.hold ? 0 : tw(s % 2.6, 1.2, 0.6) }, s, 70) + BE({ x: 400, y: 466, size: 112, gen: 7, pose: "wave", wv: o.hold ? 0 : Math.sin(s * 7), expr: "happy", halo: false }, s, 71) + BE({ x: 770, y: 464, size: 86, gen: 11, pose: "stand", look: [o.hold ? -1 : Math.sin(s * 0.9) > 0 ? -1 : 0.6, 0], halo: false }, s, 72);
        // the lines the world is built on come up
        let lines = ""; for (let x = 70; x < 980; x += 70) lines += `M${x} 0V600`; for (let y = 70; y < 600; y += 70) lines += `M0 ${y}H980`;
        inner += `<path d="${lines}" stroke="${PAL.ink}" stroke-width="2.5" opacity="${r1(0.38 * grid * 100) / 100}"/>`;
        // the program beside it: its lines are written one after another
        inner += `<rect x="820" width="160" height="600" fill="${PAL.ink}" opacity=".92"/>` + [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => { const u = o.hold ? 1 : eo(tw(s, 0.5 + i * 0.24, 0.3)); return u <= 0 ? "" : `<rect x="${838 + (i % 3) * 12}" y="${40 + i * 54}" width="${r1([90, 60, 110, 70, 96, 50, 100, 80, 64, 104][i] * u)}" height="16" rx="8" fill="${[PAL.gold, PAL.mid, PAL.cream][i % 3]}"/>`; }).join("");
        const bg = `<rect width="${W}" height="${H}" fill="#efe7d3"/><rect y="800" width="${W}" height="280" fill="#d9cdb1"/><path d="M0 800H1920" stroke="${PAL.ink}" stroke-width="5" opacity=".5"/>`;
        let st = T.screen({ x: 470, y: 96, w: 980, h: 600, inner });
        if (o.chips !== false) st += C(210, 300, L.a, { size: 54, kind: "day" }, 0.8) + T.arrow({ x1: 330, y1: 330, x2: 640, y2: 440, bend: 0.2, w: 8, opacity: o.hold ? 1 : sm(tw(s, 1.1, 0.35)) }) + C(1700, 300, L.b, { size: 54, kind: "day" }, 1.8) + C(1700, 520, L.c, { size: 42 }, 3.9);
        return { bg, stage: st };
      },
    },
    // ------------------------------------------------------------------ 11
    {
      id: "next", D: 8.6, still: 1, enter: { kind: "match", a: [960, 396], b: [960, 540], k: 1 / 0.51 },
      captions: [
        { at: 0, tr: "Sırada ne var? Planlandı, henüz yapılmadı.", en: "What comes next? Planned, not done yet." },
        { at: 3.2, tr: "Hepsi açık: github.com/myaslioglu/tesseract", en: "It is all open: github.com/myaslioglu/tesseract" },
      ],
      fact: "Next, planned, not done: beings that know themselves; a hive that remembers after its members are gone; beings that talk with the person who keeps them. Repository github.com/myaslioglu/tesseract, DOI 10.5281/zenodo.25576456, MIT. Author: Muhsin Murat Yaşlıoğlu, Istanbul University, School of Business.",
      parts(s, o = {}) {
        const L = pick({
          tr: { head: "Sırada: planlandı, henüz yapılmadı", a: ["kendini tanıyan", "varlıklar"], b: ["üyeleri gittikten sonra da", "hatırlayan bir kovan"], c: ["kendilerine bakan insanla", "konuşan varlıklar"], au: "Muhsin Murat Yaşlıoğlu · İstanbul Üniversitesi İşletme Fakültesi", lic: "MIT lisansı" },
          en: { head: "Next: planned, not done yet", a: ["beings that", "know themselves"], b: ["a hive that remembers after", "its members are gone"], c: ["beings that talk with", "the person who keeps them"], au: "Muhsin Murat Yaşlıoğlu · Istanbul University, School of Business", lic: "MIT licence" },
        }, o.lang);
        const { P, C } = kit(s, o), cs = [400, 960, 1520], cy = 262, R = 160;
        let st = floor(0);
        const ring = `<circle r="${R}" fill="${PAL.cream}" opacity=".75"/><circle r="${R}" fill="none" stroke="${PAL.ink}" stroke-width="6" stroke-dasharray="16 14"/>`;
        // 1: a being and its own picture in a mirror   2: a hive that keeps a book although the beings in it are gone   3: a being and a person, talking
        const pics = [
          T.being({ x: -62, y: 110, size: 120, gen: 12, look: [1, 0], expr: "curious", badge: false, halo: false, blink: o.hold ? 0 : blink(s, 80) }) + g(`<ellipse rx="56" ry="84" fill="#d6eef2" stroke="${PAL.ink}" stroke-width="6"/><path d="M0 84V104M-34 106H34" stroke="${PAL.ink}" stroke-width="6" stroke-linecap="round"/>` + T.being({ x: 0, y: 44, size: 62, gen: 12, look: [-1, 0], expr: "curious", badge: false, arms: false, halo: false, blink: o.hold ? 0 : blink(s, 80) }), { x: 72, y: 4 }),
          T.hive({ x: 0, y: 112, w: 210, h: 150 }) + T.book({ x: 0, y: -78 + (o.hold ? 0 : Math.sin(s * 1.8) * 4), w: 96 }) + T.being({ x: -100, y: 112, size: 54, gen: 9, opacity: 0.3, badge: false, arms: false, halo: false }) + T.being({ x: 104, y: 112, size: 54, gen: 12, opacity: 0.3, badge: false, arms: false, halo: false }),
          T.being({ x: -66, y: 110, size: 104, gen: 12, look: [1, -0.4], expr: "happy", badge: false, halo: false, blink: o.hold ? 0 : blink(s, 82) }) + T.person({ x: 74, y: 112, s: 150 }) + T.speech({ x: -56, y: -86, w: 84, h: 52, dir: 1, inner: `<path d="M-22 -6H22M-22 10H8" stroke="${PAL.ink}" stroke-width="6" stroke-linecap="round"/>` }) + T.speech({ x: 60, y: -96, w: 84, h: 52, dir: -1, inner: `<path d="M-22 -6H22M-22 10H8" stroke="${PAL.ink}" stroke-width="6" stroke-linecap="round"/>` }),
        ];
        [L.a, L.b, L.c].forEach((ls, i) => { st += P(ring + pics[i] + ls.map((ln, k) => text(0, 212 + k * 44, ln, { size: 40, weight: 800 })).join(""), cs[i], cy, 0.8 + i * 0.7, 0.4); });
        // where it all is: this stands still to the end
        const e2 = o.hold ? 1 : sm(tw(s, 3.4, 0.4)), e3 = o.hold ? 1 : sm(tw(s, 3.7, 0.4));
        st += P(chip(0, 0, "github.com/myaslioglu/tesseract", { size: 66, kind: "day", weight: 800 }), 960, 606, 2.95, 0.3) + text(960, 708, L.au, { size: 38, weight: 700, opacity: e2 }) + text(960, 756, "DOI 10.5281/zenodo.25576456 · " + L.lic, { size: 32, weight: 600, opacity: e3 });
        const wv = k => o.hold ? 0 : Math.sin(s * 7 + k);
        st += CA("pelin", { x: 150, y: FY, size: 120, pose: "wave", wv: wv(0), side: 1, expr: "happy", label: false, look: [1, 0] }, s, 32) + CA("gunes", { x: 310, y: FY + 6, size: 104, pose: "stand", expr: "happy", label: false, look: [1, 0], lift: o.hold ? 0 : bump(s % 2.4, 1.0, 0.4) * 12 }, s, 40) + CA("nehir", { x: 1770, y: FY, size: 120, pose: "wave", wv: wv(2), side: -1, expr: "happy", label: false, look: [-1, 0] }, s, 61) + CA("yildiz", { x: 1610, y: FY + 6, size: 104, expr: "happy", label: false, look: [-1, 0], lift: o.hold ? 0 : bump(s % 2.4, 2.2, 0.4) * 12 }, s, 57);
        st += C(960, 54, L.head, { size: 46 }, 0.4);
        return { bg: sky(0), stage: st };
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
  let clock = 0; for (const sc of SCENES) { sc.start = r1(clock); clock += sc.D; sc.end = r1(clock); sc.draw = function (t, o = {}) { const p = this.parts((t == null ? this.still : t) * this.D, o); return p.bg + p.stage; }; }
  const SECONDS = r1(clock);

  // ---------- the film: one frame for one second ----------
  const TD = 0.5; // a transition's length, at the start of the scene that comes in
  function picture(sec, o = {}) {
    const s0 = clamp(sec, 0, SECONDS - 1e-6), i = SCENES.findIndex(x => s0 >= x.start && s0 < x.end), sc = SCENES[i], s = s0 - sc.start, b = sc.parts(s, o), tr = sc.enter;
    if (!tr || i === 0 || s >= TD) return b.bg + b.stage;
    const prev = SCENES[i - 1], a = prev.parts(prev.D + s, o), e = s / TD, E = sm(e), op = v => r1(v * 100) / 100;
    if (tr.kind === "pan") return a.bg + `<g opacity="${op(E)}">${b.bg}</g>` + g(a.stage, { x: -W * E - 0.01 }) + g(b.stage, { x: W * (1 - E) + 0.01 });   // the camera travels along the ground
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
