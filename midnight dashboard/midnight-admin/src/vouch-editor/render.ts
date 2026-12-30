import type { ImageLayer, Layer, ShapeLayer, SlotLayer, Template, TextLayer } from './types';

const WEIGHTS = { regular: 400, medium: 500, semibold: 600, bold: 700 } as const;
const FAMILY = { poppins: 'VE Poppins', playfair: 'VE Playfair' } as const;

let fontsPromise: Promise<void> | null = null;
export function loadFonts(): Promise<void> {
  if (fontsPromise) return fontsPromise;
  const faces = [
    new FontFace(FAMILY.poppins, 'url(/fonts/Poppins-Regular.ttf)', { weight: '400' }),
    new FontFace(FAMILY.poppins, 'url(/fonts/Poppins-Medium.ttf)', { weight: '500' }),
    new FontFace(FAMILY.poppins, 'url(/fonts/Poppins-SemiBold.ttf)', { weight: '600' }),
    new FontFace(FAMILY.poppins, 'url(/fonts/Poppins-Bold.ttf)', { weight: '700' }),
    new FontFace(FAMILY.playfair, 'url(/fonts/PlayfairDisplay-Black.ttf)', { weight: '900' }),
  ];
  fontsPromise = Promise.all(faces.map((f) => f.load().then((loaded) => { document.fonts.add(loaded); }).catch(() => {}))).then(() => {});
  return fontsPromise;
}

export function fontCss(l: TextLayer, size = l.size) {
  return l.font === 'playfair' ? `900 ${size}px "${FAMILY.playfair}", Georgia, serif` : `${WEIGHTS[l.weight]} ${size}px "${FAMILY.poppins}", sans-serif`;
}

export function fillVars(text: string, values: Record<string, string | number>) {
  return text.replace(/\{(\w+)\}/g, (m, k: string) => (k in values ? String(values[k]) : m));
}

export function css(color: string) {
  if (!color) return 'rgba(0,0,0,0)';
  let h = color.slice(1);
  if (h.length === 3) h = h.split('').map((c) => c + c).join('');
  if (h.length === 6) h += 'ff';
  const n = (i: number) => parseInt(h.slice(i, i + 2), 16);
  return `rgba(${n(0)},${n(2)},${n(4)},${(n(6) / 255).toFixed(3)})`;
}

export interface RenderInputs {
  values: Record<string, string | number>;
  slots: Partial<Record<string, HTMLImageElement | null>>;
  assets: Record<string, HTMLImageElement | undefined>;
}

type Ctx = CanvasRenderingContext2D;

function shapePath(ctx: Ctx, w: number, h: number, ellipse: boolean, radius: number, inset = 0) {
  ctx.beginPath();
  const x = inset, y = inset, ww = Math.max(0, w - inset * 2), hh = Math.max(0, h - inset * 2);
  if (ellipse) ctx.ellipse(x + ww / 2, y + hh / 2, ww / 2, hh / 2, 0, 0, Math.PI * 2);
  else if (radius > 0) ctx.roundRect(x, y, ww, hh, Math.min(Math.max(0, radius - inset), ww / 2, hh / 2));
  else ctx.rect(x, y, ww, hh);
}

function gradient(ctx: Ctx, w: number, h: number, c1: string, c2: string, angle: number) {
  const a = (angle * Math.PI) / 180, dx = Math.cos(a), dy = Math.sin(a);
  const span = Math.abs(w * dx) + Math.abs(h * dy);
  const g = ctx.createLinearGradient(w / 2 - (dx * span) / 2, h / 2 - (dy * span) / 2, w / 2 + (dx * span) / 2, h / 2 + (dy * span) / 2);
  g.addColorStop(0, css(c1));
  g.addColorStop(1, css(c2));
  return g;
}

function ring(ctx: Ctx, w: number, h: number, ellipse: boolean, radius: number, width: number, c1: string, c2: string) {
  ctx.save();
  const outer = new Path2D();
  const inner = new Path2D();
  addShape(outer, w, h, ellipse, radius, 0);
  addShape(inner, w, h, ellipse, radius, width);
  outer.addPath(inner);
  ctx.fillStyle = gradient(ctx, w, h, c1, c2, 45);
  ctx.fill(outer, 'evenodd');
  ctx.restore();
}

function addShape(p: Path2D, w: number, h: number, ellipse: boolean, radius: number, inset: number) {
  const x = inset, y = inset, ww = Math.max(0, w - inset * 2), hh = Math.max(0, h - inset * 2);
  if (ellipse) p.ellipse(x + ww / 2, y + hh / 2, ww / 2, hh / 2, 0, 0, Math.PI * 2);
  else if (radius > 0) p.roundRect(x, y, ww, hh, Math.min(Math.max(0, radius - inset), ww / 2, hh / 2));
  else p.rect(x, y, ww, hh);
}

