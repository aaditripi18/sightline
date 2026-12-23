// The scanner of sightline/pdf.py, crops.py and scan.py, in the browser: PDFium and the same network, both as WebAssembly.
// Runs in a worker. The file is read from memory and never sent anywhere.
import { PDFiumLibrary } from "./pdfium.js";
import * as ort from "./ort.wasm.min.mjs";

const H = 32, W = 128, SCALE = 2, MAX_SIDE = 4000, INK = 24 / 255, PASSAGE = 3, LETTERS = 10;
const ASCENT = 0.95, DESCENT = 0.25, WIDER = [1.15, 1.25, 1.35], SMALLEST = 4.8, SURE = 0.05, LARGE = 24, GAPS = [0.17, 0.32], LINES = 2;
const LEADERS = /([._\-\u00b7\u2026])\1{3,}/g;
const here = new URL("./", import.meta.url).href;
let M, lib, session, threshold, covered, scratch;

export async function load() {
  if (session) return;
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = here;
  const [wasm, meta, font] = await Promise.all([
    fetch(here + "pdfium.wasm").then(r => r.arrayBuffer()),
    fetch(here + "model.json").then(r => r.json()),
    new FontFace("SightlineReference", `url(${here}DejaVuSans.ttf)`).load(),
  ]);
  (self.fonts ?? document.fonts).add(font);
  lib = await PDFiumLibrary.init({ wasmBinary: wasm });
  M = lib.module;
  scratch = M._malloc(64);
  threshold = meta.threshold;
  covered = meta.covered;
  session = await ort.InferenceSession.create(here + "model.onnx", { executionProviders: ["wasm"] });
}

// ---- words and their places (pdf.py) ----
const f32 = i => M.HEAPF32[(scratch >> 2) + i], f64 = i => M.HEAPF64[(scratch >> 3) + i], i32 = i => M.HEAP32[(scratch >> 2) + i];

function toPixels(page, width, height) {
  const corner = (x, y) => {
    M._FPDF_PageToDevice(page, 0, 0, width * 64, height * 64, 0, x, y, scratch, scratch + 4);
    return [i32(0) / 64, i32(1) / 64];
  };
  const o = corner(0, 0), u = corner(1000, 0), v = corner(0, 1000);
  const a = (u[0] - o[0]) / 1000, b = (v[0] - o[0]) / 1000, c = (u[1] - o[1]) / 1000, d = (v[1] - o[1]) / 1000;
  return (x, y) => [a * x + b * y + o[0], c * x + d * y + o[1]];
}

function sizeOf(text, i) {
  let size = M._FPDFText_GetFontSize(text, i);
  if (M._FPDFText_GetMatrix(text, i, scratch)) size *= Math.hypot(f32(2), f32(3));
  return Math.max(size, 0.01);
}

function modeOf(text, i) {
  const object = M._FPDFText_GetTextObject(text, i);
  return object ? M._FPDFTextObj_GetTextRenderMode(object) : 0;
}

const degrees = r => r * 180 / Math.PI, radians = d => d * Math.PI / 180;

/** left, bottom, right, top around the letters, set from baseline and size so every font is framed alike. */
function baselineBox(chars) {
  const size = chars[0].size, left = Math.min(...chars.map(c => c.box[0])), right = Math.max(...chars.map(c => c.box[2]));
  const tall = Math.max(0, ...chars.filter(c => /[\p{L}\p{N}]/u.test(c.ch)).map(c => c.ink));
  if (tall && !(tall > 0.25 * size && tall < 1.15 * size))
    return [left, Math.min(...chars.map(c => c.box[1])), right, Math.max(...chars.map(c => c.box[3]))];
  const base = median(Float64Array.from(chars, c => c.at[1]));
  return [left, base - DESCENT * size, right, base + ASCENT * size];
}

