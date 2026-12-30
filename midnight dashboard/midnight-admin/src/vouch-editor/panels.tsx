import { Fragment, useEffect, useRef, useState } from 'react';
import {
  AlignCenterHorizontal, AlignCenterVertical, AlignEndHorizontal, AlignEndVertical, AlignStartHorizontal, AlignStartVertical,
  ArrowDown, ArrowUp, Circle, Copy, Eye, EyeOff, Image as ImageIcon, Lock, Square, Star, Trash2, Type, Unlock, UserRound,
} from 'lucide-react';
import { cn } from '../lib/format';
import { SLOT_META, VARIABLE_META, clamp, type Layer, type SlotLayer, type Template } from './types';


export function NumField({ label, value, onChange, step = 1, min = -5000, max = 5000, suffix, className }: {
  label: string; value: number; onChange: (v: number) => void; step?: number; min?: number; max?: number; suffix?: string; className?: string;
}) {
  const [text, setText] = useState(fmt(value));
  const focused = useRef(false);
  useEffect(() => { if (!focused.current) setText(fmt(value)); }, [value]);
  const drag = useRef<{ x: number; v: number } | null>(null);
  return (
    <label className={cn('flex min-w-0 items-center gap-1.5 rounded-lg border border-white/[0.09] bg-black/25 pl-2 pr-1.5 focus-within:border-[#0A84FF]/60', className)}>
      <span
        className="cursor-ew-resize select-none text-[10.5px] font-semibold uppercase tracking-wide text-muted"
        title="Drag to change"
        onPointerDown={(e) => { drag.current = { x: e.clientX, v: value }; (e.target as HTMLElement).setPointerCapture(e.pointerId); }}
        onPointerMove={(e) => {
          if (!drag.current) return;
          const next = clamp(round(drag.current.v + Math.round((e.clientX - drag.current.x) / 2) * step), min, max);
          onChange(next);
        }}
        onPointerUp={() => { drag.current = null; }}
      >{label}</span>
      <input
        className="h-7 w-full min-w-0 bg-transparent text-right text-xs tnum outline-none"
        value={text}
        inputMode="decimal"
        onFocus={() => { focused.current = true; }}
        onBlur={() => { focused.current = false; setText(fmt(value)); }}
        onChange={(e) => {
          setText(e.target.value);
          const n = Number(e.target.value.replace(',', '.'));
          if (e.target.value.trim() !== '' && Number.isFinite(n)) onChange(clamp(n, min, max));
        }}
        onKeyDown={(e) => {
          if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
            e.preventDefault();
            const n = clamp(round(value + (e.key === 'ArrowUp' ? 1 : -1) * step * (e.shiftKey ? 10 : 1)), min, max);
            onChange(n);
            setText(fmt(n));
          }
          if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
        }}
      />
      {suffix && <span className="text-[10.5px] text-muted">{suffix}</span>}
    </label>
  );
}

const round = (n: number) => Math.round(n * 100) / 100;
const fmt = (n: number) => String(round(n));

function splitColor(c: string): [string, number] {
  if (!c) return ['#ffffff', 100];
  let h = c.slice(1);
  if (h.length === 3) h = h.split('').map((x) => x + x).join('');
  const rgb = '#' + h.slice(0, 6);
  const a = h.length === 8 ? Math.round((parseInt(h.slice(6, 8), 16) / 255) * 100) : 100;
  return [rgb, a];
}

function joinColor(rgb: string, alpha: number) {
  const a = Math.round(clamp(alpha, 0, 100) * 2.55).toString(16).padStart(2, '0');
  return (rgb + (a === 'ff' ? '' : a)).toLowerCase();
}