function drawPicture(ctx: Ctx, img: HTMLImageElement, x: number, y: number, w: number, h: number, fit: 'cover' | 'contain', blur: number, k: number) {
  const scale = (fit === 'cover' ? Math.max : Math.min)(w / img.naturalWidth, h / img.naturalHeight);
  const iw = img.naturalWidth * scale, ih = img.naturalHeight * scale;
  if (blur) ctx.filter = `blur(${(blur / 2) * k}px)`;
  ctx.drawImage(img, x + (w - iw) / 2, y + (h - ih) / 2, iw, ih);
  ctx.filter = 'none';
}

export function wrapText(ctx: Ctx, text: string, width: number, spacing: number, maxLines: number): string[] {
  const measure = (s: string) => ctx.measureText(s).width + spacing * Math.max(s.length - 1, 0);
  const clip = (s: string) => {
    if (measure(s) <= width) return s;
    while (s && measure(s + '…') > width) s = s.slice(0, -1);
    return s.trimEnd() + '…';
  };
  const lines: string[] = [];
  for (const paragraph of text.split('\n')) {
    let line = '';
    for (const word of paragraph.split(' ')) {
      const trial = line ? `${line} ${word}` : word;
      if (measure(trial) <= width || !line) line = measure(trial) <= width ? trial : clip(trial);
      else {
        lines.push(line);
        line = measure(word) <= width ? word : clip(word);
      }
    }
    lines.push(line);
  }
  if (maxLines && lines.length > maxLines) {
    lines.length = maxLines;
    if (!lines[maxLines - 1].endsWith('…')) lines[maxLines - 1] = clip(lines[maxLines - 1] + '…');
  }
  return lines;
}

function drawText(ctx: Ctx, l: TextLayer, values: Record<string, string | number>) {
  let text = fillVars(l.text, values);
  if (l.uppercase) text = text.toUpperCase();
  ctx.font = fontCss(l);
  const lines = wrapText(ctx, text, l.w, l.letterSpacing, Math.round(l.maxLines));
  const lh = l.size * l.lineHeight;
  const total = lh * lines.length;
  const top = l.valign === 'top' ? 0 : l.valign === 'middle' ? (l.h - total) / 2 : l.h - total;
  const m = ctx.measureText('Hg');
  const ascent = m.fontBoundingBoxAscent ?? l.size * 0.9, descent = m.fontBoundingBoxDescent ?? l.size * 0.25;
  ctx.textBaseline = 'alphabetic';
  ctx.lineJoin = 'round';
  ctx.fillStyle = css(l.color);
  ctx.strokeStyle = css(l.strokeColor);
  ctx.lineWidth = l.strokeWidth * 2;
  lines.forEach((line, i) => {
    const width = ctx.measureText(line).width + l.letterSpacing * Math.max(line.length - 1, 0);
    let x = l.align === 'left' ? 0 : l.align === 'center' ? (l.w - width) / 2 : l.w - width;
    const y = top + i * lh + lh / 2 + (ascent - descent) / 2;
    const chunks = l.letterSpacing ? [...line] : [line];
    for (const c of chunks) {
      if (l.strokeWidth > 0) ctx.strokeText(c, x, y);
      ctx.fillText(c, x, y);
      x += ctx.measureText(c).width + l.letterSpacing;
    }
  });
}

function starPath(ctx: Ctx, cx: number, cy: number, r: number) {
  ctx.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = Math.PI / 2 + (i * Math.PI) / 5, rr = i % 2 === 0 ? r : r * 0.47;
    const px = cx + rr * Math.cos(a), py = cy - rr * Math.sin(a);
    if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }
  ctx.closePath();
}

