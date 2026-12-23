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
const instant = session(1, "Instant", { instant: true });
const first = session(2, "첫 대화"), second = session(3, "다음 대화");
const service = session(4, "서비스 기록", { channel_type: "managed_service" });
const sessions = [first, second, service];

// Run from server with PY pointing to its Python interpreter. The board uses a temporary database.
const bridge = require("node:child_process").spawn(process.env.PY || ".venv/bin/python",
  ["docs/checks/improvements.py"], {stdio:["pipe","pipe","inherit"]});
const replies = [];
require("node:readline").createInterface({input:bridge.stdout}).on("line", line => replies.shift()(JSON.parse(line)));
function send(args) {
  return new Promise(resolve => {
    replies.push(resolve);
    bridge.stdin.write(JSON.stringify(args) + "\n");
  });
}

async function check(browser, android) {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true, serviceWorkers: "block",
    ...(android ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.13 MaruiAndroidRunnerFiles MaruiAndroidArtifactImages MaruiAndroidYouTube MaruiAndroidSkillImport MaruiAndroidFileDownloads MaruiAndroidNotifications MaruiAndroidThemeBars" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const key = android ? "mobile" : "desktop";
  let dropReply = true;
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
    const item = [instant, ...sessions].find(s => path.split("/")[3] === s.session_id);
    let json = { data: [], next_offset: null, services: [], settings: {} };
    if(path.endsWith("/automation/overview")) json.sessions=[instant,first];
    if (path === "/v1/improvements") {
      const request = route.request(), method = request.method();
      const body = method === "POST" ? request.postDataJSON() : undefined;
      const reply = await send({ key, path: path + new URL(request.url()).search, method, body });
      if (dropReply && method === "POST") {
        dropReply = false;
        return route.abort();
      }
      return route.fulfill(reply);
    }
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = [{ id: "test", name: "test", default: true, image_input:true }];
    if (path === "/v1/sessions") json = route.request().method() === "POST" ? first : { data: sessions, next_offset: null };
    if (path === "/v1/sessions/instant") json = instant;
    if (item && path.endsWith(item.session_id)) json = item;
    if (item && path.endsWith("/history")) json.data = [{ status: "completed", message: { content: item.name + " 답변" } }];
    return route.fulfill({ json });
  });
  page.on("pageerror",e=>console.error(e));
  await page.goto(chat);
  await page.getByText("Instant 답변", {exact:true}).waitFor();
  const click=sel=>android?page.tap(sel):page.click(sel);
  await page.fill("#prompt", "대화 초안");
  const shot = async name => {
    if (process.env.SHOTS) await page.screenshot({path:process.env.SHOTS + "/" + key + name + ".png"});
  };
  assert.equal(await page.textContent(".cat-speech"), "개선 요구!!");
  await shot("-chat");
  if (android) await click("#show-improvements");
  else await page.press("#show-improvements","Enter");
  await page.waitForSelector("#improvements[open]");
  if (android) await page.getByText("대화 목록에서 제목을 검색하고 싶어요.", {exact:true}).waitFor();
  else await page.getByText("아직 등록된 개선 요구사항이 없습니다.").waitFor();
  await click("#improvement-new");
  await page.fill("#improvement-input","  ");
  await click("#improvement-save");
  await page.getByText("개선할 점을 입력하세요.").waitFor();
  const content = android ? "사진을 여러 장 선택하고 싶어요." : "대화 목록에서 제목을 검색하고 싶어요.";
  await page.fill("#improvement-input",content);
  await shot("-form");
  await click("#improvement-save");
  await page.waitForFunction(()=>!document.getElementById("improvement-save").disabled);
  assert.equal(await page.inputValue("#improvement-input"),content);
  await click("#improvement-save");
  await page.waitForSelector("#improvement-editor",{state:"hidden"});
  await page.getByText(content,{exact:true}).waitFor();
  assert.equal(await page.locator("#improvement-list li").count(), android ? 2 : 1);
  await shot("-list");
  await click("#improvement-new");
  await page.goBack();
  await page.waitForSelector("#improvement-editor",{state:"hidden"});
  if (android) {
    for (let i=0; i<30; i++) {
      const reply = await send({key:"desktop",path:"/v1/improvements",method:"POST",
        body:{request_id:require("node:crypto").randomUUID(),content:"<img src=x> " + "가".repeat(720)}});
      assert.equal(reply.status,200);
    }
    await page.setViewportSize({width:320,height:640});
    await click("#improvement-reload");
    await page.waitForSelector("#improvement-more");
    await click("#improvement-more");
    await page.getByText(content,{exact:true}).waitFor();
    assert.equal(await page.locator("#improvement-list img").count(),0);
    assert.equal(await page.locator("#improvement-list li").count(),32);
    await page.setViewportSize({width:800,height:360});
    await page.locator("#improvement-list li:last-child").scrollIntoViewIfNeeded();
    assert(await page.locator("#improvement-scroll").evaluate(e=>e.scrollWidth<=e.clientWidth));
    assert((await page.locator("#improvement-new").boundingBox()).y < 360);
    await page.goBack();
  } else await click("#improvement-back");
  await page.waitForSelector("#improvements",{state:"hidden"});
  assert.equal(await page.inputValue("#prompt"),"대화 초안");
  await click("#brand-home");
  await page.waitForSelector('#brand-home[aria-label="Instant로 이동"]');
  assert.equal(await page.textContent(".cat-speech"),"개선 요구!!");
  assert.deepEqual(errors,[]);
  console.log("PASS", key);
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const android of [false,true]) await check(browser, android);
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error);process.exitCode=1;}).finally(()=>bridge.stdin.end());
