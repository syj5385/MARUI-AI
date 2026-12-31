"""Verification tests for the shared web and Android chat palettes."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHAT_WEB = ROOT / "app" / "chat_web"
KEY_WEB = ROOT / "app" / "key_web"
HOME_WEB = ROOT / "app" / "home_web"
ANDROID_ASSETS = ROOT / "MaruiAndroidNative" / "app" / "src" / "main" / "assets"

EXPECTED_TOKENS = (
    "bgBase",
    "bgSurface",
    "bgSubtle",
    "textMain",
    "textMuted",
    "border",
    "primary",
    "primaryContrast",
    "primarySoft",
    "secondary",
    "secondaryContrast",
    "secondarySoft",
    "danger",
    "dangerSoft",
)


def _luminance(hex_color: str) -> float:
    r, g, b = (int(hex_color[i : i + 2], 16) / 255.0 for i in (1, 3, 5))

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def test_single_source_of_truth_parity():
    web_themes = json.loads((CHAT_WEB / "themes.json").read_text(encoding="utf-8"))
    android_themes = json.loads((ANDROID_ASSETS / "themes.json").read_text(encoding="utf-8"))
    android_ui = json.loads((ANDROID_ASSETS / "ui.json").read_text(encoding="utf-8"))

    assert web_themes == android_themes
    themes = web_themes["themes"]
    assert len(themes) == len({t["id"] for t in themes}) == 11
    assert web_themes["defaultThemeId"] == themes[0]["id"] == "pure-white"
    for theme in themes:
        assert not theme["isDark"]
        assert theme["tokens"]["bgBase"] == theme["tokens"]["bgSurface"] == "#FFFFFF"

    assert len(android_ui["themes"]) == len(themes)
    for src, ui_entry in zip(themes, android_ui["themes"]):
        assert ui_entry["id"] == src["id"]
        assert ui_entry["name"] == src["nameKo"]
        assert ui_entry["isDark"] == src["isDark"]
        assert set(EXPECTED_TOKENS) <= src["tokens"].keys()
        for key in src["tokens"]:
            assert ui_entry[key] == src["tokens"][key]


def test_themes_css_defines_all_palettes_and_tokens():
    web_themes = json.loads((CHAT_WEB / "themes.json").read_text(encoding="utf-8"))["themes"]
    css_text = (CHAT_WEB / "themes.css").read_text(encoding="utf-8")

    for theme in web_themes:
        selector = f'[data-theme="{theme["id"]}"]'
        assert selector in css_text
        for token_value in theme["tokens"].values():
            assert token_value in css_text


def test_palettes_wcag_aa_contrast():
    web_themes = json.loads((CHAT_WEB / "themes.json").read_text(encoding="utf-8"))["themes"]
    for theme in web_themes:
        tok = theme["tokens"]
        # Main text against base & surface must pass WCAG AA (>= 4.5)
        assert _contrast(tok["textMain"], tok["bgBase"]) >= 4.5, theme["id"]
        assert _contrast(tok["textMain"], tok["bgSurface"]) >= 4.5, theme["id"]
        assert _contrast(tok["textMain"], tok["bgSubtle"]) >= 4.5, theme["id"]
        # Muted text must remain readable (>= 4.0)
        assert _contrast(tok["textMuted"], tok["bgBase"]) >= 4.0, theme["id"]
        assert _contrast(tok["textMuted"], tok["bgSurface"]) >= 4.5, theme["id"]
        # Primary button contrast
        assert _contrast(tok["primaryContrast"], tok["primary"]) >= 4.5, theme["id"]
        if "chatChrome" in tok:
            assert _contrast(tok["textMain"], tok["chatChrome"]) >= 4.5, theme["id"]
            assert _contrast(tok["textMuted"], tok["chatChrome"]) >= 4.5, theme["id"]
            assert _contrast(tok["chatSendContrast"], tok["chatSend"]) >= 4.5, theme["id"]
        # Dark elevation hierarchy: bgBase < bgSurface < bgSubtle
        if theme["isDark"]:
            assert _luminance(tok["bgBase"]) < _luminance(tok["bgSurface"]) < _luminance(tok["bgSubtle"])


def test_web_stylesheets_have_no_hardcoded_colors():
    hex_re = re.compile(r"(?:light-dark\(|#[0-9a-fA-F]{3,8}\b)")
    for css_path in (CHAT_WEB / "style.css", KEY_WEB / "style.css", HOME_WEB / "style.css"):
        text = css_path.read_text(encoding="utf-8")
        # Ignore CSS ID selectors like #add-skill (followed by letter/hyphen, not pure hex color value)
        for line in text.splitlines():
            stripped = line.strip()
            if ":" not in stripped:
                continue
            prop_val = stripped.split(":", 1)[1]
            assert not hex_re.search(prop_val), f"Hardcoded color in {css_path.name}: {stripped}"


def test_all_web_pages_load_themes_css_and_theme_js():
    pages = (
        CHAT_WEB / "index.html",
        CHAT_WEB / "updates.html",
        CHAT_WEB / "offline.html",
        KEY_WEB / "index.html",
        HOME_WEB / "index.html",
    )
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert "/conversions/themes.css" in html, page.name
        assert "/conversions/theme.js" in html, page.name


def test_theme_js_switches_palettes_migrates_choices_and_keeps_white_accent():
    web_themes = json.loads((CHAT_WEB / "themes.json").read_text(encoding="utf-8"))["themes"]
    theme_js = (CHAT_WEB / "theme.js").read_text(encoding="utf-8")
    probe = f"""
