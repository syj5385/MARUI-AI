// Run with Node and Playwright Chromium. All HTTP traffic is intercepted.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function verify(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 550 }, serviceWorkers: "block" });
  page.setDefaultTimeout(5000);
  await page.route("**/*", route => {
    const url = new URL(route.request().url()).pathname;
    if (url.endsWith("/controls")) return route.fulfill({ json: { secure: { name: "예제", target: "대상" } } });
    if (url.endsWith("/secure/challenge")) return route.fulfill({ json: {
      target: "대상", items: [], tool: { name: "예제", target: "대상",
        fields: [{ id: "sample", label: "입력", purpose: "테스트" }] }
    } });
    const file = url === "/conversions" ? "chat_web/index.html" : url.replace("/conversions/", "chat_web/")
      .replace("/keys/", "key_web/").replace("chat_web/markdown-it.js", "chat_web/vendor/markdown-it.js");
    const asset = path.join(__dirname, "../app", file);
    if (/^(chat|key)_web\//.test(file) && !file.includes("..") && fs.existsSync(asset) && fs.statSync(asset).isFile())
      return route.fulfill({ path: asset });
    return route.fulfill({ status: 401, json: { error: { code: "unauthorized" } } });
  });
  await page.goto("http://localhost/conversions");
  await page.locator("#signin").waitFor({ state: "visible" });
  await page.evaluate(() => {
    el("signin").hidden = true;
    el("app").hidden = false;
    selected = { chat_style: "intent", session_id: "demo", backend: "codex" };
    const attachment = { name: "secure-input.marui.json", kind: "file", preview_has_html: false,
      preview: "interactive", url: "/v1/sessions/sess_" + "1".repeat(32) + "/turns/turn_" + "2".repeat(32) + "/artifacts/0" };
    renderHistoryPage([{ turn_id: "test", status: "completed", input: { content: "계정 연결" },
      message: { content: "보안 입력", attachments: [attachment] } }], selected.session_id);
  });
  await page.getByText("보안 입력 열기", { exact: true }).click();
  const mode = page.locator(".secure-delivery .dropdown-trigger").nth(1);
  await mode.click();
  const auto = page.getByRole("option", { name: "자동 승인", exact: true });
  // Check before Playwright can scroll a covered item into view.
  const hit = await auto.evaluate(async item => {
    await Promise.all(item.parentElement.getAnimations().map(a => a.finished));
    const r = item.getBoundingClientRect();
    return document.elementFromPoint(r.x + r.width/2, r.y + r.height/2) === item;
  });
  assert.ok(hit);
  await auto.click();
  assert.equal(await mode.innerText(), "자동 승인");
  await mode.click();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  assert.equal(await mode.innerText(), "조건부 승인");
  if (width > 640) {
    const [left, right] = await page.evaluate(() => {
      el("chat-settings").showModal();
      const menu = document.querySelector(".settings-menu-scroll");
      const box = menu.querySelector(".card-list").getBoundingClientRect();
      return [box.left - menu.parentElement.getBoundingClientRect().left,
        menu.getBoundingClientRect().left + menu.clientWidth - box.right];
    });
    assert.ok(left >= 16 && Math.abs(left - right) < 1);
  }
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [390, 1220]) await verify(browser, width);
  } finally { await browser.close(); }
})();
