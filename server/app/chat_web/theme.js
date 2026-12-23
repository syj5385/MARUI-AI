"use strict";

// Shared page startup. WebKit can allow pinch gestures despite viewport limits.
for (const type of ["gesturestart", "gesturechange"]) {
  document.addEventListener(type, event => event.preventDefault(), { passive: false, capture: true });
}

// Applies the saved chat theme before first paint. The picker lives in app.js.
(() => {
  const storageKey = "marui-chat-theme";
  const systemThemes = { light: "mono-stone", dark: "rosewood-amber" };
  const presets = [
    { id: "warm-paper", name: "웜 페이퍼", mode: "light",
      bg: "#F6F2EA", surface: "#FFFDF9", border: "#E6DDD0", text: "#26211D", muted: "#756B61", accent: "#B4533C", accentFg: "#FFFFFF", accentSoft: "#F5E6E1", userBubble: "#EFE7DC" },
    { id: "soft-lavender", name: "소프트 라벤더", mode: "light",
      bg: "#F3F0F8", surface: "#FCFBFD", border: "#E2DCF0", text: "#231E2E", muted: "#6D6580", accent: "#6D54A3", accentFg: "#FFFFFF", accentSoft: "#EBE4F7", userBubble: "#EAE3F6" },
    { id: "mono-stone", name: "모노 스톤", mode: "light",
      bg: "#F4F4F5", surface: "#FFFFFF", border: "#E4E4E7", text: "#18181B", muted: "#71717A", accent: "#27272A", accentFg: "#FFFFFF", accentSoft: "#E4E4E7", userBubble: "#EAEAEC" },
    { id: "matcha-sage", name: "말차 세이지", mode: "light",
      bg: "#F1F5F0", surface: "#FBFCFA", border: "#DCE5DA", text: "#1D2A21", muted: "#5E7063", accent: "#3D6B52", accentFg: "#FFFFFF", accentSoft: "#E1EDE5", userBubble: "#E4ECE3" },
    { id: "nordic-mist", name: "노르딕 미스트", mode: "light",
      bg: "#F0F4F8", surface: "#FAFCFF", border: "#DAE4EF", text: "#182433", muted: "#5C6F84", accent: "#2F6399", accentFg: "#FFFFFF", accentSoft: "#E1ECF7", userBubble: "#E3ECF6" },
    { id: "blush-peach", name: "블러쉬 피치", mode: "light",
      bg: "#F9F2F0", surface: "#FFFDFC", border: "#EEDDD8", text: "#2E2020", muted: "#7D6565", accent: "#C25D69", accentFg: "#FFFFFF", accentSoft: "#F8E5E7", userBubble: "#F3E4E1" },
    { id: "butter-cream", name: "버터 크림", mode: "light",
      bg: "#F8F4E6", surface: "#FFFDF5", border: "#EAE0C3", text: "#2B2518", muted: "#786D54", accent: "#B87A1E", accentFg: "#FFFFFF", accentSoft: "#F6EBD2", userBubble: "#EFE7CE" },
    { id: "ocean-mint", name: "오션 민트", mode: "light",
      bg: "#EEF6F6", surface: "#FAFEFE", border: "#D4E7E7", text: "#142B2D", muted: "#537174", accent: "#0F766E", accentFg: "#FFFFFF", accentSoft: "#DDF2F0", userBubble: "#E1EFEF" },
    { id: "sakura-milk", name: "사쿠라 밀크", mode: "light",
      bg: "#FAF1F5", surface: "#FFFCFE", border: "#F0DAE5", text: "#2D1D25", muted: "#7C6070", accent: "#BE4B7E", accentFg: "#FFFFFF", accentSoft: "#F9E3EE", userBubble: "#F4E3EC" },
    { id: "apricot-sunset", name: "애프리콧 선셋", mode: "light",
      bg: "#FBF3EB", surface: "#FFFDF9", border: "#EFE0D0", text: "#2E2118", muted: "#7D6756", accent: "#D9652B", accentFg: "#FFFFFF", accentSoft: "#FBE6DA", userBubble: "#F5E6D8" },
    { id: "sand-olive", name: "샌드 올리브", mode: "light",
      bg: "#F4F3EC", surface: "#FDFDF9", border: "#E2DFD0", text: "#27271E", muted: "#6F6E5B", accent: "#6B7034", accentFg: "#FFFFFF", accentSoft: "#ECEEDB", userBubble: "#EAE8DB" },
    { id: "indigo-linen", name: "인디고 린넨", mode: "light",
      bg: "#F1F2FA", surface: "#FCFCFF", border: "#DCE0F2", text: "#1B1E36", muted: "#5D6285", accent: "#4338CA", accentFg: "#FFFFFF", accentSoft: "#E5E7FB", userBubble: "#E5E7F7" },
    { id: "cloud-ice", name: "클라우드 아이스", mode: "light",
      bg: "#EFF7FC", surface: "#FBFEFF", border: "#D6E9F5", text: "#162634", muted: "#567085", accent: "#0284C7", accentFg: "#FFFFFF", accentSoft: "#DEF1FC", userBubble: "#E0EFF9" },
    { id: "white-cobalt", name: "코발트 블루", mode: "light", group: "white",
      bg: "#FFFFFF", surface: "#FFFFFF", border: "#DCE3EF", text: "#152139", muted: "#59657A", accent: "#1854DA", accentFg: "#FFFFFF", accentSoft: "#EAF1FF", userBubble: "#DFEBFF" },
    { id: "white-emerald", name: "에메랄드", mode: "light", group: "white",
      bg: "#FFFFFF", surface: "#FFFFFF", border: "#D8E5DF", text: "#142B23", muted: "#52695F", accent: "#00734E", accentFg: "#FFFFFF", accentSoft: "#E4F7EE", userBubble: "#D6F4E5" },
    { id: "white-violet", name: "바이올렛", mode: "light", group: "white",
      bg: "#FFFFFF", surface: "#FFFFFF", border: "#E4DFEE", text: "#261C38", muted: "#665C76", accent: "#7430D4", accentFg: "#FFFFFF", accentSoft: "#F2EBFF", userBubble: "#EDE2FF" },
    { id: "white-raspberry", name: "라즈베리", mode: "light", group: "white",
      bg: "#FFFFFF", surface: "#FFFFFF", border: "#EDDFE5", text: "#321A28", muted: "#725A66", accent: "#BD155C", accentFg: "#FFFFFF", accentSoft: "#FFEBF3", userBubble: "#FFDFEC" },
    { id: "white-tangerine", name: "탠저린", mode: "light", group: "white",
      bg: "#FFFFFF", surface: "#FFFFFF", border: "#EEE1D7", text: "#312219", muted: "#715F51", accent: "#B74300", accentFg: "#FFFFFF", accentSoft: "#FFF0E4", userBubble: "#FFE7D2" },
    { id: "white-lagoon", name: "블루 라군", mode: "light", group: "white",
      bg: "#FFFFFF", surface: "#FFFFFF", border: "#D6E6EC", text: "#112B36", muted: "#506773", accent: "#006D90", accentFg: "#FFFFFF", accentSoft: "#E1F6FC", userBubble: "#D7F1FC" },
    { id: "charcoal-ink", name: "차콜 잉크", mode: "dark",
      bg: "#17181B", surface: "#212328", border: "#32353D", text: "#F1F2F4", muted: "#9BA1AE", accent: "#E2E5EB", accentFg: "#17181B", accentSoft: "#2E313A", userBubble: "#2A2D35" },
    { id: "midnight-slate", name: "미드나잇 슬레이트", mode: "dark",
      bg: "#111827", surface: "#1A2333", border: "#2B374D", text: "#EFF4FA", muted: "#93A4BD", accent: "#60A5FA", accentFg: "#0F172A", accentSoft: "#22324A", userBubble: "#223047" },
    { id: "espresso-dark", name: "에스프레소 다크", mode: "dark",
      bg: "#1B1715", surface: "#26201D", border: "#3A312C", text: "#F5EFEA", muted: "#AA9B90", accent: "#D9825B", accentFg: "#1B1715", accentSoft: "#392A23", userBubble: "#312824" },
    { id: "forest-night", name: "포레스트 나이트", mode: "dark",
      bg: "#121C17", surface: "#1A2721", border: "#2B3D34", text: "#ECF5F0", muted: "#90A89B", accent: "#52B788", accentFg: "#0D1B14", accentSoft: "#1F362B", userBubble: "#22342B" },
    { id: "velvet-plum", name: "벨벳 플럼", mode: "dark",
      bg: "#191522", surface: "#231E30", border: "#362F48", text: "#F3EFFA", muted: "#A49AB8", accent: "#B794F4", accentFg: "#191522", accentSoft: "#302646", userBubble: "#2D263E" },
    { id: "obsidian-oled", name: "옵시디언 OLED", mode: "dark",
      bg: "#0A0B0D", surface: "#14161A", border: "#262A32", text: "#F4F6F8", muted: "#8E96A4", accent: "#2DD4BF", accentFg: "#081A18", accentSoft: "#152E2C", userBubble: "#1C2026" },
    { id: "rosewood-amber", name: "로즈우드 엠버", mode: "dark",
      bg: "#1D1518", surface: "#281D21", border: "#3E2E34", text: "#F8EFF2", muted: "#B098A1", accent: "#E89A68", accentFg: "#1D1518", accentSoft: "#3B272B", userBubble: "#332429" },
  ];
  const tokens = ["bg", "surface", "border", "text", "muted", "accent", "accentFg", "accentSoft", "userBubble"];
  const byId = new Map(presets.map(preset => [preset.id, preset]));
  const legacy = new Map(Object.entries({
    claude: "warm-paper", "claude-dark": "charcoal-ink", ocean: "nordic-mist",
    forest: "matcha-sage", lavender: "soft-lavender", rose: "sakura-milk",
    mono: "mono-stone", midnight: "midnight-slate",
  }));
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)");
  const nativeTheme = navigator.userAgent.includes("MaruiAndroidThemeBars");
  let choice = "auto";

  function normalize(id) {
    if (id === null) return "auto";
    return id === "auto" || byId.has(id) ? id : legacy.get(id) || "warm-paper";
  }

  function resolve(id) {
    if (id !== "auto") return normalize(id);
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
    for (let n=0; n<=100; n+=2) {
      const candidate = "#" + [1,3,5].map(i => {
        const channel = hex => parseInt(hex.slice(i,i+2),16);
        return Math.round((channel(foreground)*(100-n)+channel(ink)*n)/100).toString(16).padStart(2,"0");
      }).join("");
      const fg = luminance(candidate);
      if ((Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05) >= 4.55) return candidate;
    }
    return ink;
  }

  function paint(element, id) {
    const theme = byId.get(id);
    for (const token of tokens) element.style.setProperty("--" + token, theme[token]);
    const a = luminance(theme.accent), b = luminance(theme.accentSoft);
    const contrast = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    element.style.setProperty("--active-text", contrast >= 4.5 ? "var(--accent)" : "var(--link)");
    element.dataset.theme = id;
    element.dataset.mode = theme.mode;
    element.style.colorScheme = theme.mode;
    return theme;
  }

  function apply(id, persist) {
    choice = normalize(id);
    if (persist) {
      try { localStorage.setItem(storageKey, choice); } catch { /* Storage may be unavailable. */ }
    }
    const root = document.documentElement;
    const theme = paint(root, resolve(choice));
    root.style.setProperty("--approval-action", readable(theme.accent,theme.surface,theme.text));
    root.style.setProperty("--approval-emphasis", readable(theme.accent,theme.accentSoft,theme.text));
    root.style.setProperty("--approval-secondary", readable(theme.muted,theme.surface,theme.text));
    root.dataset.themeChoice = choice;
    document.querySelector('meta[name="theme-color"]').content = theme.bg;
    if (nativeTheme) top.prompt("marui-theme-bars", theme.mode + " " + theme.bg);
    window.dispatchEvent(new Event("marui-theme-change"));
  }

  let saved = null;
  try { saved = localStorage.getItem(storageKey); } catch { /* Use the system theme. */ }
  apply(saved, saved !== null && normalize(saved) !== saved);
  prefersDark.addEventListener("change", () => { if (choice === "auto") apply(choice, false); });
  window.addEventListener("storage", event => {
    if (event.key === storageKey || event.key === null) apply(event.newValue, false);
  });
  window.chatTheme = { presets, systemThemes, paint, resolve, current: () => choice, set: id => apply(id, true) };
})();