export function ColorField({ label, value, onChange, allowNone }: { label: string; value: string; onChange: (v: string) => void; allowNone?: boolean }) {
  const [rgb, alpha] = splitColor(value);
  const none = !value;
  return (
    <div className="flex items-center gap-2">
      <span className="w-[72px] shrink-0 text-[11px] text-muted">{label}</span>
      <label className="relative h-7 w-9 shrink-0 cursor-pointer overflow-hidden rounded-md border border-white/15 checker">
        <span className="absolute inset-0" style={{ background: none ? 'transparent' : value.length > 7 ? `${rgb}${value.slice(7)}` : rgb }} />
        {none && <span className="absolute left-1/2 top-[-4px] h-[38px] w-px rotate-45 bg-red-400" />}
        <input type="color" className="absolute inset-0 cursor-pointer opacity-0" value={rgb} onChange={(e) => onChange(joinColor(e.target.value, none ? 100 : alpha))} />
      </label>
      <input
        className="h-7 w-[76px] rounded-md border border-white/[0.09] bg-black/25 px-1.5 text-xs uppercase tnum outline-none focus:border-[#0A84FF]/60"
        value={none ? '' : rgb.toUpperCase()}
        placeholder={allowNone ? 'None' : ''}
        onChange={(e) => {
          const v = e.target.value.trim();
          if (/^#?[0-9a-f]{6}$/i.test(v)) onChange(joinColor(v.startsWith('#') ? v : '#' + v, none ? 100 : alpha));
          if (!v && allowNone) onChange('');
        }}
      />
      <NumField label="A" value={none ? 0 : alpha} min={0} max={100} suffix="%" className="w-[74px]" onChange={(a) => onChange(joinColor(rgb, a))} />
      {allowNone && !none && (
        <button type="button" className="text-[11px] text-muted hover:text-white" onClick={() => onChange('')} title="Remove">✕</button>
      )}
    </div>
  );
}

function Select<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-[72px] shrink-0 text-[11px] text-muted">{label}</span>
      <div className="flex flex-1 flex-wrap gap-1">
        {options.map(([v, l]) => (
          <button key={v} type="button" onClick={() => onChange(v)}
            className={cn('h-7 rounded-md border px-2 text-[11px] font-medium transition', v === value ? 'border-[#0A84FF]/60 bg-[#0A84FF]/20 text-white' : 'border-white/[0.09] bg-black/20 text-muted hover:text-white')}>
            {l}
          </button>
        ))}
      </div>
    </div>
  );
}

function Check({ label, value, onChange }: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-[12px] text-muted">
      <input type="checkbox" className="accent-[#0A84FF]" checked={value} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2 border-t border-white/[0.06] px-3.5 py-3 first:border-t-0">
      <h4 className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-muted">{title}</h4>
      {children}
    </section>
  );
}


type Patch = (patch: Partial<Layer>, key?: string) => void;