function wordsOf(text, pageNo, map) {
  const out = [], o = map(0, 0), u = map(1, 0);
  const pageTurn = degrees(Math.atan2(u[1] - o[1], u[0] - o[0])), zoom = Math.hypot(u[0] - o[0], u[1] - o[1]);
  let chars = [], joined = false;
  const flush = () => {
    const whole = chars, cuts = new Set([0, whole.length]);
    chars = [];
    let at = 0;  // regular expressions count UTF-16 units, letters may take two
    const start = whole.map(c => (at += c.ch.length) - c.ch.length);
    for (const m of whole.map(c => c.ch).join("").matchAll(LEADERS)) { cuts.add(start.indexOf(m.index)); cuts.add(start.indexOf(m.index) + m[0].length); }
    [...cuts].sort((a, b) => a - b).forEach((b, i, all) => { if (i) { emit(whole.slice(all[i - 1], b)); joined = true; } });
  };
  const emit = chars => {
    if (!chars.length) return;
    const first = chars[0], last = chars[chars.length - 1], { turn, size } = first;
    let x0 = 0, y0 = 0, x1, y1, corner;
    if (turn === 0) {
      [x0, y0, x1, y1] = baselineBox(chars);
      corner = map(x0, y1);
    } else {
      const ax = Math.cos(radians(-turn)), ay = Math.sin(radians(-turn)), g = last.box;
      const tail = Math.min(Math.abs((g[2] - g[0]) * ax) + Math.abs((g[3] - g[1]) * ay), size);
      x1 = Math.max((last.at[0] - first.at[0]) * ax + (last.at[1] - first.at[1]) * ay, 0) + tail;
      y1 = (ASCENT + DESCENT) * size;
      corner = map(first.at[0] - ay * ASCENT * size, first.at[1] + ax * ASCENT * size);
    }
    out.push({ text: chars.map(c => c.ch).join(""), box: [...corner, corner[0] + (x1 - x0) * zoom, corner[1] + (y1 - y0) * zoom],
      page: pageNo, size, angle: pageTurn + turn, mode: modeOf(text, first.i), joined });
  };
  const count = M._FPDFText_CountChars(text);
  for (let i = 0; i < count; i++) {
    const code = M._FPDFText_GetUnicode(text, i);
    const ch = code < 0x110000 && !(code >= 0xd800 && code < 0xe000) ? String.fromCodePoint(code) : "\ufffd";
    if ((/\s/u.test(ch) && code !== 0xfeff) || code < 32 || code === 0x85 || M._FPDFText_IsGenerated(text, i) === 1) { flush(); joined = false; continue; }
    let turn = degrees(M._FPDFText_GetCharAngle(text, i)) % 360;
    if (turn < 0) turn += 360;
    if (Math.min(turn, 360 - turn) < 2) turn = 0;
    M._FPDFText_GetLooseCharBox(text, i, scratch);  // left, top, right, bottom
    const box = [f32(0), f32(3), f32(2), f32(1)];
    M._FPDFText_GetCharBox(text, i, scratch, scratch + 8, scratch + 16, scratch + 24);  // left, right, bottom, top
    const ink = f64(3) - f64(2);
    M._FPDFText_GetCharOrigin(text, i, scratch, scratch + 8);
    const c = { ch, i, turn, box, ink, at: [f64(0), f64(1)], size: sizeOf(text, i) };
    if (chars.length) {
      const last = chars[chars.length - 1], h = Math.max(c.size, last.size);
      const ax = Math.cos(radians(-turn)), ay = Math.sin(radians(-turn)), dx = c.at[0] - last.at[0], dy = c.at[1] - last.at[1];
      const step = dx * ax + dy * ay, rise = Math.abs(-dx * ay + dy * ax), gap = turn === 0 ? box[0] - last.box[2] : step - 1.1 * h;
      if (Math.abs(turn - last.turn) > 1 || rise > 0.9 * h || gap > 0.6 * h || step < -h) { flush(); joined = false; }
      else if (rise > 0.1 * h || Math.min(c.size, last.size) < 0.87 * h) { flush(); joined = true; }
    }
    chars.push(c);
  }
  flush();
  return out;
}

// ---- word images (crops.py) ----
/** Pillow's bilinear resize of a w x h float image: a triangle filter as wide as the reduction. */
export function resize(src, w, h, W2, H2) {
  const pass = (src, n, m, lines, get, set) => {
    const scale = n / m, reach = Math.max(scale, 1);
    for (let i = 0; i < m; i++) {
      const c = (i + 0.5) * scale, lo = Math.max(0, Math.trunc(c - reach + 0.5)), hi = Math.min(n, Math.trunc(c + reach + 0.5));
      const k = []; let sum = 0;
      for (let j = lo; j < hi; j++) { const v = Math.max(0, 1 - Math.abs((j + 0.5 - c) / reach)); k.push(v); sum += v; }
      for (let l = 0; l < lines; l++) { let t = 0; for (let j = lo; j < hi; j++) t += k[j - lo] * get(l, j); set(l, i, sum ? t / sum : 0); }
    }
  };
  const mid = new Float32Array(W2 * h), out = new Float32Array(W2 * H2);
  pass(src, w, W2, h, (l, j) => src[l * w + j], (l, i, v) => { mid[l * W2 + i] = v; });
  pass(mid, h, H2, W2, (l, j) => mid[j * W2 + l], (l, i, v) => { out[i * W2 + l] = v; });
  return out;
}

