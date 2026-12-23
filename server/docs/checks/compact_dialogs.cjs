// Run from server/ with Playwright. LIVE=1 checks deployed assets. All session requests are mocked.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

async function check(browser, width, height, android, large = false) {
  const page = await browser.newPage({
    ignoreHTTPSErrors:true, serviceWorkers:"block", viewport:{width,height},
    ...(android ? {hasTouch:true, isMobile:true,
      userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.13 MaruiAndroidRunnerFiles MaruiAndroidArtifactImages MaruiAndroidYouTube MaruiAndroidSkillImport MaruiAndroidFileDownloads MaruiAndroidNotifications MaruiAndroidThemeBars"} : {})
  });
  page.setDefaultTimeout(5000);
  const errors = [], deletes = [];
  page.on("pageerror", e => errors.push(e.message));
  const instant = {session_id:"sess_"+"1".repeat(32),name:"Instant",instant:true,backend:"codex",model:"test",status:"active"};
  const sessions = Array.from({length:42}, (_,i) => ({...instant,session_id:"sess_"+String(200+i).padStart(32,"0"),instant:false,name:"가계부 스킬에 암호화 엑셀 열기 도구 추가 "+(i+1)}));
  if (!process.env.LIVE) {
    for (const file of ["app.js","index.html","style.css"]) {
      await page.route(file === "index.html" ? "**/conversions" : "**/conversions/"+file+"*", route=>route.fulfill({path:"app/chat_web/"+file}));
    }
  }
  await page.route("**/v1/**",async route=>{
    const req=route.request(), path=new URL(req.url()).pathname;
    let json={data:[],services:[],settings:{},next_offset:null};
    if(path==="/v1/capabilities") json={agent_backends:["codex"]};
    if(path==="/v1/models") json.data=[{id:"test",name:"test",default:true}];
    if(path==="/v1/sessions") json.data=sessions;
    if(path==="/v1/sessions/instant" || path.endsWith(instant.session_id)) json=instant;
    if(req.method()==="DELETE") deletes.push(path);
    if(path==="/v1/test-dialog"){
      const info={name:"시험 도구",operations:["read"],account:"긴 설명 ".repeat(800)};
      return route.fulfill({status:409,json:{error:{code:"tool_first_use",message:JSON.stringify(info)}}});
    }
    return route.fulfill({json});
  });
  await page.addInitScript(()=>{
    window.prompt=(name,value)=>name==="marui-system-mode"?"light":value;
  });
  const tap=sel=>android?page.tap(sel):page.click(sel);
  async function measure(selector) {
    const info=await page.locator(selector).evaluate(el=>{
      const r=el.getBoundingClientRect();
      return {x:r.left,y:r.top,w:r.width,h:r.height,overflow:el.scrollWidth-el.clientWidth,
        dx:Math.abs(r.left*2+r.width-innerWidth),dy:Math.abs(r.top*2+r.height-innerHeight)};
    });
    assert(info.x>=15 && info.y>=12 && info.h<=height*.85+1 && info.h>80 &&
      info.overflow<=1 && info.dx<=2 && info.dy<=2, selector+JSON.stringify(info));
    return info;
  }
  try {
    await page.goto("https://localhost:5447/conversions");
    await page.waitForFunction(()=>!!selected?.session_id);
    if(large) await page.evaluate(()=>document.documentElement.style.fontSize="22px");
    await tap("#show-sessions");
    await page.waitForSelector("#session-list li:nth-child(42)");
    await page.waitForFunction(()=>document.querySelector("#sidebar").getBoundingClientRect().left>=-0.1);
    const row="#session-list li:first-child .session-menu ";
    async function action(name){
      await tap(row+"summary");
      await tap(row+'button[aria-label="'+name+'"]');
    }
    await action("삭제");
    const short=await measure("#delete-dialog");
    assert(short.h<=(large?300:215) && short.w<=401, JSON.stringify(short));
    if(process.env.SHOTS)await page.screenshot({path:"../delete-"+width+".png"});
    const scroll=await page.evaluate(()=>{
      document.getElementById("delete-caption").textContent="길이가 긴 대화 이름".repeat(200);
      const body=document.querySelector("#delete-dialog .decision-body");
      const cancel=document.getElementById("cancel-delete");
      const y=cancel.getBoundingClientRect().top;
      body.scrollTop=body.scrollHeight;
      return body.scrollTop>0 && body.getBoundingClientRect().bottom<=y+1 &&
        y===cancel.getBoundingClientRect().top && body.scrollWidth<=body.clientWidth+1 &&
        document.getElementById("delete-caption").getBoundingClientRect().bottom<=y+1;
    });
    assert(scroll);
    await measure("#delete-dialog");
    if(android)await tap("#cancel-delete");else await page.locator("#cancel-delete").press("Enter");
    await action("이름 변경");
    await measure("#rename-dialog");
    await page.fill("#session-name","테스트");
    await tap("#cancel-rename");
    await action("태그");
    await measure("#tag-dialog");
    await tap("#cancel-tag-dialog");
    await tap("#show-chat-settings");
    await measure("#chat-settings");
    await tap("#display-settings-nav");
    await measure("#chat-settings");
    await tap("#close-chat-settings");
    await tap("#show-improvements");
    await measure("#improvements");
    await tap("#improvement-new");
    await measure("#improvement-editor");
    await tap("#improvement-cancel");
    await tap("#improvement-back");
    await page.evaluate(()=>{window.testDecision=api("/v1/test-dialog").catch(error=>error.code);});
    const firstUse='dialog[aria-label="도구 최초 실행 확인"]';
    await page.locator(firstUse).waitFor();
    await measure(firstUse);
    assert(await page.locator(firstUse+" .decision-body").evaluate(el=>el.scrollHeight>el.clientHeight && el.clientHeight>0));
    await tap(firstUse+" .decision-actions button:nth-child(2)");
    assert.equal(await page.evaluate(()=>window.testDecision),"approval_user_denied");
    assert.deepEqual(deletes,[]);
    assert.deepEqual(errors,[]);
    console.log("PASS",width,height,android?"WebView touch":"desktop",short);
  } finally {await page.close();}
}
(async()=>{
  const browser=await chromium.launch();
  try {
    for(const spec of [[390,844,true],[740,360,true],[320,520,true,true],[1280,820,false]])await check(browser,...spec);
  } finally {await browser.close();}
})().catch(e=>{console.error(e); process.exitCode=1;});