export function LayerProperties({ layer, tpl, onPatch, variables, textRef }: {
  layer: Layer; tpl: Template; onPatch: Patch; variables: string[]; textRef: React.RefObject<HTMLTextAreaElement>;
}) {
  const p = (field: keyof Layer | string) => (v: unknown) => onPatch({ [field]: v } as Partial<Layer>, `${layer.id}:${field}`);
  const n = (field: string) => (layer as unknown as Record<string, number>)[field];
  const s = (field: string) => (layer as unknown as Record<string, string>)[field];

  const insertVar = (name: string) => {
    if (layer.type !== 'text') return;
    const el = textRef.current;
    const token = `{${name}}`;
    const start = el?.selectionStart ?? layer.text.length, end = el?.selectionEnd ?? layer.text.length;
    const next = layer.text.slice(0, start) + token + layer.text.slice(end);
    onPatch({ text: next } as Partial<Layer>);
    requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(start + token.length, start + token.length); });
  };

  const alignTo = (where: 'l' | 'c' | 'r' | 't' | 'm' | 'b') => {
    const patch: Partial<Layer> = {};
    if (where === 'l') patch.x = 0;
    if (where === 'c') patch.x = Math.round((tpl.width - layer.w) / 2);
    if (where === 'r') patch.x = tpl.width - layer.w;
    if (where === 't') patch.y = 0;
    if (where === 'm') patch.y = Math.round((tpl.height - layer.h) / 2);
    if (where === 'b') patch.y = tpl.height - layer.h;
    onPatch(patch);
  };

  return (
    <div>
      {layer.type === 'slot' && (
        <div className="mx-3.5 mt-3 rounded-xl border border-dashed border-[#FFD60A]/40 bg-[#FFD60A]/[0.06] px-3 py-2 text-[11.5px] leading-relaxed text-[#FFE58A]">
          <b>Placeholder · {SLOT_META[(layer as SlotLayer).slot].label}.</b> {SLOT_META[(layer as SlotLayer).slot].hint}. The bot fills it in for every vouch. Move and resize it wherever you want.
        </div>
      )}
      <Section title="Position">
        <div className="grid grid-cols-2 gap-1.5">
          <NumField label="X" value={layer.x} onChange={p('x')} />
          <NumField label="Y" value={layer.y} onChange={p('y')} />
          <NumField label="W" value={layer.w} min={1} onChange={p('w')} />
          <NumField label="H" value={layer.h} min={1} onChange={p('h')} />
          <NumField label="Rot" value={layer.rotation} min={-360} max={360} suffix="°" onChange={p('rotation')} />
          <NumField label="Opac" value={Math.round(layer.opacity * 100)} min={0} max={100} suffix="%" onChange={(v) => p('opacity')(v / 100)} />
        </div>
        <div className="flex gap-1">
          {([['l', AlignStartVertical, 'Left'], ['c', AlignCenterVertical, 'Center'], ['r', AlignEndVertical, 'Right'],
            ['t', AlignStartHorizontal, 'Top'], ['m', AlignCenterHorizontal, 'Middle'], ['b', AlignEndHorizontal, 'Bottom']] as const).map(([k, Icon, t]) => (
            <button key={k} type="button" className="btn btn-ghost btn-xs !px-1.5" title={`Align to canvas ${t.toLowerCase()}`} onClick={() => alignTo(k)}><Icon className="h-3.5 w-3.5" /></button>
          ))}
        </div>
      </Section>

      {layer.type === 'text' && (
        <>
          <Section title="Text">
            <textarea ref={textRef} className="input min-h-[78px] w-full resize-y !py-2 text-[13px]" value={layer.text} onChange={(e) => p('text')(e.target.value)} />
            <div className="flex flex-wrap gap-1">
              {variables.map((v) => (
                <button key={v} type="button" title={VARIABLE_META[v] ?? v} onClick={() => insertVar(v)}
                  className="rounded-md border border-[#64D2FF]/25 bg-[#64D2FF]/[0.08] px-1.5 py-0.5 font-mono text-[10.5px] text-[#9BE3FF] hover:bg-[#64D2FF]/20">
                  {`{${v}}`}
                </button>
              ))}
            </div>
          </Section>
          <Section title="Font">
            <Select label="Family" value={layer.font} options={[['poppins', 'Poppins'], ['playfair', 'Playfair']]} onChange={p('font')} />
            {layer.font === 'poppins' && (
              <Select label="Weight" value={layer.weight} options={[['regular', 'Regular'], ['medium', 'Medium'], ['semibold', 'Semi'], ['bold', 'Bold']]} onChange={p('weight')} />
            )}
            <div className="grid grid-cols-2 gap-1.5">
              <NumField label="Size" value={layer.size} min={4} max={400} onChange={p('size')} />
              <NumField label="Line" value={layer.lineHeight} min={0.5} max={4} step={0.05} onChange={p('lineHeight')} />
              <NumField label="Track" value={layer.letterSpacing} min={-20} max={100} step={0.1} onChange={p('letterSpacing')} />
              <NumField label="Lines" value={layer.maxLines} min={0} max={50} onChange={p('maxLines')} />
            </div>
            <p className="text-[10.5px] text-muted">Lines 0 = as many as fit. Long text gets “…” at the end.</p>
            <ColorField label="Color" value={layer.color} onChange={p('color')} />
            <Select label="Align" value={layer.align} options={[['left', 'Left'], ['center', 'Center'], ['right', 'Right']]} onChange={p('align')} />
            <Select label="Vertical" value={layer.valign} options={[['top', 'Top'], ['middle', 'Middle'], ['bottom', 'Bottom']]} onChange={p('valign')} />
            <Check label="UPPERCASE" value={layer.uppercase} onChange={p('uppercase')} />
          </Section>
          <Section title="Outline">
            <NumField label="Width" value={layer.strokeWidth} min={0} max={40} onChange={p('strokeWidth')} />
            <ColorField label="Color" value={layer.strokeColor} onChange={p('strokeColor')} />
          </Section>
        </>
      )}

      {(layer.type === 'rect' || layer.type === 'ellipse') && (
        <Section title="Fill">
          <ColorField label="Color" value={layer.fill} onChange={p('fill')} allowNone />
          <ColorField label="Gradient" value={layer.fill2} onChange={p('fill2')} allowNone />
          {layer.fill2 && <NumField label="Angle" value={layer.angle} min={0} max={360} suffix="°" onChange={p('angle')} />}
          {layer.type === 'rect' && <NumField label="Corner" value={layer.radius} min={0} max={2500} onChange={p('radius')} />}
          <ColorField label="Border" value={layer.stroke} onChange={p('stroke')} allowNone />
          {layer.stroke && <NumField label="Border" value={layer.strokeWidth} min={0} max={100} suffix="px" onChange={p('strokeWidth')} />}
          <NumField label="Glass" value={layer.blur} min={0} max={100} onChange={p('blur')} />
          <NumField label="Soften" value={layer.feather} min={0} max={200} onChange={p('feather')} />
          <p className="text-[10.5px] text-muted">Glass blurs everything behind the shape, like frosted glass. Soften blurs the shape itself, for glows.</p>
        </Section>
      )}

      {layer.type === 'image' && (
        <Section title="Image">
          <Select label="Fit" value={layer.fit} options={[['cover', 'Fill'], ['contain', 'Fit']]} onChange={p('fit')} />
          <NumField label="Corner" value={layer.radius} min={0} max={2500} onChange={p('radius')} />
          <NumField label="Blur" value={layer.imgBlur} min={0} max={60} onChange={p('imgBlur')} />
        </Section>
      )}

      {layer.type === 'slot' && (layer as SlotLayer).slot === 'stars' && (
        <Section title="Stars">
          <ColorField label="On" value={s('starOn')} onChange={p('starOn')} />
          <ColorField label="Off" value={s('starOff')} onChange={p('starOff')} />
          <NumField label="Gap" value={n('starGap')} min={0} max={2} step={0.05} onChange={p('starGap')} />
          <Select label="Align" value={s('align') as 'left'} options={[['left', 'Left'], ['center', 'Center'], ['right', 'Right']]} onChange={p('align')} />
        </Section>
      )}

      {layer.type === 'slot' && (layer as SlotLayer).slot !== 'stars' && (
        <Section title="Picture">
          <Select label="Shape" value={s('shape') as 'circle'} options={[['circle', 'Circle'], ['rounded', 'Rounded'], ['square', 'Square']]} onChange={p('shape')} />
          {s('shape') === 'rounded' && <NumField label="Corner" value={n('radius')} min={0} max={2500} onChange={p('radius')} />}
          <Select label="Fit" value={s('fit') as 'cover'} options={[['cover', 'Fill'], ['contain', 'Fit']]} onChange={p('fit')} />
          <NumField label="Blur" value={n('imgBlur')} min={0} max={60} onChange={p('imgBlur')} />
          {(layer as SlotLayer).slot.startsWith('avatar') && (
            <>
              <NumField label="Ring" value={n('ringWidth')} min={0} max={60} suffix="px" onChange={p('ringWidth')} />
              {n('ringWidth') > 0 && (
                <>
                  <NumField label="Gap" value={n('ringGap')} min={0} max={40} suffix="px" onChange={p('ringGap')} />
                  <ColorField label="Ring from" value={s('ringColor')} onChange={p('ringColor')} />
                  <ColorField label="Ring to" value={s('ringColor2')} onChange={p('ringColor2')} />
                </>
              )}
            </>
          )}
        </Section>
      )}

      <Section title="Shadow">
        <div className="grid grid-cols-2 gap-1.5">
          <NumField label="Blur" value={layer.shadowBlur} min={0} max={200} onChange={p('shadowBlur')} />
          <NumField label="Y" value={layer.shadowY} min={-200} max={200} onChange={p('shadowY')} />
        </div>
        {(layer.shadowBlur > 0 || layer.shadowY !== 0) && <ColorField label="Color" value={layer.shadowColor} onChange={p('shadowColor')} />}
      </Section>
    </div>
  );
}

