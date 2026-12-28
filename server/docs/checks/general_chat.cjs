// Run from server/ with Playwright on NODE_PATH. All requests stay local.
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

async function check(browser, width) {
  const page = await browser.newPage({viewport:{width, height:width===740?360:840}, hasTouch:true});
  const errors = [], sent = [];
  const general = {};
  page.setDefaultTimeout(5000);
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url()).pathname;
    const file = url === "/conversions" ? "chat_web/index.html"
      : url.replace("/conversions/", "chat_web/").replace("/keys/", "key_web/")
        .replace("chat_web/markdown-it.js", "chat_web/vendor/markdown-it.js");
    if (/^(chat_web|key_web)\/[\w.-]+(\/[\w.-]+)?$/.test(file) && fs.existsSync("app/"+file))
      return route.fulfill({path:path.resolve("app", file)});
    if (!url.startsWith("/v1/")) return route.fulfill({status:204});
    const req=route.request();
    sent.push([req.method(),url]);
    const s={session_id:"sess_"+"a".repeat(32),name:"이전 대화",status:"active",model:"test",backend:"codex"};
    const settings={enabled:true,chat:true,quiet:false,quiet_start:"23:00",quiet_end:"07:00",exception:true,
      missed:"hour",retries:2,retention:30,push:false,sound:true,preview:false,skip_open:true,failure:true,
      notify_requested:true,notify_schedule:true,notify_tool:true,notify_direct:false,notify_shared:true,notify_approval:true};
    let json={data:[],next_offset:null,services:[],unread:[],jobs:[]};
    if(url.endsWith("/capabilities")) json={agent_backends:["codex"]};
    if(url.endsWith("/models")) json.data=[{id:"test",name:"기본 모델",backend:"codex",default:true,reasoning_efforts:["low","high"]}];
    if(url.endsWith("/latest-general")||url.endsWith(s.session_id)) json=s;
    if(url.endsWith("/sessions")) json.data=[s];
    if(url.endsWith("/history")) json.data=[{turn_id:"turn_1",status:"completed",created_at:new Date().toISOString(),
      input:{content:"질문"},message:{content:"이전 대화의 답변"}}];
    if(url.endsWith("/automation/overview")) json={sessions:[s],data:[],services:[],settings};
    if(url==="/v1/settings/general") {
      if(req.method()==="PUT") Object.assign(general,req.postDataJSON());
      json=general;
    } else if(req.method()==="PUT") {
      assert.equal(url,"/v1/sessions/automation/settings");
      json=req.postDataJSON();
      assert.deepEqual(json,{...settings,notify_direct:true});
    }
    return route.fulfill({json});
  });
  await page.goto("http://localhost/conversions");
  await page.getByText("이전 대화의 답변",{exact:true}).first().waitFor();
  assert(!sent.some(([method])=>method!=="GET"));
  const ui = await page.evaluate(async ()=>{
    renderDetails();
    el("chat-settings").showModal();
    setSettingsView("common");
    renderCommonSettings({});
    return {label:el("info-channel-type").textContent,actions:!el("session-actions").hidden,
      models:el("default-session-model").options.length, tabs:[...el("schedule-tabs").children].map(b=>b.dataset.tab)};
  });
  assert.equal(ui.label,"일반 대화");
  assert(ui.actions && ui.models>0);
  assert.deepEqual(ui.tabs,["list","preferences","runs"]);
  const picker = page.locator("#auxiliary-session-model-trigger");
  await picker.tap();
  await page.keyboard.press("End");
  await page.keyboard.press("Enter");
  await page.waitForFunction(()=>!el("auxiliary-session-reasoning").disabled);
  await page.locator("#auxiliary-session-reasoning").press("End");
  await page.waitForFunction(()=>commonSettingsState.auxiliary_reasoning_effort==="high");
  assert.equal(general.auxiliary_model,"test");
  assert(!general.default_model);
  await page.evaluate(()=>loadCommonSettings());
  assert.equal(await page.locator("#auxiliary-session-reasoning").inputValue(),"2");
  await picker.tap();
  await page.keyboard.press("Home");
  await page.keyboard.press("Enter");
  await page.waitForFunction(()=>!commonSettingsState.auxiliary_model);
  assert.equal(general.auxiliary_reasoning_effort,null);
  await page.evaluate(()=>showChatSettingsPanel("notifications"));
  await page.locator("#schedule-option-notify_direct").check();
  await page.waitForFunction(()=>document.getElementById("schedule-feedback").textContent.includes("저장했습니다"));
  assert.equal(await page.locator('[id*="instant"],[name="proactive"],[name="notify_ai"]').count(),0);
  assert.equal(await page.locator('#general-runner').count(),1);
  await page.evaluate(()=>{el("chat-settings").close();el("open-general").click();});
  await page.waitForFunction(()=>!selected);
  assert(!sent.some(([,url])=>url.includes("/instant")));
  assert.deepEqual(errors,[]);
  await page.close();
  console.log(width,"passed");
}
(async()=>{
  const browser=await chromium.launch();
  try {for(const width of [390,1280,320,740])await check(browser,width);}
  finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