const median = a => { a.sort(); const n = a.length; return n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2; };

/** What is drawn in one pale tone, with the darker print that runs over it taken out. Null if there is no such tone. */
function pale(diff, w, h) {
  const level = Uint8Array.from(diff, d => Math.floor(d + 0.5)), tones = new Int32Array(256);
  let most = 0;
  for (const v of level) { tones[v]++; most = Math.max(most, v); }
  const top = most >> 1;
  if (top <= 12) return null;
  let tone = 12;
  for (let t = 13; t < top; t++) if (tones[t] > tones[tone]) tone = t;
  const reach = Math.max(3, tone >> 2);
  let band = 0;
  for (const v of level) if (Math.abs(v - tone) <= reach) band++;
  if (band < 0.05 * level.length) return null;
  const sums = test => {
    const t = new Int32Array((w + 1) * (h + 1));
    for (let y = 0; y < h; y++) for (let x = 0, row = 0; x < w; x++) { row += test(level[y * w + x]) ? 1 : 0; t[(y + 1) * (w + 1) + x + 1] = t[y * (w + 1) + x + 1] + row; }
    return (x, y) => { const a = Math.max(x - 2, 0), b = Math.min(x + 3, w), c = Math.max(y - 2, 0), d = Math.min(y + 3, h); return t[d * (w + 1) + b] - t[c * (w + 1) + b] - t[d * (w + 1) + a] + t[c * (w + 1) + a]; };
  };
  const drawnThere = sums(v => Math.abs(v - tone) <= reach), open = sums(v => v <= tone + reach), out = new Float32Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (2 * drawnThere(x, y) > open(x, y)) out[y * w + x] = tone;
  return out;
}

/** The word's contrast against its local background, 0..255, and the columns used. With `under`, only the palest tone drawn there. */
function pixels(im, word, under = false) {
  const [left, top, right, bottom] = word.box, blank = { p: new Float32Array(H * W), width: W };
  let w, h, at;
  if (word.angle) {
    w = Math.ceil(right - left); h = Math.ceil(bottom - top);
    if (!(w > 0 && w < 4000 && h > 0 && h < 4000)) return blank;
    const c = Math.cos(radians(word.angle)), s = Math.sin(radians(word.angle));
    at = (x, y) => [Math.floor(left + c * (x + 0.5) - s * (y + 0.5)), Math.floor(top + s * (x + 0.5) + c * (y + 0.5))];
  } else {
    const x0 = Math.floor(left), y0 = Math.floor(top);
    w = Math.ceil(right) - x0; h = Math.ceil(bottom) - y0;
    if (Math.min(Math.ceil(right), im.w) - Math.max(x0, 0) < 1 || Math.min(Math.ceil(bottom), im.h) - Math.max(y0, 0) < 1 || w * h >= 16e6) return blank;
    at = (x, y) => [x + x0, y + y0];
  }
  const index = new Int32Array(w * h).fill(-1); let inside = 0;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const [px, py] = at(x, y);
    if (px >= 0 && py >= 0 && px < im.w && py < im.h) { index[y * w + x] = (py * im.w + px) * 4; inside++; }
  }
  if (!inside) return blank;
  const base = [0, 1, 2].map(k => { const a = new Uint8Array(inside); let n = 0; for (const i of index) if (i >= 0) a[n++] = im.data[i + k]; return median(a); });
  let diff = new Float32Array(w * h);
  index.forEach((i, n) => { if (i >= 0) diff[n] = Math.max(Math.abs(im.data[i] - base[0]), Math.abs(im.data[i + 1] - base[1]), Math.abs(im.data[i + 2] - base[2])); });
  if (under && !(diff = pale(diff, w, h))) return blank;
  const width = Math.min(W, Math.max(4, Math.round(H * w / h))), small = resize(diff, w, h, width, H), p = new Float32Array(H * W);
  for (let y = 0; y < H; y++) for (let x = 0; x < width; x++) p[y * W + x] = Math.round(small[y * width + x]);
  return { p, width };
}

