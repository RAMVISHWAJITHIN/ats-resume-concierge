export const THEME_STORAGE_KEY = "portfolio_theme";
export const FONT_STORAGE_KEY = "portfolio_font";
export const DEFAULT_THEME = "default";
export const DEFAULT_FONT = "default";

export type ThemeCategory = "light" | "dark" | "colorful" | "minimal" | "professional";
export type ThemeFilter = "all" | ThemeCategory;

export type ThemeDefinition = {
  id: string;
  name: string;
  categories: ThemeCategory[];
  scheme: "light" | "dark";
  swatches: [string, string, string, string];
};

export type FontDefinition = {
  id: string;
  name: string;
  family: string;
  google?: string;
};

export const THEME_CATEGORIES: ThemeFilter[] = ["all", "light", "dark", "colorful", "minimal", "professional"];

export const THEMES: ThemeDefinition[] = [
  { id: "default", name: "Default", categories: ["light", "professional"], scheme: "light", swatches: ["#f4efe6", "#b4532a", "#1c1915", "#fffaf3"] },
  { id: "professional-light", name: "Professional Light", categories: ["light", "professional"], scheme: "light", swatches: ["#f7f8fa", "#1f4b99", "#1b1f24", "#d9dee7"] },
  { id: "professional-dark", name: "Professional Dark", categories: ["dark", "professional"], scheme: "dark", swatches: ["#16181d", "#8ea0b8", "#e8edf4", "#2a3038"] },
  { id: "corporate-blue", name: "Corporate Blue", categories: ["dark", "professional"], scheme: "dark", swatches: ["#0b1f3a", "#4c8dff", "#f4f7fb", "#16325c"] },
  { id: "slate", name: "Slate", categories: ["dark", "minimal", "professional"], scheme: "dark", swatches: ["#1c2128", "#9aa7b5", "#e6ebf0", "#2c333d"] },
  { id: "midnight", name: "Midnight", categories: ["dark"], scheme: "dark", swatches: ["#05040a", "#b794f6", "#f3eefe", "#1a1428"] },
  { id: "amoled", name: "AMOLED", categories: ["dark"], scheme: "dark", swatches: ["#000000", "#ffffff", "#f5f5f5", "#1a1a1a"] },
  { id: "graphite", name: "Graphite", categories: ["dark", "minimal"], scheme: "dark", swatches: ["#1a1a1a", "#c0c0c0", "#f0f0f0", "#2b2b2b"] },
  { id: "deep-purple", name: "Deep Purple", categories: ["dark", "colorful"], scheme: "dark", swatches: ["#160b24", "#c4a1ff", "#f4ecff", "#2a1840"] },
  { id: "cyberpunk", name: "Cyberpunk", categories: ["dark", "colorful"], scheme: "dark", swatches: ["#07060a", "#ff4fd8", "#f8f4ff", "#7a5cff"] },
  { id: "neon-green", name: "Neon Green", categories: ["dark", "colorful"], scheme: "dark", swatches: ["#07110a", "#39ff88", "#e9fff2", "#12301c"] },
  { id: "dracula", name: "Dracula", categories: ["dark", "colorful"], scheme: "dark", swatches: ["#282a36", "#ff79c6", "#f8f8f2", "#bd93f9"] },
  { id: "sunset", name: "Sunset", categories: ["colorful", "dark"], scheme: "dark", swatches: ["#2a1210", "#ff7a59", "#ffe8dc", "#ff5d8f"] },
  { id: "ocean", name: "Ocean", categories: ["colorful", "dark"], scheme: "dark", swatches: ["#061826", "#3ec6d8", "#e7fbff", "#1b4f72"] },
  { id: "forest", name: "Forest", categories: ["colorful", "dark"], scheme: "dark", swatches: ["#0d1710", "#7dba6a", "#eef6ea", "#1f3a28"] },
  { id: "emerald", name: "Emerald", categories: ["colorful", "dark"], scheme: "dark", swatches: ["#101614", "#2ecc71", "#eafff3", "#1c2b24"] },
  { id: "rose", name: "Rose", categories: ["light", "colorful"], scheme: "light", swatches: ["#fff5f7", "#d4537e", "#4a2433", "#f3d0db"] },
  { id: "lavender", name: "Lavender", categories: ["light", "colorful"], scheme: "light", swatches: ["#f7f3ff", "#7c5cbf", "#2f2544", "#e4d9f7"] },
  { id: "cherry", name: "Cherry", categories: ["colorful", "dark"], scheme: "dark", swatches: ["#2a1014", "#e85d75", "#fff1e8", "#7a2433"] },
  { id: "solarized", name: "Solarized", categories: ["colorful", "light"], scheme: "light", swatches: ["#fdf6e3", "#268bd2", "#073642", "#eee8d5"] },
  { id: "minimal-white", name: "Minimal White", categories: ["light", "minimal"], scheme: "light", swatches: ["#ffffff", "#111111", "#222222", "#ececec"] },
  { id: "warm-cream", name: "Warm Cream", categories: ["light", "minimal"], scheme: "light", swatches: ["#f6efe4", "#8a5a3b", "#3d2b1f", "#eadcc8"] },
  { id: "soft-pastel", name: "Soft Pastel", categories: ["light", "minimal", "colorful"], scheme: "light", swatches: ["#f8f4fb", "#8aa2d6", "#3d4454", "#f0d9e8"] },
  { id: "nordic", name: "Nordic", categories: ["light", "minimal"], scheme: "light", swatches: ["#f4f7f8", "#5b7c8d", "#243038", "#d9e2e7"] },
  { id: "sandstone", name: "Sandstone", categories: ["light", "minimal"], scheme: "light", swatches: ["#f3eadb", "#a67c52", "#3f3226", "#e4d3b8"] },
  { id: "sage-peach", name: "Sage & Peach", categories: ["light", "colorful"], scheme: "light", swatches: ["#6B8F71", "#FFB08A", "#f4efe6", "#fffaf3"] },
  { id: "indigo-marigold", name: "Indigo & Marigold", categories: ["light", "colorful"], scheme: "light", swatches: ["#3226A3", "#FFB400", "#f4efe6", "#fffaf3"] },
  { id: "teal-coral", name: "Teal & Coral", categories: ["light", "colorful"], scheme: "light", swatches: ["#0F766E", "#FF6F61", "#f4efe6", "#fffaf3"] },
  { id: "plum-ivory", name: "Plum & Ivory", categories: ["light", "colorful"], scheme: "light", swatches: ["#5B2A86", "#FFF4E4", "#f4efe6", "#fffaf3"] },
  { id: "navy-mustard", name: "Navy & Mustard", categories: ["light", "colorful"], scheme: "light", swatches: ["#0D2B45", "#E5A700", "#f4efe6", "#fffaf3"] },
  { id: "forest-sand", name: "Forest & Sand", categories: ["light", "colorful"], scheme: "light", swatches: ["#1F4D3A", "#E9C46A", "#f4efe6", "#fffaf3"] },
  { id: "charcoal-lime", name: "Charcoal & Lime", categories: ["light", "colorful"], scheme: "light", swatches: ["#2B2D31", "#A3E635", "#f4efe6", "#fffaf3"] },
  { id: "burgundy-blush", name: "Burgundy & Blush", categories: ["light", "colorful"], scheme: "light", swatches: ["#7A1E3A", "#F4C2C2", "#f4efe6", "#fffaf3"] },
  { id: "ocean-sunset", name: "Ocean & Sunset", categories: ["light", "colorful"], scheme: "light", swatches: ["#1D4E89", "#F28C38", "#f4efe6", "#fffaf3"] },
  { id: "slate-mint", name: "Slate & Mint", categories: ["light", "colorful"], scheme: "light", swatches: ["#334155", "#5EEAD4", "#f4efe6", "#fffaf3"] },
];

