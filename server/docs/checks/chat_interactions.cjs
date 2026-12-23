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
async function check(browser, android, width=390, height=844) {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true, serviceWorkers: "block",
    ...(android ? { viewport: { width, height }, isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.13 MaruiAndroidFileDownloads" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const sent = [], decisions=[];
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
    if (path === "/v1/models") json.data = [{id:"test",name:"test",default:true,image_input:true}];
    if (path === "/v1/sessions/instant" || path.endsWith(instant.session_id)) json = instant;
    if (path.endsWith("/history")) json.data = [{status:"completed",message:{content:"이전 답변"}}];
    if (path.endsWith("/tool-jobs")) json = {jobs:[]};
    if (path.includes("/approvals/")) decisions.push([path.split("/").pop(),route.request().postDataJSON().decision]);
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
  const click=loc=>android?loc.tap():loc.click();
  const dialogs=()=>page.locator("dialog[open]").evaluateAll(items=>items.map(d=>d.id));
  const initial=await dialogs();
  const add=page.locator("#attach-picker");
  await click(add);
  await page.locator("#attach-menu").waitFor();
  assert.equal(await page.locator("#attach-menu button:visible").count(),2);
  assert.deepEqual(await dialogs(),initial);
  const anchor=await add.boundingBox();
  const bar=await page.locator("#attach-menu").boundingBox();
  assert(bar.y+bar.height<=anchor.y+1);
  for(const id of ["attach-file","attach-media"]){
    if(id==="attach-media")await click(add);
    const chooser=page.waitForEvent("filechooser");
    await click(page.locator("#"+id));
    await (await chooser).setFiles([]);
  }
  assert.equal(await page.locator("#prompt").inputValue(),"자료 조회");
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
  await frame("message.delta",{delta:"본문이 이어집니다.\n\n".repeat(85)});
  const atEnd=()=>page.waitForFunction(()=>{const h=document.querySelector("#history");return h.scrollHeight>2*h.clientHeight && Math.abs(h.scrollHeight-h.clientHeight-h.scrollTop)<3});
  await atEnd();
  const history=page.locator("#history");
  await history.evaluate(h=>h.scrollTop-=260);
  await page.waitForFunction(()=>!followLatest);
  const before=await history.evaluate(h=>h.scrollTop);
  await frame("message.delta",{delta:"아래에 새 내용이 표시됩니다.\n\n"});
  await page.waitForTimeout(100);
  assert(Math.abs(before-await history.evaluate(h=>h.scrollTop))<3);
  await history.evaluate(h=>h.scrollTop=h.scrollHeight);
  await atEnd();
  await frame("message.delta",{delta:"마지막 줄\n\n".repeat(10)});
  await page.getByText(/마지막 줄/).first().waitFor();
  await atEnd();
  const extension={title:"작업 시간 연장",scope:"time_extension",single_use:true,details:"15분을 모두 사용했습니다. 10분 더 진행할까요?"};
  for(const [id,info,label,decision] of [
    ["tool",{title:"도구 실행",scope:"general",execution:{mode:"ask",operations:[]},details:"{}"},"자동 승인","tool_auto"],
    ["clock",extension,"10분 연장","extend_time"],
    ["again",extension,"종료","deny"]]){
    await frame("approval.requested",{approval:{...info,id}});
    const card=page.locator(".turn-approvals .tool-approval").last();
    await card.waitFor();
    if(id!=="tool"){
      assert.match(await card.innerText(),/5분 안에/);
      assert.equal(await card.locator("button").count(),2);
    }
    await click(card.getByRole("button",{name:label,exact:true}));
    await page.waitForTimeout(100);
    assert.deepEqual(await dialogs(),initial);
    assert.deepEqual(decisions.at(-1),[id,decision]);
    await frame("approval.resolved",{approval_id:id,decision});
    await card.waitFor({state:"hidden"});
  }
  assert.equal(decisions.length,3);
  assert.equal(sent.length,1);
  assert.deepEqual(errors,[]);
  console.log("PASS",android?"Android WebView UA "+width:"Desktop","scroll, both pickers, auto, extend, stop");
  await page.close();
}
(async()=>{
  const browser=await chromium.launch();
  try {await check(browser,false);await check(browser,true);await check(browser,true,740,360);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
