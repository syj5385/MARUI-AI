const {chromium}=require('playwright');
const assert=require('node:assert/strict');
// From server/, run with Playwright on NODE_PATH. LIVE=1 checks deployed assets.
// Chat requests and preview content are mocked. No user session or device is needed.
const [policy,layout]=JSON.parse(require('node:child_process').execFileSync(
 process.env.PYTHON || '.venv/bin/python', ['-B','-c',
 'from app.reply_views import HTML_POLICY,PREVIEW_LAYOUT;import json;print(json.dumps([HTML_POLICY,PREVIEW_LAYOUT.decode()]))'],
 {encoding:'utf8'}));
const sid="sess_"+"1".repeat(32), tid="turn_"+"2".repeat(32);
const base="/v1/sessions/"+sid+"/turns/"+tid+"/artifacts/";
const session={session_id:sid,name:'카드 확인',status:'active',model:'test',backend:'codex'};
const card=(w,i)=>({name:"날씨 정보 "+i+".html",preview_width:w,kind:"file",preview:"ui",url:base+i});
const turnPath=base.split('/artifacts')[0];
const turn={turn_id:tid,session_id:sid,status:'completed',created_at:'2026-12-18T00:00:00Z',completed_at:'2026-12-18T00:01:00Z',
 input:{content:"요청"},message:{content:"카드를 띄웠습니다.",attachments:[card('medium',0)]}};
(async()=>{
 const b=await chromium.launch();
 try {
 for(const [width,height,android] of [[390,844,true],[740,360,true],[1280,850,false]]){
  const page=await b.newPage({viewport:{width,height},ignoreHTTPSErrors:true,hasTouch:android,isMobile:android,...(android?{userAgent:'Mozilla/5.0 (Linux; Android 15; wv) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36 MaruiAndroid/2.12 MaruiAndroidFileDownloads MaruiAndroidArtifactImages'}:{})});
  page.setDefaultTimeout(5000);
  const errors=[], writes=[];
  page.on("pageerror",e=>errors.push(e.message));
  let loads=0, controls=0, release, restored=false;
  const delayed=new Promise(r=>release=r);
  if(!process.env.LIVE)for(const name of ["app.js","schedules.js","style.css","index.html"])await page.route(name==="index.html"?"**/conversions*":"**/conversions/"+name+"*",route=>route.fulfill({path:"app/chat_web/"+name}));
  await page.route('**/v1/**',async route=>{
    const req=route.request(),u=new URL(req.url()),path=u.pathname;
    if(req.method()!=="GET" && path!=="/v1/sessions/instant") writes.push(path);
    if(path.startsWith(base)&&u.searchParams.has("preview")){
      loads++;
      if(loads===1)await delayed;
      if(loads===2)return route.fulfill({status:503,contentType:'text/html',body:"error"});
      return route.fulfill({contentType:'text/html',body:'<p id="ok">ready</p><input id="entry">'+layout,headers:{"Content-Security-Policy":policy}});
    }
    let json={data:[],sessions:[],services:[],settings:{}};
    if(path===base+"2/controls"){
      if(++controls===1)return route.fulfill({status:503,json:{error:{code:"test"}}});
      return route.fulfill({json:{actions:[],stream:{tool_id:"test",label:"연결"}}});
    }
    if(path==='/v1/capabilities')json={agent_backends:['codex']};
    if(path==='/v1/sessions')json={data:[session],next_offset:null};
    if(path.endsWith(sid))json=session;
    if(path.endsWith('/history'))json={data:restored?[turn]:[],next_offset:null};
    if(path===turnPath)json=turn;
    if(path===turnPath+'/events')return route.fulfill({contentType:'text/event-stream',body:'id: 1\nevent: turn.started\ndata: {}\n\nid: 2\nevent: turn.progress\ndata: {"stage":"preview"}\n\nid: 3\nevent: turn.completed\ndata: {}\n\n'});
    return route.fulfill({json});
  });
  await page.goto("https://localhost:5447/conversions?session="+sid);
  await page.waitForFunction(s=>selected?.session_id===s,sid);
  await page.evaluate(([s,t])=>startBackgroundTurn(s,t,"running",{content:"요청"}),[sid,tid]);
  const article=page.locator('#messages article.assistant:has(iframe)').first();
  const content=article.locator('.content'),summary=article.locator('.work-result');
  async function gated(){
    await article.locator('.preview-loading').waitFor();
    assert.equal(await content.isVisible(),false);
    assert.equal(await summary.isVisible(),false);
    assert.equal(await article.locator('.message-copy').isVisible(),false);
  }
  await gated();
  release();
  await content.waitFor();
  await summary.waitFor();
  assert.equal(await content.innerText(),turn.message.content);
  assert.equal(await article.locator(".answer-card").count(),0);
  assert.match(await summary.innerText(),/완료/);
  await article.frameLocator("iframe").locator("#entry").fill("유지");
  await article.locator(".card-files-toggle").click();
  assert.equal(await article.frameLocator("iframe").locator("#entry").inputValue(),"유지");
  assert.equal(loads,1);
  restored=true;
  await page.reload({waitUntil:"domcontentloaded"});
  await gated();
  const retry=article.locator('.preview-retry');
  await retry.waitFor({timeout:20000});
  await gated();
  await retry.focus();
  await retry.press("Enter");
  await content.waitFor();
  await summary.waitFor();
  assert.equal(loads,3);
  await page.evaluate(file=>{
    const el=appendMessage("assistant","실시간 영상");
    el.parentElement.id="native-test";
    appendDownloads(el.parentElement,[file]);
  },{...card("wide",2),name:"stream.marui.json",preview:"interactive",preview_has_html:false,tool_stream:true});
  const native=page.locator("#native-test");
  await native.locator(".preview-retry").waitFor();
  assert.equal(await native.locator(".content").isVisible(),false);
  await native.locator(".preview-retry").click();
  await native.locator(".content").waitFor();
  await native.locator(".tool-player").waitFor();
  assert.equal(controls,2);
  assert.deepEqual(writes,[]);
  assert.deepEqual(errors,[]);
  console.log("PASS",width,height,"delayed preview, restore, 503, retry, no writes");
  await page.close();
 }
 } finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
