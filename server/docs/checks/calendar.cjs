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
  let personal=true, tools=true, entries=[];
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
    if(path.endsWith("/automation/overview")) json.sessions=[recentChat,first];
    if(path.endsWith("/automation/calendar")){
      const b=route.request().postDataJSON();
      if(b.action==="list") json={personal,tools,items:entries,month:b.month};
      if(b.action==="filters"){personal=b.personal;tools=b.tools;json={saved:true};}
      if(b.action==="create"){
        assert.equal(b.event.reminder,30);
        entries=[{event:b.event,...b.event,kind:"personal",revision:1,event_id:"e",occurrence:b.event.start.slice(0,10)},
          {kind:"tool",start:b.event.start,title:"거실 조명 켜기",status:"active",repeat_label:"매일"}];
        json={event_id:"e",start:b.event.start};
      }
      if(b.action==="delete"){entries=[];json={deleted:"e"};}
    }
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = [{ id: "test", name: "test", default: true, image_input:true }];
    if (path === "/v1/sessions") json = route.request().method() === "POST" ? first : { data: sessions, next_offset: null };
    if (path === "/v1/sessions/latest-general") json = recentChat;
    if (item && path.endsWith(item.session_id)) json = item;
    if (item && path.endsWith("/history")) json.data = [{ status: "completed", message: { content: item.name + " 답변" } }];
    return route.fulfill({ json });
  });
  page.on("pageerror",e=>console.error(e));
  await page.goto(chat);
  await page.getByText("최근 대화 답변", {exact:true}).waitFor();
  const click=sel=>android?page.tap(sel):page.click(sel);
  await click("#show-calendar");
  await page.waitForSelector("#cal-days button");
  await page.waitForTimeout(400);
  const width=await page.locator("#calendar").evaluate(e=>e.offsetWidth);
  assert.equal(width,android?390:520);
  await click("#cal-next");
  await click("#cal-days button:nth-of-type(14)");
  await click("#cal-add");
  await click("#cal-new");
  await page.fill("#cal-form input[name=title]","진료");
  await page.fill("#cal-form input[name=reminder]","30");
  await click("#cal-form button[type=submit]");
  await page.getByText("진료",{exact:true}).waitFor();
  await click("#cal-personal");
  await page.getByText("진료",{exact:true}).waitFor({state:"hidden"});
  await click("#cal-personal");
  await click("#cal-tools");
  await click("#cal-tools");
  await page.waitForSelector("#cal-tools:enabled");
  await page.screenshot({path:"../"+(android?"mobile":"desktop")+".png"});
  await click(".cal-row.personal .plain-button");
  page.on("dialog",d=>d.accept());
  await click("#cal-delete");
  await page.getByText("진료",{exact:true}).waitFor({state:"hidden"});
  await click("#cal-add");
  await click("#cal-tool");
  await page.waitForSelector("#schedule-editor[open]");
  assert.equal(await page.locator("#schedule-form select[name=kind]").inputValue(),"tool");
  await click("#close-schedule");
  await page.waitForTimeout(300);
  await page.goBack();
  await page.waitForSelector("#calendar.open",{state:"hidden"});
  await page.setViewportSize({width:800,height:400});
  await click("#show-calendar");
  await page.waitForSelector("#calendar.open");
  assert.equal(await page.locator("#calendar").evaluate(e=>e.offsetWidth),420);
  assert(await page.locator("#calendar").evaluate(e=>e.scrollWidth<=e.clientWidth));
  await click("#cal-close");
  await page.waitForTimeout(400);
  assert(await page.locator("#app").evaluate(e=>e.scrollWidth<=e.clientWidth));
  await page.setViewportSize({width:660,height:850});
  await click("#show-calendar");
  await page.waitForSelector("#calendar.open");
  assert.equal(await page.locator("#calendar").evaluate(e=>e.offsetWidth),420);
  await click("#cal-close");
  assert.deepEqual(errors,[]);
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
