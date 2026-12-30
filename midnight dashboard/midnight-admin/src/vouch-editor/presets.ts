import { makeLayer, type Layer, type Template } from './types';

const T = (p: Partial<Layer>) => makeLayer('text', p);
const R = (p: Partial<Layer>) => makeLayer('rect', p);
const SL = (p: Partial<Layer>) => makeLayer('slot', p);

export function starterTemplate(): Template {
  return {
    version: 1, width: 1200, height: 600, background: '#0e0c14',
    layers: [
      SL({ name: 'Background art', slot: 'game_art', shape: 'square', x: 0, y: 0, w: 1200, h: 600, imgBlur: 24, opacity: 0.55, locked: true }),
      R({ name: 'Dark overlay', x: 0, y: 0, w: 1200, h: 600, radius: 0, fill: '#08070cee', fill2: '#08070c88', angle: 0, locked: true }),
      makeLayer('ellipse', { name: 'Accent glow', x: 820, y: 360, w: 560, h: 360, fill: '#ed424566', feather: 160 } as Partial<Layer>),
      R({ name: 'Header pill', x: 48, y: 36, w: 470, h: 80, radius: 40, fill: '#ffffff12', stroke: '#ffffff26', strokeWidth: 1, blur: 14 }),
      SL({ name: 'Customer avatar', slot: 'avatar_customer', x: 58, y: 46, w: 60, h: 60, ringWidth: 3, ringGap: 3 }),
      T({ name: 'Customer name', text: '{customer}', x: 134, y: 48, w: 370, h: 32, size: 22, weight: 'bold' }),
      T({ name: 'Vouched on', text: 'Vouched · {date}', x: 134, y: 80, w: 370, h: 24, size: 14, weight: 'medium', color: '#bab6cc', uppercase: true, letterSpacing: 1 }),
      SL({ name: 'Logo', slot: 'logo', shape: 'rounded', radius: 16, x: 1088, y: 42, w: 64, h: 64 }),
      T({ name: 'Vouch number', text: 'VOUCH #{vouch_id}', x: 640, y: 44, w: 430, h: 36, size: 26, weight: 'bold', align: 'right' }),
      T({ name: 'Brand', text: '{brand}', x: 640, y: 82, w: 430, h: 24, size: 13, weight: 'bold', color: '#ff8c42', align: 'right', uppercase: true, letterSpacing: 2.2 }),
      R({ name: 'Quote panel', x: 48, y: 144, w: 1104, h: 300, radius: 28, fill: '#ffffff12', stroke: '#ffffff26', strokeWidth: 1, blur: 16, shadowBlur: 24, shadowY: 8 }),
      SL({ name: 'Stars', slot: 'stars', shape: 'square', x: 84, y: 178, w: 260, h: 44, align: 'left' }),
      T({ name: 'Rating label', text: '{rating_label}', x: 360, y: 182, w: 300, h: 36, size: 20, weight: 'semibold', color: '#ffd27a', valign: 'middle' }),
      T({ name: 'Comment', text: '“{comment}”', x: 84, y: 240, w: 1032, h: 180, size: 25, weight: 'medium', lineHeight: 1.55, maxLines: 4 }),
      R({ name: 'Helper card', x: 48, y: 472, w: 560, h: 96, radius: 24, fill: '#ffffff12', stroke: '#ffffff26', strokeWidth: 1, blur: 14 }),
      SL({ name: 'Helper avatar', slot: 'avatar_helper', x: 64, y: 486, w: 68, h: 68, ringWidth: 3, ringGap: 3 }),
      T({ name: 'Helper name', text: '{helper}', x: 148, y: 492, w: 440, h: 32, size: 22, weight: 'bold' }),
      T({ name: 'Helper stats', text: '{helper_vouches} vouches · {helper_average} avg · rank {helper_rank}', x: 148, y: 526, w: 440, h: 24, size: 14, weight: 'medium', color: '#bab6cc' }),
      R({ name: 'Game card', x: 628, y: 472, w: 270, h: 96, radius: 24, fill: '#ffffff12', stroke: '#ffffff26', strokeWidth: 1, blur: 14 }),
      SL({ name: 'Game icon', slot: 'game_art', shape: 'rounded', radius: 12, x: 646, y: 498, w: 44, h: 44 }),
      T({ name: 'Game label', text: 'GAME · {runs} RUNS', x: 704, y: 494, w: 180, h: 22, size: 12, weight: 'semibold', color: '#bab6cc', letterSpacing: 1.2 }),
      T({ name: 'Game name', text: '{game}', x: 704, y: 516, w: 184, h: 30, size: 19, weight: 'semibold', maxLines: 1 }),
      T({ name: 'Verification code', text: 'VERIFIED  {code}', x: 918, y: 506, w: 234, h: 28, size: 13, weight: 'semibold', color: '#57f287', align: 'right', valign: 'middle', letterSpacing: 0.6 }),
    ],
  };
}

