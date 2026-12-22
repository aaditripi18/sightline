// The scanner of sightline/pdf.py, crops.py and scan.py, in the browser: PDFium and the same network, both as WebAssembly.
// Runs in a worker. The file is read from memory and never sent anywhere.
import { PDFiumLibrary } from "./pdfium.js";
import * as ort from "./ort.wasm.min.mjs";

const H = 32, W = 128, SCALE = 2, MAX_SIDE = 4000, INK = 24 / 255, PASSAGE = 3;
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
  self.fonts.add(font);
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

function effectiveSize(text, i) {
  let size = M._FPDFText_GetFontSize(text, i);
  if (M._FPDFText_GetMatrix(text, i, scratch)) size *= Math.hypot(f32(2), f32(3));
  return size;
}

const degrees = r => r * 180 / Math.PI, radians = d => d * Math.PI / 180;

function wordsOf(text, pageNo, map) {
  const out = [], o = map(0, 0), u = map(1, 0);
  const pageTurn = degrees(Math.atan2(u[1] - o[1], u[0] - o[0])), zoom = Math.hypot(u[0] - o[0], u[1] - o[1]);
  let chars = [];
  const add = (t, box, size, angle) => out.push({ text: t, box, page: pageNo, size, angle });
  const flush = () => {
    if (!chars.length) return;
    const first = chars[0], t = chars.map(c => c.ch).join(""), size = effectiveSize(text, first.i);
    if (first.turn === 0) {
      let [x0, y0, x1, y1] = first.box;
      for (const { box: b } of chars) { x0 = Math.min(x0, b[0]); y0 = Math.min(y0, b[1]); x1 = Math.max(x1, b[2]); y1 = Math.max(y1, b[3]); }
      const a = map(x0, y1);
      if (pageTurn === 0) add(t, [...a, ...map(x1, y0)], size, 0);
      else add(t, [...a, a[0] + (x1 - x0) * zoom, a[1] + (y1 - y0) * zoom], size, pageTurn);
    } else {
      const last = chars[chars.length - 1], ax = Math.cos(radians(-first.turn)), ay = Math.sin(radians(-first.turn));
      const g = last.box, tail = Math.min(Math.abs((g[2] - g[0]) * ax) + Math.abs((g[3] - g[1]) * ay), size);
      const length = Math.max((last.at[0] - first.at[0]) * ax + (last.at[1] - first.at[1]) * ay, 0) + tail;
      const c = map(first.at[0] - ay * 0.93 * size, first.at[1] + ax * 0.93 * size);
      add(t, [...c, c[0] + length * zoom, c[1] + 1.17 * size * zoom], size, pageTurn + first.turn);
    }
    chars = [];
  };
  const count = M._FPDFText_CountChars(text);
  for (let i = 0; i < count; i++) {
    const code = M._FPDFText_GetUnicode(text, i);
    const ch = code < 0x110000 && !(code >= 0xd800 && code < 0xe000) ? String.fromCodePoint(code) : "\ufffd";
    if (/\s/u.test(ch) || code < 32 || code === 0x85 || M._FPDFText_IsGenerated(text, i) === 1) { flush(); continue; }
    let turn = degrees(M._FPDFText_GetCharAngle(text, i)) % 360;
    if (turn < 0) turn += 360;
    if (Math.min(turn, 360 - turn) < 2) turn = 0;
    M._FPDFText_GetLooseCharBox(text, i, scratch);  // left, top, right, bottom
    const box = [f32(0), f32(3), f32(2), f32(1)];
    M._FPDFText_GetCharOrigin(text, i, scratch, scratch + 8);
    const at = [f64(0), f64(1)];
    if (chars.length) {
      const last = chars[chars.length - 1];
      if (Math.abs(turn - last.turn) > 1) flush();
      else if (turn === 0) {
        const h = Math.max(last.box[3] - last.box[1], 0.1);
        if (Math.abs(box[1] - last.box[1]) > 0.5 * h || box[0] - last.box[2] > 0.6 * h || box[0] < last.box[0] - h) flush();
      } else {
        const h = Math.max(effectiveSize(text, i), 0.1), dx = at[0] - last.at[0], dy = at[1] - last.at[1];
        const ax = Math.cos(radians(-turn)), ay = Math.sin(radians(-turn)), along = dx * ax + dy * ay;
        if (Math.abs(-dx * ay + dy * ax) > 0.5 * h || !(along > -h && along < 1.6 * h)) flush();
      }
    }
    chars.push({ ch, box, i, turn, at });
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

/** The word's contrast against its local background, 0..255, and the columns used. */
function pixels(im, word) {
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
  const diff = new Float32Array(w * h);
  index.forEach((i, n) => { if (i >= 0) diff[n] = Math.max(Math.abs(im.data[i] - base[0]), Math.abs(im.data[i + 1] - base[1]), Math.abs(im.data[i + 2] - base[2])); });
  const width = Math.min(W, Math.max(4, Math.round(H * w / h))), small = resize(diff, w, h, width, H), p = new Float32Array(H * W);
  for (let y = 0; y < H; y++) for (let x = 0; x < width; x++) p[y * W + x] = Math.round(small[y * width + x]);
  return { p, width };
}

const normal = t => t.normalize("NFKC").replace(/[\p{Cf}\p{Mn}]/gu, "");
const drawable = c => { const n = c.codePointAt(0); return covered.some(([a, b]) => n >= a && n <= b); };
const comparable = t => { const s = [...normal(t)]; return s.some(c => /[\p{L}\p{N}]/u.test(c)) && s.every(drawable); };
const drawn = new Map();

function reference(text, width) {
  const key = width + "|" + text;
  if (drawn.has(key)) return drawn.get(key);
  const t = normal(text), size = 40, ascent = 38, height = 48;  // DejaVu Sans at 40 px, as Pillow measures it
  let g = new OffscreenCanvas(8, 8).getContext("2d");
  g.font = `${size}px SightlineReference`;
  const w = Math.max(1, Math.trunc(g.measureText(t).width));
  g = new OffscreenCanvas(w, height).getContext("2d", { willReadFrequently: true });
  g.font = `${size}px SightlineReference`;
  g.fillStyle = "#fff";
  g.fillText(t, 0, ascent);
  const rgba = g.getImageData(0, 0, w, height).data, a = new Float32Array(w * height);
  for (let i = 0; i < a.length; i++) a[i] = rgba[i * 4 + 3];
  const small = resize(a, w, height, width, H), out = new Float32Array(H * W);
  for (let y = 0; y < H; y++) for (let x = 0; x < width; x++) out[y * W + x] = small[y * width + x] / 255;
  if (drawn.size > 20000) drawn.clear();
  drawn.set(key, out);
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
  const out = new Float32Array(words.length), n = words.length;
  for (let from = 0; from < n; from += 256) {
    const part = words.slice(from, from + 256), x = new Float32Array(part.length * 2 * H * W);
    part.forEach((w, i) => {
      const { p, width } = pixels(im, w);
      for (let k = 0; k < p.length; k++) x[i * 2 * H * W + k] = p[k] / 255;
      if (comparable(w.text)) x.set(reference(w.text, width), (i * 2 + 1) * H * W);
      else w.symbol = p.some(v => v / 255 >= INK) ? 1 : 0;
    });
    const got = (await session.run({ pairs: new ort.Tensor("float32", x, [part.length, 2, H, W]) })).visible.data;
    part.forEach((w, i) => { out[from + i] = w.symbol ?? got[i]; });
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

export function split(words) {
  const seen = [], hidden = [];
  let run = [];
  const close = () => { if (run.length) hidden.push({ page: run[0].page + 1, text: run.map(w => w.text).join(" "), words: run.length, alarm: run.length >= PASSAGE }); run = []; };
  for (const w of words) {
    if (w.hidden) { if (run.length && run[0].page !== w.page) close(); run.push(w); }
    else { close(); seen.push(w.text); }
  }
  close();
  return { seen: seen.join(" "), hidden };
}
