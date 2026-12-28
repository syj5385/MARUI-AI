// Run from server/ with Playwright on NODE_PATH. LIVE=1 tests deployed assets with mock data.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

async function check(browser, width, height) {
  const touch = width < 1000;
  const page = await browser.newPage({
    viewport: { width, height }, ignoreHTTPSErrors: true, serviceWorkers: "block",
    ...(touch ? { isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.12 MaruiAndroidFileDownloads" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [], saves = [];
  page.on("pageerror", e => errors.push(e.message));
  if (!process.env.LIVE) {
    await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/, route => {
      const path = new URL(route.request().url()).pathname;
      const dir = path.startsWith("/keys/") ? "key_web" : "chat_web";
      const file = path === "/conversions" ? "index.html" : path.split("/").pop();
      return route.fulfill({ path: "app/" + dir + "/" + (file === "markdown-it.js" ? "vendor/" : "") + file });
    });
  }
  const session = { session_id: "sess_" + "1".repeat(32), name: "테스트", status: "active", backend: "codex", model: "test0" };
  const recentChat = { ...session, session_id: "sess_" + "2".repeat(32) };
  await page.route("**/v1/**", route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    let json = { data: [], services: [], settings: {} };
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = Array.from({ length: 20 }, (_, i) => ({
      id: "test" + i, name: "모델 " + i, default: i === 0,
    }));
    if (path === "/v1/sessions") json = { data: [session], next_offset: null };
    if (path.endsWith("/latest-general") || path.endsWith(recentChat.session_id)) json = recentChat;
    if (path === "/v1/settings/general" && req.method() === "PUT") {
      json = req.postDataJSON();
      saves.push(json.default_model);
    }
    return route.fulfill({ json });
  });
  const press = selector => touch ? page.tap(selector) : page.click(selector);
  await page.goto("https://localhost:5447/conversions");
  // Seek through each transition so a slow test host cannot skip a sampled frame.
  async function motion(selector, opening) {
    const samples = await page.locator(selector).evaluate(el => {
      const animations = el.getAnimations();
      const clip = animations.find(a => a.transitionProperty === "clip-path");
      if (!clip) throw new Error("Missing clip transition on " + el.className);
      const style = getComputedStyle(el);
      const pointer = style.pointerEvents;
      const values = [0.2, 0.8].map(fraction => {
        clip.currentTime = fraction * clip.effect.getTiming().duration;
        return style.clipPath;
      });
      for (const animation of animations) animation.finish();
      return { values, pointer, frames: clip.effect.getKeyframes().map(frame => frame.clipPath) };
    });
    assert.notEqual(samples.values[0], samples.values[1]);
    assert.equal(samples.frames[0].includes("100%"), opening);
    assert.equal(samples.frames.at(-1).includes("100%"), !opening);
    assert.equal(samples.pointer === "none", !opening);
  }
  const row = "#session-list .session-row:first-child ";
  for (const [button, menu] of [["#attach-picker", "#attach-menu"], [row + "summary", row + ".list-actions"]]) {
    if (button.startsWith(row)) await press("#show-sessions");
    await press(button);
    await motion(menu, true);
    await press(button);
    await motion(menu, false);
  }
  await press("#show-chat-settings");
  if (width <= 640) {
    await press("#common-settings-nav");
    assert.equal(await page.locator("#chat-settings-title").textContent(), "일반 설정");
  }
  const trigger = "#default-session-model-trigger", list = "#default-session-model-list";
  await press(trigger);
  await motion(list, true);
  const button = await page.locator(trigger).boundingBox();
  const box = await page.locator(list).boundingBox();
  assert(Math.abs(box.y - (button.y + button.height + 4)) < 1);
  assert(box.x >= 0 && box.x + box.width <= width && box.y + box.height <= height + 1);
  await page.keyboard.press("End");
  assert(await page.locator(list).evaluate(el =>
    el.lastElementChild === document.activeElement && el.scrollTop > 0 &&
    el.lastElementChild.getBoundingClientRect().bottom <= el.getBoundingClientRect().bottom + 1));
  await page.keyboard.press("Escape");
  await motion(list, false);
  assert(await page.locator(trigger).evaluate(el => el === document.activeElement));
  assert.equal(await page.locator(list).isVisible(), false);
  // Reopen during closing and ensure the end of the previous transition cannot hide the new list.
  await page.keyboard.press("ArrowDown");
  await motion(list, true);
  await page.keyboard.press("Escape");
  await page.keyboard.press("ArrowDown");
  await page.locator(list).evaluate(el => Promise.all(el.getAnimations().map(a => a.finished)));
  assert.equal(await page.locator(trigger).getAttribute("aria-expanded"), "true");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelector("#default-session-model").value === "codex:test0" &&
    !document.querySelector("#default-session-model-trigger").disabled);
  assert.deepEqual(saves, ["test0"]);
  await page.locator(list).waitFor({ state: "hidden" });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await press(trigger);
  assert.equal(await page.locator(list).evaluate(el => el.getAnimations().length), 0);
  await press("#common-default-model-heading");
  assert.equal(await page.locator(list).isVisible(), false);
  assert.equal(await page.locator(trigger).getAttribute("aria-expanded"), "false");
  assert.deepEqual(errors, []);
  console.log("PASS", width, height);
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const [w, h] of [[1280, 850], [390, 844], [740, 360], [320, 640]]) await check(browser, w, h);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