export function blankTemplate(): Template {
  return { version: 1, width: 1200, height: 600, background: '#120f1a', layers: [] };
}


const GOLD = '#ffd34d';
const PURPLE = '#7c4dff';
const MUTED = '#c9c3ef';
const IMG = (src: string, p: Partial<Layer>) => makeLayer('image', { name: 'Gear 5 artwork', src, locked: true, ...p });

export function gear5Banner(src = ''): Template {
  return {
    version: 1, width: 1200, height: 990, background: '#0c0826',
    layers: [
      IMG(src, { x: 0, y: 0, w: 1200, h: 675 }),
      R({ name: 'Fade into strip', x: 0, y: 520, w: 1200, h: 160, fill: '#0c082600', fill2: '#0c0826', angle: 90, locked: true }),
      makeLayer('ellipse', { name: 'Purple glow', x: -120, y: 700, w: 700, h: 320, fill: '#7c4dff55', feather: 160 } as Partial<Layer>),
      SL({ name: 'Customer avatar', slot: 'avatar_customer', x: 56, y: 640, w: 104, h: 104, ringWidth: 4, ringGap: 4, ringColor: PURPLE, ringColor2: GOLD, shadowBlur: 24, shadowY: 6 }),
      T({ name: 'Customer name', text: '{customer}', x: 180, y: 676, w: 560, h: 44, size: 34, weight: 'bold', maxLines: 1 }),
      T({ name: 'Vouched on', text: 'vouched · {date}', x: 180, y: 722, w: 560, h: 26, size: 16, weight: 'semibold', color: MUTED, uppercase: true, letterSpacing: 1.6 }),
      SL({ name: 'Stars', slot: 'stars', shape: 'square', x: 800, y: 676, w: 344, h: 54, align: 'right', starOn: GOLD, shadowBlur: 16, shadowColor: '#ffb80066' }),
      T({ name: 'Vouch number', text: 'VOUCH #{vouch_id}', x: 744, y: 730, w: 400, h: 28, size: 16, weight: 'bold', color: GOLD, align: 'right', letterSpacing: 2 }),
      R({ name: 'Quote panel', x: 56, y: 776, w: 1088, h: 112, radius: 24, fill: '#ffffff0f', stroke: '#ffffff1f', strokeWidth: 1 }),
      T({ name: 'Comment', text: '“{comment}”', x: 84, y: 790, w: 1032, h: 84, size: 23, weight: 'medium', lineHeight: 1.5, maxLines: 2, valign: 'middle' }),
      SL({ name: 'Helper avatar', slot: 'avatar_helper', x: 56, y: 912, w: 52, h: 52, ringWidth: 2, ringGap: 2, ringColor: PURPLE, ringColor2: GOLD }),
      T({ name: 'Helper', text: 'Carried by {helper}', x: 122, y: 912, w: 520, h: 28, size: 19, weight: 'semibold', maxLines: 1 }),
      T({ name: 'Helper stats', text: '{helper_vouches} vouches · {helper_average} avg', x: 122, y: 940, w: 520, h: 24, size: 14, weight: 'medium', color: MUTED }),
      SL({ name: 'Game icon', slot: 'game_art', shape: 'rounded', radius: 10, x: 760, y: 914, w: 46, h: 46 }),
      T({ name: 'Game', text: '{game}', x: 818, y: 912, w: 326, h: 28, size: 19, weight: 'semibold', maxLines: 1 }),
      T({ name: 'Verification code', text: 'VERIFIED {code}', x: 818, y: 940, w: 326, h: 24, size: 13, weight: 'semibold', color: '#57f287', letterSpacing: 0.8 }),
    ],
  };
}

