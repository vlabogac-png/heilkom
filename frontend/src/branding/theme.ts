export type BrandingTokens = {
  primary: string;
  accent: string;
  logo: string;
};

export const BRANDING_UPDATED_EVENT = "heilkom:branding-updated";

type BrandingStore = Record<string, BrandingTokens>;

const STORAGE_KEY = "heilkom.branding.v1";

export const DEFAULT_BRANDING: BrandingTokens = {
  primary: "162 61% 26%",
  accent: "217 82% 57%",
  logo: "none",
};

const parseHsl = (raw: string): { h: number; s: number; l: number } | null => {
  const normalized = raw
    .trim()
    .replace(/^hsl\(/i, "")
    .replace(/\)$/g, "")
    .replace(/,/g, " ");
  const match = normalized.match(
    /^(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)%\s+(-?\d+(?:\.\d+)?)%$/
  );
  if (!match) {
    return null;
  }
  const h = Number(match[1]);
  const s = Number(match[2]);
  const l = Number(match[3]);
  if (!Number.isFinite(h) || !Number.isFinite(s) || !Number.isFinite(l)) {
    return null;
  }
  return {
    h: ((h % 360) + 360) % 360,
    s: Math.max(0, Math.min(100, s)),
    l: Math.max(0, Math.min(100, l)),
  };
};

const normalizeHsl = (raw: string, fallback: string): string => {
  const parsed = parseHsl(raw);
  if (!parsed) {
    return fallback;
  }
  return `${Math.round(parsed.h)} ${Math.round(parsed.s)}% ${Math.round(parsed.l)}%`;
};

const clampByte = (value: number): number => Math.max(0, Math.min(255, Math.round(value)));

const hslToRgb = (raw: string): { r: number; g: number; b: number } | null => {
  const parsed = parseHsl(raw);
  if (!parsed) {
    return null;
  }
  const h = parsed.h / 360;
  const s = parsed.s / 100;
  const l = parsed.l / 100;
  if (s === 0) {
    const gray = clampByte(l * 255);
    return { r: gray, g: gray, b: gray };
  }
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const hueToRgb = (t: number): number => {
    let x = t;
    if (x < 0) x += 1;
    if (x > 1) x -= 1;
    if (x < 1 / 6) return p + (q - p) * 6 * x;
    if (x < 1 / 2) return q;
    if (x < 2 / 3) return p + (q - p) * (2 / 3 - x) * 6;
    return p;
  };
  return {
    r: clampByte(hueToRgb(h + 1 / 3) * 255),
    g: clampByte(hueToRgb(h) * 255),
    b: clampByte(hueToRgb(h - 1 / 3) * 255),
  };
};

const srgbToLinear = (channel: number): number => {
  const value = channel / 255;
  return value <= 0.04045 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
};

const pickForegroundForColor = (color: string, threshold: number = 0.62): string => {
  const rgb = hslToRgb(color);
  if (!rgb) {
    return "0 0% 100%";
  }
  const luminance =
    0.2126 * srgbToLinear(rgb.r) +
    0.7152 * srgbToLinear(rgb.g) +
    0.0722 * srgbToLinear(rgb.b);
  return luminance > threshold ? "0 0% 0%" : "0 0% 100%";
};

export const pickForegroundToken = (color: string): string => pickForegroundForColor(color);

const rgbToHex = (r: number, g: number, b: number): string =>
  `#${[r, g, b].map((v) => clampByte(v).toString(16).padStart(2, "0")).join("")}`;

const hslToHex = (raw: string, fallbackHex: string): string => {
  const parsed = parseHsl(raw);
  if (!parsed) {
    return fallbackHex;
  }
  const h = parsed.h / 360;
  const s = parsed.s / 100;
  const l = parsed.l / 100;
  if (s === 0) {
    const gray = clampByte(l * 255);
    return rgbToHex(gray, gray, gray);
  }
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const hueToRgb = (t: number): number => {
    let x = t;
    if (x < 0) x += 1;
    if (x > 1) x -= 1;
    if (x < 1 / 6) return p + (q - p) * 6 * x;
    if (x < 1 / 2) return q;
    if (x < 2 / 3) return p + (q - p) * (2 / 3 - x) * 6;
    return p;
  };
  const r = clampByte(hueToRgb(h + 1 / 3) * 255);
  const g = clampByte(hueToRgb(h) * 255);
  const b = clampByte(hueToRgb(h - 1 / 3) * 255);
  return rgbToHex(r, g, b);
};

