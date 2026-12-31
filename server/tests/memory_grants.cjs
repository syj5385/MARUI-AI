// No live services. Exercise the actual administrator panel at narrow and wide widths.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function check(browser,width,height) {
  const page=await browser.newPage({viewport:{width,height},serviceWorkers:"block"});
  page.setDefaultTimeout(4500);
  const state={revision:0,grants:[],skills:[{skill_id:"s",stamp:"abcd123456",name:"모의 스킬"}],tools:[{tool_id:"demo",version:"0123456789",name:"기록 · 운동",
    operations:["gateway.memory.read","gateway.memory.append","gateway.memory.create","gateway.memory.mkdir","gateway.memory.delete"]}]};
  await page.route("**/*",route=>{
    const url=new URL(route.request().url()).pathname;
    if(url==="/v1/admin/keys")return route.fulfill({json:{data:[{owner_id:"example",purpose:"sample",
      created_at:"2026-12-31T00:00:00Z",enabled:true,backends:["codex"]}]}});
    if(url.endsWith("/memory-grants")){
      if(route.request().method()==="PUT"){
        const body=route.request().postDataJSON();
        assert.equal(body.revision,state.revision++);
        state.grants=body.grants;
        if(body.policy)Object.assign(state.skills[0],body.policy);
      }
      return route.fulfill({json:state});
    }
    if(url.endsWith("/packages"))return route.fulfill({json:{items:[]}});
    const file=url==="/keys"?"key_web/index.html":url.replace("/keys/","key_web/")
      .replace("/conversions/","chat_web/").replace("chat_web/markdown-it.js","chat_web/vendor/markdown-it.js");
    const asset=path.join(__dirname,"../app",file);
    if(/^(chat|key)_web\//.test(file)&&!file.includes("..")&&fs.existsSync(asset)&&fs.statSync(asset).isFile())
      return route.fulfill({path:asset});
    return route.fulfill({status:404});
  });
  await page.goto("http://localhost/keys");
  await page.getByRole("button",{name:"키 도구 연결 관리"}).click();
  await page.locator(".memory-tool summary").first().click();
  await page.getByLabel("스킬 신뢰",{exact:true}).check();
  await page.getByLabel("문서 수정 항상 승인").check();
  await page.getByRole("button",{name:"스킬 신뢰 설정 저장"}).click();
  await page.getByText("스킬 신뢰 설정을 저장했습니다.").waitFor();
  assert.ok(state.skills[0].trusted && state.skills[0].update && !state.skills[0].delete);
  const group=page.locator(".memory-tool summary").last();
  await group.click();
  await page.getByLabel("기억문서 경로").fill("meetings/");
  await page.getByLabel("폴더 생성",{exact:true}).check();
  await page.getByRole("button",{name:"기억문서 권한 저장"}).click();
  await page.getByText("기억문서 권한을 저장했습니다.").waitFor();
  assert.equal(state.grants[0].path,"meetings/");
  assert.deepEqual(state.grants[0].operations,["gateway.memory.mkdir"]);
  await group.click();
  assert.ok(await page.locator("#sdk-dialog .decision-body").evaluate(n=>n.scrollWidth<=n.clientWidth+1));
  await page.getByRole("button",{name:"기억문서 권한 해제"}).click();
  await page.waitForFunction(()=>document.querySelectorAll(".memory-path input[aria-label]").length===1);
  assert.equal(state.grants.length,0);
  await page.locator("#sdk-done").click();
  await page.close();
}

(async()=>{
  const browser=await chromium.launch();
  try {for(const [w,h] of [[360,720],[720,360],[1280,800]])await check(browser,w,h);}
  finally {await browser.close();}
})();