function drawSlot(ctx: Ctx, l: SlotLayer, inputs: RenderInputs, k: number) {
  if (l.slot === 'stars') {
    const star = Math.min(l.h, l.w / (5 + 4 * l.starGap));
    const total = star * 5 + star * l.starGap * 4;
    const x0 = l.align === 'left' ? 0 : l.align === 'center' ? (l.w - total) / 2 : l.w - total;
    const rating = Number(inputs.values.rating) || 0;
    for (let i = 0; i < 5; i++) {
      starPath(ctx, x0 + star / 2 + i * star * (1 + l.starGap), l.h / 2 + star * 0.04, star / 2);
      ctx.fillStyle = css(i < rating ? l.starOn : l.starOff);
      ctx.fill();
    }
    return;
  }
  const ellipse = l.shape === 'circle';
  const radius = l.shape === 'rounded' ? l.radius : 0;
  const ringW = l.slot.startsWith('avatar') ? l.ringWidth : 0;
  const inset = ringW + (ringW ? l.ringGap : 0);
  const img = inputs.slots[l.slot];
  ctx.save();
  shapePath(ctx, l.w, l.h, ellipse, radius, inset);
  ctx.clip();
  if (img) drawPicture(ctx, img, inset, inset, l.w - inset * 2, l.h - inset * 2, l.fit, l.imgBlur, k);
  else if (l.slot.startsWith('avatar')) {
    ctx.fillStyle = '#342e42';
    ctx.fillRect(0, 0, l.w, l.h);
    const name = String(inputs.values[l.slot === 'avatar_customer' ? 'customer' : 'helper'] ?? '?');
    ctx.fillStyle = '#f6f5fc';
    ctx.font = `700 ${Math.min(l.w, l.h) * 0.42}px "${FAMILY.poppins}", sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText((name[0] ?? '?').toUpperCase(), l.w / 2, l.h / 2);
    ctx.textAlign = 'left';
  }
  ctx.restore();
  if (ringW) ring(ctx, l.w, l.h, ellipse, radius, ringW, l.ringColor, l.ringColor2);
}

function drawShape(ctx: Ctx, l: ShapeLayer) {
  const ellipse = l.type === 'ellipse';
  shapePath(ctx, l.w, l.h, ellipse, l.radius);
  ctx.fillStyle = l.fill2 ? gradient(ctx, l.w, l.h, l.fill, l.fill2, l.angle) : css(l.fill);
  ctx.fill();
  if (l.stroke && l.strokeWidth > 0) ring(ctx, l.w, l.h, ellipse, l.radius, l.strokeWidth, l.stroke, l.stroke);
}

function drawImage(ctx: Ctx, l: ImageLayer, inputs: RenderInputs, k: number) {
  const img = inputs.assets[l.src];
  if (!img) return;
  ctx.save();
  shapePath(ctx, l.w, l.h, false, l.radius);
  ctx.clip();
  drawPicture(ctx, img, 0, 0, l.w, l.h, l.fit, l.imgBlur, k);
  ctx.restore();
}

export function renderTemplate(canvas: HTMLCanvasElement, t: Template, inputs: RenderInputs, k: number) {
  const W = Math.max(1, Math.round(t.width * k)), H = Math.max(1, Math.round(t.height * k));
  if (canvas.width !== W) canvas.width = W;
  if (canvas.height !== H) canvas.height = H;
  const ctx = canvas.getContext('2d')!;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = css(t.background || '#120f1a');
  ctx.fillRect(0, 0, W, H);
  const tile = document.createElement('canvas');
  for (const l of t.layers) {
    if (!l.visible || l.opacity <= 0) continue;
    drawLayer(ctx, tile, l, inputs, k, canvas);
  }
}

function drawLayer(ctx: Ctx, tile: HTMLCanvasElement, l: Layer, inputs: RenderInputs, k: number, canvas: HTMLCanvasElement) {
  const tw = Math.max(1, Math.round(l.w * k)), th = Math.max(1, Math.round(l.h * k));
  tile.width = tw;
  tile.height = th;
  const tc = tile.getContext('2d')!;
  tc.setTransform(k, 0, 0, k, 0, 0);
  if (l.type === 'rect' || l.type === 'ellipse') drawShape(tc, l);
  else if (l.type === 'text') drawText(tc, l, inputs.values);
  else if (l.type === 'image') drawImage(tc, l, inputs, k);
  else if (l.type === 'slot') drawSlot(tc, l, inputs, k);

  const cx = (l.x + l.w / 2) * k, cy = (l.y + l.h / 2) * k;
  const rot = (l.rotation * Math.PI) / 180;

  if ((l.type === 'rect' || l.type === 'ellipse') && l.blur > 0 && !l.feather) {
    const snap = document.createElement('canvas');
    snap.width = canvas.width;
    snap.height = canvas.height;
    snap.getContext('2d')!.drawImage(canvas, 0, 0);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(rot);
    ctx.translate(-tw / 2, -th / 2);
    ctx.scale(k, k);
    shapePath(ctx, l.w, l.h, l.type === 'ellipse', l.radius);
    ctx.clip();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = l.opacity;
    ctx.filter = `blur(${(l.blur / 2) * k}px)`;
    ctx.drawImage(snap, 0, 0);
    ctx.restore();
  }

  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(rot);
  ctx.globalAlpha = l.opacity;
  const feather = l.type === 'rect' || l.type === 'ellipse' ? l.feather : 0;
  if (feather) ctx.filter = `blur(${(feather / 2) * k}px)`;
  if (l.shadowBlur || l.shadowY) {
    ctx.shadowColor = css(l.shadowColor);
    ctx.shadowBlur = l.shadowBlur * k;
    ctx.shadowOffsetY = l.shadowY * k;
  }
  ctx.drawImage(tile, -tw / 2, -th / 2);
  ctx.restore();
}

export function hitLayer(l: Layer, px: number, py: number) {
  const cx = l.x + l.w / 2, cy = l.y + l.h / 2;
  const a = (-l.rotation * Math.PI) / 180;
  const dx = px - cx, dy = py - cy;
  const lx = dx * Math.cos(a) - dy * Math.sin(a), ly = dx * Math.sin(a) + dy * Math.cos(a);
  return Math.abs(lx) <= l.w / 2 && Math.abs(ly) <= l.h / 2;
}

export function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });
}