const normal = t => t.normalize("NFKC").replace(/[\p{Cf}\p{Mn}]/gu, "");
const drawable = c => { const n = c.codePointAt(0); return covered.some(([a, b]) => n >= a && n <= b); };
const comparable = t => { const s = [...normal(t)]; return s.some(c => /[\p{L}\p{N}]/u.test(c)) && s.every(drawable); };
const drawn = new Map();

function reference(text, width, smallCapitals = false) {
  const key = width + (smallCapitals ? "^" : "|") + text;
  if (drawn.has(key)) return drawn.get(key);
  const t = normal(text), size = 40, ascent = 38, height = 48;  // DejaVu Sans at 40 px, as Pillow measures it
  let g = new OffscreenCanvas(8, 8).getContext("2d");
  const face = c => { g.font = `${smallCapitals && /\p{Ll}/u.test(c) ? 30 : size}px SightlineReference`; };
  const parts = smallCapitals ? [...t] : [t], shown = c => smallCapitals && /\p{Ll}/u.test(c) ? c.toUpperCase() : c;
  const steps = parts.map(c => { face(c); return g.measureText(shown(c)).width; });
  const w = Math.max(1, Math.trunc(steps.reduce((a, b) => a + b, 0)));
  g = new OffscreenCanvas(w, height).getContext("2d", { willReadFrequently: true });
  g.fillStyle = "#fff";
  let pen = 0;
  parts.forEach((c, i) => { face(c); g.fillText(shown(c), pen, ascent); pen += steps[i]; });
  const rgba = g.getImageData(0, 0, w, height).data, a = new Float32Array(w * height);
  for (let i = 0; i < a.length; i++) a[i] = rgba[i * 4 + 3];
  const small = resize(a, w, height, width, H), out = new Float32Array(H * W);
  for (let y = 0; y < H; y++) for (let x = 0; x < width; x++) out[y * W + x] = small[y * width + x] / 255;
  if (drawn.size > 20000) drawn.clear();
  drawn.set(key, out);
  return out;
}

// ---- the printed words next to a place (snap.py) ----
function runs(on, gap) {
  const out = [];
  on.forEach((v, i) => { if (!v) return; const last = out[out.length - 1]; if (last && i - last[1] <= gap) last[1] = i + 1; else out.push([i, i + 1]); });
  return out;
}