export const FONTS: FontDefinition[] = [
  { id: "default", name: "Default", family: "'Source Sans 3', sans-serif" },
  { id: "inter", name: "Inter", family: "'Inter', sans-serif", google: "Inter:wght@400;500;600;700" },
  { id: "poppins", name: "Poppins", family: "'Poppins', sans-serif", google: "Poppins:wght@400;500;600;700" },
  { id: "roboto", name: "Roboto", family: "'Roboto', sans-serif", google: "Roboto:wght@400;500;700" },
  { id: "space-grotesk", name: "Space Grotesk", family: "'Space Grotesk', sans-serif", google: "Space+Grotesk:wght@400;500;600;700" },
  { id: "outfit", name: "Outfit", family: "'Outfit', sans-serif", google: "Outfit:wght@400;500;600;700" },
  { id: "manrope", name: "Manrope", family: "'Manrope', sans-serif", google: "Manrope:wght@400;500;600;700" },
  { id: "montserrat", name: "Montserrat", family: "'Montserrat', sans-serif", google: "Montserrat:wght@400;500;600;700" },
  { id: "nunito", name: "Nunito", family: "'Nunito', sans-serif", google: "Nunito:wght@400;500;600;700" },
  { id: "lato", name: "Lato", family: "'Lato', sans-serif", google: "Lato:wght@400;700" },
  { id: "playfair-display", name: "Playfair Display", family: "'Playfair Display', serif", google: "Playfair+Display:wght@400;600;700" },
  { id: "fira-code", name: "Fira Code", family: "'Fira Code', monospace", google: "Fira+Code:wght@400;500;600;700" },
];

