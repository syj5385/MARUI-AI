// From server/ with Playwright on NODE_PATH. LIVE=1 checks deployed assets with mocked APIs.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
async function check(browser,width,height) {
  const touch=width<1000,narrow=width<=640;
  const page=await browser.newPage({viewport:{width,height},ignoreHTTPSErrors:true,serviceWorkers:"block",
    ...(touch?{isMobile:true,hasTouch:true,userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.12 MaruiAndroidFileDownloads"}:{})});
  page.setDefaultTimeout(4500);
  const errors=[],calls=[];
  page.on("pageerror",e=>{errors.push(e.message);console.log(e.message)});
  if (!process.env.LIVE) await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/,route=>{
    const path=new URL(route.request().url()).pathname;
    const dir=path.startsWith("/keys/")?"key_web":"chat_web";
    const file=path==="/conversions"?"index.html":path.split("/").pop();
    return route.fulfill({path:"app/"+dir+"/"+(file==="markdown-it.js"?"vendor/":"")+file});
  });
  const session={session_id:"sess_"+"1".repeat(32),name:"테스트",status:"active",backend:"codex",model:"test0"};
  const instant={...session,session_id:"sess_"+"2".repeat(32),instant:true};
  let offline=false;
  const sdk = JSON.parse(require("node:child_process").execFileSync(".venv/bin/python",["-c",
    "from app.sdk_catalog import items;import json;print(json.dumps(list(items(['gateway.file.*','gateway.network']))))"]));
  const fields=[{id:"password",label:"비밀번호",kind:"password",purpose:"로그인"}];
  const posts=[],state={
      tools:[{id:"t",name:"현관",target:"장치",version:"abc",scopes:[{id:"chat",name:"일반 및 Instant"},{id:"service:home",name:"홈 서비스"}],fields}],
      items:[{id:"i",label:"테스트 계정",category:"일반",last_use:1740000000,fields},{id:"p",label:"필드 연결",category:"일반",fields:[{...fields[0],id:"pin"}]}],
      links:[{tool_id:"t",item:"i",target:"카메라",scope:"chat",mode:"ask",revision:"link"},
        {tool_id:"t",item:"i",target:"현관문",scope:"chat",mode:"auto",revision:"second"},
        {tool_id:"gone",item:"i",target:"지난 세션",scope:"chat",mode:"auto",review:true,revision:"expired"}],
      schedules:[{title:"아침 예약",item:"i",tool_id:"t",target:"카메라",blocked:1}],revision:"v"
    };
  await page.route("**/v1/**",route=>{
    const req=route.request(),url=new URL(req.url()),path=url.pathname;
    calls.push(req.method()+" "+path+url.search);
    let json={data:[],services:[],settings:{}};
    if(path==="/v1/capabilities")json={agent_backends:["codex"]};
    if(path==="/v1/models")json.data=[{id:"test0",name:"모델",default:true}];
    if(path==="/v1/sessions")json={data:[session],next_offset:null};
    if(path.endsWith("/instant")||path.endsWith(instant.session_id))json=instant;
    if(path==="/v1/tool-library")json={tools:[{id:"t",kind:"native",name:"test",version:"abcd",bindings:[]}],configuration:{retries:1},optimization:{policy:{}},issues:[],skill_count:2};
    if(path.endsWith("/diagnostics"))json={items:[{tool_id:"t",status:"declared",version:"abcd"}],running:false};
    if(path.endsWith("/shares"))json={items:[]};
    if(path.endsWith("/sdk")){
      if(offline)return route.fulfill({status:503,json:{error:{code:"isolation_unavailable"}}});
      json={items:[...sdk,{kind:"other",name:"not-a-builtin"}]};
    }
    if(path.endsWith("/packages"))json={items:[{digest:"a".repeat(64),name:"demo",version:"1"}]};
    if(path.endsWith("/vault")){
      if(req.method()==="POST"){
        const edit=req.postDataJSON();
        posts.push(edit);
        if(edit.action==="create")state.items.push({id:"new",label:edit.label,category:edit.category,fields:edit.fields});
        return route.fulfill({json:{ok:true}});
      }
      json=state;
    }
    return route.fulfill({json});
  });
  const press=selector=>touch?page.tap(selector):page.click(selector);
  const fit=async s=>assert(await page.locator(s).evaluate(e=>e.scrollWidth<=e.clientWidth+1),s+" overflow "+width);
  const shot=async name=>{if(process.env.SHOTS && [390,1280,320,740,641,820].includes(width))await page.screenshot({path:process.env.SHOTS+"/"+name+width+".png"})};
  const menu=async()=>{if(narrow)await press("#chat-settings-back")};
  await page.goto("https://localhost:5447/conversions");
  await press("#show-sessions");await press("#show-chat-settings");await press("#library-settings-nav");await press("[data-library=list]");
  await page.locator("#library-search").waitFor();
  await fit("#library-settings-panel");
  assert.deepEqual(await page.locator(".session-settings-nav h3").allTextContents(),
    ["세션 관리","화면","Tool 및 Secret","실행환경 관리"]);
  assert.deepEqual(await page.locator('[aria-labelledby="settings-group-tools"] button').allTextContents(),
    ["도구 관리","스킬 관리","Secret 및 Key","Gateway SDK"]);
  assert(!await page.locator("#library-body").getByText(/비밀값 보관함|공통 SDK 목록|내장 SDK/).count());
  await press("[data-library=installs]");
  await press(".sdk-library summary");await page.getByText(/demo 1/).waitFor();
  assert(!calls.some(x=>x.endsWith("/vault")||x.endsWith("/sdk")));
  await menu();await shot("menu");await press("#vault-settings-nav");
  const vaultTab=async tab=>{
    if(narrow && await page.locator("#vault-content").isVisible())await press("#chat-settings-back");
    await press('[data-vault="'+tab+'"]');
    await page.locator("#vault-body h3").waitFor();
  };
  assert.deepEqual(await page.locator("#vault-tabs button").allTextContents(),
    ["비밀값 목록","도구 연결 관리","사용 현황"]);
  await shot("vaultmenu");
  if(narrow)await vaultTab("items");
  const vault=page.locator("#vault-body"), dialog=page.locator("#vault-dialog");
  const alias=vault.getByText("테스트 계정",{exact:true});
  await alias.waitFor();
  await fit("#vault-settings-panel");await shot("vault");
  const search=page.getByLabel("계정 검색 · 별칭 또는 카테고리");
  await search.fill("other");assert(!await alias.isVisible());
  await search.fill("테스트");
  await press('[aria-label="테스트 계정 상세 정보 및 수정"]');
  const secret=page.locator("#vault-dialog input[type=password]");
  assert(!(await dialog.innerText()).includes("지난 세션"));
  assert.equal(await secret.inputValue(),"");await secret.fill("test-only");
  await page.goBack();await dialog.waitFor({state:"hidden"});
  assert.equal(await secret.count(),0);
  await press('[aria-label="비밀값 신규 등록"]');
  await fit("#vault-form-body");await shot("create");
  await dialog.getByLabel("계정 별칭").fill("독립 등록");
  await press('[aria-label="사용자 이름 필드 삭제"]');
  await press('[aria-label="필드 추가"]');
  assert.equal(await secret.count(),2);
  await dialog.getByLabel("필드 ID").last().fill("custompass");
  await secret.first().fill("synthetic");
  await secret.last().fill("test-only");
  if(width===390){
    await page.setViewportSize({width:844,height:390});
    await page.locator("#vault-tabs").waitFor();
    await page.setViewportSize({width,height});
    await page.locator("#vault-tabs").waitFor({state:"hidden"});
    assert.equal(await secret.first().inputValue(),"synthetic");
  }
  await page.locator("#vault-form-body").evaluate(e=>e.scrollTop=e.scrollHeight);
  assert(await page.locator("#vault-form-body").evaluate(e=>e.getBoundingClientRect().bottom<=e.nextElementSibling.getBoundingClientRect().top+1));
  await press("#vault-submit");
  await dialog.waitFor({state:"hidden"});
  await vault.getByText("독립 등록",{exact:true}).waitFor();
  assert.equal(posts[0].action,"create");
  assert.equal(posts[0].tool_id,undefined);
  assert.equal(posts[0].values.custompass,"test-only");
  assert.equal(await secret.count(),0);
  await vaultTab("links");await shot("links");
  await press('[aria-label="신규 연결"]');await press("#vault-form .settings-nav-item");
  await dialog.getByLabel(/대상 ID/).fill("기기2");
  async function choose(index,name) {
    await dialog.locator(".dropdown-trigger").nth(index).click();
    await dialog.getByRole("option",{name,exact:true}).click();
  }
  await choose(1,"필드 연결");
  await press("#vault-submit");assert(await dialog.isVisible());
  await choose(2,"비밀번호 · pin");
  await fit("#vault-form-body");await shot("link");
  await press("#vault-submit");await dialog.waitFor({state:"hidden"});
  assert.deepEqual(posts.at(-1).mapping,{password:"pin"});
  assert(!posts.at(-1).values);
  const checks=vault.locator('input[type=checkbox]');
  const action=name=>page.locator("#vault-actions").getByRole("button",{name,exact:true});
  const change=action("승인 방식 변경"), detach=action("연결 해제");
  await checks.last().check();
  assert(await change.isDisabled() && await detach.isEnabled());
  await fit("#vault-actions");await shot("expired");
  await checks.last().uncheck();
  await checks.nth(1).check();
  await vault.locator('input[type=checkbox]').first().check();
  await change.click();
  await choose(0,"조건부 승인");
  await dialog.getByLabel("허용할 값").fill("status");
  await choose(1,"일반");await fit("#vault-form-body");await shot("policy");
  await press("#vault-submit");await dialog.waitFor({state:"hidden"});
  assert.equal(posts.at(-1).action,"policy");
  assert.deepEqual(posts.at(-1).conditions,{field:"action",equals:"status",channel:"general"});
  assert.deepEqual(posts.at(-1).links.sort(),["link","second"]);
  const pencil=vault.locator("button[aria-label$='연결 정보 수정']").first();
  await pencil.click();
  await dialog.getByText("사용 승인 정책",{exact:true}).waitFor();
  await choose(2,"자동 승인");
  await press("#vault-submit");await dialog.waitFor({state:"hidden"});
  assert.equal(posts.at(-1).action,"policy");
  assert.equal(posts.at(-1).mode,"auto");
  assert.deepEqual(posts.at(-1).links,["link"]);
  await pencil.click();
  await dialog.getByLabel(/대상 ID/).fill("새 현관");
  await choose(0,"홈 서비스");
  await dialog.getByText(/기존 예약 보류/).waitFor();
  await choose(2,"자동 승인");
  await fit("#vault-form-body");await shot("edit");
  await press("#vault-submit");await dialog.waitFor({state:"hidden"});
  const update=posts.at(-1);
  assert.equal(update.edit_link,"link");
  assert.equal(update.action,"bind");
  assert.equal(update.mode,"auto");
  assert.equal(update.scope,"service:home");
  assert.equal(update.target,"새 현관");
  assert.equal(update.item,"i");
  await vaultTab("usage");
  await vault.getByText("아침 예약").waitFor();
  assert((await vault.innerText()).includes("계정 연결 필요"));
  await fit("#vault-body");await shot("usage");
  await vaultTab("links");
  await vault.locator('input[type=checkbox]').first().check();
  await checks.last().check();
  await detach.click();await press("#vault-cancel");
  assert.equal(posts.length,5);
  await detach.click();await press("#vault-submit");await dialog.waitFor({state:"hidden"});
  assert.equal(posts.at(-1).action,"detach");
  assert.deepEqual(posts.at(-1).links.sort(),["expired","link"]);
  await menu();await press("#chat-settings-back");
  await page.locator(".session-settings-nav").waitFor();
  await press("#sdk-settings-nav");
  const rows=page.locator("#sdk-list [data-sdk]");
  await rows.first().waitFor();
  assert.deepEqual(await rows.allTextContents(),sdk.map(i=>i.name));
  await fit("#sdk-list");await shot("sdk");
  const network='[data-sdk="gateway.network"]';
  if(touch)await press(network);else await page.locator(network).press("Enter");
  const caption=page.locator("#sdk-detail caption");
  assert.equal(await caption.textContent(),"gateway.network");
  const table=page.locator("#sdk-detail table");
  assert((await table.innerText()).includes("이 키의 확인 대상입니다."));
  assert((await table.innerText()).includes("LAN"));
  for(const selector of ["#sdk-detail","#sdk-settings-panel","#sdk-detail table"])await fit(selector);
  assert(await table.evaluate(t=>t.querySelector("th").offsetWidth < t.offsetWidth*.4));
  await shot("detail");
  await page.locator("#sdk-detail tr:last-child").scrollIntoViewIfNeeded();
  await fit("#sdk-detail");
  if(narrow){
    if(width===390){
      await page.setViewportSize({width:840,height:390});
      await rows.first().waitFor();
      await page.setViewportSize({width,height});
      await rows.first().waitFor({state:"hidden"});
      assert.equal(await caption.textContent(),"gateway.network");
    }
    await page.goBack();await rows.first().waitFor();
  }
  await press('[data-sdk="gateway.state.history"]');
  assert((await table.innerText()).includes("6개"));
  assert((await table.innerText()).includes("이 SDK만으로는"));
  if(narrow)await press("#chat-settings-back");
  await press('[data-sdk="gateway.sqlite.delete"]');
  assert((await table.innerText()).includes("영구 삭제"));
  await fit("#sdk-detail");
  if(narrow)await press("#chat-settings-back");
  await press("#chat-settings-back");
  await page.locator(".session-settings-nav").waitFor();
  offline=true;await press("#sdk-settings-nav");
  const retry=page.getByRole("button",{name:"다시 시도",exact:true});
  await retry.waitFor();offline=false;await retry.click();await rows.first().waitFor();
  await page.goBack();await page.locator(".session-settings-nav").waitFor();
  await press("#vault-settings-nav");await vaultTab("links");
  await pencil.click();
  await fit("#vault-form-body");
  await press("#vault-cancel");
  await press("#close-chat-settings");await page.waitForFunction(()=>!history.state?.modal);
  assert.equal(await secret.count(),0);
  assert(!calls.some(x=>x.includes(" /v1/tool-library/")&&!x.endsWith("/vault")&&!x.startsWith("GET ")));
  assert.deepEqual(errors,[]);
  console.log("PASS",width,height);
  await page.close();
}
(async()=>{
  const browser=await chromium.launch();
  try{for(const size of [[390,844],[1280,850],[320,640],[740,360],[641,840],[640,840]])await check(browser,...size)}
  finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
