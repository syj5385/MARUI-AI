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
  let missing = false, polls = 0;
  const tid = "turn_" + "a".repeat(32);
  const scheduled = {
    turn_id: tid, status:"completed", schedule_result:{source_session_id:first.session_id},
    tool_schedule:{id:"run",state:"completed",delivery:"sent"},
    message:{content:"아침 날씨입니다.\n\n현재 **서울** 기온은 8°C입니다.", attachments:[
      {kind:"file", name:"오늘의날씨.csv", url:"/v1/sessions/"+instant.session_id+"/turns/"+tid+"/artifacts/0"}
    ]}
  };
  await page.route(previous, route => route.fulfill({ contentType: "text/html", body: "<p>Previous</p>" }));
  const reminder = {
    turn_id:"turn_" + "b".repeat(32), status:"completed", message:{content:"테스트"},
    schedule_result:{source_session_id:first.session_id}
  };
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
    const item = [instant, ...sessions].find(s => path.split("/")[3] === s.session_id);
    let json = { data: [], next_offset: null, services: [], settings: {} };
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = [{ id: "test", name: "test", default: true }];
    if (path === "/v1/sessions") json = route.request().method() === "POST" ? first : { data: sessions, next_offset: null };
    if (path.endsWith("/chat") || path.endsWith("/turns/turn_test")) {
      json = { turn_id: "turn_test", status: "completed", message: { content: first.name + " 답변" } };
    }
    if (path === "/v1/sessions/instant") json = instant;
    if (item && path.endsWith(item.session_id)) {
      if (item === first && missing) {

        return route.fulfill({ status: 404, json: { error: { code: "unavailable" } } });
      }
      json = item;
    }
    if (item && path.endsWith("/history")) json.data = [{ status: "completed", message: { content: item.name + " 답변" } }];
    if (item === instant && path.endsWith("/history")) json.data.push(scheduled);
    if (path.endsWith("/automation/messages") && new URL(route.request().url()).searchParams.get("sid") === instant.session_id) {
      polls++;
      json = {data:[scheduled, {...reminder, ready:Date.now()/1000}],unread:[instant.session_id]};
    }
    return route.fulfill({ json });
  });
  await page.goto(chat);
  const card = page.locator(".schedule-result").filter({hasText:"아침 날씨"});
  const simple = page.locator(".schedule-result").filter({hasText:"테스트"});
  const go = card.getByRole("button", {name:"대화창으로 이동"});
  await go.waitFor();
  assert.equal(await card.count(), 1);
  assert.equal(await card.locator("h3").textContent(),"예약 실행");
  assert.equal(await card.locator(".content strong").textContent(),"서울");
  assert.equal(await page.locator(".direct-run").count(),0);
  assert.equal(await page.getByText("Instant 답변",{exact:true}).count(),1);
  const toggle = page.getByRole("button",{name:"첨부 파일",exact:true});
  assert.equal(await toggle.getAttribute("aria-expanded"),"false");
  await toggle.click();
  await page.getByText("오늘의날씨.csv").waitFor();
  await toggle.click();
  await page.fill("#prompt", "Instant 초안");
  await simple.waitFor({timeout:12000});
  const before = polls;
  await page.waitForTimeout(5800);
  assert.ok(polls > before);
  assert.equal(await simple.count(), 1);
  assert.equal(await simple.locator("h3").textContent(),"예약 실행");
  assert.ok(await simple.evaluate(c => c.scrollWidth<=c.clientWidth));
  assert.equal(await page.inputValue("#prompt"),"Instant 초안");
  if (process.env.SHOTS) await simple.screenshot({path:process.env.SHOTS+(android?"message-mobile":"message-desktop")+".png"});
  await page.keyboard.press("Tab");
  await go.focus();
  assert.ok(await go.evaluate(b => {
    const s = getComputedStyle(b);
    return s.borderTopWidth==="0px" && s.boxShadow==="none" && s.backgroundColor==="rgba(0, 0, 0, 0)"
      && s.outlineStyle!=="none" && b.offsetHeight>=44;
  }));
  assert.ok(await card.evaluate(c => c.scrollWidth<=c.clientWidth && document.body.scrollWidth<=innerWidth));
  if (process.env.SHOTS) await card.screenshot({path:process.env.SHOTS+(android?"mobile":"desktop")+".png"});
  if (android) await simple.getByRole("button",{name:"대화창으로 이동"}).tap();
  else await go.press("Enter");
  await page.getByText("첫 대화 답변",{exact:true}).waitFor();
  await page.goBack();
  await go.waitFor();
  assert.equal(await page.inputValue("#prompt"), "Instant 초안");
  missing = true;
  await go.click();
  await card.getByText("예약한 대화를 열 수 없습니다.").waitFor();
  scheduled.schedule_result.source_session_id = null;
  await page.reload();
  await card.getByText("예약한 대화가 삭제되었습니다.").waitFor();
  assert.equal(await go.count(),0);
  assert.deepEqual(errors, []);
  console.log("PASS", android ? "Android WebView UA" : "Desktop");
  await page.close();
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try {
    for (const android of [false, true]) await check(browser, android);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
