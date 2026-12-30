"use strict";

// Shared page startup. WebKit can allow pinch gestures despite viewport limits.
for (const type of ["gesturestart", "gesturechange"]) {
  document.addEventListener(type, event => event.preventDefault(), { passive: false, capture: true });
}

// Applies the saved Multi-Hue chat theme before first paint (FOUC prevention).
// Palette source: server/app/chat_web/themes.json.
(() => {
  const storageKey = "marui-chat-theme";
  const defaultThemeId = "pure-white";
  const presets = [
    {
      id: "pure-white",
      name: "퓨어 화이트",
      englishName: "Pure White",
      description: "흰 바탕에 차콜 또는 직접 고른 포인트 색을 적용합니다.",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F4F5F7",
        textMain: "#111827", textMuted: "#5B6472", border: "#E5E7EB",
        primary: "#1F2937", primaryContrast: "#FFFFFF", primarySoft: "#F1F3F5",
        secondary: "#2563EB", secondaryContrast: "#FFFFFF", secondarySoft: "#EFF6FF",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-mono-ink",
      name: "모노 잉크",
      englishName: "Mono Ink",
      description: "순백 바탕에 깊은 먹색 포인트 하나만 사용해 타이포그래피와 여백에 집중한 극미니멀 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F4F5F7",
        textMain: "#111317", textMuted: "#666D7A", border: "#E5E7EB",
        primary: "#111827", primaryContrast: "#FFFFFF", primarySoft: "#F1F3F5",
        secondary: "#374151", secondaryContrast: "#FFFFFF", secondarySoft: "#F3F4F6",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-cobalt-pure",
      name: "코발트 퓨어",
      englishName: "Cobalt Pure",
      description: "깨끗한 화이트 위에 선명한 코발트 블루 하나로 신뢰감과 명쾌함을 주는 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F4F6FA",
        textMain: "#121620", textMuted: "#646E82", border: "#E4E8F0",
        primary: "#2563EB", primaryContrast: "#FFFFFF", primarySoft: "#EFF6FF",
        secondary: "#2563EB", secondaryContrast: "#FFFFFF", secondarySoft: "#EFF6FF",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-emerald-crisp",
      name: "에메랄드 크리스프",
      englishName: "Emerald Crisp",
      description: "순백 배경과 산뜻한 에메랄드 그린 포인트로 눈이 편안하고 경쾌한 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F4F7F5",
        textMain: "#131917", textMuted: "#61706A", border: "#E3EAE6",
        primary: "#047A56", primaryContrast: "#FFFFFF", primarySoft: "#ECFDF5",
        secondary: "#047A56", secondaryContrast: "#FFFFFF", secondarySoft: "#ECFDF5",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-vermilion-pop",
      name: "버밀리온 팝",
      englishName: "Vermilion Pop",
      description: "화이트 캔버스에 생동감 있는 주홍빛(버밀리온) 포인트로 에너지를 더한 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F8F5F4",
        textMain: "#1A1514", textMuted: "#736866", border: "#EBE5E3",
        primary: "#C33C26", primaryContrast: "#FFFFFF", primarySoft: "#FEF2F0",
        secondary: "#C33C26", secondaryContrast: "#FFFFFF", secondarySoft: "#FEF2F0",
        danger: "#C81E1E", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-royal-violet",
      name: "로얄 바이올렛",
      englishName: "Royal Violet",
      description: "순백 바탕에 세련된 바이올렛 포인트 하나로 AI 어시스턴트 감성을 살린 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F6F5FA",
        textMain: "#16141F", textMuted: "#6B677B", border: "#E8E6F0",
        primary: "#6D28D9", primaryContrast: "#FFFFFF", primarySoft: "#F5F3FF",
        secondary: "#6D28D9", secondaryContrast: "#FFFFFF", secondarySoft: "#F5F3FF",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-olive-amber",
      name: "올리브 & 앰버",
      englishName: "Olive & Amber",
      description: "차분한 올리브(Primary)와 따뜻한 앰버(Secondary)로 기능과 알림 상태를 자연스럽게 분리한 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F5F6F4",
        textMain: "#171A17", textMuted: "#666E67", border: "#E5E8E4",
        primary: "#3B624B", primaryContrast: "#FFFFFF", primarySoft: "#EDF4F0",
        secondary: "#D97706", secondaryContrast: "#FFFFFF", secondarySoft: "#FEF6E7",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-indigo-coral",
      name: "인디고 & 코랄",
      englishName: "Indigo & Coral",
      description: "지적인 인디고(Primary)와 경쾌한 코랄(Secondary)이 균형을 이루는 모던 화이트 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F5F6FA",
        textMain: "#151726", textMuted: "#656B82", border: "#E5E7F0",
        primary: "#3730A3", primaryContrast: "#FFFFFF", primarySoft: "#EEF2FF",
        secondary: "#F06449", secondaryContrast: "#FFFFFF", secondarySoft: "#FFF1EE",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-slate-mint",
      name: "슬레이트 & 민트",
      englishName: "Slate & Mint",
      description: "단정한 슬레이트(Primary) 위에 청량한 민트(Secondary)로 작업·예약 상태를 강조한 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F4F6F8",
        textMain: "#141A21", textMuted: "#64707D", border: "#E4E9EE",
        primary: "#334155", primaryContrast: "#FFFFFF", primarySoft: "#F1F5F9",
        secondary: "#0D9488", secondaryContrast: "#FFFFFF", secondarySoft: "#ECFAF8",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-plum-gold",
      name: "플럼 & 골드",
      englishName: "Plum & Gold",
      description: "깊이 있는 플럼(Primary)과 은은한 골드(Secondary)로 고급스러운 에디토리얼 무드를 낸 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F7F5F6",
        textMain: "#1C1519", textMuted: "#72666D", border: "#EBE5E8",
        primary: "#7E2252", primaryContrast: "#FFFFFF", primarySoft: "#FDF2F7",
        secondary: "#C58B1B", secondaryContrast: "#FFFFFF", secondarySoft: "#FCF6E6",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
    {
      id: "white-ocean-terracotta",
      name: "오션 & 테라코타",
      englishName: "Ocean & Terracotta",
      description: "시원한 오션 틸(Primary)과 포근한 테라코타(Secondary)의 보색 대비가 돋보이는 화이트 테마",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#FFFFFF", bgSurface: "#FFFFFF", bgSubtle: "#F4F7F8",
        textMain: "#131C1F", textMuted: "#607075", border: "#E3EBEE",
        primary: "#0F6278", primaryContrast: "#FFFFFF", primarySoft: "#ECF7FA",
        secondary: "#C85A3A", secondaryContrast: "#FFFFFF", secondarySoft: "#FDF2EE",
        danger: "#DC2626", dangerSoft: "#FEF2F2",
      },
    },
  ];

  const cssTokenMap = {
    bgBase: "--bg-base",
    bgSurface: "--bg-surface",
    bgSubtle: "--bg-subtle",
    textMain: "--text-main",
    textMuted: "--text-muted",
    border: "--border",
    primary: "--primary",
    primaryContrast: "--primary-contrast",
    primarySoft: "--primary-soft",
    secondary: "--secondary",
    secondaryContrast: "--secondary-contrast",
    secondarySoft: "--secondary-soft",
    danger: "--danger",
    dangerSoft: "--danger-soft",
    chatChrome: "--chat-chrome",
    chatSend: "--chat-send",
    chatSendContrast: "--chat-send-contrast",
  };

  const byId = new Map(presets.map(preset => [preset.id, preset]));
  const nativeTheme = navigator.userAgent.includes("MaruiAndroidThemeBars");
  let choice = defaultThemeId;

  function resolve(id) {
    return byId.has(id) ? id : defaultThemeId;
  }

  function luminance(hex) {
    const [r, g, b] = hex.slice(1).match(/../g).map(pair => {
      const s = parseInt(pair, 16) / 255;
      return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }

  // Keep the palette hue, moving only low-contrast text towards the theme's ink.
  function readable(foreground, background, ink) {
    const bg = luminance(background);
    for (let n = 0; n <= 100; n += 2) {
      const candidate = "#" + [1, 3, 5].map(i => {
        const channel = hex => parseInt(hex.slice(i, i + 2), 16);
        return Math.round((channel(foreground) * (100 - n) + channel(ink) * n) / 100).toString(16).padStart(2, "0");
      }).join("");
      const fg = luminance(candidate);
      if ((Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05) >= 4.55) return candidate;
    }
    return ink;
  }

  const chipKey = "marui-intent-background";
  const defaultChip = "#F4F5F7";
  let chipColor = defaultChip;
  try { chipColor = normalizeHex(localStorage.getItem(chipKey)) || defaultChip; } catch {}

  function paintChip(t) {
    const root = document.documentElement;
    const dark = luminance(chipColor) < .179;
    const ink = dark ? "#FFFFFF" : "#000000";
    root.style.setProperty("--chip-bg", chipColor);
    root.style.setProperty("--chip-title-bg", dark ? "rgb(255 255 255 / 87%)" : "transparent");
    root.style.setProperty("--chip-text", readable(t.textMain, chipColor, ink));
    root.style.setProperty("--chip-danger", readable(t.danger, chipColor, ink));
    root.style.setProperty("--chip-muted", readable(t.textMuted, chipColor, ink));
    root.style.setProperty("--chip-action", readable(t.primary, chipColor, ink));
    root.style.setProperty("--chip-detail", readable(choice === "pure-white" ? t.primary : t.secondary, chipColor, ink));
  }

  function setChipBackground(value, persist = true) {
    const color = value === null ? defaultChip : normalizeHex(value);
    if (!color) return false;
    if (persist) {
      try {
        if (value === null) localStorage.removeItem(chipKey);
        else localStorage.setItem(chipKey, color);
      } catch { return false; }
    }
    chipColor = color;
    paintChip(effectiveTokens(byId.get(choice)));
    window.dispatchEvent(new Event("marui-chip-background-change"));
    return true;
  }

  const pureWhiteAccentKey = "marui-pure-white-accent";
  const pureWhiteDefaultAccent = "#1F2937";
  const pureWhitePresets = [
    { hex: "#1F2937", name: "차콜" },
    { hex: "#2563EB", name: "블루" },
    { hex: "#2F6F4E", name: "그린" },
    { hex: "#0D9488", name: "틸" },
    { hex: "#6D4AFF", name: "바이올렛" },
    { hex: "#DB2777", name: "로즈" },
    { hex: "#D97706", name: "앰버" },
    { hex: "#DC2626", name: "레드" },
  ];

  function normalizeHex(raw) {
    if (typeof raw !== "string") return "";
    const cleaned = raw.trim().toUpperCase().replace(/^#/, "");
    return /^[0-9A-F]{6}$/.test(cleaned) ? `#${cleaned}` : "";
  }

  function blendHex(hexA, hexB, ratio) {
    return "#" + [1, 3, 5].map(i => {
      const a = parseInt(hexA.slice(i, i + 2), 16);
      const b = parseInt(hexB.slice(i, i + 2), 16);
      return Math.round(a * (1 - ratio) + b * ratio).toString(16).padStart(2, "0");
    }).join("").toUpperCase();
  }

  function getPureWhiteAccent() {
    try {
      const savedAccent = normalizeHex(localStorage.getItem(pureWhiteAccentKey) || "");
      return savedAccent || pureWhiteDefaultAccent;
    } catch {
      return pureWhiteDefaultAccent;
    }
  }

  function effectiveTokens(theme) {
    if (theme.id !== "pure-white") return theme.tokens;
    const custom = getPureWhiteAccent();
    if (custom === pureWhiteDefaultAccent) return theme.tokens;
    const contrast = luminance(custom) > 0.18 ? "#111827" : "#FFFFFF";
    const soft = blendHex(custom, "#FFFFFF", 0.88);
    return { ...theme.tokens, primary: custom, primaryContrast: contrast, primarySoft: soft };
  }

  function paint(element, id) {
    const theme = byId.get(id) || byId.get(defaultThemeId);
    const t = effectiveTokens(theme);
    element.setAttribute("data-theme", theme.id);
    element.dataset.mode = theme.mode;
    element.style.colorScheme = theme.mode;
    // Set CSS custom properties immediately to avoid any FOUC before themes.css parses.
    for (const [key, cssVar] of Object.entries(cssTokenMap)) {
      if (t[key]) element.style.setProperty(cssVar, t[key]);
      else element.style.removeProperty(cssVar);
    }
    const a = luminance(t.primary), b = luminance(t.primarySoft);
    const contrast = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    element.style.setProperty("--active-text", contrast >= 4.5 ? "var(--primary)" : "var(--link)");
    return { ...theme, tokens: t };
  }

  function apply(id, persist) {
    choice = resolve(id);
    if (persist) {
      try { localStorage.setItem(storageKey, choice); } catch { /* Storage may be unavailable. */ }
    }
    const root = document.documentElement;
    const theme = paint(root, choice);
    const t = theme.tokens;
    root.style.setProperty("--approval-action", readable(t.primary, t.bgSurface, t.textMain));
    root.style.setProperty("--approval-emphasis", readable(t.primary, t.primarySoft, t.textMain));
    root.style.setProperty("--approval-secondary", readable(t.textMuted, t.bgSurface, t.textMain));
    root.style.setProperty("--secondary-readable", readable(t.secondary, t.bgSurface, t.textMain));
    root.style.setProperty("--secondary-soft-readable", readable(t.secondary, t.secondarySoft, t.textMain));
    paintChip(t);
    // Tint two keyword colors with the current chat palette.
    const hues = [t.primary, theme.id === "pure-white" ? t.primary : t.secondary];
    hues.forEach((hue,i)=>{
      const bg=blendHex(t.bgSurface, hue, i === 0 ? .23 : .15)
      root.style.setProperty("--tag-bg-"+(i+1),bg)
      root.style.setProperty("--tag-fg-"+(i+1),readable(hue,bg,t.textMain))
    })
    root.dataset.themeChoice = choice;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = meta.dataset.bar === "chat" ? (t.chatChrome || t.bgBase) : t.bgBase;
    if (nativeTheme) top.prompt("marui-theme-bars", theme.mode + " " + t.bgBase);
    window.dispatchEvent(new Event("marui-theme-change"));
  }

  function setPureWhiteAccent(hex) {
    const normalized = normalizeHex(hex);
    if (!normalized) return;
    try { localStorage.setItem(pureWhiteAccentKey, normalized); } catch { /* Storage may be unavailable. */ }
    apply(choice, false);
  }

  let saved = null;
  try { saved = localStorage.getItem(storageKey); } catch { /* Use Pure White. */ }
  apply(saved, saved !== null && resolve(saved) !== saved);
  window.addEventListener("storage", event => {
    if (event.key === chipKey || event.key === null) setChipBackground(event.newValue ?? null, false);
    if (event.key === storageKey || event.key === pureWhiteAccentKey || event.key === null) {
      apply(event.key === storageKey ? event.newValue : choice, false);
    }
  });
  window.chatTheme = {
    defaultThemeId,
    presets,
    pureWhitePresets,
    paint,
    resolve,
    getTheme: id => byId.get(resolve(id)) || byId.get(defaultThemeId),
    current: () => choice,
    set: id => apply(id, true),
    chipBackground: () => chipColor,
    setChipBackground,
    pureWhiteAccent: getPureWhiteAccent,
    setPureWhiteAccent,
  };
})();