const store = new Map([["marui-chat-theme", "botanical-terracotta"], ["marui-pure-white-accent", "#265A55"]]);
store.set("marui-intent-background", "#cde0ef");
const media = {{ matches: false, addEventListener() {{}} }};
const rootStyle = new Map();
const rootAttrs = new Map();
const rootDataset = {{}};
const meta = {{ content: "", dataset: {{}} }};
global.window = {{
  matchMedia: () => media,
  addEventListener() {{}},
  dispatchEvent() {{}},
}};
global.Event = class Event {{ constructor(type) {{ this.type = type; }} }};
global.navigator = {{ userAgent: "Mozilla/5.0" }};
global.localStorage = {{
  getItem: k => store.has(k) ? store.get(k) : null,
  setItem: (k, v) => store.set(k, String(v)),
}};
global.document = {{
  addEventListener() {{}},
  querySelector: () => meta,
  documentElement: {{
    dataset: rootDataset,
    style: {{ setProperty: (k, v) => rootStyle.set(k, v), removeProperty: k => rootStyle.delete(k), colorScheme: "" }},
    setAttribute: (k, v) => rootAttrs.set(k, v),
  }},
}};
{theme_js}
const initialChoice = store.get("marui-chat-theme");
const results = [];
const savedAccent = window.chatTheme.pureWhiteAccent();
window.chatTheme.setPureWhiteAccent("#1F2937");
for (const preset of window.chatTheme.presets) {{
  meta.dataset.bar = "";
  window.chatTheme.set(preset.id);
  const pageColor = meta.content;
  meta.dataset.bar = "chat";
  window.chatTheme.set(preset.id);
  results.push({{
    pageColor,
    chip: rootStyle.get("--chip-bg"),
    tags: [1, 2].map(i => [rootStyle.get("--tag-bg-"+i), rootStyle.get("--tag-fg-"+i)]),
    id: preset.id,
    dataTheme: rootAttrs.get("data-theme"),
    bgBase: rootStyle.get("--bg-base"),
    primary: rootStyle.get("--primary"),
    secondary: rootStyle.get("--secondary"),
    chrome: rootStyle.get("--chat-chrome"),
    send: rootStyle.get("--chat-send"),
    themeColor: meta.content,
  }});
}}
window.chatTheme.set("rosewood-amber");
const migrated = rootAttrs.get("data-theme");
window.chatTheme.set("auto");
const autoLight = rootAttrs.get("data-theme");
media.matches = true;
window.chatTheme.set("auto");
const autoDark = rootAttrs.get("data-theme");
window.chatTheme.set("pure-white");
window.chatTheme.setPureWhiteAccent(savedAccent);
window.chatTheme.set("white-slate-mint");
window.chatTheme.set("pure-white");
const customWhite = {{
  bg: rootStyle.get("--bg-base"), accent: rootStyle.get("--primary"),
  saved: store.get("marui-pure-white-accent"), hasSendOverride: rootStyle.has("--chat-send"),
}};
console.log(JSON.stringify({{ initialChoice, results, migrated, autoLight, autoDark, customWhite }}));
"""
    out = subprocess.check_output(["node", "-e", probe], text=True)
    data = json.loads(out)
    assert 'name="theme-color" data-bar="chat"' in (CHAT_WEB / "index.html").read_text()
    assert len(data["results"]) == len(web_themes)
    assert data["initialChoice"] == "pure-white"
    assert data["migrated"] == "pure-white"
    assert data["autoLight"] == "pure-white"
    assert data["autoDark"] == "pure-white"
    assert data["customWhite"] == {
        "bg": "#FFFFFF",
        "accent": "#265A55",
        "saved": "#265A55",
        "hasSendOverride": False,
    }
    for expected, actual in zip(web_themes, data["results"]):
        assert actual["chip"] == "#CDE0EF"
        assert actual["tags"] == [["#D6EFE6", "#205F50"], ["#E9E3FA", "#58428C"]]
        for fill, ink in actual["tags"]:
            assert _contrast(ink, fill) >= 4.5
        assert actual["dataTheme"] == expected["id"]
        assert actual["bgBase"] == expected["tokens"]["bgBase"]
        assert actual["primary"] == expected["tokens"]["primary"]
        assert actual["secondary"] == expected["tokens"]["secondary"]
        assert actual["pageColor"] == expected["tokens"]["bgBase"]
        assert actual["themeColor"] == expected["tokens"].get("chatChrome", expected["tokens"]["bgBase"])
        assert actual.get("chrome") == expected["tokens"].get("chatChrome")
        assert actual.get("send") == expected["tokens"].get("chatSend")


def test_assistant_headers_share_the_windows_cat_logo():
    logo = (ROOT / "MaruiWindowsNative/src/MaruiWindowsNative.App/Assets/marui_logo_cat.png").read_bytes()
    assert (CHAT_WEB / "marui-logo.png").read_bytes() == logo
    assert (ANDROID_ASSETS.parent / "res/drawable-nodpi/marui_logo_cat.png").read_bytes() == logo
    css = (CHAT_WEB / "style.css").read_text(encoding="utf-8")
    assert "currentColor" in css.split(".assistant-brand .logo-cat-mark {", 1)[1].split("}", 1)[0]


def test_prototype_ui_structure_and_home_suggestions():
    html = (CHAT_WEB / "index.html").read_text(encoding="utf-8")
    app_js = (CHAT_WEB / "app.js").read_text(encoding="utf-8")
    css = (CHAT_WEB / "style.css").read_text(encoding="utf-8")

    # Home mascot + 3 clickable recommendation chips wired to immediate sendMessage()
    assert 'id="welcome-mascot-btn"' in html
    assert 'id="welcome-suggestions"' in html
    assert html.count('class="pill-btn suggestion-chip"') == 3
    assert "sendMessage(text)" in app_js and "suggestion-chip" in app_js

    # Theme-tinted two-cat YE logo mark in both topbar & home mascot
    assert 'class="logo-cat-mark topbar-logo-cat"' in html
    assert 'class="logo-cat-mark welcome-logo-cat"' in html
    assert (CHAT_WEB / "marui-logo.png").is_file()
    key_css = (CHAT_WEB.parent / "key_web" / "style.css").read_text(encoding="utf-8")
    assert ".logo-cat-mark {" in key_css and "background-color: var(--primary);" in key_css
    assert "/conversions/marui-logo.png?v=ye-logo-1" in key_css

    # Bottom sheet model picker + horizontal pill tabs
    assert 'id="model-dialog" class="model-dialog sheet-dialog"' in html
    assert 'class="sheet-handle"' in html
    assert 'id="instant-minutes-pills"' not in html
    assert 'id="instant-limit-pills"' not in html

    # Settings hub card-list structure + calendar two-card layout
    assert 'class="settings-group card-list"' in html
    assert 'class="card cal-card"' in html
    assert 'class="card cal-agenda-card"' in html

    # Settings backdrop must stay on --bg-base so bgSurface cards stand out
    assert "--bg-base" in css
    assert ".sheet-dialog" in css
    assert ".suggestion-chip" in css
    assert ".empty-state-card" in css


def test_feedback_refinements_in_web_ui():
    html = (CHAT_WEB / "index.html").read_text(encoding="utf-8")
    app_js = (CHAT_WEB / "app.js").read_text(encoding="utf-8")
    css = (CHAT_WEB / "style.css").read_text(encoding="utf-8")

    # 1. Plan button without ON/OFF text; vertical model/reasoning pill; unboxed work summary & full-width AI prose
    assert "✦ Plan ON" not in app_js and "✦ Plan OFF" not in app_js
    assert '"✦ Plan"' in app_js or "'✦ Plan'" in app_js
    assert ".work-result" in css and ".answer-card" in css
    assert "flex-direction: column" in css

    # 2. Current open session badge & highlight in drawer
    assert "is-current" in app_js and "session-current-badge" in app_js
    assert ".session-row.is-current" in css

    # 3. Left-aligned borderless red text logout button
    assert 'id="settings-logout" class="logout-button" type="button"' in html
    assert ".logout-button" in css

    # 4. Themed memory tree card styles
    assert ".memory-tree-folder" in css and ".memory-tree-item" in css

    # 5. Vertical spacing around Gateway SDK namespace pills
    assert "#sdk-ns-tabs" in css

    # 6. Borderless calendar filter toggles with color dots
    assert 'class="cal-dot personal"' in html
    assert 'class="cal-dot tool"' in html
    assert 'class="cal-filter-chip cal-filter-personal"' in html
    assert 'class="cal-filter-chip cal-filter-tools"' in html


def test_second_feedback_batch_in_web_ui():
    html = (CHAT_WEB / "index.html").read_text(encoding="utf-8")
    app_js = (CHAT_WEB / "app.js").read_text(encoding="utf-8")
    css = (CHAT_WEB / "style.css").read_text(encoding="utf-8")

    # Borderless primary work-history, unboxed muted notices, themed queued requests
    assert ".work-history-toggle" in css and "color: var(--primary);" in css
    assert ".turn-notices p { color: var(--text-muted); }" in css
    assert "대기 ${index + 1}" in app_js
    assert ".queued-turn-item" in css

    # Rounded 16px cards for previews, media/stream, and secret cards
    assert "dialog.preview-viewer:not(.is-full)" in css
    assert ".tool-player" in css and "border-radius: 16px" in css

    # Renamed menus: 대화 세션 & 기억문서; retired model and context sections removed
    assert "<span>대화 세션</span>" in html
    assert "일반 &amp; Instant 대화 세션" not in html
    assert 'id="general-memory-heading" class="common-section-title">개인화 Rule<' in html
    assert 'aria-labelledby="instant-session-heading" hidden' not in html
    assert 'general: "대화 세션"' in app_js

    # Memory folders collapsed by default
    assert 'folder.setAttribute("aria-expanded", "false")' in app_js
    assert "nested.hidden = true" in app_js

    # Topbar cat click disabled, active session hoisted to regular list (no separate active group)
    assert 'el("active-session-group").hidden = true' in app_js
    assert 'el("brand-home").addEventListener("click"' not in app_js

    # Tight label-toggle pairing & wider gap between calendar filters
    assert ".cal-filters { padding: 4px 0; gap: 24px;" in css
    assert "gap: 6px;" in css


def test_third_feedback_batch_in_web_ui():
    html = (CHAT_WEB / "index.html").read_text(encoding="utf-8")
    app_js = (CHAT_WEB / "app.js").read_text(encoding="utf-8")
    css = (CHAT_WEB / "style.css").read_text(encoding="utf-8")

    # 1. Outlined "+ 새 대화 시작" button (no fill, primary border & text)
    assert ".drawer-new-chat {" in css
    assert "border: 1.5px solid var(--primary);" in css
    assert "background: transparent; color: var(--primary);" in css

    # 3. Editable 3 frequent-request suggestion slots with delete/add actions & dialog
    assert 'id="suggestion-dialog"' in html
    assert "marui-home-suggestions-v1" in app_js
    assert "suggestion-action-btn" in app_js
    assert ".suggestion-action-btn.is-add" in css

    # 4. Drawer background matches chat canvas (bg-base)
    assert "background: var(--bg-base); border-right: 1px solid var(--border);" in css

    # 5. Auto-resume on send without separate resume button
    assert 'el("resume").hidden = true;' in app_js
    assert '["closed", "expired"].includes(targetSession.status)' in app_js
    assert 'sessionPath(targetSession.session_id) + "/resume", "POST"' in app_js

    # 6. Keep drawer open when opening Settings or deleting active session
    assert 'pushModalHistory("chat-settings")' in app_js
    assert 'replaceSidebarOrPush("chat-settings")' not in app_js
    assert "newSession({ keepSidebar: true })" in app_js

    # 7. Keep session menu (...) background transparent when open
    assert ".session-menu[open] summary { background: transparent; }" in css

    # 8. Vertical attachment menu with icon + label rows
    assert "<span>사진 첨부</span>" in html
    assert "<span>파일 첨부</span>" in html
    assert "flex-direction: column; align-items: stretch;" in css

    # Rounded popup dialogs with bottom padding & long-press Edit/Delete popover above favorite chips
    assert "border-radius: 20px;" in css
    assert "padding: 1.05rem 1.2rem max(1.15rem, env(safe-area-inset-bottom));" in css
    assert ".suggestion-popover {" in css
    assert "bottom: calc(100% + 6px);" in css
    assert "showSuggestionPopover" in app_js
    assert "is-delete" not in app_js
    assert 'suggestion-action-btn is-add' not in app_js

    # Unboxed work history list, keyboard-open suggestion hide, v1.0.0 version & copyright/developer credits
    assert ".work-history ol {\n  background: transparent; border: 0; border-radius: 0;" in css
    assert "body.keyboard-open .welcome-suggestions { display: none; }" in css
    assert 'id="settings-app-version" class="settings-version">v1.0.0<' in html
    assert "© 2026 마루랑 루이. All rights reserved." in html
    assert "Developed by 송영준 (Yeongjun Song)" in html
    assert '<meta name="author" content="송영준 (Yeongjun Song)">' in html

    # Web drawer parity with Android app drawer
    assert 'class="drawer-new-chat-icon"' in html
    assert 'id="session-list" class="drawer-session-list"' in html
    assert 'id="service-session-count"' not in html
    assert 'id="show-chat-settings" class="plain-button drawer-settings-btn"' in html
    assert 'class="plain-icon drawer-footer-icon"' in html
    assert 'drawer-footer-list' not in html
    assert 'width: auto; height: auto; min-height: 2.5rem;' in css
    assert '.sidebar .session-button[aria-current="true"] .session-title::before { content: none; }' in css

    # New app-ivory web icons and updated cache keys
    manifest = (CHAT_WEB / "manifest.webmanifest").read_text(encoding="utf-8")
    sw = (CHAT_WEB / "sw.js").read_text(encoding="utf-8")
    assert "ye-ivory-1" in html and "ye-ivory-1" in manifest and "ye-ivory-1" in sw
    assert "santa-cats" not in html and "santa-cats" not in manifest and "santa-cats" not in sw
    assert (CHAT_WEB / "icon-192.png").is_file() and (CHAT_WEB / "icon-512.png").is_file()
    assert (CHAT_WEB / "cat-touch-icon.png").is_file() and (CHAT_WEB / "cat-icon.svg").is_file()