const FONT_LINK_ID = "ats-font-link";
const FONT_PREVIEW_LINK_ID = "ats-font-preview-link";
export const FONT_PREVIEW_SENTENCE = "The quick brown fox jumps over the lazy dog.";

export function isThemeId(value: string | null): boolean {
  return Boolean(value && THEMES.some((theme) => theme.id === value));
}

export function isFontId(value: string | null): boolean {
  return Boolean(value && FONTS.some((font) => font.id === value));
}

export function readStoredTheme(): string {
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY) || localStorage.getItem("ats-theme");
    return isThemeId(stored) ? stored! : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

export function readStoredFont(): string {
  try {
    const stored = localStorage.getItem(FONT_STORAGE_KEY);
    return isFontId(stored) ? stored! : DEFAULT_FONT;
  } catch {
    return DEFAULT_FONT;
  }
}

export function getTheme(id: string): ThemeDefinition {
  return THEMES.find((theme) => theme.id === id) ?? THEMES[0];
}

export function getFont(id: string): FontDefinition {
  return FONTS.find((font) => font.id === id) ?? FONTS[0];
}

export function applyTheme(themeId: string): string {
  const theme = getTheme(themeId);
  const root = document.documentElement;
  root.dataset.theme = theme.id;
  root.dataset.scheme = theme.scheme;
  return theme.id;
}

function ensureStylesheet(id: string, href: string): void {
  let link = document.getElementById(id) as HTMLLinkElement | null;
  if (!link) {
    link = document.createElement("link");
    link.id = id;
    link.rel = "stylesheet";
    document.head.appendChild(link);
  }
  if (link.href !== href) link.href = href;
}

export function loadFont(fontId: string): void {
  const font = getFont(fontId);
  if (!font.google) return;
  ensureStylesheet(FONT_LINK_ID, `https://fonts.googleapis.com/css2?family=${font.google}&display=swap`);
}

export function fontPreviewText(): string {
  return [...new Set(`${FONTS.map((font) => font.name).join("")}${FONT_PREVIEW_SENTENCE}`)].join("");
}

export function loadFontPreviews(): void {
  const families = FONTS.map((font) => font.google).filter((value): value is string => Boolean(value));
  if (!families.length) return;
  const href = `https://fonts.googleapis.com/css2?${families
    .map((family) => `family=${family}`)
    .join("&")}&display=swap&text=${encodeURIComponent(fontPreviewText())}`;
  ensureStylesheet(FONT_PREVIEW_LINK_ID, href);
}

export function applyFont(fontId: string): string {
  const font = getFont(fontId);
  const root = document.documentElement;
  root.dataset.font = font.id;
  if (font.id === DEFAULT_FONT) {
    root.style.removeProperty("--app-font");
    return font.id;
  }
  root.style.setProperty("--app-font", font.family);
  loadFont(font.id);
  return font.id;
}

export function persistTheme(themeId: string): void {
  try {
    if (themeId === DEFAULT_THEME) localStorage.removeItem(THEME_STORAGE_KEY);
    else localStorage.setItem(THEME_STORAGE_KEY, getTheme(themeId).id);
    localStorage.removeItem("ats-theme");
  } catch {
    /* Keep the in-memory theme if storage is unavailable. */
  }
}

export function persistFont(fontId: string): void {
  try {
    if (fontId === DEFAULT_FONT) localStorage.removeItem(FONT_STORAGE_KEY);
    else localStorage.setItem(FONT_STORAGE_KEY, getFont(fontId).id);
  } catch {
    /* Keep the in-memory font if storage is unavailable. */
  }
}

export function resetAppearance(): void {
  persistTheme(DEFAULT_THEME);
  persistFont(DEFAULT_FONT);
  applyTheme(DEFAULT_THEME);
  applyFont(DEFAULT_FONT);
}