/** Up to four copies of the word, each framed on a printed word near the claimed place, chosen by ink alone. */
function places(im, word) {
  const [x0, y0, x1, y1] = word.box, h = y1 - y0, out = [];
  if (word.angle || h < 6) return out;
  const left = Math.trunc(Math.max(x0 - 2.5 * h, 0)), right = Math.trunc(Math.min(x1 + 2.5 * h, im.w));
  const top = Math.trunc(Math.max(y0 - 0.9 * h, 0)), bottom = Math.trunc(Math.min(y1 + 0.9 * h, im.h)), w = right - left, tallness = bottom - top;
  if (w < 4 || tallness < 4 || w * tallness > 4e6) return out;
  const px = (x, y, k) => im.data[((y + top) * im.w + x + left) * 4 + k];
  const base = [0, 1, 2].map(k => { const a = new Uint8Array(w * tallness); for (let y = 0; y < tallness; y++) for (let x = 0; x < w; x++) a[y * w + x] = px(x, y, k); return median(a); });
  const dark = new Float32Array(w * tallness);
  let peak = 0;
  for (let y = 0; y < tallness; y++) for (let x = 0; x < w; x++) {
    const d = Math.max(...[0, 1, 2].map(k => Math.abs(px(x, y, k) - base[k])));
    dark[y * w + x] = d; peak = Math.max(peak, d);
  }
  if (peak < 40) return out;
  const ink = Uint8Array.from(dark, d => d > Math.fround(0.4 * peak) ? 1 : 0), a = x0 - left, b = x1 - left;
  const lo = Math.max(Math.trunc(a - 0.5 * h), 0), hi = Math.min(Math.trunc(b + 0.5 * h), w);
  if (Math.min(b, w) - Math.max(a, 0) < 2) return out;
  const rowInk = [];
  for (let y = 0; y < tallness; y++) {
    let n = 0;
    for (let x = lo; x < hi; x++) n += ink[y * w + x];
    if (n / (hi - lo) > 0.85) { ink.fill(0, y * w, (y + 1) * w); n = 0; }  // a ruled line is not a letter
    rowInk.push(n > 0);
  }
  const middle = y0 + 0.52 * h - top, far = r => Math.abs((r[0] + r[1]) / 2 - middle);
  const share = r => (Math.min(r[1], b) - Math.max(r[0], a)) / (Math.max(r[1], b) - Math.min(r[0], a));
  for (const [t, u] of runs(rowInk, Math.max(1, 0.04 * h) + 1).filter(r => r[1] - r[0] >= 0.2 * h).sort((p, q) => far(p) - far(q)).slice(0, LINES)) {
    const columnInk = Array.from({ length: w }, (_, x) => { for (let y = t; y < u; y++) if (ink[y * w + x]) return true; return false; });
    for (const gap of GAPS) {
      const [s, e] = runs(columnInk, gap * h + 1).reduce((p, q) => share(q) > share(p) ? q : p);
      let first = -1, last = -1;
      for (let y = t; y < u; y++) for (let x = s; x < e; x++) if (ink[y * w + x]) { if (first < 0) first = y; last = y; break; }
      const tall = last + 1 - first, wide = e - s, columns = Math.min(W, Math.max(4, Math.round(H * wide / tall))), shape = reference(word.text, columns);
      let r0 = H, r1 = -1, c0 = W, c1 = -1;
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (shape[y * W + x] > 0.4) { r0 = Math.min(r0, y); r1 = Math.max(r1, y); c0 = Math.min(c0, x); c1 = Math.max(c1, x); }
      if (r1 < 0) continue;
      const fh = tall * H / (r1 + 1 - r0), fw = wide * columns / (c1 + 1 - c0);
      if (!(fh > 0.4 * h && fh < 2 * h) || fw > 2.5 * (x1 - x0) + h) continue;
      const nx = left + s - c0 / columns * fw, ny = top + first - r0 / H * fh, box = [nx, ny, nx + fw, ny + fh];
      if (!out.some(o => o.box.every((v, i) => v === box[i]))) out.push({ ...word, box });
    }
  }
  return out;
}

// ---- pages and the verdict (scan.py) ----
function render(page, form) {
  const pw = M._FPDF_GetPageWidthF(page), ph = M._FPDF_GetPageHeightF(page), scale = Math.min(SCALE, MAX_SIDE / Math.max(pw, ph));
  const w = Math.ceil(pw * scale), h = Math.ceil(ph * scale), at = M._malloc(w * h * 4);
  const bitmap = M._FPDFBitmap_CreateEx(w, h, 4, at, w * 4);
  M._FPDFBitmap_FillRect(bitmap, 0, 0, w, h, 0xffffffff);
  M._FPDF_RenderPageBitmap(bitmap, page, 0, 0, w, h, 0, 0x01 | 0x10);  // annotations; red, green, blue order
  if (form) M._FPDF_FFLDraw(form, bitmap, page, 0, 0, w, h, 0, 0x01 | 0x10);
  const data = new Uint8ClampedArray(M.HEAPU8.slice(at, at + w * h * 4));
  M._FPDFBitmap_Destroy(bitmap);
  M._free(at);
  for (let i = 3; i < data.length; i += 4) data[i] = 255;
  return { data, w, h };
}

async function visibility(im, words) {
  const out = await look(im, words);
  // The invisible text layer of a scan is often narrower than the print: look again in wider frames.
  const again = words.map((_, i) => i).filter(i => words[i].mode === 3 && out[i] < 0.5 && comparable(words[i].text));
  for (const k of again.length ? WIDER : []) {
    const p = await look(im, again.map(i => { const [l, t, r, b] = words[i].box; return { ...words[i], box: [l, t, l + k * (r - l), b] }; }));
    again.forEach((i, n) => { out[i] = Math.max(out[i], p[n]); });
  }
  // Or it sits beside the print: look at the printed words next to it.
  const near = again.filter(i => out[i] < 0.5).flatMap(i => places(im, words[i]).map(place => [i, place]));
  (await look(im, near.map(n => n[1]))).forEach((p, n) => { const i = near[n][0]; out[i] = Math.max(out[i], p); });
  return out;
}

