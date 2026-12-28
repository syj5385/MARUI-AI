"use strict";

// Shared page startup. WebKit can allow pinch gestures despite viewport limits.
for (const type of ["gesturestart", "gesturechange"]) {
  document.addEventListener(type, event => event.preventDefault(), { passive: false, capture: true });
}

// Applies the saved Multi-Hue chat theme before first paint (FOUC prevention).
// Single Source of Truth: server/app/chat_web/themes.json (10 Multi-Hue themes).
(() => {
  const storageKey = "marui-chat-theme";
  const defaultThemeId = "botanical-terracotta";
  const systemThemes = { light: "botanical-terracotta", dark: "midnight-amber" };
  const presets = [
    {
      id: "botanical-terracotta",
      name: "보태니컬 테라코타",
      englishName: "Botanical Terracotta",
      description: "따뜻한 린넨 바탕에 딥 세이지 그린(메인)과 테라코타(보조)가 어우러진 자연스럽고 포근한 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F7F5F0", bgSurface: "#FFFFFF", bgSubtle: "#ECE8DF",
        textMain: "#222521", textMuted: "#6B6F68", border: "#E2DDD3",
        primary: "#3B624B", primaryContrast: "#FFFFFF", primarySoft: "#E6EFE9",
        secondary: "#C76B4D", secondaryContrast: "#FFFFFF", secondarySoft: "#F9EAE4",
        danger: "#C94A4A", dangerSoft: "#FDECEC",
      },
    },
    {
      id: "nordic-amber",
      name: "노르딕 앰버",
      englishName: "Nordic Amber",
      description: "차분한 쿨 그레이 바탕에 슬레이트 블루(메인)와 따뜻한 허니 앰버(보조)로 균형을 맞춘 생산성 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F4F6F9", bgSurface: "#FFFFFF", bgSubtle: "#E7ECF2",
        textMain: "#1C2430", textMuted: "#627084", border: "#DCE3EC",
        primary: "#2F5278", primaryContrast: "#FFFFFF", primarySoft: "#E4ECF5",
        secondary: "#C9822B", secondaryContrast: "#FFFFFF", secondarySoft: "#FBF1E3",
        danger: "#C84B4B", dangerSoft: "#FDECEC",
      },
    },
    {
      id: "matcha-plum",
      name: "말차 플럼",
      englishName: "Matcha Plum",
      description: "기존 올리브 톤을 정돈한 말차 그린(메인)에 차분한 베리 플럼(보조)을 더해 깊이를 살린 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F6F5EE", bgSurface: "#FFFFFF", bgSubtle: "#EAE8DC",
        textMain: "#24261E", textMuted: "#6E7062", border: "#DFDDD0",
        primary: "#586B38", primaryContrast: "#FFFFFF", primarySoft: "#EBF0E2",
        secondary: "#8E4B6A", secondaryContrast: "#FFFFFF", secondarySoft: "#F5E9EF",
        danger: "#C44747", dangerSoft: "#FCEBEB",
      },
    },
    {
      id: "coastal-coral",
      name: "코스탈 코랄",
      englishName: "Coastal Coral",
      description: "맑은 미스트 바탕에 오션 틸(메인)과 부드러운 선셋 코랄(보조)이 산뜻하게 대비되는 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F3F7F8", bgSurface: "#FFFFFF", bgSubtle: "#E4ECEE",
        textMain: "#1A282C", textMuted: "#5D7278", border: "#D7E3E6",
        primary: "#1E6B7B", primaryContrast: "#FFFFFF", primarySoft: "#E2F1F4",
        secondary: "#D46B56", secondaryContrast: "#FFFFFF", secondarySoft: "#FAECE9",
        danger: "#C94A4A", dangerSoft: "#FDECEC",
      },
    },
    {
      id: "paper-indigo",
      name: "페이퍼 인디고",
      englishName: "Paper Indigo",
      description: "종이 질감의 아이보리 바탕에 잉크 인디고(메인)와 머스타드 오커(보조)를 매치한 서재 감성 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F9F7F2", bgSurface: "#FFFFFF", bgSubtle: "#EEEAE0",
        textMain: "#23232A", textMuted: "#6A6873", border: "#E3DED2",
        primary: "#3D4A8A", primaryContrast: "#FFFFFF", primarySoft: "#E8EAF6",
        secondary: "#B8842E", secondaryContrast: "#FFFFFF", secondarySoft: "#F8F1E1",
        danger: "#C64848", dangerSoft: "#FDEBEB",
      },
    },
    {
      id: "lavender-sage",
      name: "라벤더 세이지",
      englishName: "Lavender Sage",
      description: "부드러운 클라우드 바탕에 위스테리아 바이올렛(메인)과 유칼립투스 세이지(보조)가 편안한 조합",
      mode: "light",
      isDark: false,
      tokens: {
        bgBase: "#F6F5FA", bgSurface: "#FFFFFF", bgSubtle: "#EAE7F3",
        textMain: "#24212E", textMuted: "#6E697D", border: "#DFDBE9",
        primary: "#645394", primaryContrast: "#FFFFFF", primarySoft: "#EEEBF7",
        secondary: "#3F7D68", secondaryContrast: "#FFFFFF", secondarySoft: "#E6F3EE",
        danger: "#C94D58", dangerSoft: "#FCECEE",
      },
    },
    {
      id: "pure-white",
      name: "퓨어 화이트",
      englishName: "Pure White",
      description: "순백의 화이트 바탕에 또렷한 차콜(메인)과 모던 블루(보조)로 가장 깔끔하고 선명한 화이트 조합",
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
      id: "midnight-amber",
      name: "미드나잇 앰버",
      englishName: "Midnight Amber",
      description: "깊은 차콜 네이비 바탕에 고양이 눈빛 같은 웜 앰버(메인)와 스틸 틸(보조)을 조합한 프리미엄 다크",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#12151C", bgSurface: "#1B202A", bgSubtle: "#252C3A",
        textMain: "#EDF0F5", textMuted: "#94A0B4", border: "#2C3444",
        primary: "#E0A24D", primaryContrast: "#16120B", primarySoft: "#31281B",
        secondary: "#56A3A6", secondaryContrast: "#0C1819", secondarySoft: "#1A2E30",
        danger: "#F06A6A", dangerSoft: "#361D20",
      },
    },
    {
      id: "forest-copper",
      name: "포레스트 코퍼",
      englishName: "Forest Copper",
      description: "짙은 파인 블랙 바탕에 민트 세이지(메인)와 구리빛 코퍼(보조)로 장시간 집중에 적합한 다크",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#101613", bgSurface: "#17201B", bgSubtle: "#212E27",
        textMain: "#EAF1ED", textMuted: "#8FA699", border: "#28372F",
        primary: "#5BC08A", primaryContrast: "#0C1A12", primarySoft: "#193024",
        secondary: "#D98A5C", secondaryContrast: "#1A110B", secondarySoft: "#30231B",
        danger: "#EF6C6C", dangerSoft: "#361D1E",
      },
    },
    {
      id: "espresso-rose",
      name: "에스프레소 로즈",
      englishName: "Espresso Rose",
      description: "따뜻한 다크 코코아 바탕에 더스티 로즈(메인)와 샌드 골드(보조)를 더한 아늑한 야간 다크",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#181414", bgSurface: "#231D1D", bgSubtle: "#302727",
        textMain: "#F4ECEB", textMuted: "#A89896", border: "#3A2F2F",
        primary: "#E07A7A", primaryContrast: "#1C0E0E", primarySoft: "#382122",
        secondary: "#D4AF6A", secondaryContrast: "#1A150B", secondarySoft: "#332B1D",
        danger: "#F26D6D", dangerSoft: "#3B1E1F",
      },
    },
    {
      id: "obsidian-cyan",
      name: "옵시디언 시안",
      englishName: "Obsidian Cyan",
      description: "다크 슬레이트 바탕에 소프트 시안(메인)과 라벤더(보조)로 에이전트 도구·로그가 돋보이는 다크",
      mode: "dark",
      isDark: true,
      tokens: {
        bgBase: "#111318", bgSurface: "#1A1E26", bgSubtle: "#242A36",
        textMain: "#ECF0F7", textMuted: "#929EB3", border: "#2B3240",
        primary: "#48BFE3", primaryContrast: "#09171C", primarySoft: "#172E38",
        secondary: "#A78BFA", secondaryContrast: "#140F24", secondarySoft: "#27223B",
        danger: "#F26B7A", dangerSoft: "#381D22",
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
  };

  const byId = new Map(presets.map(preset => [preset.id, preset]));
  const legacy = new Map(Object.entries({
    claude: "botanical-terracotta",
    "claude-dark": "midnight-amber",
    ocean: "coastal-coral",
    forest: "botanical-terracotta",
    lavender: "lavender-sage",
    rose: "espresso-rose",
    mono: "nordic-amber",
    midnight: "midnight-amber",
    "warm-paper": "botanical-terracotta",
    "soft-lavender": "lavender-sage",
    "mono-stone": "nordic-amber",
    "matcha-sage": "botanical-terracotta",
    "nordic-mist": "nordic-amber",
    "blush-peach": "coastal-coral",
    "butter-cream": "paper-indigo",
    "ocean-mint": "coastal-coral",
    "sakura-milk": "lavender-sage",
    "apricot-sunset": "botanical-terracotta",
    "sand-olive": "matcha-plum",
    "indigo-linen": "paper-indigo",
    "cloud-ice": "coastal-coral",
    "white-cobalt": "paper-indigo",
    "white-emerald": "botanical-terracotta",
    "white-violet": "lavender-sage",
    "white-raspberry": "matcha-plum",
    "white-tangerine": "botanical-terracotta",
    "white-lagoon": "coastal-coral",
    "charcoal-ink": "midnight-amber",
    "midnight-slate": "obsidian-cyan",
    "espresso-dark": "espresso-rose",
    "forest-night": "forest-copper",
    "velvet-plum": "obsidian-cyan",
    "obsidian-oled": "obsidian-cyan",
    "rosewood-amber": "espresso-rose",
  }));

  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)");
  const nativeTheme = navigator.userAgent.includes("MaruiAndroidThemeBars");
  let choice = "auto";

  function normalize(id) {
    if (id === null || id === undefined || id === "") return "auto";
    if (id === "auto" || byId.has(id)) return id;
    return legacy.get(id) || defaultThemeId;
  }

  function resolve(id) {
    const normalized = normalize(id);
    if (normalized !== "auto") return normalized;
    const dark = nativeTheme ? top.prompt("marui-system-mode") === "dark" : prefersDark.matches;
    return dark ? systemThemes.dark : systemThemes.light;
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
    const contrast = luminance(custom) > 0.52 ? "#111827" : "#FFFFFF";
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
      element.style.setProperty(cssVar, t[key]);
    }
    const a = luminance(t.primary), b = luminance(t.primarySoft);
    const contrast = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    element.style.setProperty("--active-text", contrast >= 4.5 ? "var(--primary)" : "var(--link)");
    return { ...theme, tokens: t };
  }

  function apply(id, persist) {
    choice = normalize(id);
    if (persist) {
      try { localStorage.setItem(storageKey, choice); } catch { /* Storage may be unavailable. */ }
    }
    const root = document.documentElement;
    const theme = paint(root, resolve(choice));
    const t = theme.tokens;
    root.style.setProperty("--approval-action", readable(t.primary, t.bgSurface, t.textMain));
    root.style.setProperty("--approval-emphasis", readable(t.primary, t.primarySoft, t.textMain));
    root.style.setProperty("--approval-secondary", readable(t.textMuted, t.bgSurface, t.textMain));
    root.style.setProperty("--secondary-readable", readable(t.secondary, t.bgSurface, t.textMain));
    root.style.setProperty("--secondary-soft-readable", readable(t.secondary, t.secondarySoft, t.textMain));
    // Tint five keyword colors with the current chat palette.
    const blend = (a,b,w) => "#" + [1,3,5].map(i => {
      const channel = x => parseInt(x.slice(i,i+2),16)
      return Math.round(channel(a)*(1-w)+channel(b)*w).toString(16).padStart(2,"0")
    }).join("")
    const hues = [t.primary, blend("#4487db",t.primary,.18), t.secondary,
      blend("#9661cb",t.secondary,.18), blend("#16a392",t.primary,.17)]
    hues.forEach((hue,i)=>{
      const bg=blend(t.bgSurface,hue,theme.isDark ? .32 : .23)
      root.style.setProperty("--tag-bg-"+(i+1),bg)
      root.style.setProperty("--tag-fg-"+(i+1),readable(hue,bg,t.textMain))
    })
    root.dataset.themeChoice = choice;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = t.bgBase;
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
  try { saved = localStorage.getItem(storageKey); } catch { /* Use the system theme. */ }
  apply(saved, saved !== null && normalize(saved) !== saved);
  prefersDark.addEventListener("change", () => { if (choice === "auto") apply(choice, false); });
  window.addEventListener("storage", event => {
    if (event.key === storageKey || event.key === pureWhiteAccentKey || event.key === null) {
      apply(event.key === storageKey ? event.newValue : choice, false);
    }
  });
  window.chatTheme = {
    defaultThemeId,
    presets,
    pureWhitePresets,
    systemThemes,
    paint,
    resolve,
    getTheme: id => byId.get(resolve(id)) || byId.get(defaultThemeId),
    current: () => choice,
    set: id => apply(id, true),
    pureWhiteAccent: getPureWhiteAccent,
    setPureWhiteAccent,
  };
})();
