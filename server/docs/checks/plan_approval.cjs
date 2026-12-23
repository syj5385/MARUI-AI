const {chromium}=require('playwright');
const assert=require('node:assert/strict');
// From server/, run with Playwright on NODE_PATH. LIVE=1 checks deployed assets.
// Chat requests and preview content are mocked. No user session or device is needed.
const sid="sess_"+"1".repeat(32), tid="turn_"+"2".repeat(32);
const base="/v1/sessions/"+sid+"/turns/"+tid+"/artifacts/";
const session={session_id:sid,name:'계획 확인',status:'active',model:'test',backend:'codex'};
const turnPath=base.split('/artifacts')[0];
const child="turn_"+"3".repeat(32);
const endpoint="/v1/sessions/"+sid+"/turns/"+child+"/approvals/pkg";
const turn={turn_id:tid,session_id:sid,status:"completed",created_at:new Date().toISOString(),
 input:{content:"웹 검색 도구 설치"},message:{content:"계획 실행 중"},reports:[{active:true,current:"이전 보고"}],
 plan:{phase:"executing",revision:2,step_statuses:["running"],total_steps:1,deliveries:[],approvals:[]}};
(async()=>{
 const b=await chromium.launch();
 try {
 for(const instant of [true,false]) for(const [width,height,android] of [[390,844,true],[740,360,true],[1280,850,false]]){
  session.instant=instant;
  turn.plan.phase="executing";
  turn.plan.approvals=[{approval_turn:{session_id:sid,turn_id:child},
    approvals:[{id:"pkg",title:"도구 패키지 일괄 설치",details:"pip · ddgs",single_use:true,packages:true,scope:"general_other"}]}];
  const page=await b.newPage({viewport:{width,height},ignoreHTTPSErrors:true,hasTouch:android,isMobile:android,...(android?{userAgent:'Mozilla/5.0 (Linux; Android 15; wv) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36 MaruiAndroid/2.13 MaruiAndroidFileDownloads MaruiAndroidArtifactImages'}:{})});
  page.setDefaultTimeout(5000);
  const errors=[], writes=[];
  page.on("pageerror",e=>errors.push(e.message));
  if(!process.env.LIVE)for(const name of ["app.js","schedules.js","style.css","index.html"])await page.route(name==="index.html"?"**/conversions*":"**/conversions/"+name+"*",route=>route.fulfill({path:"app/chat_web/"+name}));
  await page.route('**/v1/**',async route=>{
    const req=route.request(),u=new URL(req.url()),path=u.pathname;
    if(req.method()!=="GET" && path!=="/v1/sessions/instant") writes.push(path);
    if(path===endpoint){
      assert.deepEqual(req.postDataJSON(),{decision:instant?"deny":"allow"});
      turn.plan.approvals=[];
      return route.fulfill({json:{ok:true}});
    }
    if(path===turnPath+"/progress")return route.fulfill({contentType:"text/event-stream",body:""});
    let json={data:[],sessions:[],services:[],settings:{}};
    if(path==='/v1/capabilities')json={agent_backends:['codex']};
    if(path==='/v1/sessions')json={data:[session],next_offset:null};
    if(path.endsWith(sid))json=session;
    if(path.endsWith('/history'))json={data:[turn],next_offset:null};
    if(path===turnPath)json=turn;
    if(path===turnPath+'/events')return route.fulfill({contentType:'text/event-stream',body:'id: 1\nevent: turn.started\ndata: {}\n\nid: 2\nevent: turn.progress\ndata: {"stage":"preview"}\n\nid: 3\nevent: turn.completed\ndata: {}\n\n'});
    return route.fulfill({json});
  });

  await page.goto("https://localhost:5447/conversions?session="+sid);
  await page.waitForFunction(s=>selected?.session_id===s,sid);
  const approve=page.getByRole("button",{name:"전체 설치 승인",exact:true});
  await approve.waitFor().catch(async e=>{console.log(errors, await page.locator('#messages').innerText());throw e});
  assert.equal(await page.locator(".turn-approvals button").filter({hasText:"자동 승인"}).count(),0);
  assert.match(await page.locator(".turn-approvals").innerText(),/ddgs/);
  assert.match(await page.locator(".turn-progress").innerText(),/승인 대기 중/);
  assert.match(await page.locator(".turn-progress").innerText(),/5분/);
  assert.equal(writes.length,0);
  const button=instant?page.getByRole("button",{name:"거절",exact:true}):approve;
  if(android)await button.tap();else {await button.focus();await button.press("Enter");}
  await approve.waitFor({state:"hidden",timeout:12000});
  assert.deepEqual(writes,[endpoint]);
  assert(!/승인 대기/.test(await page.locator(".turn-progress").innerText()));
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  assert.deepEqual(errors,[]);
  console.log("PASS",instant?"Instant":"general",width,height,"Plan package card and decision");
  await page.close();
 }
 } finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
