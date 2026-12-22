// From server/, run with Playwright on NODE_PATH. LIVE=1 uses the deployed web assets.
// All session requests are mocked, including in live mode.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const origin = "https://localhost:5447";
const chat = origin + "/conversions";
const previous = origin + "/before-chat";
const session = (n, name, extra = {}) => ({
  session_id: "sess_" + String(n).repeat(32), name, status: "active",
  backend: "codex", model: "test", ...extra,
});
const instant = session(1, "Instant", { instant: true });
const first = session(2, "첫 대화"), second = session(3, "다음 대화");
const service = session(4, "서비스 기록", { channel_type: "managed_service" });
const sessions = [first, second, service];

async function check(browser, android) {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true, serviceWorkers: "block",
    ...(android ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.12 MaruiAndroidFileDownloads" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  let failNextInstant = false, usageAllowed = true, usageCalls = 0;
  const sent = [];
  await page.route(previous, route => route.fulfill({ contentType: "text/html", body: "<p>Previous</p>" }));
  if (!process.env.LIVE) {
    await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/, route => {
      const path = new URL(route.request().url()).pathname;
      const dir = path.startsWith("/keys/") ? "key_web" : "chat_web";
      const name = path === "/conversions" ? "index.html" : path.split("/").pop();
      return route.fulfill({ path: "app/" + dir + "/" + (name === "markdown-it.js" ? "vendor/" : "") + name });
    });
  }
  await page.route("**/v1/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/chat") || (path === "/v1/sessions" && route.request().method() === "POST")) sent.push(path);
    const item = [instant, ...sessions].find(s => path.split("/")[3] === s.session_id);
    let json = { data: [], next_offset: null, services: [], settings: {} };
    if (path === "/v1/backend-usage") usageCalls++;
    if (path === "/v1/backend-usage") json = {data:[
      {provider:"codex", checked_at:1798000000, rows:[{group:"계정 공통", window:"주간", remaining:52, reset:1798381659}]},
      {provider:"antigravity", checked_at:1798000000, rows:["Gemini Models","Claude and GPT models"].flatMap(group =>
        ["주간","5시간"].map((window,i)=>({group,window,remaining:i?100:94.8,reset:i?null:1798381659})))}
    ]};
    if (path === "/v1/capabilities") json = { agent_backends: usageAllowed ? ["codex"] : [] };
    if (path === "/v1/models") json.data = [{ id: "test", name: "test", default: true }];
    if (path === "/v1/sessions") json = route.request().method() === "POST" ? first : { data: sessions, next_offset: null };
    if (path.endsWith("/chat") || path.endsWith("/turns/turn_test")) {
      json = { turn_id: "turn_test", status: "completed", message: { content: first.name + " 답변" } };
    }
    if (path === "/v1/sessions/instant") json = instant;
    if (item && path.endsWith(item.session_id)) {
      if (item === instant && failNextInstant) {
        failNextInstant = false;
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
  const click = selector => page.locator(selector).click();
  const choose = async item => {
    await click("#show-sessions");
    if (item === service) await click("#service-sessions-title");
    await page.locator(".session-button").filter({ hasText: item.name }).first().click();
    await expectSession(item);
  };
  const exit = async () => {
    await page.goBack();
    assert.equal(page.url(), previous);
  };

  await page.goto(previous);
  await page.goto(chat);
  await expectSession(instant);
  const cat = page.locator("#brand-home svg");
  assert.equal((await cat.boundingBox()).width, android ? 30 : 36);
  const mismatches = await cat.evaluate(svg => {
    const original = chatTheme.current();
    const body = svg.querySelector(".cat-body"), eye = svg.querySelector(".cat-eye");
    const failures = [];
    for (const { id, accent } of chatTheme.presets) {
      chatTheme.set(id);
      svg.style.color = accent;
      const face = getComputedStyle(body).fill;
      if (face !== getComputedStyle(svg).color || face === getComputedStyle(eye).fill) failures.push(id);
    }
    svg.style.removeProperty("color");
    chatTheme.set(original);
    return failures;
  });
  assert.deepEqual(mismatches, []);
  assert.equal(await page.locator('#show-usage,#show-details,#instant-help,#instant-guide,a[href="/guides"]').count(), 0);
  const prompt = page.locator("#prompt");
  const options = page.locator("#chat-commands:not([hidden]) [role=option]");
  const command = async name => {
    await prompt.fill(name);
    await prompt.press("Enter");
    assert.equal(await prompt.inputValue(), "");
  };
  await prompt.fill("/");
  assert.deepEqual(await options.locator("strong").allTextContents(), ["/status", "/usage"]);
  for (const [width,height] of android ? [[320,640],[844,390],[390,844]] : [[1280,720]]) {
    await page.setViewportSize({width,height});
    const box = await page.locator("#chat-commands").boundingBox();
    assert(box.y >= 0 && box.x >= 0 && box.x + box.width <= width && box.y + box.height <= (await prompt.boundingBox()).y);
    if (process.env.CMD_SCREEN) await page.screenshot({path:process.env.CMD_SCREEN + width + ".png"});
  }
  await prompt.press("ArrowDown");
  assert.equal(await prompt.getAttribute("aria-activedescendant"), "command-usage");
  await prompt.press("Tab");
  assert.equal(await prompt.inputValue(), "/usage");
  await prompt.press("Backspace");
  assert.equal(await options.count(), 1);
  await prompt.press("Escape");
  assert.equal(await options.count(), 0);
  assert.equal(await prompt.inputValue(), "/usag");
  await page.locator("#file-input").setInputFiles({name:"test.txt", mimeType:"text/plain", buffer:Buffer.from("draft")});
  await page.waitForSelector("#attachments li");
  await prompt.fill("/st");
  assert.equal(await options.count(), 1);
  await prompt.dispatchEvent("keydown", {key:"Enter", isComposing:true});
  assert.equal(await prompt.inputValue(), "/st");
  if (android) await options.first().tap();
  else await options.first().click();
  await page.waitForSelector("#details[open]");
  assert.equal(await page.textContent("#info-id"), instant.session_id);
  await click("#close-details");
  await page.waitForFunction(()=>!history.state?.modal);
  assert.equal(await page.locator("#attachments li").count(), 1);
  await click('#attachments button[aria-label="test.txt 제거"]');
  await prompt.fill("/usage 설명");
  assert.equal(await options.count(), 0);
  await prompt.fill("/");
  await prompt.press("ArrowUp");
  if (android) await page.locator("#send").tap();
  else await click("#send");
  await page.waitForSelector("#usage-results progress");
  const values = () => page.locator("#usage-results progress").evaluateAll(bars => bars.map(bar=>bar.value));
  assert.deepEqual(await values(), [52,94.8,100,94.8,100]);
  if (android) {
    for (const [width,height] of [[320,640],[844,390],[390,844]]) {
      await page.setViewportSize({width,height});
      assert(await page.locator("#usage-dialog .decision-body").evaluate(e => e.scrollWidth <= e.clientWidth));
      assert(await page.locator("#usage-close").evaluate(e=>e.getBoundingClientRect().bottom<=innerHeight));
    }
  }
  if (process.env.USAGE_SCREEN) await page.screenshot({path:'/private/tmp/usage-'+android+'.png'});
  await click("#usage-mode");
  assert.deepEqual(await values(), [48,5.2,0,5.2,0]);
  await click("#usage-close");
  await page.waitForFunction(()=>!history.state?.modal);
  await page.fill("#prompt", "Instant 초안");
  await choose(first);
  await choose(second);
  for (const [action, open] of [["#show-sessions", "#sidebar.open"], ["/usage", "#usage-dialog[open]"], ["/status", "#details[open]"]]) {
    if (action.startsWith("/")) await command(action);
    else await click(action);
    await page.waitForSelector(open);
    await page.goBack();
    await page.waitForSelector(open, { state: "detached" });
    await expectSession(second);
  }
  await page.fill("#prompt", "일반 초안");
  await page.goBack();
  await expectSession(instant);
  assert.equal(await page.inputValue("#prompt"), "Instant 초안");
  await page.goForward();
  await expectSession(second);
  assert.equal(await page.inputValue("#prompt"), "일반 초안");
  await page.goBack();
  await expectSession(instant);
  await exit();

  await page.goto(chat + "?session=" + first.session_id);
  await expectSession(first);
  await page.reload();
  await expectSession(first);
  await command("/status");
  await page.reload();
  await expectSession(first);
  await page.waitForFunction(() => !history.state?.modal);
  failNextInstant = true;
  await page.goBack();
  await page.waitForSelector("#status:not([hidden])");
  await expectSession(first);
  await page.goBack();
  await expectSession(instant);
  await exit();

  for (const button of ["#brand-home", "#open-instant"]) {
    await page.goto(chat);
    await expectSession(instant);
    await choose(service);
    await prompt.fill("메시지 금지");
    assert(await page.locator("#send").isDisabled());
    await command("/status");
    assert.equal(await page.textContent("#info-id"), service.session_id);
    await click("#show-schedules");
    await page.waitForSelector("#session-schedules");
    await click("#close-details");
    await page.waitForFunction(()=>!history.state?.modal);
    if (button === "#open-instant") await click("#show-sessions");
    await click(button);
    await expectSession(instant);
    await exit();
  }
  await page.goto(chat);
  await expectSession(instant);
  await click("#show-sessions");
  const shortcuts = page.locator(".sidebar-scroll > :first-child button");
  assert.deepEqual((await shortcuts.allTextContents()).map(s => s.trim()), ["⚡ Instant", "일반대화"]);
  assert.equal(await page.locator("#sessions-title + button").count(), 0);
  const instantButton = page.locator("#open-instant");
  const generalButton = page.getByRole("button", { name: "일반대화", exact: true });
  await generalButton.waitFor();
  const [left, right] = await Promise.all([instantButton.boundingBox(), generalButton.boundingBox()]);
  assert.equal(left.y, right.y);
  assert.ok(left.x + left.width <= right.x);
  if (android) await generalButton.tap();
  else {
    await instantButton.focus();
    await page.keyboard.press("Tab");
    assert.ok(await generalButton.evaluate(button => button.matches(":focus-visible")));
    await page.keyboard.press("Enter");
  }
  await page.waitForFunction(() => history.state?.chatView === "session" && !history.state.session);
  await page.goBack();
  await expectSession(instant);
  await exit();
  await page.goto(chat);
  await expectSession(instant);
  await click("#brand-home");
  await command("/status");
  assert.equal(await page.textContent("#info-status"), "새 대화");
  await click("#close-details");
  await page.waitForFunction(()=>!history.state?.modal);
  assert.deepEqual(sent, []);
  await page.fill("#prompt", "첫 질문");
  await click("#send");
  await expectSession(first);
  await page.goBack();
  await expectSession(instant);
  await exit();
  const calls = usageCalls;
  const turns = sent.length;
  usageAllowed = false;
  await page.goto(chat);
  await expectSession(instant);
  await prompt.fill("/");
  assert.deepEqual(await options.locator("strong").allTextContents(), ["/status"]);
  await prompt.fill("/usage");
  await prompt.press("Enter");
  await page.getByText("현재 키로 모델 사용량을 조회할 수 없습니다.").waitFor();
  await command("/status");
  await page.waitForSelector("#details[open]");
  assert.equal(usageCalls, calls);
  assert.equal(sent.length, turns);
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
