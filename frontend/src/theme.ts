export const THEME_STORAGE_KEY = "ats-theme";
export const DEFAULT_THEME = "burgundy-blush";

export type ThemeId =
  | "sage-peach"
  | "indigo-marigold"
  | "teal-coral"
  | "plum-ivory"
  | "navy-mustard"
  | "forest-sand"
  | "charcoal-lime"
  | "burgundy-blush"
  | "ocean-sunset"
  | "slate-mint";

export type ThemeDefinition = {
  id: ThemeId;
  name: string;
  primary: string;
  secondary: string;
};

export const THEMES: ThemeDefinition[] = [
  { id: "sage-peach", name: "Sage & Peach", primary: "#6B8F71", secondary: "#FFB08A" },
  { id: "indigo-marigold", name: "Indigo & Marigold", primary: "#3226A3", secondary: "#FFB400" },
  { id: "teal-coral", name: "Teal & Coral", primary: "#0F766E", secondary: "#FF6F61" },
  { id: "plum-ivory", name: "Plum & Ivory", primary: "#5B2A86", secondary: "#FFF4E4" },
  { id: "navy-mustard", name: "Navy & Mustard", primary: "#0D2B45", secondary: "#E5A700" },
  { id: "forest-sand", name: "Forest & Sand", primary: "#1F4D3A", secondary: "#E9C46A" },
  { id: "charcoal-lime", name: "Charcoal & Lime", primary: "#2B2D31", secondary: "#A3E635" },
  { id: "burgundy-blush", name: "Burgundy & Blush", primary: "#7A1E3A", secondary: "#F4C2C2" },
  { id: "ocean-sunset", name: "Ocean & Sunset", primary: "#1D4E89", secondary: "#F28C38" },
  { id: "slate-mint", name: "Slate & Mint", primary: "#334155", secondary: "#5EEAD4" },
];

export function isThemeId(value: string | null): value is ThemeId {
  return Boolean(value && THEMES.some((theme) => theme.id === value));
}

export function readStoredTheme(): ThemeId {
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    return isThemeId(stored) ? stored : DEFAULT_THEME;
  } catch {
    return DEFAULT_THEME;
  }
}

export function getTheme(id: string): ThemeDefinition {
  return THEMES.find((theme) => theme.id === id) ?? THEMES.find((theme) => theme.id === DEFAULT_THEME)!;
}

export function applyTheme(themeId: string): ThemeId {
  const theme = getTheme(themeId);
  document.documentElement.dataset.theme = theme.id;
  return theme.id;
}

export function persistTheme(themeId: string): void {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, getTheme(themeId).id);
  } catch {
    /* Keep the in-memory theme if storage is unavailable. */
  }
}