export function gear5Overlay(src = ''): Template {
  return {
    version: 1, width: 1200, height: 675, background: '#0c0826',
    layers: [
      IMG(src, { x: 0, y: 0, w: 1200, h: 675 }),
      R({ name: 'Bottom shade', x: 0, y: 400, w: 1200, h: 275, fill: '#0c082600', fill2: '#0c0826cc', angle: 90, locked: true }),
      R({ name: 'Glass bar', x: 230, y: 452, w: 740, h: 190, radius: 28, fill: '#140d3a8c', stroke: '#ffffff33', strokeWidth: 1.5, blur: 18, shadowBlur: 30, shadowY: 10 }),
      SL({ name: 'Customer avatar', slot: 'avatar_customer', x: 258, y: 478, w: 76, h: 76, ringWidth: 3, ringGap: 3, ringColor: PURPLE, ringColor2: GOLD }),
      T({ name: 'Customer name', text: '{customer}', x: 350, y: 482, w: 330, h: 36, size: 26, weight: 'bold', maxLines: 1 }),
      T({ name: 'Vouched on', text: '{date}', x: 350, y: 518, w: 330, h: 24, size: 14, weight: 'semibold', color: MUTED, uppercase: true, letterSpacing: 1.4 }),
      SL({ name: 'Stars', slot: 'stars', shape: 'square', x: 690, y: 486, w: 252, h: 40, align: 'right', starOn: GOLD }),
      T({ name: 'Rating label', text: '{rating_label}', x: 690, y: 528, w: 252, h: 24, size: 14, weight: 'bold', color: GOLD, align: 'right', uppercase: true, letterSpacing: 1.6 }),
      T({ name: 'Comment', text: '“{comment}”', x: 258, y: 566, w: 684, h: 56, size: 18, weight: 'medium', lineHeight: 1.5, maxLines: 2 }),
      R({ name: 'Helper chip', x: 40, y: 40, w: 330, h: 64, radius: 32, fill: '#140d3a99', stroke: '#ffffff33', strokeWidth: 1, blur: 14 }),
      SL({ name: 'Helper avatar', slot: 'avatar_helper', x: 48, y: 48, w: 48, h: 48 }),
      T({ name: 'Helper', text: '{helper}', x: 108, y: 50, w: 250, h: 26, size: 18, weight: 'bold', maxLines: 1 }),
      T({ name: 'Game', text: '{game} · {runs} runs', x: 108, y: 76, w: 250, h: 20, size: 13, weight: 'semibold', color: MUTED, maxLines: 1 }),
      R({ name: 'Number chip', x: 950, y: 40, w: 210, h: 48, radius: 24, fill: '#140d3a99', stroke: '#ffd34d66', strokeWidth: 1, blur: 14 }),
      T({ name: 'Vouch number', text: '#{vouch_id}', x: 950, y: 40, w: 210, h: 48, size: 20, weight: 'bold', color: GOLD, align: 'center', valign: 'middle', letterSpacing: 1.5 }),
    ],
  };
}

