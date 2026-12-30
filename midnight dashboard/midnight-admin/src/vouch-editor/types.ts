
export type LayerType = 'rect' | 'ellipse' | 'text' | 'image' | 'slot';
export type SlotKind = 'avatar_customer' | 'avatar_helper' | 'game_art' | 'logo' | 'helper_badge' | 'stars';
export type Align = 'left' | 'center' | 'right';

export interface LayerBase {
  id: string;
  name: string;
  type: LayerType;
  x: number; y: number; w: number; h: number;
  rotation: number;
  opacity: number;
  visible: boolean;
  locked: boolean;
  shadowColor: string; shadowBlur: number; shadowY: number;
}

export interface ShapeLayer extends LayerBase {
  type: 'rect' | 'ellipse';
  fill: string; fill2: string; angle: number; radius: number;
  stroke: string; strokeWidth: number; blur: number; feather: number;
}

export interface TextLayer extends LayerBase {
  type: 'text';
  text: string;
  font: 'poppins' | 'playfair';
  weight: 'regular' | 'medium' | 'semibold' | 'bold';
  size: number; color: string;
  align: Align; valign: 'top' | 'middle' | 'bottom';
  letterSpacing: number; lineHeight: number; maxLines: number;
  uppercase: boolean; strokeColor: string; strokeWidth: number;
}

export interface ImageLayer extends LayerBase {
  type: 'image';
  src: string; fit: 'cover' | 'contain'; radius: number; imgBlur: number;
}

export interface SlotLayer extends LayerBase {
  type: 'slot';
  slot: SlotKind;
  shape: 'circle' | 'rounded' | 'square'; radius: number;
  fit: 'cover' | 'contain'; imgBlur: number;
  ringWidth: number; ringColor: string; ringColor2: string; ringGap: number;
  starOn: string; starOff: string; starGap: number; align: Align;
}

export type Layer = ShapeLayer | TextLayer | ImageLayer | SlotLayer;

export interface Template {
  version: 1;
  width: number;
  height: number;
  background: string;
  layers: Layer[];
}

export interface DesignSummary {
  id: string; name: string; saved_at: number; saved_by: string; source: 'editor' | 'ai' | 'helper'; layers: number; width: number; height: number;
}

export interface TemplateState {
  draft: Template | null;
  live: Template | null;
  enabled: boolean;
  updated_at: number | null;
  updated_by: string | null;
  published_at: number | null;
  variables: string[];
  slots: SlotKind[];
}

export interface SampleData {
  vouch_id: number;
  values: Record<string, string | number>;
  images: Partial<Record<SlotKind, string | null>>;
}

const COMMON = { rotation: 0, opacity: 1, visible: true, locked: false, shadowColor: '#00000099', shadowBlur: 0, shadowY: 0 };

export const SHAPE_DEFAULTS = { fill: '#ffffff22', fill2: '', angle: 90, radius: 0, stroke: '', strokeWidth: 0, blur: 0, feather: 0 };
export const TEXT_DEFAULTS = {
  text: 'Text', font: 'poppins' as const, weight: 'regular' as const, size: 32, color: '#ffffff', align: 'left' as const,
  valign: 'top' as const, letterSpacing: 0, lineHeight: 1.25, maxLines: 0, uppercase: false, strokeColor: '#000000', strokeWidth: 0,
};
export const IMAGE_DEFAULTS = { src: '', fit: 'cover' as const, radius: 0, imgBlur: 0 };
export const SLOT_DEFAULTS = {
  slot: 'avatar_customer' as SlotKind, shape: 'circle' as const, radius: 24, fit: 'cover' as const, imgBlur: 0,
  ringWidth: 0, ringColor: '#ed4245', ringColor2: '#ff8c42', ringGap: 3, starOn: '#ffc83d', starOff: '#ffffff2e', starGap: 0.25,
  align: 'center' as const,
};

export const SLOT_META: Record<SlotKind, { label: string; hint: string; size: [number, number] }> = {
  avatar_customer: { label: 'Customer avatar', hint: 'Profile picture of the member who wrote the vouch', size: [96, 96] },
  avatar_helper: { label: 'Helper avatar', hint: 'Profile picture of the helper who got the vouch', size: [96, 96] },
  game_art: { label: 'Game art', hint: 'Icon of the game the carry was for', size: [96, 96] },
  logo: { label: 'Server logo', hint: 'The logo emoji of the server', size: [80, 80] },
  helper_badge: { label: 'Helper badge', hint: 'The helper badge emoji', size: [64, 64] },
  stars: { label: 'Rating stars', hint: '1 to 5 stars from the vouch rating', size: [300, 52] },
};

export const VARIABLE_META: Record<string, string> = {
  customer: 'Name of the member who vouched',
  helper: 'Name of the helper',
  game: 'Game name',
  runs: 'Number of runs',
  rating: 'Rating, 1 to 5',
  rating_label: 'Poor, Okay, Good, Great or Outstanding',
  comment: 'The vouch text',
  vouch_id: 'Vouch number, e.g. 0042',
  date: 'Date, e.g. 15 Nov 2026',
  code: 'Verification code',
  helper_vouches: 'Total vouches of the helper',
  helper_average: 'Average rating of the helper',
  helper_rank: 'Leaderboard rank, e.g. #3',
  brand: 'Server name',
};

let counter = 0;
export const newId = () => `${Date.now().toString(36)}${(counter++).toString(36)}${Math.random().toString(36).slice(2, 6)}`;

export function makeLayer(type: LayerType, at: Partial<Layer> = {}): Layer {
  const base = { id: newId(), x: 100, y: 100, w: 200, h: 120, ...COMMON };
  switch (type) {
    case 'rect': return { ...base, ...SHAPE_DEFAULTS, type, name: 'Rectangle', radius: 18, ...at } as ShapeLayer;
    case 'ellipse': return { ...base, ...SHAPE_DEFAULTS, type, name: 'Ellipse', ...at } as ShapeLayer;
    case 'text': return { ...base, ...TEXT_DEFAULTS, type, name: 'Text', w: 360, h: 60, ...at } as TextLayer;
    case 'image': return { ...base, ...IMAGE_DEFAULTS, type, name: 'Image', ...at } as ImageLayer;
    case 'slot': {
      const slot = ((at as Partial<SlotLayer>).slot ?? 'avatar_customer') as SlotKind;
      const [w, h] = SLOT_META[slot].size;
      const shape = slot.startsWith('avatar') ? 'circle' : slot === 'stars' ? 'square' : 'rounded';
      return { ...base, ...SLOT_DEFAULTS, type, name: SLOT_META[slot].label, w, h, shape, slot, ...at } as SlotLayer;
    }
  }
}

export function normalizeTemplate(t: Partial<Template> | null | undefined): Template {
  const layers = Array.isArray(t?.layers) ? t!.layers : [];
  return {
    version: 1,
    width: clamp(Number(t?.width) || 1200, 200, 3000),
    height: clamp(Number(t?.height) || 700, 200, 3000),
    background: t?.background || '#120f1a',
    layers: layers
      .filter((l) => l && ['rect', 'ellipse', 'text', 'image', 'slot'].includes(l.type))
      .map((l) => ({ ...makeLayer(l.type, l.type === 'slot' ? { slot: (l as SlotLayer).slot } : {}), ...l, id: l.id || newId() }) as Layer),
  };
}

export const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