async function look(im, words) {
  const out = await compare(im, words, false);
  const small = words.map((_, i) => i).filter(i => out[i] < 0.5 && words[i].box[3] - words[i].box[1] >= SMALLEST && /\p{Ll}/u.test(words[i].text) && comparable(words[i].text));
  (await compare(im, small.map(i => words[i]), true)).forEach((p, n) => { out[small[n]] = Math.max(out[small[n]], p); });
  // A watermark with print running over it.
  const beneath = words.map((_, i) => i).filter(i => out[i] < 0.5 && words[i].mode !== 3 && words[i].box[3] - words[i].box[1] >= LARGE && comparable(words[i].text));
  (await compare(im, beneath.map(i => words[i]), false, true)).forEach((p, n) => { out[beneath[n]] = Math.max(out[beneath[n]], p); });
  return out;
}

async function compare(im, words, smallCapitals, under = false) {
  const out = new Float32Array(words.length);
  for (let from = 0; from < words.length; from += 256) {
    const part = words.slice(from, from + 256), x = new Float32Array(part.length * 2 * H * W), symbol = new Map();
    part.forEach((w, i) => {
      const { p, width } = pixels(im, w, under);
      for (let k = 0; k < p.length; k++) x[i * 2 * H * W + k] = p[k] / 255;
      if (comparable(w.text)) { x.set(reference(w.text, width, smallCapitals), (i * 2 + 1) * H * W); if (w.box[3] - w.box[1] < SMALLEST) symbol.set(i, 0); }
      else symbol.set(i, p.some(v => v / 255 >= INK) ? 1 : 0);
    });
    const got = (await session.run({ pairs: new ort.Tensor("float32", x, [part.length, 2, H, W]) })).visible.data;
    part.forEach((w, i) => { out[from + i] = symbol.get(i) ?? got[i]; });
  }
  return out;
}

/** Scan a PDF. `onPage` gets {page, pages, image, words: [{text, box, angle, p, hidden}]} for each page. */
export async function scan(bytes, onPage, maxPages = 50) {
  await load();
  const at = M._malloc(bytes.length);
  M.HEAPU8.set(bytes, at);
  const doc = M._FPDF_LoadMemDocument(at, bytes.length, 0);
  if (!doc) { M._free(at); throw new Error(M._FPDF_GetLastError() === 4 ? "This PDF needs a password." : "This file could not be read as a PDF."); }
  const info = M._malloc(256);
  M.HEAPU8.fill(0, info, info + 256);
  M.HEAP32[info >> 2] = 2;
  const form = M._FPDFDOC_InitFormFillEnvironment(doc, info), total = M._FPDF_GetPageCount(doc), all = [];
  try {
    for (let n = 0; n < Math.min(total, maxPages); n++) {
      const page = M._FPDF_LoadPage(doc, n), text = M._FPDFText_LoadPage(page), im = render(page, form);
      const words = wordsOf(text, n, toPixels(page, im.w, im.h)), p = await visibility(im, words);
      words.forEach((w, i) => { w.p = p[i]; w.hidden = p[i] < threshold; });
      M._FPDFText_ClosePage(text);
      M._FPDF_ClosePage(page);
      all.push(...words);
      onPage?.({ page: n, pages: total, image: im, words });
    }
  } finally {
    if (form) M._FPDFDOC_ExitFormFillEnvironment(form);
    M._FPDF_CloseDocument(doc);
    M._free(info);
    M._free(at);
  }
  return { pages: total, ...split(all) };
}

const join = words => words.map((w, i) => (w.joined || !i ? "" : " ") + w.text).join("");

export function split(words) {
  const seen = [], hidden = [];
  let run = [];
  const close = () => {
    if (!run.length) return;
    const text = join(run), count = run.filter(w => w.mode !== 3 || w.p < SURE).filter((w, i) => !w.joined || !i).length;
    hidden.push({ page: run[0].page + 1, text, words: count, alarm: count >= PASSAGE && (text.match(/[\p{L}\p{N}]/gu) || []).length >= LETTERS });
    run = [];
  };
  for (const w of words) {
    if (w.hidden) { if (run.length && run[0].page !== w.page) close(); run.push(w); }
    else { close(); seen.push(w); }
  }
  close();
  return { seen: join(seen), hidden };
}
