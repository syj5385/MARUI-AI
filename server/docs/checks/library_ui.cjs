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

  await page.route("**/v1/**",route=>{
    const req=route.request(),url=new URL(req.url()),path=url.pathname,params=url.searchParams;
    calls.push(req.method()+" "+path+url.search);
    let json={data:[],services:[],settings:{}};
    if(path==="/v1/capabilities")json={agent_backends:["codex"]};
    if(path==="/v1/models")json.data=[{id:"test0",name:"모델",default:true}];
    if(path==="/v1/sessions")json={data:[session],next_offset:null};
    if(path.endsWith("/instant")||path.endsWith(instant.session_id))json=instant;
    if(path==="/v1/tool-library")json=report;
    if(path.endsWith("/rules")){
      const payload=req.postDataJSON();
      Object.assign(config.rules,payload.edits);
      if(payload.retries!=null)config.retries=payload.retries;
      json=config;
    }
    if(path.endsWith("/first-use")){report.first_use=req.postDataJSON();json={first_use:report.first_use};}
    if(path.endsWith("/diagnostics")){
      if(req.method()==="POST")diagnosed=req.postDataJSON();
      json={items:[{tool_id:"t",status:"passed",version:"abc"}],running:false};
    }
    if(path.endsWith("/shares"))json={items:[{name:"공유 항목",approved:true,version:"abc"}]};
    if(path.endsWith("/packages"))json={items:[{digest:"b".repeat(64),name:"demo",version:"1"}]};
    if(path.endsWith("/proposals"))json={proposals:[{name:"새 도구",status:"installed",channel:"general"}]};
    if(path.startsWith("/v1/tool-library/")&&path.endsWith("/history"))json={current:"abc",items:[]};
    if(path.endsWith("/source"))json={state:"state",version:"abc",files:[{path:"main.py",content:"print(1)"}]};
    if(path.endsWith("/tool-library/sessions"))json=req.method()==="POST"?
       {status:"installed",linked_channels:["instant","general"],version:"abc",tool_id:"x"}:
       {items:[{session_id:session.session_id,tool_id:"x",title:"현재 대화",channel:"general",mode:"always",name:"세션 도구 예시",description:"설명",version:"abc",duplicates:[]}]};
    return route.fulfill({json});
  });
  const config={revision:1,retries:3,rules:{t:{links:["general","instant"],timeout:123,key:"on_demand",services:{rid:"always"}}}};
  const t={id:"t",name:"카메라 상태 조회",kind:"script",version:"abc",source:"집",general_allowed:true,configurable:true,
    description:"카메라 확인",operations:["gateway.network"],stats:{recent:[],calls:2,last:"2026-01-21"},tokens:300,accounts:{count:1,review:true},
    bindings:[{registration_id:"rid",name:"홈 서비스",matched:true,enabled:true,runner_configured:true,alias:"cam"}],
    check:{status:"verified"},execution:{inherited:"ask",mode:"ask",selected:"inherit"}};
  const report={tools:[t,{...t,id:"u",name:"b".repeat(65),operations:[],accounts:null,bindings:[],source:"계산기"},
    {id:"n",name:"tool_search",kind:"native",management:"자동 제공",bindings:[],version:"xyz"},
    {...t,id:"m",kind:"mcp",name:"문서 읽기",source:"문서",accounts:null,execution:null}],
    configuration:config,issues:[],skill_count:2,services:[{name:"홈 서비스",registration_id:"rid"}],
    optimization:{policy:{}},first_use:["gateway.network"],sdk_choices:["gateway.network","gateway.file.*"]};
  let diagnosed;
  const press=selector=>touch?page.tap(selector):page.click(selector);
  const fit=async()=>{for(const s of ["#library-settings-panel","#library-scroll","#library-body","#library-batch"]){
    if(await page.isVisible(s))assert(await page.locator(s).evaluate(e=>e.scrollWidth<=e.clientWidth+1),s+" overflow "+width);
  }};
  const shot=async name=>{if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+"/"+name+width+".png"})};
  const tab=key=>press("[data-library="+key+"]");
  const cam='[data-id="t"] ';
  page.on("dialog",d=>d.accept());
  await page.goto("https://localhost:5447/conversions");
  await press("#show-sessions");await press("#show-chat-settings");await press("#library-settings-nav");await press("[data-library=list]");
  await page.locator("#library-search").waitFor();
  await shot("list");await fit();
  await press("#library-options summary");
  await press("#library-kind-trigger");await page.keyboard.press("ArrowDown");await page.keyboard.press("Enter");
  await fit();
  await page.selectOption("#library-kind","script",{force:true});
  await page.selectOption("#library-group","source",{force:true});
  assert.equal(await page.locator(".library-entry:visible").count(),2);
  await press("#library-options summary");
  await page.fill("#library-search","cam");
  assert.equal(await page.locator(".library-entry:visible").count(),1);
  await press(cam+".catalog-name");
  await shot("detail");await fit();
  await page.getByRole("button",{name:"사용 설정",exact:true}).click();
  assert.equal(await page.locator(cam+".library-modes select").count(),5);
  for(const label of ["자동 최적화에서 제외","일반 대화에 연결","Instant에 연결","계정 연결 및 사용 승인"])
    assert(await page.locator(cam+".catalog-detail").getByText(label,{exact:true}).isVisible(),label);
  await fit();await shot("settings");
  const timeout=page.locator(cam+'input[type=number]');
  assert.equal(await timeout.inputValue(),"123");
  await timeout.fill("96");await timeout.press("Tab");
  await page.getByText(/저장했습니다. 다음/).waitFor();
  assert.equal(config.rules.t.timeout,96);
  await page.locator(cam+" .catalog-tabs button").filter({hasText:"실행"}).click();
  assert(await page.isVisible(cam+"textarea"));
  await page.locator(cam+" .catalog-tabs button").filter({hasText:"기록"}).click();
  await page.goBack();await page.locator("#library-search").waitFor();
  assert.equal(await page.inputValue("#library-search"),"cam");
  if(touch){
    const button=page.locator(cam+".catalog-name");
    await button.scrollIntoViewIfNeeded();
    const pos=await button.boundingBox();
    const cdp=await page.context().newCDPSession(page);
    await cdp.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:pos.x+20,y:pos.y+14}]});
    await page.locator("#library-menu").waitFor();
    await cdp.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    await cdp.detach();
  }else await page.click(cam+".catalog-name",{button:"right"});
  await page.locator("#library-menu-list").getByText("소스 보기").click();
  await page.locator("#library-source pre").waitFor();await press("#library-source-close");
  await press("#library-select");await press(cam+".catalog-name");await fit();await shot("batch");
  await Promise.all([page.waitForResponse(r=>r.url().endsWith("/diagnostics")&&r.request().method()==="GET"),
    page.locator("#library-batch").getByText("검증").click()]);
  assert.deepEqual(diagnosed,{targets:[{tool_id:"t",version:"abc"}]});
  await page.selectOption("#library-many","always",{force:true});
  await page.locator("#library-batch").getByText("선택 적용").click();
  await page.locator("#library-batch small").getByText(/저장/).waitFor();
  assert.equal(config.rules.t.key,"always");assert.equal(config.rules.t.services.rid,"always");
  assert.equal(config.rules.t.timeout,96);
  await press(cam+".catalog-name");
  await Promise.all([page.waitForResponse(r=>r.url().endsWith("/rules")),
    page.locator("#library-batch").getByText("모두 비활성화").click()]);
  assert.equal(config.rules.t.services.rid,"disabled");
  assert.deepEqual(config.rules.t.links,["general","instant"]);
  assert.equal(config.rules.u,undefined);
  await tab("defaults");
  await page.selectOption("#library-attempts","2",{force:true});
  await page.locator("#library-defaults small").getByText(/저장했습니다/).waitFor();
  assert.equal(config.retries,2);
  await press("#library-defaults summary");await page.getByLabel("gateway.file.*",{exact:true}).check();
  await page.waitForFunction(()=>document.querySelector("#library-defaults details")?.open&&
    document.querySelectorAll("#library-defaults input:checked").length===2);
  assert.deepEqual(report.first_use,["gateway.network","gateway.file.*"]);
  await fit();await shot("defaults");
  await tab("health");await press("#library-optimization summary");
  assert.equal(await page.locator("#library-optimization input").count(),7);
  await fit();await shot("health");
  await tab("installs");await page.getByText(/새 도구 · 설치 완료/).waitFor();
  await press(".sdk-library summary");await page.getByText(/demo 1/).waitFor();
  await tab("shares");await page.getByText("가져오기 및 검토").waitFor();
  await tab("sessions");await page.getByText("소스 확인 및 라이브러리 등록").click();
  await press("#library-promote");await page.getByText(/등록 완료 · Instant/).waitFor();
  await fit();assert.deepEqual(errors,[]);
  await page.close();console.log("PASS",width,height);
}
(async()=>{
  const browser=await chromium.launch();
  try{for(const size of [[1280,850],[390,844],[320,640],[740,360],[641,840],[640,840],[820,980]])await check(browser,...size)}
  finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
