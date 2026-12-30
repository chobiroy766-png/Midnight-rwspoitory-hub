import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ChevronDown, Circle, Download, Eye, EyeOff, FileJson, Image as ImageIcon, LayoutTemplate, Maximize, Minus, Plus, Redo2, RefreshCw,
  ArrowDown, ArrowUp, BookmarkPlus, ChevronLeft, Copy, Inbox, Layers as LayersIcon, Lock, MoreHorizontal, RotateCw, SlidersHorizontal, Unlock, X, Rocket, Send, Save, Sparkles, Square, Star, Trash2, Type, Undo2, Upload, UserRound,
} from 'lucide-react';
import { cardStudio, vouchTemplate } from '../api/client';
import { MySubmissions, SubmissionsDrawer, SubmitDialog, useSubmissionCount } from './Submissions';
import { PageHeader, Spinner, Toggle } from '../components/ui/basics';
import { ConfirmDialog, Modal, Popover } from '../components/ui/overlays';
import { cn } from '../lib/format';
import { isTyping } from '../lib/hooks';
import { useLiveEvent } from '../lib/live';
import { AiConnector } from './AiConnector';
import { useToast } from '../lib/toast';
import { CanvasProperties, LayerProperties, LayersList } from './panels';
import { PRESETS, starterTemplate, type Preset } from './presets';
import { hitLayer, loadFonts, loadImage, renderTemplate, type RenderInputs } from './render';
import { SLOT_META, clamp, makeLayer, newId, normalizeTemplate, type DesignSummary, type Layer, type SlotKind, type Template, type TemplateState } from './types';


interface History { past: Template[]; present: Template; future: Template[] }

function useHistory(initial: Template) {
  const [h, setH] = useState<History>({ past: [], present: initial, future: [] });
  const last = useRef<{ key?: string; t: number }>({ t: 0 });
  const set = useCallback((next: Template | ((t: Template) => Template), key?: string) => {
    const now = Date.now();
    const same = !!key && last.current.key === key && (key.startsWith('drag') || now - last.current.t < 1200);
    last.current = { key, t: now };
    setH((s) => {
      const value = typeof next === 'function' ? next(s.present) : next;
      if (value === s.present) return s;
      return same ? { ...s, present: value, future: [] } : { past: [...s.past.slice(-99), s.present], present: value, future: [] };
    });
  }, []);
  const undo = useCallback(() => setH((s) => (s.past.length ? { past: s.past.slice(0, -1), present: s.past[s.past.length - 1], future: [s.present, ...s.future] } : s)), []);
  const redo = useCallback(() => setH((s) => (s.future.length ? { past: [...s.past, s.present], present: s.future[0], future: s.future.slice(1) } : s)), []);
  const reset = useCallback((t: Template) => { last.current = { t: 0 }; setH({ past: [], present: t, future: [] }); }, []);
  const breakChain = useCallback(() => { last.current = { t: 0 }; }, []);
  return { tpl: h.present, set, undo, redo, reset, breakChain, canUndo: h.past.length > 0, canRedo: h.future.length > 0 };
}


type Handle = { hx: -1 | 0 | 1; hy: -1 | 0 | 1 };
const HANDLES: Handle[] = [
  { hx: -1, hy: -1 }, { hx: 0, hy: -1 }, { hx: 1, hy: -1 }, { hx: 1, hy: 0 },
  { hx: 1, hy: 1 }, { hx: 0, hy: 1 }, { hx: -1, hy: 1 }, { hx: -1, hy: 0 },
];
const CURSORS = ['nwse', 'ns', 'nesw', 'ew', 'nwse', 'ns', 'nesw', 'ew'];

type Guide = { axis: 'x' | 'y'; at: number };
type Op =
  | { kind: 'move'; id: string; start: Layer; px: number; py: number; key: string }
  | { kind: 'resize'; id: string; start: Layer; px: number; py: number; handle: Handle; key: string }
  | { kind: 'rotate'; id: string; start: Layer; key: string };

const SNAP = 6;

function snapTargets(tpl: Template, skip: string) {
  const xs = [0, tpl.width / 2, tpl.width], ys = [0, tpl.height / 2, tpl.height];
  for (const l of tpl.layers) {
    if (l.id === skip || !l.visible || l.rotation) continue;
    xs.push(l.x, l.x + l.w / 2, l.x + l.w);
    ys.push(l.y, l.y + l.h / 2, l.y + l.h);
  }
  return { xs, ys };
}

function bestSnap(points: number[], targets: number[], threshold: number): { delta: number; at: number } | null {
  let best: { delta: number; at: number } | null = null;
  for (const p of points) for (const t of targets) {
    const d = t - p;
    if (Math.abs(d) <= threshold && (!best || Math.abs(d) < Math.abs(best.delta))) best = { delta: d, at: t };
  }
  return best;
}

const round = (v: number) => Math.round(v * 10) / 10;


const LOCAL_KEY = 'midnight-card-studio';
const MOBILE_QUERY = '(max-width: 1023px)';

type Sheet = 'add' | 'edit' | 'layers' | 'templates' | 'more' | null;

function useIsMobile() {
  const [mobile, setMobile] = useState(() => typeof window !== 'undefined' && window.matchMedia(MOBILE_QUERY).matches);
  useEffect(() => {
    const mq = window.matchMedia(MOBILE_QUERY);
    const h = () => setMobile(mq.matches);
    mq.addEventListener('change', h);
    return () => mq.removeEventListener('change', h);
  }, []);
  return mobile;
}

function buzz() {
  try { navigator.vibrate?.(8); } catch {  }
}

function readLocal(): Template | null {
  try {
    const raw = localStorage.getItem(LOCAL_KEY);
    return raw ? normalizeTemplate(JSON.parse(raw)) : null;
  } catch { return null; }
}

