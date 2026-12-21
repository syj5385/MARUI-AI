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
  const fmt=instant?"Instant":"general";
  const tool={name:"기기 상태",category:"공용 도구",version:"b".repeat(64),tool_id:"skill."+"a".repeat(64),
    channel:instant?"instant":"general",operations:[],schema:{type:"object"},packages:[],check:"verified"};
  const saved=[];
  await page.route('**/v1/**',async route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    let json={data:[],sessions:[],services:[],settings:{}};
    if(path==='/v1/capabilities')json={agent_backends:['codex']};
    if(path==='/v1/sessions')json={data:[session],next_offset:null};
    if(path.endsWith(sid))json=session;
    if(path.endsWith('/history'))json={data:[],next_offset:null};
    if(path.endsWith('/automation/overview'))json={sessions:[session],services:[],data:[],settings:{}};
    if(path.includes('/automation/tools/'))json={data:[tool]};
    if(path.endsWith('/schedules') && req.method()==="POST")saved.push(req.postDataJSON());
    return route.fulfill({json});
  });
  await page.goto("https://localhost:5447/conversions?session="+sid);
  await page.waitForFunction(id=>selected?.session_id===id,sid);
  const editor=page.locator("#schedule-editor");
  const pick=async(id,text)=>{
    await page.locator("#"+id+"-trigger").click();
    await page.locator("#"+id+"-list [role=option]").getByText(text,{exact:true}).or(page.locator("#"+id+"-list [role=option]").filter({hasText:text})).first().click();
  };
  async function open(){
    await page.evaluate(()=>document.getElementById("new-schedule").click());
    await editor.waitFor();
    await editor.locator('[name=title]').fill("일정 확인");
    await pick("schedule-kind","도구 직접 실행");
    await editor.locator("#direct-choices button").first().click();
  }
  const submit=editor.locator('button[type=submit]');
  await open();
  assert(!await editor.locator('[name=review]').isChecked());
  await submit.click();
  await editor.waitFor({state:"hidden"});
  assert(!saved[0].tool.review);
  assert.equal(await editor.locator("#direct-approval,[name=hours]").count(),0);
  assert(!("approval" in saved[0].tool || "hours" in saved[0].tool));
  assert(!("delivery" in saved[0].tool || "recipient" in saved[0].tool));
  assert.equal(await editor.locator("#direct-delivery,#direct-recipient").count(),0);
  assert.equal(await editor.getByText("결과는 Instant의 예약 실행 카드로 받습니다.").count(),1);
  await open();
  await editor.locator('[name=review]').check();
  await editor.locator('[name=clock]').check();
  await editor.locator("#review-edit").click();
  await page.locator("#fullscreen-editor-text").fill("상태를 확인한 후 필요한 경우 후속 실행");
  await page.locator("#fullscreen-editor-done").click();
  await editor.locator("#review-tools summary").click();
  await editor.locator("#review-add").click();
  await page.locator("#fullscreen-editor-text").fill('{"n":4}');
  await page.locator("#fullscreen-editor-done").click();
  await pick("schedule-repeat","간격 반복");
  await editor.locator("[name=interval_minutes]").fill("90");
  assert(await editor.evaluate(el=>el.scrollWidth<=el.clientWidth+1 && el.querySelector(".decision-body").scrollWidth<=el.querySelector(".decision-body").clientWidth+2));
  if(android)await submit.tap();else {await submit.focus();await submit.press("Enter");}
  await editor.waitFor({state:"hidden"});
  assert.equal(saved.length,2);
  assert(!("approval" in saved[1].tool || "hours" in saved[1].tool));
  assert.equal(saved[1].interval_minutes,90);
  assert.equal(saved[1].tool.review.steps[0].arguments.n,4);
  assert(saved[1].tool.clock && saved[1].tool.review.goal.includes("상태"));
  assert.deepEqual(errors,[]);
  console.log("PASS",fmt,width,height,"default, review, steps, interval, submit");
  await page.close();
 }
 } finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
