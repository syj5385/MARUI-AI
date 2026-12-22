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
async function check(browser, android) {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true, serviceWorkers: "block",
    ...(android ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.12 MaruiAndroidFileDownloads" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const sent = [];
  if (!process.env.LIVE) {
    await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/, route => {
      const path = new URL(route.request().url()).pathname;
      const dir = path.startsWith("/keys/") ? "key_web" : "chat_web";
      const name = path === "/conversions" ? "index.html" : path.split("/").pop();
      return route.fulfill({ path: "app/" + dir + "/" + (name === "markdown-it.js" ? "vendor/" : "") + name });
    });
  }
  const prefix = "자료를 모아서 확인합니다.\n\n";
  const answer = "최종 결과입니다.";
  const created_at = new Date(Date.now() - 15000).toISOString();
  const turn = {turn_id:"turn_test", status:"running", created_at};
  await page.route("**/v1/**", route => {
    const path = new URL(route.request().url()).pathname;
    let json = {data:[], services:[], settings:{}, next_offset:null};
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = [{id:"test",name:"test",default:true}];
    if (path === "/v1/sessions/instant" || path.endsWith(instant.session_id)) json = instant;
    if (path.endsWith("/history")) json.data = [{status:"completed",message:{content:"이전 답변"}}];
    if (path.endsWith("/tool-jobs")) json = {jobs:[]};
    if (path.endsWith("/chat")) {sent.push(path); json = turn;}
    if (path.endsWith("/turns/turn_test")) json = {...turn,status:"completed",completed_at:new Date().toISOString(),
      message:{content:prefix+answer,progress:prefix}};
    return route.fulfill({json});
  });
  await page.addInitScript(() => {
    const request = window.fetch.bind(window);
    window.fetch = (url, options) => {
      if (!String(url).endsWith("/events?work=true")) return request(url, options);
      return Promise.resolve(new Response(new ReadableStream({
        start(controller) {
          let index = 0;
          window.progressFrame = (event, payload) => {
            const id = event === "work.jobs" ? "" : "id: " + (++index) + "\n";
            controller.enqueue(new TextEncoder().encode(id + "event: " + event + "\ndata: " + JSON.stringify(payload) + "\n\n"));
          };
        }
      }),{headers:{"Content-Type":"text/event-stream"}}));
    };
  });
  await page.goto(chat);
  await page.getByText("이전 답변",{exact:true}).first().waitFor();
  await page.locator("#prompt").fill("자료 조회");
  await page.locator("#send").click();
  await page.waitForFunction(()=>typeof window.progressFrame==="function");
  const frame=(event,data)=>page.evaluate(([type,value])=>window.progressFrame(type,value),[event,data]);
  await frame("turn.started",{});
  await frame("message.delta",{delta:prefix});
  await frame("turn.progress",{stage:"tool"});
  await frame("turn.report",{timestamp:new Date().toISOString(),report:{current:"내역 확인 중",completed:2,total:5,next:"검산 예정"}});
  await frame("work.jobs",{jobs:[{job_id:"a",name:"조회",status:"running",progress:{current:"읽는 중",completed:1,total:3}},{job_id:"b",name:"대조",status:"queued"}]});
  await page.getByText("자료를 모아서 확인합니다.",{exact:true}).first().waitFor();
  const progress=page.locator(".turn-progress").last();
  assert.match(await progress.innerText(),/내역 확인 중 \(2\/5\)/);
  assert.match(await progress.innerText(),/읽는 중 \(1\/3\)/);
  assert.equal(await page.locator(".work-job").count(),2);
  assert.equal(await page.locator(".answer-card").count(),1);
  assert.ok(await progress.evaluate(n=>n.scrollWidth<=n.clientWidth+1));
  await frame("work.jobs",{jobs:[]});
  await frame("turn.progress",{stage:"tool_returned"});
  await page.getByText(/도구 호출 후 모델 응답 대기 중/).first().waitFor();
  await frame("turn.progress",{stage:"preview"});
  await page.getByText("시각화 카드를 만드는 중…").first().waitFor();
  assert.equal(await page.locator(".work-job").count(),0);
  await frame("turn.completed",{});
  await page.locator(".answer-card").getByText(answer).first().waitFor();
  assert.equal(await page.locator(".answer-progress").count(),1);
  assert.equal(await page.locator(".turn-progress").count(),0);
  assert.equal(sent.length,1);
  assert.deepEqual(errors,[]);
  console.log("PASS",android?"Android WebView UA":"Desktop");
  await page.close();
}
(async()=>{
  const browser=await chromium.launch();
  try {for(const android of [false,true])await check(browser,android);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
