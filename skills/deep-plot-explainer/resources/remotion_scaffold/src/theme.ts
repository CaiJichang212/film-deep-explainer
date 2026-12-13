export const PALETTE = {
  bgBase: '#0C0F14',
  bgCard: '#141A24',
  bgCardAlt: '#1A2230',
  borderSubtle: 'rgba(148, 163, 184, 0.18)',
  borderWarm: 'rgba(244, 185, 66, 0.34)',
  borderCrimson: 'rgba(224, 58, 62, 0.45)',
  borderViolet: 'rgba(167, 139, 250, 0.36)',
  amber: '#F4B942',
  amberSoft: 'rgba(244, 185, 66, 0.16)',
  crimson: '#E03A3E',
  crimsonBright: '#FF5C5F',
  crimsonSoft: 'rgba(224, 58, 62, 0.18)',
  cyan: '#4EA8DE',
  cyanSoft: 'rgba(78, 168, 222, 0.18)',
  emerald: '#34D399',
  emeraldSoft: 'rgba(52, 211, 153, 0.16)',
  violet: '#A78BFA',
  violetSoft: 'rgba(167, 139, 250, 0.16)',
  parchment: '#EFE7D6',
  paper: '#EFE7D6',
  paperDark: '#DFD4BE',
  paperInk: '#1A1D24',
  ink: '#F5F2EB',
  inkSoft: '#B6C0CE',
  inkMuted: '#7B8798',
  muted: '#7B8798',
} as const;

export const FONT_SANS =
  "'Hiragino Sans GB', 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif";
export const FONT_MONO = "'SF Mono', 'Menlo', 'Monaco', 'Courier New', monospace";
export const FONT_SERIF = "'Songti SC', 'STSong', Georgia, serif";

export const LAYOUT = {
  width: 1920,
  height: 1080,
  topBarHeight: 78,
  stageTop: 90,
  stageBottom: 915,
  stageHeight: 825,
  stagePadX: 48,
  subtitleZoneHeight: 150,
} as const;

export const WHITELIST_ASSETS = [] as const;

export type WhitelistAsset = (typeof WHITELIST_ASSETS)[number];