export default function VouchEditor({ studio = false }: { studio?: boolean }) {
  const api = studio ? cardStudio : vouchTemplate;
  const toast = useToast();
  const hist = useHistory(starterTemplate());
  const { tpl, set } = hist;
  const [server, setServer] = useState<TemplateState | null>(null);
  const [loading, setLoading] = useState(true);
  const [savedJson, setSavedJson] = useState('');
  const [selected, setSelected] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [zoom, setZoom] = useState(0.6);
  const [showSlots, setShowSlots] = useState(true);
  const [guides, setGuides] = useState<Guide[]>([]);
  const [busy, setBusy] = useState<'' | 'save' | 'publish' | 'toggle' | 'upload'>('');
  const [inputs, setInputs] = useState<RenderInputs>({ values: {}, slots: {}, assets: {} });
  const [sampleId, setSampleId] = useState<number | undefined>();
  const [fontsReady, setFontsReady] = useState(false);
  const [preview, setPreview] = useState<{ open: boolean; url?: string; loading?: boolean; error?: string }>({ open: false });
  const [confirmPreset, setConfirmPreset] = useState<Preset | null>(null);
  const [opRef] = useState<{ op: Op | null }>({ op: null });
  const [fitRequest, setFitRequest] = useState(0);
  const [imported, setImported] = useState<Template | null>(null);
  const [aiOpen, setAiOpen] = useState(false);
  const [designs, setDesigns] = useState<DesignSummary[]>([]);
  const [confirmDesign, setConfirmDesign] = useState<DesignSummary | null>(null);
  const [naming, setNaming] = useState<{ open: boolean; name: string }>({ open: false, name: '' });
  const [aiDraft, setAiDraft] = useState(false);
  const mobile = useIsMobile();
  const navigate = useNavigate();
  const [sheet, setSheet] = useState<Sheet>(null);
  const [hint, setHint] = useState(true);
  const [autoSaved, setAutoSaved] = useState(true);
  const touches = useRef(new Map<number, { x: number; y: number }>());
  const gesture = useRef<{ kind: 'pan'; x: number; y: number; sl: number; st: number } | { kind: 'pinch'; d: number; z: number; mx: number; my: number; sl: number; st: number } | null>(null);
  const lastTap = useRef<{ id: string; t: number }>({ id: '', t: 0 });
  const [submitOpen, setSubmitOpen] = useState(false);
  const [mineOpen, setMineOpen] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(() => !studio && new URLSearchParams(window.location.search).has('submissions'));

  const canvasRef = useRef<HTMLCanvasElement>(null);
  const boardRef = useRef<HTMLDivElement>(null);
  const viewportRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const importRef = useRef<HTMLInputElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const clipboard = useRef<Layer | null>(null);

  const layer = tpl.layers.find((l) => l.id === selected) ?? null;
  const dirty = savedJson !== '' && JSON.stringify(tpl) !== savedJson;


  useEffect(() => {
    loadFonts().then(() => setFontsReady(true));
    api.get().then((st) => {
      setServer(st);
      const t = normalizeTemplate((studio ? readLocal() : null) ?? st.draft ?? st.live ?? starterTemplate());
      hist.reset(t);
      setSavedJson(JSON.stringify(t));
    }, (e) => toast.apiError(e, 'Could not load the template')).finally(() => setLoading(false));
  }, []);

  const loadDesigns = useCallback(() => {
    if (studio) return;
    vouchTemplate.designs().then((r) => setDesigns(r.designs), () => {});
  }, []);
  useEffect(() => { loadDesigns(); }, [loadDesigns]);

  const loadDraftFromServer = async () => {
    try {
      const st = await vouchTemplate.get();
      setServer(st);
      const t = normalizeTemplate(st.draft ?? st.live ?? starterTemplate());
      hist.reset(t);
      setSavedJson(JSON.stringify(t));
      setSelected(null);
    } catch (e) { toast.apiError(e, 'Could not load the draft'); }
    setAiDraft(false);
  };

  useLiveEvent('vouch_template.updated', (ev) => {
    if (studio) return;
    if (ev.what === 'designs') { loadDesigns(); return; }
    if (dirty) { setAiDraft(true); return; }
    void loadDraftFromServer().then(() => toast.info(ev.what === 'live' ? 'The AI published a new card' : 'The AI saved a new draft', 'It is loaded on the canvas.'));
  });

  const loadDesign = async (d: DesignSummary) => {
    try {
      const full = await vouchTemplate.design(d.id);
      hist.set(normalizeTemplate(full.template));
      setSelected(null);
      toast.success(`Loaded “${d.name}”`, 'Save the draft or publish to keep it.');
    } catch (e) { toast.apiError(e, 'Could not load the design'); }
  };

  const saveDesign = async () => {
    try {
      const r = await vouchTemplate.saveDesign(naming.name, tpl);
      setDesigns(r.designs);
      setNaming({ open: false, name: '' });
      toast.success('Saved to the library');
    } catch (e) { toast.apiError(e, 'Could not save the design'); }
  };

  const removeDesign = async (d: DesignSummary) => {
    try { setDesigns((await vouchTemplate.deleteDesign(d.id)).designs); } catch (e) { toast.apiError(e, 'Could not delete it'); }
  };

  const loadSample = useCallback((id?: number) => {
    api.sample(id).then(async (s) => {
      setSampleId(s.vouch_id);
      const slots: RenderInputs['slots'] = {};
      await Promise.all(Object.entries(s.images).map(async ([k, src]) => { slots[k] = src ? await loadImage(src).catch(() => null) : null; }));
      setInputs((p) => ({ ...p, values: s.values, slots }));
    }, (e) => toast.apiError(e, 'Could not load the sample vouch'));
  }, [toast]);
  useEffect(() => { loadSample(); }, [loadSample]);

  useEffect(() => {
    const missing = tpl.layers.filter((l) => l.type === 'image' && l.src && !(l.src in inputs.assets)).map((l) => (l as { src: string }).src);
    if (!missing.length) return;
    setInputs((p) => ({ ...p, assets: { ...p.assets, ...Object.fromEntries(missing.map((m) => [m, undefined])) } }));
    missing.forEach((id) => loadImage(api.assetUrl(id)).then((img) => setInputs((p) => ({ ...p, assets: { ...p.assets, [id]: img } })), () => {}));
  }, [tpl.layers, inputs.assets]);


  useEffect(() => {
    const c = canvasRef.current;
    if (!c) return;
    const id = requestAnimationFrame(() => renderTemplate(c, tpl, inputs, zoom * (window.devicePixelRatio || 1)));
    return () => cancelAnimationFrame(id);
  }, [tpl, inputs, zoom, fontsReady]);

  const fit = useCallback(() => {
    const v = viewportRef.current;
    if (!v) return;
    const room = mobile ? 40 : 80;
    setZoom(clamp(Math.min((v.clientWidth - room) / tpl.width, (v.clientHeight - room) / tpl.height), 0.05, 3));
  }, [tpl.width, tpl.height, mobile]);
  useEffect(() => { if (!loading) fit(); }, [loading, fitRequest]);


  const patchLayer = useCallback((id: string, patch: Partial<Layer>, key?: string) => {
    set((t) => ({ ...t, layers: t.layers.map((l) => (l.id === id ? ({ ...l, ...patch } as Layer) : l)) }), key);
  }, [set]);

  const addLayer = useCallback((l: Layer) => {
    set((t) => ({ ...t, layers: [...t.layers, l] }));
    setSelected(l.id);
  }, [set]);

  const centered = (w: number, h: number) => ({ x: Math.round((tpl.width - w) / 2), y: Math.round((tpl.height - h) / 2) });

  const add = (type: 'text' | 'rect' | 'ellipse') => {
    const l = makeLayer(type);
    addLayer({ ...l, ...centered(l.w, l.h) } as Layer);
  };
  const addSlot = (slot: SlotKind) => {
    const l = makeLayer('slot', { slot });
    addLayer({ ...l, ...centered(l.w, l.h) } as Layer);
  };

  const remove = useCallback((id: string) => {
    set((t) => ({ ...t, layers: t.layers.filter((l) => l.id !== id) }));
    setSelected(null);
  }, [set]);

  const duplicate = useCallback((id: string) => {
    const src = tpl.layers.find((l) => l.id === id);
    if (!src) return;
    const copy = { ...src, id: newId(), name: `${src.name} copy`, x: src.x + 20, y: src.y + 20, locked: false } as Layer;
    set((t) => {
      const i = t.layers.findIndex((l) => l.id === id);
      const layers = [...t.layers];
      layers.splice(i + 1, 0, copy);
      return { ...t, layers };
    });
    setSelected(copy.id);
  }, [tpl.layers, set]);

  const move = useCallback((id: string, dir: 1 | -1) => {
    set((t) => {
      const i = t.layers.findIndex((l) => l.id === id), j = i + dir;
      if (i < 0 || j < 0 || j >= t.layers.length) return t;
      const layers = [...t.layers];
      [layers[i], layers[j]] = [layers[j], layers[i]];
      return { ...t, layers };
    });
  }, [set]);

  const reorder = useCallback((from: string, to: string) => {
    set((t) => {
      const layers = [...t.layers];
      const i = layers.findIndex((l) => l.id === from);
      const [item] = layers.splice(i, 1);
      const j = layers.findIndex((l) => l.id === to);
      layers.splice(i <= j ? j + 1 : j, 0, item);
      return { ...t, layers };
    });
  }, [set]);


  const toBoard = (e: { clientX: number; clientY: number }) => {
    const r = boardRef.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left) / zoom, y: (e.clientY - r.top) / zoom };
  };

  const pick = (x: number, y: number) => [...tpl.layers].reverse().find((l) => l.visible && !l.locked && hitLayer(l, x, y)) ?? null;

  const onBoardDown = (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    const p = toBoard(e);
    const hit = (layer && !layer.locked && layer.visible && hitLayer(layer, p.x, p.y)) ? layer : pick(p.x, p.y);
    if (!hit) { setSelected(null); return; }
    if (e.pointerType === 'touch') {
      const now = Date.now();
      if (lastTap.current.id === hit.id && now - lastTap.current.t < 320 && hit.type === 'text') {
        setSelected(hit.id);
        setSheet('edit');
        lastTap.current = { id: '', t: 0 };
        setTimeout(() => { textRef.current?.focus(); textRef.current?.select(); }, 120);
        e.preventDefault();
        return;
      }
      lastTap.current = { id: hit.id, t: now };
      setHint(false);
    }
    setSelected(hit.id);
    opRef.op = { kind: 'move', id: hit.id, start: hit, px: p.x, py: p.y, key: `drag-${newId()}` };
    e.preventDefault();
  };

  const startResize = (e: React.PointerEvent, handle: Handle) => {
    if (!layer) return;
    e.stopPropagation();
    e.preventDefault();
    const p = toBoard(e);
    opRef.op = { kind: 'resize', id: layer.id, start: layer, px: p.x, py: p.y, handle, key: `drag-${newId()}` };
  };

  const startRotate = (e: React.PointerEvent) => {
    if (!layer) return;
    e.stopPropagation();
    e.preventDefault();
    opRef.op = { kind: 'rotate', id: layer.id, start: layer, key: `drag-${newId()}` };
  };

  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      const op = opRef.op;
      if (!op || !boardRef.current) return;
      const p = toBoard(e);
      const s = op.start;
      const thr = SNAP / zoom;
      const snapping = !e.altKey;
      if (op.kind === 'move') {
        let x = s.x + (p.x - op.px), y = s.y + (p.y - op.py);
        const g: Guide[] = [];
        if (snapping && !s.rotation) {
          const { xs, ys } = snapTargets(tpl, s.id);
          const sx = bestSnap([x, x + s.w / 2, x + s.w], xs, thr);
          const sy = bestSnap([y, y + s.h / 2, y + s.h], ys, thr);
          if (sx) { x += sx.delta; g.push({ axis: 'x', at: sx.at }); }
          if (sy) { y += sy.delta; g.push({ axis: 'y', at: sy.at }); }
        }
        setGuides(g);
        patchLayer(s.id, { x: round(x), y: round(y) }, op.key);
      } else if (op.kind === 'resize') {
        const { hx, hy } = op.handle;
        const a = (s.rotation * Math.PI) / 180, cos = Math.cos(a), sin = Math.sin(a);
        const dx = p.x - op.px, dy = p.y - op.py;
        const lx = dx * cos + dy * sin, ly = -dx * sin + dy * cos;
        let w = Math.max(4, s.w + hx * lx), h = Math.max(4, s.h + hy * ly);
        if (e.shiftKey && hx && hy) {
          const k = Math.max(w / s.w, h / s.h);
          w = s.w * k; h = s.h * k;
        }
        const g: Guide[] = [];
        if (snapping && !s.rotation) {
          const { xs, ys } = snapTargets(tpl, s.id);
          if (hx) {
            const edge = hx > 0 ? s.x + w : s.x + s.w - w;
            const sx = bestSnap([edge], xs, thr);
            if (sx) { w += hx * sx.delta; g.push({ axis: 'x', at: sx.at }); }
          }
          if (hy) {
            const edge = hy > 0 ? s.y + h : s.y + s.h - h;
            const sy = bestSnap([edge], ys, thr);
            if (sy) { h += hy * sy.delta; g.push({ axis: 'y', at: sy.at }); }
          }
        }
        setGuides(g);
        const dcl = (hx * (w - s.w)) / 2, dcy = (hy * (h - s.h)) / 2;
        const cx = s.x + s.w / 2 + dcl * cos - dcy * sin, cy = s.y + s.h / 2 + dcl * sin + dcy * cos;
        patchLayer(s.id, { w: round(w), h: round(h), x: round(cx - w / 2), y: round(cy - h / 2) }, op.key);
      } else {
        const cx = s.x + s.w / 2, cy = s.y + s.h / 2;
        let deg = (Math.atan2(p.y - cy, p.x - cx) * 180) / Math.PI + 90;
        if (deg > 180) deg -= 360;
        deg = e.shiftKey ? Math.round(deg / 15) * 15 : Math.abs(deg) < 2 ? 0 : Math.round(deg * 10) / 10;
        patchLayer(s.id, { rotation: deg }, op.key);
      }
    };
    const onUp = () => {
      if (opRef.op) hist.breakChain();
      opRef.op = null;
      setGuides([]);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    return () => { window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp); };
  });

  const onBoardMove = (e: React.PointerEvent) => {
    if (opRef.op || e.pointerType === 'touch') return;
    const p = toBoard(e);
    setHover(pick(p.x, p.y)?.id ?? null);
  };

  const onDoubleClick = (e: React.MouseEvent) => {
    const p = toBoard(e);
    const hit = pick(p.x, p.y);
    if (hit?.type === 'text') { setSelected(hit.id); requestAnimationFrame(() => { textRef.current?.focus(); textRef.current?.select(); }); }
  };


  const onViewDown = (e: React.PointerEvent) => {
    if (e.pointerType !== 'touch') {
      if (e.target === e.currentTarget) setSelected(null);
      return;
    }
    const v = viewportRef.current;
    if (!v) return;
    touches.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    setHint(false);
    if (touches.current.size >= 2) {
      opRef.op = null;
      setGuides([]);
      const [a, b] = [...touches.current.values()];
      const r = v.getBoundingClientRect();
      gesture.current = { kind: 'pinch', d: Math.hypot(a.x - b.x, a.y - b.y) || 1, z: zoom, mx: (a.x + b.x) / 2 - r.left, my: (a.y + b.y) / 2 - r.top, sl: v.scrollLeft, st: v.scrollTop };
    } else if (!opRef.op) {
      if (e.target === e.currentTarget || !boardRef.current?.contains(e.target as Node)) setSelected(null);
      gesture.current = { kind: 'pan', x: e.clientX, y: e.clientY, sl: v.scrollLeft, st: v.scrollTop };
    }
  };

  const onViewMove = (e: React.PointerEvent) => {
    if (e.pointerType !== 'touch' || !touches.current.has(e.pointerId)) return;
    touches.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const v = viewportRef.current, g = gesture.current;
    if (!v || !g) return;
    if (g.kind === 'pan') {
      v.scrollLeft = g.sl - (e.clientX - g.x);
      v.scrollTop = g.st - (e.clientY - g.y);
    } else if (touches.current.size >= 2) {
      const [a, b] = [...touches.current.values()];
      const nz = clamp(g.z * (Math.hypot(a.x - b.x, a.y - b.y) / g.d), 0.05, 4);
      const r = v.getBoundingClientRect();
      const mx = (a.x + b.x) / 2 - r.left, my = (a.y + b.y) / 2 - r.top;
      setZoom(nz);
      requestAnimationFrame(() => {
        v.scrollLeft = (g.sl + g.mx) * (nz / g.z) - mx;
        v.scrollTop = (g.st + g.my) * (nz / g.z) - my;
      });
    }
  };

  const onViewUp = (e: React.PointerEvent) => {
    if (e.pointerType !== 'touch') return;
    touches.current.delete(e.pointerId);
    if (touches.current.size === 0) gesture.current = null;
    else if (gesture.current?.kind === 'pinch' && touches.current.size === 1) gesture.current = null;
  };

  useEffect(() => {
    if (!mobile) return undefined;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = prev; };
  }, [mobile]);

  useEffect(() => {
    if (loading) return undefined;
    const id = requestAnimationFrame(() => fit());
    return () => cancelAnimationFrame(id);
  }, [mobile, sheet === null, loading]);

  useEffect(() => {
    if (!mobile || !hint) return undefined;
    const t = setTimeout(() => setHint(false), 5000);
    return () => clearTimeout(t);
  }, [mobile, hint]);

  useEffect(() => {
    if (!studio || loading) return undefined;
    setAutoSaved(false);
    const t = setTimeout(() => {
      try { localStorage.setItem(LOCAL_KEY, JSON.stringify(tpl)); } catch {  }
      setSavedJson(JSON.stringify(tpl));
      setAutoSaved(true);
    }, 700);
    return () => clearTimeout(t);
  }, [tpl, studio, loading]);

  const onWheel = (e: React.WheelEvent) => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    setZoom((z) => clamp(z * (e.deltaY < 0 ? 1.1 : 1 / 1.1), 0.1, 4));
  };


  const save = useCallback(async () => {
    if (studio) {
      try { localStorage.setItem(LOCAL_KEY, JSON.stringify(tpl)); } catch {  }
      setSavedJson(JSON.stringify(tpl));
      toast.success('Saved on this device', 'Send it to the team when you are happy with it.');
      return;
    }
    setBusy('save');
    try {
      const st = await vouchTemplate.saveDraft(tpl);
      setServer(st);
      setSavedJson(JSON.stringify(tpl));
      toast.success('Draft saved', 'New vouch cards still use the published version.');
    } catch (e) { toast.apiError(e, 'Could not save'); }
    setBusy('');
  }, [tpl, toast, studio]);

  const publish = async (t: Template = tpl) => {
    setBusy('publish');
    try {
      const st = await vouchTemplate.publish(t);
      setServer(st);
      setSavedJson(JSON.stringify(t));
      toast.success('Published', 'New vouch cards use this design from now on.');
    } catch (e) { toast.apiError(e, 'Could not publish'); }
    setBusy('');
  };

  const toggle = async (enabled: boolean) => {
    setBusy('toggle');
    try {
      setServer(await vouchTemplate.setEnabled(enabled));
      toast.success(enabled ? 'Custom card on' : 'Built-in card on', enabled ? 'New vouches use your published design.' : 'New vouches use the original card again.');
    } catch (e) { toast.apiError(e, 'Could not switch'); }
    setBusy('');
  };

  const openPreview = async () => {
    setPreview((p) => ({ open: true, url: p.url, loading: true }));
    try {
      const url = await api.preview(tpl, sampleId);
      setPreview((p) => { if (p.url) URL.revokeObjectURL(p.url); return { open: true, url }; });
    } catch (e) {
      setPreview({ open: true, error: (e as Error).message });
    }
  };


  const applyPreset = async (preset: Preset) => {
    if (!preset.image) {
      hist.set(preset.make());
      setSelected(null);
      return;
    }
    setBusy('upload');
    try {
      const blob = await (await fetch(preset.image)).blob();
      const data = await shrink(new File([blob], 'template.webp', { type: blob.type }));
      const { id } = await api.upload(data);
      const img = await loadImage(data);
      setInputs((p) => ({ ...p, assets: { ...p.assets, [id]: img } }));
      const t = preset.make(id);
      hist.set(t);
      setSelected(null);
      if (t.width !== tpl.width || t.height !== tpl.height) requestAnimationFrame(() => setFitRequest((n) => n + 1));
    } catch (e) { toast.apiError(e, 'Could not load the template'); }
    setBusy('');
  };

  const upload = async (file: File) => {
    setBusy('upload');
    try {
      const data = await shrink(file);
      const { id } = await api.upload(data);
      const img = await loadImage(data);
      setInputs((p) => ({ ...p, assets: { ...p.assets, [id]: img } }));
      const k = Math.min(1, (tpl.width * 0.6) / img.naturalWidth, (tpl.height * 0.6) / img.naturalHeight);
      const w = Math.round(img.naturalWidth * k), h = Math.round(img.naturalHeight * k);
      addLayer(makeLayer('image', { src: id, name: file.name.replace(/\.[^.]+$/, '').slice(0, 40) || 'Image', w, h, ...centered(w, h) }));
    } catch (e) { toast.apiError(e, 'Could not upload the image'); }
    setBusy('');
  };

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(tpl, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'vouch-template.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };

  const importJson = async (file: File) => {
    try {
      const t = normalizeTemplate(JSON.parse(await file.text()));
      hist.set(t);
      setSelected(null);
      setImported(t);
    } catch { toast.error('Could not import', 'That file is not a vouch template.'); }
  };


  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); if (!busy) void save(); return; }
      if (isTyping(e)) return;
      if (mod && e.key.toLowerCase() === 'z') { e.preventDefault(); (e.shiftKey ? hist.redo : hist.undo)(); return; }
      if (mod && e.key.toLowerCase() === 'y') { e.preventDefault(); hist.redo(); return; }
      if (mod && e.key.toLowerCase() === 'v' && clipboard.current) {
        e.preventDefault();
        const c = { ...clipboard.current, id: newId(), x: clipboard.current.x + 20, y: clipboard.current.y + 20 } as Layer;
        clipboard.current = c;
        addLayer(c);
        return;
      }
      if (!layer) { if (e.key === '0' && mod) { e.preventDefault(); fit(); } return; }
      if (mod && e.key.toLowerCase() === 'c') { clipboard.current = { ...layer }; return; }
      if (mod && e.key.toLowerCase() === 'd') { e.preventDefault(); duplicate(layer.id); return; }
      if (mod && e.key === ']') { e.preventDefault(); move(layer.id, 1); return; }
      if (mod && e.key === '[') { e.preventDefault(); move(layer.id, -1); return; }
      if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); remove(layer.id); return; }
      if (e.key === 'Escape') { setSelected(null); return; }
      const step = e.shiftKey ? 10 : 1;
      const d = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
      if (d && !layer.locked) { e.preventDefault(); patchLayer(layer.id, { x: layer.x + d[0], y: layer.y + d[1] }, `nudge-${layer.id}`); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [layer, hist, busy, save, addLayer, duplicate, move, remove, patchLayer, fit]);

  useEffect(() => {
    if (!dirty) return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', h);
    return () => window.removeEventListener('beforeunload', h);
  }, [dirty]);


  const status = useMemo(() => {
    if (studio) return { tone: 'muted', text: 'Your own design. Nothing changes on the server until the team accepts it' };
    if (!server) return null;
    if (server.enabled && server.live) return { tone: 'green', text: 'Your design is live on new vouches' };
    if (server.live) return { tone: 'orange', text: 'Published, but the built-in card is switched on' };
    return { tone: 'muted', text: 'Not published yet: new vouches use the built-in card' };
  }, [server, studio]);

  if (loading) return <div className="grid h-[60vh] place-items-center"><Spinner /></div>;

  const z = zoom;
  const hs = mobile ? 22 : 10;
  const pad = mobile ? 20 : 40;

  const templatesMenu = (close: () => void) => (
    <div className={mobile ? '' : 'w-[300px]'}>
      {mobile ? (
        <div className="grid grid-cols-2 gap-2.5">
          {PRESETS.map((p) => (
            <button key={p.id} type="button" onClick={() => { setConfirmPreset(p); close(); }}
              className="overflow-hidden rounded-2xl border border-white/[0.08] bg-white/[0.04] text-left active:scale-[0.98] transition">
              {p.image ? <img src={p.image} alt="" className="aspect-[12/7] w-full object-cover" /> : <div className="grid aspect-[12/7] place-items-center bg-gradient-to-br from-[#1b1530] to-[#0b1020]"><LayoutTemplate className="h-6 w-6 text-white/40" /></div>}
              <div className="px-2.5 py-2"><div className="truncate text-[13px] font-semibold">{p.label}</div>{p.hint && <div className="line-clamp-2 text-[11px] text-muted">{p.hint}</div>}</div>
            </button>
          ))}
        </div>
      ) : PRESETS.map((p) => (
        <MenuItem key={p.id} label={p.label} hint={p.hint} thumb={p.image} onClick={() => { setConfirmPreset(p); close(); }} />
      ))}
      {server?.live && !studio && <MenuItem label="Load published version" hint="Throw away the draft and start from what is live" onClick={() => { hist.set(normalizeTemplate(server.live)); setSelected(null); close(); }} />}
      {!studio && <>
        <div className="my-1 h-px bg-white/[0.07]" />
        <div className="px-2.5 pb-1 pt-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted">Saved designs</div>
        <div className={mobile ? '' : 'max-h-[220px] overflow-y-auto'}>
          {designs.length === 0 && <div className="px-2.5 py-1.5 text-[12px] text-muted">Nothing saved yet.</div>}
          {designs.map((d) => (
            <div key={d.id} className="group flex items-center">
              <div className="min-w-0 flex-1">
                <MenuItem icon={d.source === 'ai' ? Sparkles : LayoutTemplate} label={d.name}
                  hint={`${d.source === 'ai' ? 'Made by AI · ' : d.source === 'helper' ? 'From a helper · ' : ''}${d.layers} layers · ${new Date(d.saved_at * 1000).toLocaleDateString()}`}
                  onClick={() => { setConfirmDesign(d); close(); }} />
              </div>
              <button type="button" className={cn('btn btn-ghost btn-icon btn-sm', !mobile && 'opacity-0 group-hover:opacity-100 focus:opacity-100')} title="Delete" aria-label={`Delete ${d.name}`} onClick={() => void removeDesign(d)}><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </div>
        <MenuItem icon={BookmarkPlus} label="Save to library" hint="Keep this design to load it later" onClick={() => { setNaming({ open: true, name: '' }); close(); }} />
      </>}
      <div className="my-1 h-px bg-white/[0.07]" />
      <MenuItem icon={Download} label="Export JSON" hint="Download this design as a file" onClick={() => { exportJson(); close(); }} />
      <MenuItem icon={FileJson} label="Import JSON" hint="Load a design from a file" onClick={() => { importRef.current?.click(); close(); }} />
    </div>
  );

  const stage = (
    <div ref={viewportRef} className={cn('checker-dark relative min-w-0 flex-1', mobile ? 'overflow-hidden' : 'overflow-auto')} onWheel={onWheel}
      style={mobile ? { touchAction: 'none' } : undefined}
      onPointerDown={onViewDown} onPointerMove={onViewMove} onPointerUp={onViewUp} onPointerCancel={onViewUp}>
      <div className="flex min-h-full min-w-full items-center justify-center" style={{ width: tpl.width * z + pad * 2, height: tpl.height * z + pad * 2, padding: pad }}
        onPointerDown={(e) => { if (e.target === e.currentTarget && e.pointerType !== 'touch') setSelected(null); }}>
        <div ref={boardRef} className="relative shrink-0 shadow-[0_30px_80px_-20px_rgba(0,0,0,0.8)]" style={{ width: tpl.width * z, height: tpl.height * z, touchAction: 'none' }}
          onPointerDown={onBoardDown} onPointerMove={onBoardMove} onPointerLeave={() => setHover(null)} onDoubleClick={onDoubleClick}>
          <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />

          {showSlots && tpl.layers.filter((l) => l.type === 'slot' && l.visible).map((l) => (
            <Frame key={l.id} l={l} z={z} className="border-2 border-dashed border-[#FFD60A]/80">
              <span className="absolute -top-[22px] left-0 flex items-center gap-1 whitespace-nowrap rounded-md bg-[#FFD60A] px-1.5 py-0.5 text-[10px] font-bold text-black shadow">
                {l.type === 'slot' && l.slot === 'stars' ? <Star className="h-3 w-3" /> : <UserRound className="h-3 w-3" />}
                {l.type === 'slot' ? SLOT_META[l.slot].label : ''}
              </span>
            </Frame>
          ))}

          {hover && hover !== selected && (() => {
            const h = tpl.layers.find((l) => l.id === hover);
            return h ? <Frame l={h} z={z} className="border border-[#0A84FF]/70" /> : null;
          })()}

          {guides.map((g, i) => (
            <div key={i} className="pointer-events-none absolute bg-[#FF375F]"
              style={g.axis === 'x' ? { left: g.at * z, top: 0, width: 1, height: '100%' } : { top: g.at * z, left: 0, height: 1, width: '100%' }} />
          ))}

          {layer && layer.visible && (
            <Frame l={layer} z={z} className={cn(mobile ? 'border-2' : 'border', layer.locked ? 'border-[#FF9F0A]' : 'border-[#0A84FF]')}>
              {!layer.locked && (
                <>
                  {HANDLES.map((hd, i) => (
                    <span key={i} onPointerDown={(e) => startResize(e, hd)}
                      className={cn('pointer-events-auto absolute border border-[#0A84FF] bg-white shadow', mobile ? 'rounded-full border-2' : 'rounded-[3px]')}
                      style={{ width: hs, height: hs, left: `calc(${(hd.hx + 1) * 50}% - ${hs / 2}px)`, top: `calc(${(hd.hy + 1) * 50}% - ${hs / 2}px)`, cursor: `${CURSORS[i]}-resize`, touchAction: 'none' }} />
                  ))}
                  <span className="absolute left-1/2 w-px -translate-x-1/2 bg-[#0A84FF]" style={{ top: mobile ? -38 : -26, height: mobile ? 30 : 18 }} />
                  <span onPointerDown={startRotate} title="Rotate (Shift = 15° steps)"
                    className={cn('pointer-events-auto absolute left-1/2 grid -translate-x-1/2 cursor-grab place-items-center rounded-full border border-[#0A84FF] bg-white shadow', mobile && 'border-2')}
                    style={{ top: mobile ? -38 - hs : -34, width: mobile ? hs : 12, height: mobile ? hs : 12, touchAction: 'none' }}>
                    {mobile && <RotateCw className="h-3 w-3 text-[#0A84FF]" />}
                  </span>
                  <span className="absolute left-1/2 whitespace-nowrap rounded bg-[#0A84FF] px-1.5 py-0.5 text-[10px] font-semibold text-white tnum"
                    style={{ bottom: mobile ? -(hs / 2 + 22) : -24, transform: `translateX(-50%) rotate(${-layer.rotation}deg)` }}>
                    {Math.round(layer.w)} × {Math.round(layer.h)}{layer.rotation ? ` · ${Math.round(layer.rotation)}°` : ''}
                  </span>
                </>
              )}
            </Frame>
          )}
        </div>
      </div>
    </div>
  );

  const propsPanel = layer
    ? <LayerProperties layer={layer} tpl={tpl} variables={server?.variables ?? []} textRef={textRef} onPatch={(patch, key) => patchLayer(layer.id, patch, key)} />
    : <CanvasProperties tpl={tpl} onChange={(patch, key) => set((t) => ({ ...t, ...patch }), key)} />;

  const sampleControl = (
    <span className="flex items-center gap-1 text-[11px] text-muted" title="Vouch used for the preview data">
      Sample #
      <input className="h-6 w-14 rounded bg-black/30 px-1 text-[11px] tnum outline-none ring-1 ring-white/10 focus:ring-[#0A84FF]/60"
        defaultValue={sampleId ?? ''} key={sampleId} inputMode="numeric"
        onKeyDown={(e) => { if (e.key === 'Enter') loadSample(Number((e.target as HTMLInputElement).value) || undefined); }} />
      <button type="button" className="text-muted hover:text-white" title="Reload sample" onClick={() => loadSample(sampleId)}><RefreshCw className="h-3 w-3" /></button>
    </span>
  );

  const layersPanel = (
    <LayersList tpl={tpl} selected={selected} onSelect={setSelected} onPatchLayer={(id, patch) => patchLayer(id, patch)}
      onMove={move} onReorder={reorder} onDuplicate={duplicate} onDelete={remove} />
  );

  const primaryAction = studio
    ? <button type="button" className="btn btn-primary btn-sm" onClick={() => setSubmitOpen(true)}><Send className="h-4 w-4" /> {mobile ? 'Send' : 'Send to team'}</button>
    : <button type="button" className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => void publish()}>{busy === 'publish' ? <Spinner className="h-3.5 w-3.5" /> : <Rocket className="h-4 w-4" />} Publish</button>;

  const desktop = (
    <>
      <PageHeader
        title={studio ? 'Card studio' : 'Vouch card editor'}
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            {status && (
              <span className="flex items-center gap-1.5">
                <span className={cn('h-2 w-2 rounded-full', status.tone === 'green' ? 'bg-st-open' : status.tone === 'orange' ? 'bg-[#FF9F0A]' : 'bg-white/30')} />
                {status.text}
              </span>
            )}
            {dirty && <span className="text-[#FFD60A]">· Unsaved changes</span>}
          </span>
        }
        actions={studio ? (
          <button type="button" className="btn btn-sm" onClick={() => setMineOpen(true)}><Inbox className="h-4 w-4" /> Designs you sent</button>
        ) : server?.live ? (
          <div className="flex items-center gap-2 text-xs text-muted">
            <Toggle checked={server.enabled} onChange={(v) => !busy && toggle(v)} label="Use custom card for new vouches" />
            <span className="hidden sm:inline">Use custom card</span>
          </div>
        ) : undefined}
      />

      <div className="glass flex flex-col overflow-hidden rounded-[20px]" style={{ height: 'calc(100vh - 210px)', minHeight: 560 }}>
        <div className="flex flex-wrap items-center gap-1.5 border-b border-white/[0.07] px-3 py-2">
          <ToolBtn icon={Type} label="Text" onClick={() => add('text')} />
          <ToolBtn icon={Square} label="Rectangle" onClick={() => add('rect')} />
          <ToolBtn icon={Circle} label="Ellipse" onClick={() => add('ellipse')} />
          <ToolBtn icon={ImageIcon} label={busy === 'upload' ? 'Uploading…' : 'Image'} onClick={() => fileRef.current?.click()} />
          <Popover trigger={({ toggle: t }) => (
            <button type="button" className="btn btn-sm border-[#FFD60A]/30 text-[#FFE58A]" onClick={t}>
              <UserRound className="h-3.5 w-3.5" /> Placeholder <ChevronDown className="h-3 w-3" />
            </button>
          )}>
            {(close) => (
              <div className="w-[280px]">
                <p className="px-2.5 pb-1.5 pt-1 text-[11px] text-muted">The bot fills these in for every vouch.</p>
                {(Object.keys(SLOT_META) as SlotKind[]).map((k) => (
                  <button key={k} type="button" className="flex w-full items-start gap-2.5 rounded-xl px-2.5 py-2 text-left hover:bg-white/[0.06]" onClick={() => { addSlot(k); close(); }}>
                    {k === 'stars' ? <Star className="mt-0.5 h-4 w-4 text-[#FFD60A]" /> : <UserRound className="mt-0.5 h-4 w-4 text-[#FFD60A]" />}
                    <span><span className="block text-[13px] font-medium">{SLOT_META[k].label}</span><span className="block text-[11px] text-muted">{SLOT_META[k].hint}</span></span>
                  </button>
                ))}
              </div>
            )}
          </Popover>

          <span className="mx-1 h-6 w-px bg-white/10" />
          <button type="button" className="btn btn-ghost btn-sm btn-icon" disabled={!hist.canUndo} onClick={hist.undo} title="Undo (Ctrl Z)"><Undo2 className="h-4 w-4" /></button>
          <button type="button" className="btn btn-ghost btn-sm btn-icon" disabled={!hist.canRedo} onClick={hist.redo} title="Redo (Ctrl Y)"><Redo2 className="h-4 w-4" /></button>
          <span className="mx-1 h-6 w-px bg-white/10" />
          <button type="button" className="btn btn-ghost btn-sm btn-icon" onClick={() => setZoom((v) => clamp(v / 1.2, 0.1, 4))} title="Zoom out"><Minus className="h-4 w-4" /></button>
          <button type="button" className="w-12 text-center text-xs tnum text-muted hover:text-white" onClick={() => setZoom(1)} title="100%">{Math.round(z * 100)}%</button>
          <button type="button" className="btn btn-ghost btn-sm btn-icon" onClick={() => setZoom((v) => clamp(v * 1.2, 0.1, 4))} title="Zoom in"><Plus className="h-4 w-4" /></button>
          <button type="button" className="btn btn-ghost btn-sm btn-icon" onClick={fit} title="Fit to screen (Ctrl 0)"><Maximize className="h-4 w-4" /></button>
          <button type="button" className={cn('btn btn-ghost btn-sm', showSlots && 'text-[#FFE58A]')} onClick={() => setShowSlots((v) => !v)} title="Show or hide placeholder frames">
            {showSlots ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}<span className="hidden xl:inline">Placeholders</span>
          </button>

          <span className="flex-1" />

          <Popover align="right" trigger={({ toggle: t }) => (
            <button type="button" className="btn btn-ghost btn-sm" onClick={t}><LayoutTemplate className="h-4 w-4" /> Templates <ChevronDown className="h-3 w-3" /></button>
          )}>
            {templatesMenu}
          </Popover>
          {!studio && <SubmissionsButton onClick={() => setReviewOpen(true)} />}
          {!studio && <button type="button" className="btn btn-sm" onClick={() => setAiOpen(true)} title="Let Claude or ChatGPT design cards here"><Sparkles className="h-4 w-4 text-[#C4B5FD]" /> AI</button>}
          <button type="button" className="btn btn-sm" onClick={openPreview} title="Render with the bot, exactly as it will be posted"><Eye className="h-4 w-4" /> Preview</button>
          <button type="button" className="btn btn-sm" disabled={!!busy} onClick={save}>{busy === 'save' ? <Spinner className="h-3.5 w-3.5" /> : <Save className="h-4 w-4" />} {studio ? 'Save' : 'Save draft'}</button>
          {primaryAction}
        </div>

        <div className="flex min-h-0 flex-1">
          {stage}
          <aside className="flex w-[318px] shrink-0 flex-col border-l border-white/[0.07] bg-black/20">
            <div className="flex items-center gap-2 border-b border-white/[0.07] px-3.5 py-2.5">
              <h3 className="min-w-0 flex-1 truncate text-[13px] font-semibold">{layer ? layer.name : 'Canvas'}</h3>
              {layer && <span className="rounded bg-white/[0.06] px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-muted">{layer.type === 'slot' ? 'placeholder' : layer.type}</span>}
            </div>
            <div className="min-h-0 flex-[3] overflow-y-auto">{propsPanel}</div>
            <div className="flex items-center gap-2 border-y border-white/[0.07] px-3.5 py-2">
              <h3 className="flex-1 text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">Layers · {tpl.layers.length}</h3>
              {sampleControl}
            </div>
            <div className="min-h-0 flex-[2] overflow-y-auto">{layersPanel}</div>
          </aside>
        </div>
      </div>
    </>
  );

  const SHEET_TITLE: Record<NonNullable<Sheet>, string> = {
    add: 'Add to your card', edit: layer ? layer.name : 'Card settings', layers: `Layers · ${tpl.layers.length}`, templates: 'Templates', more: 'More',
  };
  const DOCK: { id: NonNullable<Sheet>; label: string; icon: typeof Type }[] = [
    { id: 'add', label: 'Add', icon: Plus },
    { id: 'edit', label: layer ? 'Edit' : 'Card', icon: SlidersHorizontal },
    { id: 'layers', label: 'Layers', icon: LayersIcon },
    { id: 'templates', label: 'Templates', icon: LayoutTemplate },
    { id: 'more', label: 'More', icon: MoreHorizontal },
  ];
  const closeSheet = () => setSheet(null);
  const addTile = (icon: typeof Type, label: string, onClick: () => void, tone = 'text-white') => (
    <button type="button" onClick={() => { onClick(); buzz(); closeSheet(); }}
      className="flex flex-col items-center gap-1.5 rounded-2xl border border-white/[0.08] bg-white/[0.04] px-2 py-3.5 transition active:scale-95 active:bg-white/[0.1]">
      {(() => { const I = icon; return <I className={cn('h-6 w-6', tone)} />; })()}
      <span className="text-[12px] font-medium">{label}</span>
    </button>
  );

  const mobileView = (
    <div className="ve-mobile fixed inset-x-0 top-0 z-[60] flex h-[100dvh] flex-col bg-[#070A12]">
      <div className="flex items-center gap-1.5 border-b border-white/[0.07] bg-[#0B0F1A]/95 px-2 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))] backdrop-blur">
        <button type="button" className="btn btn-ghost btn-icon btn-sm" aria-label="Back" onClick={() => navigate('/')}><ChevronLeft className="h-5 w-5" /></button>
        <div className="min-w-0 flex-1 leading-tight">
          <div className="truncate text-[14px] font-bold">{studio ? 'Card studio' : 'Card editor'}</div>
          <div className="truncate text-[11px] text-muted">
            {studio ? (autoSaved ? 'Saved on this phone' : 'Saving…') : dirty ? <span className="text-[#FFD60A]">Unsaved changes</span> : status?.text}
          </div>
        </div>
        <button type="button" className="btn btn-ghost btn-icon btn-sm" disabled={!hist.canUndo} onClick={hist.undo} aria-label="Undo"><Undo2 className="h-[18px] w-[18px]" /></button>
        <button type="button" className="btn btn-ghost btn-icon btn-sm" disabled={!hist.canRedo} onClick={hist.redo} aria-label="Redo"><Redo2 className="h-[18px] w-[18px]" /></button>
        <button type="button" className="btn btn-ghost btn-icon btn-sm" onClick={openPreview} aria-label="Preview from the bot"><Eye className="h-[18px] w-[18px]" /></button>
        {primaryAction}
      </div>

      <div className="relative flex min-h-0 flex-1">
        {stage}
        {hint && (
          <div className="pointer-events-none absolute inset-x-0 top-3 flex justify-center">
            <span className="animate-fade-up rounded-full bg-black/70 px-3 py-1.5 text-[11px] text-white/90 ring-1 ring-white/10 backdrop-blur">Tap to select · drag to move · pinch to zoom</span>
          </div>
        )}
        <button type="button" onClick={fit} aria-label="Fit to screen"
          className="absolute right-3 top-3 grid h-9 w-9 place-items-center rounded-full bg-black/55 text-white/85 ring-1 ring-white/10 backdrop-blur active:scale-95">
          <Maximize className="h-4 w-4" />
        </button>
        {layer && !sheet && (
          <div className="absolute inset-x-0 bottom-3 flex justify-center px-3">
            <div className="flex items-center gap-0.5 rounded-2xl bg-[#121828]/95 p-1 shadow-[0_12px_40px_-8px_rgba(0,0,0,0.8)] ring-1 ring-white/10 backdrop-blur animate-fade-up">
              <SelBtn icon={SlidersHorizontal} label="Edit" onClick={() => setSheet('edit')} accent />
              <SelBtn icon={Copy} label="Copy" onClick={() => { duplicate(layer.id); buzz(); }} />
              <SelBtn icon={ArrowUp} label="Front" onClick={() => move(layer.id, 1)} />
              <SelBtn icon={ArrowDown} label="Back" onClick={() => move(layer.id, -1)} />
              <SelBtn icon={layer.locked ? Lock : Unlock} label={layer.locked ? 'Locked' : 'Lock'} onClick={() => patchLayer(layer.id, { locked: !layer.locked })} />
              <SelBtn icon={Trash2} label="Delete" danger onClick={() => { remove(layer.id); buzz(); }} />
            </div>
          </div>
        )}
      </div>

      {sheet && (
        <div className="flex max-h-[56dvh] min-h-[38dvh] flex-col rounded-t-[22px] border-t border-white/[0.09] bg-[#0E1322] shadow-[0_-20px_50px_-20px_rgba(0,0,0,0.9)] animate-fade-up">
          <div className="flex justify-center pt-2"><span className="h-1 w-10 rounded-full bg-white/20" /></div>
          <div className="flex items-center gap-2 px-4 pb-2 pt-1">
            <h3 className="min-w-0 flex-1 truncate text-[15px] font-semibold">{SHEET_TITLE[sheet]}</h3>
            {sheet === 'edit' && layer && <span className="rounded bg-white/[0.06] px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-muted">{layer.type === 'slot' ? 'placeholder' : layer.type}</span>}
            {sheet === 'layers' && sampleControl}
            <button type="button" className="btn btn-ghost btn-icon btn-sm" aria-label="Close" onClick={closeSheet}><X className="h-4 w-4" /></button>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-3">
            {sheet === 'add' && (
              <div className="px-4">
                <div className="grid grid-cols-4 gap-2">
                  {addTile(Type, 'Text', () => add('text'))}
                  {addTile(Square, 'Box', () => add('rect'))}
                  {addTile(Circle, 'Circle', () => add('ellipse'))}
                  {addTile(ImageIcon, busy === 'upload' ? 'Loading…' : 'Photo', () => fileRef.current?.click(), 'text-[#64D2FF]')}
                </div>
                <p className="mb-2 mt-4 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#FFE58A]">Placeholders · the bot fills these in</p>
                <div className="grid grid-cols-2 gap-2">
                  {(Object.keys(SLOT_META) as SlotKind[]).map((k) => (
                    <button key={k} type="button" onClick={() => { addSlot(k); buzz(); closeSheet(); }}
                      className="flex items-center gap-2.5 rounded-2xl border border-[#FFD60A]/20 bg-[#FFD60A]/[0.06] px-3 py-2.5 text-left active:scale-[0.97] transition">
                      {k === 'stars' ? <Star className="h-5 w-5 shrink-0 text-[#FFD60A]" /> : <UserRound className="h-5 w-5 shrink-0 text-[#FFD60A]" />}
                      <span className="min-w-0"><span className="block truncate text-[13px] font-medium">{SLOT_META[k].label}</span><span className="block truncate text-[10px] text-muted">{SLOT_META[k].hint}</span></span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            {sheet === 'edit' && propsPanel}
            {sheet === 'layers' && layersPanel}
            {sheet === 'templates' && <div className="px-4">{templatesMenu(closeSheet)}</div>}
            {sheet === 'more' && (
              <div className="flex flex-col px-2">
                {studio
                  ? <MenuItem icon={Inbox} label="Designs you sent" hint="See what the team said" onClick={() => { setMineOpen(true); closeSheet(); }} />
                  : <MenuItem icon={Save} label="Save draft" hint="Keep it without publishing" onClick={() => { void save(); closeSheet(); }} />}
                <MenuItem icon={showSlots ? EyeOff : Eye} label={showSlots ? 'Hide placeholder frames' : 'Show placeholder frames'} hint="The yellow boxes the bot fills in" onClick={() => setShowSlots((v) => !v)} />
                {!studio && <MenuItem icon={Inbox} label="Submissions" hint="Designs helpers sent in" onClick={() => { setReviewOpen(true); closeSheet(); }} />}
                {!studio && <MenuItem icon={Sparkles} label="Design with AI" hint="Connect Claude or ChatGPT" onClick={() => { setAiOpen(true); closeSheet(); }} />}
                {!studio && server?.live && (
                  <div className="flex items-center gap-3 rounded-xl px-2.5 py-2">
                    <span className="flex-1 text-[13px] font-medium">Use custom card for new vouches</span>
                    <Toggle checked={server.enabled} onChange={(v) => !busy && toggle(v)} label="Use custom card for new vouches" />
                  </div>
                )}
                <MenuItem icon={Download} label="Export JSON" hint="Save this design as a file" onClick={() => { exportJson(); closeSheet(); }} />
                <MenuItem icon={FileJson} label="Import JSON" hint="Load a design from a file" onClick={() => { importRef.current?.click(); closeSheet(); }} />
                <p className="px-2.5 pt-2 text-[11px] text-muted">Tip: double tap a text to change it. Two fingers zoom and move the view.</p>
              </div>
            )}
          </div>
        </div>
      )}

      <nav className="flex items-stretch justify-around border-t border-white/[0.07] bg-[#0B0F1A] px-1 pb-[max(0.4rem,env(safe-area-inset-bottom))] pt-1.5" aria-label="Editor tools">
        {DOCK.map((d) => {
          const on = sheet === d.id;
          const I = d.icon;
          return (
            <button key={d.id} type="button" onClick={() => setSheet(on ? null : d.id)} aria-pressed={on}
              className={cn('flex min-w-0 flex-1 flex-col items-center gap-0.5 rounded-xl py-1.5 text-[10px] font-medium transition active:scale-95', on ? 'text-white' : 'text-muted')}>
              <span className={cn('grid h-8 w-12 place-items-center rounded-full transition', on ? 'bg-gradient-to-br from-[#0A84FF] to-[#5E5CE6] shadow-[0_6px_18px_-4px_rgba(10,132,255,0.7)]' : d.id === 'add' ? 'bg-white/[0.08]' : '')}>
                <I className="h-[18px] w-[18px]" />
              </span>
              {d.label}
            </button>
          );
        })}
      </nav>
    </div>
  );

  return (
    <>
      {mobile ? mobileView : desktop}

      <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void upload(f); }} />
      <input ref={importRef} type="file" accept="application/json,.json" hidden
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void importJson(f); }} />

      <Modal open={preview.open} onClose={() => setPreview((p) => ({ ...p, open: false }))} title="Preview from the bot" size="xl"
        footer={<>
          <button type="button" className="btn btn-sm" onClick={openPreview}><RefreshCw className="h-4 w-4" /> Render again</button>
          {studio
            ? <button type="button" className="btn btn-primary btn-sm" onClick={() => { setSubmitOpen(true); setPreview((p) => ({ ...p, open: false })); }}><Send className="h-4 w-4" /> Send to team</button>
            : <button type="button" className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => { void publish(); setPreview((p) => ({ ...p, open: false })); }}><Rocket className="h-4 w-4" /> Publish</button>}
        </>}>
        <p className="mb-3 text-xs text-muted">Rendered by the bot with vouch #{sampleId ?? '…'}, exactly like it will be posted.</p>
        <div className="relative grid min-h-[200px] place-items-center rounded-xl bg-black/30">
          {preview.error ? <p className="p-6 text-sm text-[#FF8A80]">{preview.error}</p>
            : preview.url ? <img src={preview.url} alt="Vouch card preview" className={cn('w-full rounded-xl', preview.loading && 'opacity-40')} />
              : null}
          {preview.loading && (
            <span className="absolute flex flex-col items-center gap-2 rounded-xl bg-black/50 px-4 py-3 text-xs text-muted">
              <Spinner />Rendering on the bot, this can take a few seconds…
            </span>
          )}
        </div>
      </Modal>

      <ConfirmDialog open={!!imported} onClose={() => setImported(null)} danger={false}
        title="Template imported. Publish it now?"
        body="Publish makes new vouch cards and /vouchcard use this design right away. Choose Cancel to keep it in the editor only."
        confirmLabel="Publish now"
        onConfirm={() => { if (imported) void publish(imported); setImported(null); }} />

      {!studio && <AiConnector open={aiOpen} onClose={() => setAiOpen(false)} />}
      {studio && <SubmitDialog open={submitOpen} onClose={() => setSubmitOpen(false)} template={tpl} onSent={() => setMineOpen(true)} />}
      {studio && <MySubmissions open={mineOpen} onClose={() => setMineOpen(false)} />}
      {!studio && <SubmissionsDrawer open={reviewOpen} onClose={() => setReviewOpen(false)} onChanged={() => {}}
        onLoad={(t, name) => { hist.set(t); setSelected(null); toast.info(`Opened “${name}”`, 'Save the draft or publish to use it.'); if (t.width !== tpl.width || t.height !== tpl.height) requestAnimationFrame(() => setFitRequest((n) => n + 1)); }} />}
      <ConfirmDialog open={!!confirmDesign} onClose={() => setConfirmDesign(null)} danger={false}
        title={`Load “${confirmDesign?.name}”?`} body="This replaces what is on the canvas. You can undo it with Ctrl Z." confirmLabel="Load"
        onConfirm={() => { if (confirmDesign) void loadDesign(confirmDesign); setConfirmDesign(null); }} />
      <ConfirmDialog open={aiDraft} onClose={() => setAiDraft(false)} danger={false}
        title="The AI saved a new draft" body="You have unsaved changes on the canvas. Load the AI's draft and drop them?" confirmLabel="Load AI draft"
        onConfirm={() => { void loadDraftFromServer(); }} />
      <Modal open={naming.open} onClose={() => setNaming({ open: false, name: '' })} title="Save to library" size="sm"
        footer={<><button type="button" className="btn btn-sm" onClick={() => setNaming({ open: false, name: '' })}>Cancel</button>
          <button type="button" className="btn btn-primary btn-sm" disabled={!naming.name.trim()} onClick={() => void saveDesign()}>Save</button></>}>
        <input autoFocus className="input w-full" maxLength={60} placeholder="Name, for example Gold Gear 5" value={naming.name}
          onChange={(e) => setNaming({ open: true, name: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter' && naming.name.trim()) void saveDesign(); }} />
      </Modal>
      <ConfirmDialog open={!!confirmPreset} onClose={() => setConfirmPreset(null)} danger={false}
        title={`Start from “${confirmPreset?.label}”?`} body="This replaces what is on the canvas. You can undo it with Ctrl Z." confirmLabel="Replace"
        onConfirm={() => { if (confirmPreset) void applyPreset(confirmPreset); setConfirmPreset(null); }} />
    </>
  );
}


function Frame({ l, z, className, children }: { l: Layer; z: number; className?: string; children?: React.ReactNode }) {
  return (
    <div className={cn('pointer-events-none absolute', className)}
      style={{ left: l.x * z, top: l.y * z, width: l.w * z, height: l.h * z, transform: l.rotation ? `rotate(${l.rotation}deg)` : undefined }}>
      {children}
    </div>
  );
}

function ToolBtn({ icon: Icon, label, onClick }: { icon: typeof Type; label: string; onClick: () => void }) {
  return <button type="button" className="btn btn-sm" onClick={onClick}><Icon className="h-3.5 w-3.5" /> <span className="hidden lg:inline">{label}</span></button>;
}

function SelBtn({ icon: Icon, label, onClick, accent, danger }: { icon: typeof Type; label: string; onClick: () => void; accent?: boolean; danger?: boolean }) {
  return (
    <button type="button" onClick={onClick}
      className={cn('flex w-[52px] flex-col items-center gap-0.5 rounded-xl py-1.5 text-[10px] font-medium transition active:scale-95',
        accent ? 'bg-[#0A84FF]/20 text-[#7cc0ff]' : danger ? 'text-[#FF8A80]' : 'text-white/85')}>
      <Icon className="h-[18px] w-[18px]" />{label}
    </button>
  );
}

function SubmissionsButton({ onClick }: { onClick: () => void }) {
  const { pending } = useSubmissionCount();
  return (
    <button type="button" className="btn btn-sm" onClick={onClick} title="Card designs helpers sent in">
      <Inbox className="h-4 w-4" /> Submissions
      {pending > 0 && <span className="rounded-full bg-[#FF9F0A] px-1.5 text-[10px] font-bold text-black tnum">{pending}</span>}
    </button>
  );
}

function MenuItem({ label, hint, onClick, icon: Icon = Upload, thumb }: { label: string; hint?: string; onClick: () => void; icon?: typeof Type; thumb?: string }) {
  return (
    <button type="button" className="flex w-full items-start gap-2.5 rounded-xl px-2.5 py-2 text-left hover:bg-white/[0.06]" onClick={onClick}>
      {thumb ? <img src={thumb} alt="" className="mt-0.5 h-8 w-14 shrink-0 rounded-md object-cover ring-1 ring-white/15" /> : <Icon className="mt-0.5 h-4 w-4 text-muted" />}
      <span><span className="block text-[13px] font-medium">{label}</span>{hint && <span className="block text-[11px] text-muted">{hint}</span>}</span>
    </button>
  );
}

async function shrink(file: File): Promise<string> {
  const url = URL.createObjectURL(file);
  try {
    const img = await loadImage(url);
    const scale = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement('canvas');
    c.width = Math.round(img.naturalWidth * scale);
    c.height = Math.round(img.naturalHeight * scale);
    c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height);
    for (const q of [0.92, 0.82, 0.7, 0.55]) {
      const data = c.toDataURL('image/webp', q);
      if (data.length * 0.75 < 850_000) return data;
    }
    throw new Error('The image is too big, even after shrinking it.');
  } finally {
    URL.revokeObjectURL(url);
  }
}