const SIZES: [number, number, string][] = [[1200, 600, '2:1'], [1200, 675, '16:9'], [1200, 800, '3:2'], [1080, 1080, 'Square'], [1080, 1350, 'Portrait']];

export function CanvasProperties({ tpl, onChange }: { tpl: Template; onChange: (patch: Partial<Template>, key?: string) => void }) {
  return (
    <div>
      <Section title="Canvas">
        <div className="grid grid-cols-2 gap-1.5">
          <NumField label="W" value={tpl.width} min={200} max={3000} onChange={(v) => onChange({ width: Math.round(v) }, 'canvas:w')} />
          <NumField label="H" value={tpl.height} min={200} max={3000} onChange={(v) => onChange({ height: Math.round(v) }, 'canvas:h')} />
        </div>
        <div className="flex flex-wrap gap-1">
          {SIZES.map(([w, h, l]) => (
            <button key={l} type="button" className={cn('chip !h-7 !px-2.5 !text-[11px]', tpl.width === w && tpl.height === h && 'chip-on')} onClick={() => onChange({ width: w, height: h })}>{l}</button>
          ))}
        </div>
        <ColorField label="Background" value={tpl.background} onChange={(v) => onChange({ background: v || '#000000' }, 'canvas:bg')} />
      </Section>
      <Section title="How it works">
        <ul className="list-disc space-y-1.5 pl-4 text-[11.5px] leading-relaxed text-muted">
          <li>Add text, shapes, images and <span className="text-[#FFE58A]">placeholders</span> from the toolbar.</li>
          <li>Placeholders (yellow dashed frames) are filled by the bot for each vouch: profile pictures, game art, logo, stars.</li>
          <li>Text can use variables like <code className="text-[#9BE3FF]">{'{customer}'}</code> or <code className="text-[#9BE3FF]">{'{comment}'}</code>.</li>
          <li><b>Save draft</b> keeps your work. <b>Publish</b> makes new vouch cards use it.</li>
        </ul>
      </Section>
      <Section title="Shortcuts">
        <dl className="grid grid-cols-[auto,1fr] gap-x-3 gap-y-1 text-[11px] text-muted">
          {[['Ctrl Z / Y', 'Undo / redo'], ['Ctrl C / V', 'Copy / paste'], ['Ctrl D', 'Duplicate'], ['Del', 'Delete'], ['Arrows', 'Nudge (Shift = 10px)'],
            ['Ctrl ] / [', 'Forward / backward'], ['Shift drag', 'Keep ratio, 15° steps'], ['Alt drag', 'No snapping'], ['Ctrl wheel', 'Zoom'], ['Ctrl S', 'Save draft']].map(([k, v]) => (
            <Fragment key={k}><dt className="font-mono text-[10.5px] text-[#D5DCEA]">{k}</dt><dd>{v}</dd></Fragment>
          ))}
        </dl>
      </Section>
    </div>
  );
}


