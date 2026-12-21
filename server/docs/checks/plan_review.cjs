const {chromium}=require('playwright');
const assert=require('node:assert/strict');
// From server/, run with Playwright on NODE_PATH. LIVE=1 checks deployed assets.
// Chat requests and preview content are mocked. No user session or device is needed.
const sid="sess_"+"1".repeat(32), tid="turn_"+"2".repeat(32);
const base="/v1/sessions/"+sid+"/turns/"+tid+"/artifacts/";
const session={session_id:sid,name:'계획 확인',status:'active',model:'test',backend:'codex'};
const turnPath=base.split('/artifacts')[0];
const turn={turn_id:tid,session_id:sid,status:'completed',created_at:'2026-12-18T00:00:00Z',completed_at:'2026-12-18T00:01:00Z',
 input:{content:"요청"},message:{content:"계획 변경 · 자료 확인"},plan:{phase:"approval",revision:2,
 amendment:true,approvals:[],deliveries:[],step_statuses:["completed"],changes:[{action:"revise",step:2,reason:"자료 확인"}]}};
(async()=>{
 const b=await chromium.launch();
 try {
 for(const instant of [true,false]) for(const [width,height,android] of [[390,844,true],[740,360,true],[1280,850,false]]){
  session.instant=instant;
  const page=await b.newPage({viewport:{width,height},ignoreHTTPSErrors:true,hasTouch:android,isMobile:android,...(android?{userAgent:'Mozilla/5.0 (Linux; Android 15; wv) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36 MaruiAndroid/2.12 MaruiAndroidFileDownloads MaruiAndroidArtifactImages'}:{})});
  page.setDefaultTimeout(5000);
  const errors=[], writes=[];
  page.on("pageerror",e=>errors.push(e.message));
  if(!process.env.LIVE)for(const name of ["app.js","schedules.js","style.css","index.html"])await page.route(name==="index.html"?"**/conversions*":"**/conversions/"+name+"*",route=>route.fulfill({path:"app/chat_web/"+name}));
  await page.route('**/v1/**',async route=>{
    const req=route.request(),u=new URL(req.url()),path=u.pathname;
    if(req.method()!=="GET" && path!=="/v1/sessions/instant") writes.push(path);
    if(path===turnPath+"/plan"){
      assert.equal(req.postDataJSON().revision,2);
      assert.equal(req.postDataJSON().action,"approve");
      turn.plan.phase="done";turn.plan.step_statuses=["completed","completed"];
      return route.fulfill({json:turn});
    }
    let json={data:[],sessions:[],services:[],settings:{}};
    if(path==='/v1/capabilities')json={agent_backends:['codex']};
    if(path==='/v1/sessions')json={data:[session],next_offset:null};
    if(path.endsWith(sid))json=session;
    if(path.endsWith('/history'))json={data:[turn],next_offset:null};
    if(path===turnPath)json=turn;
    if(path===turnPath+'/events')return route.fulfill({contentType:'text/event-stream',body:'id: 1\nevent: turn.started\ndata: {}\n\nid: 2\nevent: turn.progress\ndata: {"stage":"preview"}\n\nid: 3\nevent: turn.completed\ndata: {}\n\n'});
    return route.fulfill({json});
  });
  turn.plan.phase="approval";turn.plan.step_statuses=["completed"];
  await page.goto("https://localhost:5447/conversions?session="+sid);
  await page.waitForFunction(s=>selected?.session_id===s,sid);
  const approve=page.getByRole("button",{name:"변경 승인",exact:true});
  await approve.waitFor().catch(async e=>{console.log(errors, await page.locator('#messages').innerText());throw e});
  assert.equal(await page.locator(".plan-actions button").count(),2);
  if(android)await approve.tap();else {await approve.focus();await approve.press("Enter");}
  const history=page.locator(".plan-changes");
  await history.waitFor({timeout:15000});
  await history.locator("summary").click();
  assert.match(await history.innerText(),/자료 확인/);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.reload();
  await history.waitFor();
  assert.deepEqual(writes,[turnPath+"/plan"]);
  assert.deepEqual(errors,[]);
  console.log("PASS",instant?"Instant":"general",width,height,"revision, approval, history");
  await page.close();
 }
 } finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