export function gear5Frosted(src = ''): Template {
  return {
    version: 1, width: 1200, height: 675, background: '#0c0826',
    layers: [
      IMG(src, { x: 0, y: 0, w: 1200, h: 675, imgBlur: 10 }),
      R({ name: 'Dim', x: 0, y: 0, w: 1200, h: 675, fill: '#0c0826aa', fill2: '#2a0f6b66', angle: 45, locked: true }),
      R({ name: 'Card', x: 120, y: 96, w: 960, h: 484, radius: 36, fill: '#ffffff12', stroke: '#ffffff38', strokeWidth: 1.5, blur: 22, shadowBlur: 40, shadowY: 14 }),
      R({ name: 'Accent line', x: 160, y: 96, w: 220, h: 4, radius: 2, fill: GOLD, fill2: PURPLE, angle: 0 }),
      SL({ name: 'Customer avatar', slot: 'avatar_customer', x: 160, y: 136, w: 92, h: 92, ringWidth: 4, ringGap: 4, ringColor: PURPLE, ringColor2: GOLD }),
      T({ name: 'Customer name', text: '{customer}', x: 272, y: 144, w: 470, h: 42, size: 32, weight: 'bold', maxLines: 1 }),
      T({ name: 'Vouched on', text: 'vouched · {date}', x: 272, y: 190, w: 470, h: 26, size: 15, weight: 'semibold', color: MUTED, uppercase: true, letterSpacing: 1.6 }),
      T({ name: 'Vouch number', text: 'VOUCH #{vouch_id}', x: 740, y: 146, w: 300, h: 36, size: 26, weight: 'bold', align: 'right' }),
      T({ name: 'Brand', text: '{brand}', x: 740, y: 186, w: 300, h: 24, size: 13, weight: 'bold', color: GOLD, align: 'right', uppercase: true, letterSpacing: 2.4 }),
      SL({ name: 'Stars', slot: 'stars', shape: 'square', x: 160, y: 262, w: 280, h: 48, align: 'left', starOn: GOLD, shadowBlur: 14, shadowColor: '#ffb80066' }),
      T({ name: 'Rating label', text: '{rating_label}', x: 456, y: 266, w: 300, h: 40, size: 20, weight: 'semibold', color: GOLD, valign: 'middle' }),
      T({ name: 'Comment', text: '“{comment}”', x: 160, y: 330, w: 880, h: 120, size: 24, weight: 'medium', lineHeight: 1.5, maxLines: 3 }),
      R({ name: 'Divider', x: 160, y: 470, w: 880, h: 1, fill: '#ffffff26' }),
      SL({ name: 'Helper avatar', slot: 'avatar_helper', x: 160, y: 494, w: 60, h: 60, ringWidth: 2, ringGap: 2, ringColor: PURPLE, ringColor2: GOLD }),
      T({ name: 'Helper', text: '{helper}', x: 236, y: 496, w: 360, h: 30, size: 21, weight: 'bold', maxLines: 1 }),
      T({ name: 'Helper stats', text: '{helper_vouches} vouches · rank {helper_rank}', x: 236, y: 526, w: 360, h: 24, size: 14, weight: 'medium', color: MUTED }),
      SL({ name: 'Game icon', slot: 'game_art', shape: 'rounded', radius: 12, x: 640, y: 500, w: 48, h: 48 }),
      T({ name: 'Game', text: '{game}', x: 700, y: 498, w: 340, h: 28, size: 19, weight: 'semibold', maxLines: 1 }),
      T({ name: 'Verification code', text: 'VERIFIED {code}', x: 700, y: 526, w: 340, h: 24, size: 13, weight: 'semibold', color: '#57f287', letterSpacing: 0.8 }),
    ],
  };
}

export interface Preset { id: string; label: string; hint: string; image?: string; make: (asset?: string) => Template }

export const PRESETS: Preset[] = [
  { id: 'gear5-banner', label: 'Gear 5 · Banner', hint: 'Artwork on top, details in a strip below', image: '/templates/vouch-gear5.webp', make: gear5Banner },
  { id: 'gear5-overlay', label: 'Gear 5 · Overlay', hint: 'Full artwork with a glass bar at the bottom', image: '/templates/vouch-gear5.webp', make: gear5Overlay },
  { id: 'gear5-frosted', label: 'Gear 5 · Frosted', hint: 'Blurred artwork behind a frosted card', image: '/templates/vouch-gear5.webp', make: gear5Frosted },
  { id: 'starter', label: 'Starter card', hint: 'Close to the built-in card, ready to tweak', make: starterTemplate },
  { id: 'blank', label: 'Empty canvas', hint: 'Start from nothing', make: blankTemplate },
];