const ICONS = { rect: Square, ellipse: Circle, text: Type, image: ImageIcon, slot: UserRound };

export function LayersList({ tpl, selected, onSelect, onPatchLayer, onMove, onReorder, onDuplicate, onDelete }: {
  tpl: Template; selected: string | null; onSelect: (id: string) => void;
  onPatchLayer: (id: string, patch: Partial<Layer>) => void; onMove: (id: string, dir: 1 | -1) => void;
  onReorder: (from: string, to: string) => void; onDuplicate: (id: string) => void; onDelete: (id: string) => void;
}) {
  const [renaming, setRenaming] = useState<string | null>(null);
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const items = [...tpl.layers].reverse();
  return (
    <div className="space-y-0.5 p-1.5">
      {items.length === 0 && <p className="px-2 py-4 text-center text-xs text-muted">No layers yet. Add something from the toolbar.</p>}
      {items.map((l) => {
        const Icon = l.type === 'slot' && (l as SlotLayer).slot === 'stars' ? Star : ICONS[l.type];
        const on = l.id === selected;
        return (
          <div
            key={l.id}
            draggable={renaming !== l.id}
            onDragStart={(e) => { setDragging(l.id); e.dataTransfer.effectAllowed = 'move'; }}
            onDragOver={(e) => { e.preventDefault(); setOver(l.id); }}
            onDragLeave={() => setOver((o) => (o === l.id ? null : o))}
            onDrop={(e) => { e.preventDefault(); if (dragging && dragging !== l.id) onReorder(dragging, l.id); setDragging(null); setOver(null); }}
            onDragEnd={() => { setDragging(null); setOver(null); }}
            onClick={() => onSelect(l.id)}
            className={cn(
              'group flex h-8 cursor-pointer items-center gap-2 rounded-lg px-2 text-[12px] transition',
              on ? 'bg-[#0A84FF]/20 text-white ring-1 ring-[#0A84FF]/40' : 'text-[#C9D1E0] hover:bg-white/[0.05]',
              over === l.id && dragging !== l.id && 'ring-1 ring-[#FFD60A]/60',
              !l.visible && 'opacity-50',
            )}
          >
            <Icon className={cn('h-3.5 w-3.5 shrink-0', l.type === 'slot' ? 'text-[#FFD60A]' : 'text-muted')} />
            {renaming === l.id ? (
              <input autoFocus className="h-6 min-w-0 flex-1 rounded bg-black/40 px-1 text-[12px] outline-none ring-1 ring-[#0A84FF]/60" defaultValue={l.name}
                onClick={(e) => e.stopPropagation()}
                onBlur={(e) => { onPatchLayer(l.id, { name: e.target.value.slice(0, 60) || l.name }); setRenaming(null); }}
                onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); if (e.key === 'Escape') setRenaming(null); }} />
            ) : (
              <span className="min-w-0 flex-1 truncate" onDoubleClick={(e) => { e.stopPropagation(); setRenaming(l.id); }} title="Double-click to rename">{l.name}</span>
            )}
            {l.type === 'slot' && <span className="rounded bg-[#FFD60A]/15 px-1 text-[9px] font-bold uppercase tracking-wide text-[#FFD60A]">Auto</span>}
            <span className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 data-[on=true]:opacity-100" data-on={on || l.locked || !l.visible}>
              <IconBtn title={l.visible ? 'Hide' : 'Show'} onClick={() => onPatchLayer(l.id, { visible: !l.visible })}>{l.visible ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}</IconBtn>
              <IconBtn title={l.locked ? 'Unlock' : 'Lock'} onClick={() => onPatchLayer(l.id, { locked: !l.locked })}>{l.locked ? <Lock className="h-3.5 w-3.5 text-[#FF9F0A]" /> : <Unlock className="h-3.5 w-3.5" />}</IconBtn>
            </span>
          </div>
        );
      })}
      {selected && tpl.layers.some((l) => l.id === selected) && (
        <div className="flex gap-1 border-t border-white/[0.06] px-1 pt-2">
          <button type="button" className="btn btn-ghost btn-xs" onClick={() => onMove(selected, 1)} title="Bring forward"><ArrowUp className="h-3.5 w-3.5" /></button>
          <button type="button" className="btn btn-ghost btn-xs" onClick={() => onMove(selected, -1)} title="Send backward"><ArrowDown className="h-3.5 w-3.5" /></button>
          <button type="button" className="btn btn-ghost btn-xs" onClick={() => onDuplicate(selected)} title="Duplicate"><Copy className="h-3.5 w-3.5" /></button>
          <span className="flex-1" />
          <button type="button" className="btn btn-ghost btn-xs text-[#FF8A80]" onClick={() => onDelete(selected)} title="Delete"><Trash2 className="h-3.5 w-3.5" /></button>
        </div>
      )}
    </div>
  );
}

function IconBtn({ title, onClick, children }: { title: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" title={title} className="grid h-6 w-6 place-items-center rounded text-muted hover:bg-white/10 hover:text-white"
      onClick={(e) => { e.stopPropagation(); onClick(); }}>{children}</button>
  );
}
