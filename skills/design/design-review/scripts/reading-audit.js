// Reading-page audit: contrast, text size, line height, line length, target
// size and overflow, at WCAG AA (default) or AAA.
// A single function expression: no dependencies, no globals, no side effects.
// Playwright: const r = await page.evaluate(fs.readFileSync(path, "utf8"));
//   (emulate the scheme first: page.emulateMedia({ colorScheme: "dark" }),
//   and set the viewport, e.g. 390 x 800, before calling).
// Console: paste "(" + this file + ")()" and read the returned object.
// Options: { level: "aa" | "aaa", skip: "extra css selector", minChars: 45, maxChars: 75 }
//   minChars and maxChars are the 45-75 reading target; WCAG 1.4.8 itself allows 80.
//   aa  (default): contrast 4.5:1 (3:1 large text, 1.4.3), targets 24px (2.5.8),
//       no overflow at the viewport (1.4.10). Text size, line height (1.4.8 is
//       AAA) and line length come back as `notes`, not `findings`.
//   aaa: contrast 7:1 (4.5:1 large, 1.4.6), targets 44px (2.5.5); text size,
//       line height 1.5 and line length above 80 characters (1.4.8) are
//       failures. A line of 76 to 80 characters passes 1.4.8 and comes back
//       as a note, "above the 45-75 reading target".
// A target is measured at the box with the longest shorter side among an input and its labels
// (input.labels): a visually hidden radio inside a 44px label is the label's size.
// At AA an undersized target passes when its 24px circle meets no other target (2.5.8 spacing).
// Under a coarse pointer (any-pointer: coarse, so a hybrid device counts as touch) every target needs 44px at either level, with no spacing
// exception, because a fingertip covers the gap a mouse would aim through (frontend-craft,
// Input, Density, and Units). The result names the pointer it was measured under.
// A disabled control (`:disabled`, `aria-disabled="true"`) is an inactive component and exempt from contrast (1.4.3).
// A box 1 px or less wide or tall (a visually hidden, `sr-only` input) is no target a finger can reach.
// Gradient text (background-clip: text) is a contrast note: its stops need a person.
// Too-narrow columns are only checked at 768px and wider; phones are narrow by nature.
// Limits: background images and gradients are not composited; text on them
// needs a person.
(opts = {}) => {
  const AAA = opts.level === "aaa";
  const NOTE = AAA ? [] : ["fontSize", "lineHeight", "lineLength"];
  const SKIP = ".mermaid, script, style, noscript, svg" + (opts.skip ? ", " + opts.skip : "");
  const MIN_CH = opts.minChars || 45;
  const MAX_CH = opts.maxChars || 75;
  const WCAG_MAX_CH = 80; // 1.4.8: at most 80 characters per line
  const ctx = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (css) => {
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillStyle = "#000";
    ctx.fillStyle = css;
    ctx.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = (top, bottom) => {
    const a = top[3] + bottom[3] * (1 - top[3]);
    return [0, 1, 2].map((i) => (top[i] * top[3] + bottom[i] * bottom[3] * (1 - top[3])) / (a || 1)).concat(a);
  };
  const lum = ([r, g, b]) => {
    const f = (v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const ratio = (a, b) => {
    const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };
  const background = (el) => {
    const layers = [];
    for (let n = el; n; n = n.parentElement) {
      const c = rgba(getComputedStyle(n).backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] === 1) break;
    }
    // Canvas default is white in light and black in dark when nothing opaque is set.
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    return layers.reduceRight((below, layer) => over(layer, below), dark ? [0, 0, 0, 1] : [255, 255, 255, 1]);
  };
  const name = (el) => {
    const id = el.id ? "#" + el.id : "";
    const cls = typeof el.className === "string" && el.className.trim() ? "." + el.className.trim().split(/\s+/).join(".") : "";
    return el.tagName.toLowerCase() + id + cls;
  };
  const visible = (el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
  const skipped = (el) => el.closest(SKIP) !== null;
  const hasOwnText = (el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
  // Text painted by a background through background-clip: text has a transparent color.
  const gradientText = (el) => {
    for (let n = el; n; n = n.parentElement) {
      const s = getComputedStyle(n);
      if ((s.backgroundClip === "text" || s.webkitBackgroundClip === "text") && s.backgroundImage !== "none") return true;
    }
    return false;
  };
  const snippet = (el) => el.textContent.trim().replace(/\s+/g, " ").slice(0, 40);
  const out = { contrast: [], fontSize: [], lineHeight: [], lineLength: [], targets: [], overflow: [] };
  const notes = { contrast: [], fontSize: [], lineHeight: [], lineLength: [], targets: [], overflow: [] };
  const add = (key, el, observed, required) => (NOTE.includes(key) ? notes : out)[key].push({ element: name(el), text: snippet(el), observed, required });

  for (const el of document.body.querySelectorAll("*")) {
    if (skipped(el) || !visible(el) || !hasOwnText(el)) continue;
    const cs = getComputedStyle(el);
    const size = parseFloat(cs.fontSize);
    // An inactive component (a disabled control) is exempt from contrast (1.4.3).
    const inactive = el.closest('button:disabled, input:disabled, select:disabled, textarea:disabled, [aria-disabled="true"]') !== null;
    const bg = background(el);
    const fg = over(rgba(cs.color), bg);
    const large = size >= 24 || (size >= 18.66 && parseInt(cs.fontWeight, 10) >= 700);
    const need = AAA ? (large ? 4.5 : 7) : large ? 3 : 4.5;
    const got = Math.round(ratio(fg, bg) * 100) / 100;
    if (rgba(cs.color)[3] === 0 && gradientText(el)) notes.contrast.push({ element: name(el), text: snippet(el), observed: "gradient text", required: "each gradient stop at " + need + ":1, checked by hand" });
    else if (got < need && !inactive) add("contrast", el, got, need);

    if (el.matches("p, li, dd, td")) {
      if (size < 16) add("fontSize", el, size, 16);
      const lh = cs.lineHeight === "normal" ? 1.2 * size : parseFloat(cs.lineHeight);
      const rel = Math.round((lh / size) * 100) / 100;
      if (rel < 1.5) add("lineHeight", el, rel, 1.5);
    }

    if (el.matches("p")) {
      const lines = new Map();
      for (const node of [...el.childNodes].filter((n) => n.nodeType === 3)) {
        const r = document.createRange();
        for (let i = 0; i < node.length; i++) {
          r.setStart(node, i);
          r.setEnd(node, i + 1);
          const rect = r.getClientRects()[0];
          if (rect) lines.set(Math.round(rect.top), (lines.get(Math.round(rect.top)) || 0) + 1);
        }
      }
      const counts = [...lines.entries()].sort((a, b) => a[0] - b[0]).map((e) => e[1]);
      const full = counts.slice(0, -1);
      const widest = Math.max(0, ...counts);
      const avg = full.length ? full.reduce((a, b) => a + b, 0) / full.length : widest;
      if (el.textContent.trim().length >= 100) {
        if (AAA && widest > WCAG_MAX_CH) add("lineLength", el, widest, "at most " + WCAG_MAX_CH + " characters per line");
        else if (widest > MAX_CH) notes.lineLength.push({ element: name(el), text: snippet(el), observed: widest, required: "above the " + MIN_CH + "-" + MAX_CH + " reading target" });
        else if (innerWidth >= 768 && full.length && avg < MIN_CH) add("lineLength", el, Math.round(avg), "at least " + MIN_CH + " characters per line");
      }
    }
  }

  const interactive = 'a[href], button, input:not([type="hidden"]), select, textarea, summary, [role="button"], [role="link"]';
  // any-pointer, not pointer: `pointer` reports only the primary input, so a touch laptop or a tablet with a trackpad would be measured at the mouse size.
  const coarse = matchMedia("(any-pointer: coarse)").matches;
  const strict = AAA || coarse;
  const min = strict ? 44 : 24;
  const targets = [];
  for (const el of document.body.querySelectorAll(interactive)) {
    if (skipped(el) || !visible(el)) continue;
    const inline = el.matches("a") && getComputedStyle(el).display === "inline" && el.parentElement &&
      [...el.parentElement.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (inline) continue; // 2.5.8 and 2.5.5 exempt targets inside a sentence
    // The label is the real target of a hidden or small input.
    const boxes = [el, ...(el.labels || [])].map((n) => n.getBoundingClientRect());
    // The control is pressable through its largest box, by the shorter side: a wide label one line high does not make a tick box inside a 44 px label small.
    const r = boxes.reduce((a, b) => (Math.min(b.width, b.height) > Math.min(a.width, a.height) ? b : a));
    if (r.width <= 1 || r.height <= 1) continue; // visually hidden (sr-only) for a control that drives it: a finger cannot reach it
    targets.push({ el, r, small: r.width < min || r.height < min, c: [r.left + r.width / 2, r.top + r.height / 2] });
  }
  // 2.5.8 spacing exception: a 24 px circle centred on an undersized target meets no other target
  // and no other undersized target's circle. AAA (2.5.5) and touch have no spacing exception.
  const gap = (c, r) => Math.hypot(Math.max(r.left - c[0], 0, c[0] - r.right), Math.max(r.top - c[1], 0, c[1] - r.bottom));
  const spaced = (t) => !strict && targets.every((o) => o === t || o.el.contains(t.el) || t.el.contains(o.el) ||
    (gap(t.c, o.r) >= 12 && (!o.small || Math.hypot(t.c[0] - o.c[0], t.c[1] - o.c[1]) >= 24)));
  for (const t of targets) {
    if (t.small && !spaced(t)) add("targets", t.el, Math.round(t.r.width) + "x" + Math.round(t.r.height), `at least ${min}x${min} px`);
  }

  const root = document.documentElement;
  if (root.scrollWidth > root.clientWidth) out.overflow.push({ element: "html", text: "", observed: root.scrollWidth, required: "at most " + root.clientWidth + " px" });

  const count = Object.values(out).reduce((n, list) => n + list.length, 0);
  return { level: AAA ? "aaa" : "aa", pointer: coarse ? "coarse" : "fine", viewport: innerWidth, scheme: matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light", count, findings: out, notes };
}
