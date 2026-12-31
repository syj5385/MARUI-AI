// Synthetic timeline attachments, draft isolation and input focus. No live requests.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function check(browser, width) {
  const page = await browser.newPage({viewport:{width,height:740},serviceWorkers:"block"});
  page.setDefaultTimeout(4000);
  const requests = [];
  page.on("pageerror", e => console.error(e.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url()).pathname;
    if (url === "/v1/settings/general") return route.fulfill({json:{attachment_limit_mib:5}});
    if (url === "/v1/sessions/demo/chat") {
      requests.push(JSON.parse(route.request().postDataBuffer().toString().split("\n")[0]));
      if (requests.length === 1) return route.fulfill({status:422,json:{error:{code:"test"}}});
      return route.fulfill({json:{turn_id:"reply",intent_parent:"one",status:"completed"}});
    }
    const file = url === "/conversions" ? "chat_web/index.html" : url.replace("/conversions/", "chat_web/")
      .replace("/keys/", "key_web/").replace("chat_web/markdown-it.js", "chat_web/vendor/markdown-it.js");
    const asset = path.join(__dirname,"../app",file);
    if (/^(chat|key)_web\//.test(file) && !file.includes("..") && fs.existsSync(asset) && fs.statSync(asset).isFile())
      return route.fulfill({path:asset});
    if (url.includes("/turns/reply")) return route.fulfill({json:{turn_id:"reply",intent_parent:"one",status:"completed",message:{content:"확인"}}});
    return route.fulfill({status:401,json:{error:{code:"unauthorized"}}});
  });
  await page.goto("http://localhost/conversions");
  await page.locator("#signin").waitFor({state:"visible"});
  await page.evaluate(()=>{
    el("signin").hidden = true;
    el("app").hidden = false;
    selected = {chat_style:"intent",session_id:"demo",backend:"codex",model:"test",status:"active"};
    models = [{id:"test", name:"테스트",backend:"codex",imageInput:true}];
    el("model").add(new Option("테스트","codex:test",true,true));
    attachments = [{name:"main.txt",kind:"text",text:"다른 초안"}];
    intentTimeline.sync();
    renderHistoryPage(["one","two"].map(id=>({turn_id:id,status:"completed",input:{content:id},message:{content:"답변"}})),"demo");
  });
  const rows = page.locator(".intent-reply:visible");
  const one=rows.nth(0), two=rows.nth(1);
  const pick = async (row,name) => {
    await row.locator(".attach-pill").click();
    const photo=name.endsWith(".png");
    const chooser=page.waitForEvent("filechooser");
    await row.getByTitle(photo?"사진 첨부":"파일 첨부").click();
    const buffer=photo ? Buffer.from(await page.evaluate(()=>document.createElement("canvas").toDataURL().split(",")[1]),"base64") : Buffer.from("hello");
    await (await chooser).setFiles({name,mimeType:photo?"image/png":"text/plain",buffer});
    await row.getByLabel(name+" 첨부 해제").waitFor();
  };
  await pick(two,"other.txt");
  await pick(one,"test.txt");
  await pick(one,"photo.png");
  await one.getByLabel("test.txt 첨부 해제").click();
  await one.locator(".send-btn").click();
  await page.waitForFunction(()=>!sending);
  assert.equal(requests[0].intent_parent,"one");
  assert.deepEqual(requests[0].attachments.map(a=>a.name),["photo.png"]);
  assert.equal(await one.locator(".intent-files button").count(),1);
  await one.locator(".send-btn").click();
  await page.waitForFunction(()=>!sending);
  assert.equal(requests.length,2);
  assert.equal(await one.locator(".intent-files button").count(),0);
  assert.equal(await two.locator(".intent-files button").count(),1);
  assert.equal(await page.evaluate(()=>attachments[0].name),"main.txt");
  const input=two.locator("textarea");
  await input.fill("다음 질문 작성 중");
  await input.evaluate(field=>{
    field.setSelectionRange(2,4);
    renderHistoryPage([{turn_id:"latest",intent_parent:"two",status:"completed",message:{content:"새 답변"}}],"demo");
  });
  assert.deepEqual(await input.evaluate(f=>[f===document.activeElement,f.selectionStart,f.selectionEnd]),[true,2,4]);
  await page.close();
}
(async()=>{const browser=await chromium.launch();try{for(const width of [390,1220]) await check(browser,width);}finally{await browser.close();}})();
