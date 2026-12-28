// From server/, run with Playwright on NODE_PATH. LIVE=1 uses the deployed web assets.
// All session requests are mocked, including in live mode.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const origin = "https://localhost:5447";
const chat = origin + "/conversions";
const session = (n, name, extra = {}) => ({
  session_id: "sess_" + String(n).repeat(32), name, status: "active",
  backend: "codex", model: "test", ...extra,
});
const recentChat = session(1, "최근 대화", { });
const first = session(2, "첫 대화"), second = session(3, "다음 대화");
const service = session(4, "서비스 기록", { channel_type: "managed_service" });
const sessions = [first, second, service];

async function check(browser, android) {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true, serviceWorkers: "block",
    ...(android ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.13 MaruiAndroidFileDownloads" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const sent = [];
  let failNext = false;
  let finish;
  const pending = new Promise(resolve => { finish = resolve; });
  if (!process.env.LIVE) {
    await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/, route => {
      const path = new URL(route.request().url()).pathname;
      const dir = path.startsWith("/keys/") ? "key_web" : "chat_web";
      const name = path === "/conversions" ? "index.html" : path.split("/").pop();
      return route.fulfill({ headers: { "content-security-policy": "default-src 'none'; script-src 'self'; style-src 'self'; worker-src 'self'; manifest-src 'self'; img-src 'self' blob:; frame-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'" }, path: "app/" + dir + "/" + (name === "markdown-it.js" ? "vendor/" : "") + name });
    });
  }
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const item = [recentChat, ...sessions].find(s => path.split("/")[3] === s.session_id);
    let json = { data: [], next_offset: null, services: [], settings: {} };
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = [{ id: "test", name: "test", default: true }];
    if (path === "/v1/sessions") json = route.request().method() === "POST" ? first : { data: sessions, next_offset: null };
    if (path.endsWith("/chat") || path.endsWith("/turns/turn_test")) {
      if (path.endsWith("/chat")) sent.push([item.session_id, route.request().postDataJSON().message]);
      else await pending;
      json = { turn_id: "turn_test", status: "completed", message: { content: item.name + " 새 응답" } };
    }
    if (path === "/v1/sessions/latest-general") json = recentChat;
    if (item && path.endsWith(item.session_id)) {
      if (item === first && failNext) {
        failNext = false;
        return route.fulfill({ status: 503, json: { error: { code: "unavailable" } } });
      }
      json = item;
    }
    if (item && path.endsWith("/history")) json.data = [{ status: "completed", message: { content: item.name + " 답변" } }];
    return route.fulfill({ json });
  });
  const expectSession = async item => {
    await page.getByText(item.name + " 답변", { exact: true }).first().waitFor();
    assert.equal(page.url(), android ? chat : chat + "?session=" + item.session_id);
  };
  const checkWidth = async view => {
    const widths = await view.locator(".chat-main").evaluate(main => {
      const history = main.querySelector("#history");
      const style = getComputedStyle(history);
      return {
        available: history.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight),
        messages: main.querySelector("#messages").getBoundingClientRect().width,
        composer: main.querySelector("#composer-area").clientWidth,
        pane: main.clientWidth,
        overflow: history.scrollWidth - history.clientWidth,
      };
    });
    assert.ok(Math.abs(widths.messages - widths.available) < 1, JSON.stringify(widths));
    assert.equal(widths.composer, widths.pane);
    assert.equal(widths.overflow, 0);
  };
  const click = selector => page.locator(selector).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(chat);
  await expectSession(recentChat);
  await checkWidth(page);
  await click("#show-sessions");
  const firstRow = "#session-list .session-row:first-child ";
  await click(firstRow + "summary");
  assert.equal(await page.locator(firstRow + ".split-action").isVisible(), false);
  await page.setViewportSize(android ? { width: 740, height: 360 } : { width: 1280, height: 850 });
  await page.locator(firstRow + ".split-action").waitFor();
  await click(firstRow + "summary");
  await click("#show-sessions");
  await checkWidth(page);
  await page.fill("#prompt", "기존 초안");
  const guest = page.frameLocator("#split-chat");
  const split = async (view, row = firstRow) => {
    await view.locator("#show-sessions").click();
    await view.locator(row + "summary").click();
    await view.locator(row + ".split-action").click();
    await page.locator("#swap-chats").waitFor();
    await guest.locator("#close-chat").waitFor();
  };
  const position = async view => (await view.locator("#show-sessions").boundingBox()).x;
  const single = async () => {
    await page.locator("#swap-chats").waitFor({ state: "hidden" });
    await page.waitForFunction(() => !history.state?.modal);
  };
  failNext = true;
  await click("#show-sessions");
  await click(firstRow + "summary");
  await click(firstRow + ".split-action");
  await page.locator("#status").waitFor();
  await single();
  assert.equal(await page.inputValue("#prompt"), "기존 초안");
  await split(page);
  await guest.getByText(first.name + " 답변", { exact: true }).waitFor();
  assert.ok(await position(guest) < await position(page));
  await guest.locator("#prompt").fill("추가 초안");
  if (!android) await page.setViewportSize({ width: 2560, height: 1080 });
  await checkWidth(page);
  await checkWidth(guest);
  if (!android) await page.setViewportSize({ width: 1280, height: 850 });
  const dismissOutside = async (owner, target, offset = .5) => {
    await owner.locator("#show-sessions").click();
    await owner.locator("#sessions-title").click();
    assert.equal(await owner.locator("#show-sessions").getAttribute("aria-expanded"), "true");
    // Tap by coordinates to hit even a pane made inert by the open drawer.
    const { x, y, width, height } = await target.boundingBox();
    if (android) await page.touchscreen.tap(x + width * offset, y + height / 2);
    else await page.mouse.click(x + width * offset, y + height / 2);
    await owner.locator("#sidebar.open").waitFor({ state: "detached" });
    await page.waitForFunction(() => history.state?.modal === "split");
    assert.equal(await owner.locator("#show-sessions").getAttribute("aria-expanded"), "false");
    assert.ok(await page.locator("#swap-chats").isVisible());
  };
  if (!android) await dismissOutside(page, page.locator("#drawer-backdrop"), .9);
  await dismissOutside(page, guest.locator("#prompt"));
  await dismissOutside(guest, page.locator("#close-chat"));
  await dismissOutside(page, page.locator("#brand-home"));
  await dismissOutside(guest, page.locator("#swap-chats"));
  assert.ok(await position(guest) < await position(page));
  await click("#swap-chats");
  assert.ok(await position(guest) > await position(page));
  await dismissOutside(guest, page.locator("#prompt"));
  await dismissOutside(page, guest.locator("#show-sessions"));
  assert.equal(await page.inputValue("#prompt"), "기존 초안");
  assert.equal(await guest.locator("#prompt").inputValue(), "추가 초안");
  for (const view of [guest, page]) {
    assert.ok(await view.locator("#app").evaluate(node => node.scrollWidth <= node.clientWidth));
  }
  await guest.locator("#prompt").fill("/status");
  await guest.locator("#prompt").press("Enter");
  await guest.locator("#details[open]").waitFor();
  assert.equal(await guest.locator("#info-id").textContent(), first.session_id);
  assert.equal(await page.locator("#details").isVisible(), false);
  await page.goBack();
  await guest.locator("#details").waitFor({state:"hidden"});
  await guest.locator("#prompt").fill("추가 초안");
  await guest.locator("#close-chat").click();
  await single();
  await expectSession(recentChat);
  assert.equal(await page.inputValue("#prompt"), "기존 초안");
  await split(page);
  assert.equal(await guest.locator("#prompt").inputValue(), "추가 초안");
  await guest.locator("#send").click();
  await click("#send");
  await click("#swap-chats");
  finish();
  await guest.getByText(first.name + " 새 응답", { exact: true }).waitFor();
  await page.getByText(recentChat.name + " 새 응답", { exact: true }).waitFor();
  assert.equal(await guest.getByText(recentChat.name + " 새 응답").count(), 0);
  assert.equal(await page.getByText(first.name + " 새 응답").count(), 0);
  assert.deepEqual(sent.sort(), [[recentChat.session_id, "기존 초안"], [first.session_id, "추가 초안"]]);
  await click("#close-chat");
  await single();
  await guest.getByText(first.name + " 새 응답", { exact: true }).waitFor();
  assert.equal(page.url(), android ? chat : chat + "?session=" + first.session_id);
  await split(guest);
  await page.getByText(second.name + " 답변", { exact: true }).waitFor();
  assert.ok(await position(guest) > await position(page));
  await page.goBack();
  await single();
  await page.goBack();
  await guest.getByText(recentChat.name + " 답변", { exact: true }).waitFor();
  await split(guest);
  await page.setViewportSize({ width: 390, height: 844 });
  await single();
  await guest.getByText(recentChat.name + " 답변", { exact: true }).waitFor();
  await page.setViewportSize({ width: 600, height: 800 });
  await guest.locator("#show-sessions").click();
  await guest.locator("#service-sessions-title").click();
  await guest.locator("#service-session-list summary").click();
  await guest.locator("#service-session-list .split-action").click();
  await page.getByText(service.name + " 답변", {exact:true}).waitFor();
  await page.locator("#swap-chats").waitFor();
  await guest.locator("#close-chat").click();
  await single();
  await expectSession(service);
  await page.goBack();
  await expectSession(recentChat);
  assert.deepEqual(errors, []);
  console.log("PASS", android ? "Android WebView UA" : "Desktop");
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const android of [false, true]) await check(browser, android);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