const hexToHsl = (hex: string): string | null => {
  const normalized = hex.trim().replace(/^#/, "");
  const valid = normalized.match(/^[0-9a-fA-F]{6}$/);
  if (!valid) {
    return null;
  }
  const r = Number.parseInt(normalized.slice(0, 2), 16) / 255;
  const g = Number.parseInt(normalized.slice(2, 4), 16) / 255;
  const b = Number.parseInt(normalized.slice(4, 6), 16) / 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const delta = max - min;
  let h = 0;
  if (delta !== 0) {
    if (max === r) {
      h = ((g - b) / delta) % 6;
    } else if (max === g) {
      h = (b - r) / delta + 2;
    } else {
      h = (r - g) / delta + 4;
    }
    h *= 60;
    if (h < 0) {
      h += 360;
    }
  }
  const l = (max + min) / 2;
  const s = delta === 0 ? 0 : delta / (1 - Math.abs(2 * l - 1));
  return `${Math.round(h)} ${Math.round(s * 100)}% ${Math.round(l * 100)}%`;
};

const normalizeLogo = (raw: string): string => {
  const normalized = raw.trim();
  if (!normalized || normalized === "none") {
    return "none";
  }
  const urlMatch = normalized.match(/^url\((.*)\)$/i);
  if (!urlMatch) {
    return normalized;
  }
  const inner = urlMatch[1] ?? "";
  return inner.replace(/^['"]|['"]$/g, "").trim() || "none";
};

const toCssLogo = (raw: string): string => {
  const normalized = normalizeLogo(raw);
  if (normalized === "none") {
    return "none";
  }
  const escaped = normalized.replace(/"/g, '\\"');
  return `url("${escaped}")`;
};

export const toHslDisplay = (raw: string): string => {
  const normalized = raw.trim();
  if (!normalized || normalized === "none") {
    return "nicht gesetzt";
  }
  const parsed = parseHsl(normalized);
  if (parsed) {
    return `hsl(${Math.round(parsed.h)} ${Math.round(parsed.s)}% ${Math.round(parsed.l)}%)`;
  }
  return normalized;
};

export const tokenToColorHex = (raw: string, fallbackHex: string): string =>
  hslToHex(raw, fallbackHex);

export const colorHexToToken = (hex: string, fallback: string): string =>
  hexToHsl(hex) ?? fallback;

export const readCurrentBranding = (): BrandingTokens => {
  if (typeof window === "undefined") {
    return { ...DEFAULT_BRANDING };
  }
  const style = window.getComputedStyle(document.documentElement);
  return {
    primary: normalizeHsl(style.getPropertyValue("--brand-primary"), DEFAULT_BRANDING.primary),
    accent: normalizeHsl(style.getPropertyValue("--brand-accent"), DEFAULT_BRANDING.accent),
    logo: normalizeLogo(style.getPropertyValue("--brand-logo") || "none"),
  };
};

const sanitizeTokens = (tokens: Partial<BrandingTokens>): BrandingTokens => ({
  primary: normalizeHsl(tokens.primary ?? DEFAULT_BRANDING.primary, DEFAULT_BRANDING.primary),
  accent: normalizeHsl(tokens.accent ?? DEFAULT_BRANDING.accent, DEFAULT_BRANDING.accent),
  logo: normalizeLogo(tokens.logo ?? DEFAULT_BRANDING.logo),
});

const readStore = (): BrandingStore => {
  if (typeof window === "undefined") {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return {};
    }
    const parsed = JSON.parse(raw) as BrandingStore;
    if (!parsed || typeof parsed !== "object") {
      return {};
    }
    return parsed;
  } catch {
    return {};
  }
};

const writeStore = (store: BrandingStore): void => {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
};

export const loadTenantBranding = (tenantId: string): BrandingTokens | null => {
  const store = readStore();
  const raw = store[tenantId];
  if (!raw) {
    return null;
  }
  return sanitizeTokens(raw);
};

export const saveTenantBranding = (tenantId: string, tokens: BrandingTokens): BrandingTokens => {
  const sanitized = sanitizeTokens(tokens);
  const store = readStore();
  store[tenantId] = sanitized;
  writeStore(store);
  return sanitized;
};

export const clearTenantBranding = (tenantId: string): void => {
  const store = readStore();
  if (!store[tenantId]) {
    return;
  }
  delete store[tenantId];
  writeStore(store);
};

export const applyBranding = (tokens: BrandingTokens): void => {
  if (typeof document === "undefined") {
    return;
  }
  const normalized = sanitizeTokens(tokens);
  const rootStyle = document.documentElement.style;
  rootStyle.setProperty("--brand-primary", normalized.primary);
  rootStyle.setProperty("--brand-accent", normalized.accent);
  rootStyle.setProperty("--brand-primary-foreground", pickForegroundForColor(normalized.primary, 0.58));
  rootStyle.setProperty("--brand-accent-foreground", pickForegroundForColor(normalized.accent, 0.46));
  rootStyle.setProperty("--brand-logo", toCssLogo(normalized.logo));
  rootStyle.setProperty("--primary-foreground", pickForegroundForColor(normalized.primary, 0.58));
  if (typeof window !== "undefined") {
    window.dispatchEvent(
      new CustomEvent<BrandingTokens>(BRANDING_UPDATED_EVENT, {
        detail: normalized,
      })
    );
  }
};

export const applyTenantBranding = (tenantId: string): BrandingTokens => {
  const stored = loadTenantBranding(tenantId);
  const next = stored ?? { ...DEFAULT_BRANDING };
  applyBranding(next);
  return next;
};
