// From server/, NODE_PATH points at Playwright. LIVE=1 uses the deployed static files.
// Only fixture history is read, no real user sessions or messages are accessed.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");

async function check(browser,width,height) {
  const mobile=width<900;
  const page=await browser.newPage({ignoreHTTPSErrors:true,serviceWorkers:"block",
    viewport:{width,height},isMobile:mobile,hasTouch:mobile,
    ...(mobile ? {userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.13 MaruiAndroidRunnerFiles MaruiAndroidArtifactImages MaruiAndroidYouTube MaruiAndroidSkillImport MaruiAndroidFileDownloads MaruiAndroidNotifications MaruiAndroidThemeBars"} : {})});
  page.setDefaultTimeout(6000);
  const session={session_id:"sess_"+"1".repeat(32), name:"Instant",instant:true,status:"active",backend:"codex",model:"test"};
  const other={...session,session_id:"sess_"+"2".repeat(32),instant:false,name:"일반 대화"};
  const errors=[],cursors=[];
  let block, release;
  const pause=()=>{block=new Promise(r=>{release=r;});};
  const turn=n=>({turn_id:"turn_"+n, input:{content:"질문 "+n},message:{content:"기록 "+n},status:"completed"});
  let fail=true,short=false;
  page.on("pageerror",e=>errors.push(e.message));
  if(!process.env.LIVE)for (const file of ["app.js","index.html","style.css"]) {
    await page.route(file==="index.html"?"**/conversions*":"**/conversions/"+file+"*",route=>route.fulfill({path:"app/chat_web/"+file}));
  }
  await page.route("**/v1/**",async route=>{
    const url=new URL(route.request().url()), path=url.pathname;
    let json={data:[],services:[],settings:{},next_offset:null};
    if(path==="/v1/capabilities")json={agent_backends:["codex"]};
    if(path==="/v1/models")json.data=[{id:"test",name:"test",default:true}];
    if(path==="/v1/sessions")json.data=[session,other];
    if(path.endsWith("/instant")||path.endsWith(session.session_id))json=session;
    if(path.endsWith(other.session_id))json=other;
    if(path.endsWith(other.session_id+"/history")){
      assert.equal(url.searchParams.get("limit"),"100");
      assert(!url.searchParams.has("before"));
      json.data=[turn(1000)];
    }
    if(path.endsWith(session.session_id+"/history")){
      assert.equal(url.searchParams.get("limit"),"30");
      const cursor=Number(url.searchParams.get("before"));
      cursors.push(cursor);
      if(cursor===61)await block;
      if(cursor===31 && fail){fail=false;return route.fulfill({status:503,json:{error:{code:"offline"}}});}
      if(short){
        const initial=cursor===Number.MAX_SAFE_INTEGER;
        json.data=initial?[{...turn(31),input:null}]:Array.from({length:30},(_,i)=>turn(i+1));
        json.before=initial?31:null;
        return route.fulfill({json});
      }
      const start=Math.min(91,cursor)-30;
      json.data=Array.from({length:30},(_,i)=>turn(start+i));
      json.before=start>1?start:null;
    }
    await route.fulfill({json});
  });
  await page.addInitScript(()=>{window.prompt=(name,value)=>name==="marui-system-mode"?"light":value;});
  const history=page.locator("#history"),retry=page.locator("#instant-retry");
  const top=()=>history.evaluate(h=>{h.scrollTop=0;});
  const rows=page.locator("#messages .message.user");
  const pos=n=>page.locator('#messages .message.user[data-turn-id="turn_'+n+'"]').evaluate(el=>el.getBoundingClientRect().top);
  const paint=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
  try{
    pause();
    await page.goto("https://localhost:5447/conversions?session="+session.session_id);
    await page.getByText("기록 90",{exact:true}).waitFor();
    await paint();
    assert.equal(await rows.count(),30);
    assert.equal(await retry.isVisible(),false);
    assert.equal(await page.getByText("이전 대화 보기",{exact:true}).count(),0);
    assert.deepEqual(cursors,[Number.MAX_SAFE_INTEGER]);
    assert(await history.evaluate(h=>h.scrollTop>500));
    const request=page.waitForRequest(r=>r.url().endsWith("before=61"));
    if (mobile) {
      await history.evaluate(h=>{h.scrollTop=32;});
      await paint();
      const cdp=await page.context().newCDPSession(page);
      const touch=(type,y)=>cdp.send("Input.dispatchTouchEvent",{type,touchPoints:y?[{x:150,y}]:[]});
      await touch("touchStart",100);
      await touch("touchMove",135);
      await touch("touchMove",198);
      // End the drag at rest, so momentum does not move the measured row.
      await page.waitForFunction(()=>document.getElementById("history").scrollTop<=1);
      await page.waitForTimeout(180);
      await touch("touchEnd");
    } else {
      await history.focus();
      await page.keyboard.press("Home");
    }
    await request;
    await history.evaluate(h=>{h.scrollTop=150;});
    await paint();
    await top();
    await paint();
    await history.evaluate(h=>{h.scrollTop=60;});
    await paint();
    const anchor=await pos(61);
    if(process.env.TRACE)console.log("before",anchor,await history.evaluate(h=>[h.scrollTop,h.scrollHeight,h.clientHeight,followLatest]));
    release();
    await page.getByText("기록 31",{exact:true}).waitFor();
    await paint();
    if(process.env.TRACE)console.log("after",await pos(61),await history.evaluate(h=>[h.scrollTop,h.scrollHeight,h.clientHeight,followLatest]));
    assert(Math.abs(await pos(61)-anchor)<2, "anchor moved");
    assert.equal(await rows.count(),60);
    assert.deepEqual(cursors,[Number.MAX_SAFE_INTEGER,61]);
    await top();
    await retry.waitFor();
    await history.evaluate(h=>{h.scrollTop=150;});
    await paint();
    await top();
    await paint();
    assert.equal(cursors.length,3);
    assert.equal(await rows.count(),60);
    const oldTop=await pos(31);
    if (mobile) await retry.tap(); else await retry.press("Enter");
    await page.getByText("기록 1",{exact:true}).waitFor();
    await paint();
    assert(Math.abs(await pos(31)-oldTop)<2,"anchor moved on retry");
    assert(!await retry.isVisible());
    assert.deepEqual(await rows.evaluateAll(r=>r.map(e=>e.dataset.turnId)), Array.from({length:90},(_,i)=>"turn_"+(i+1)));
    await top();
    await paint();
    assert.deepEqual(cursors,[Number.MAX_SAFE_INTEGER,61,31,31]);
    pause();
    await page.evaluate(id=>openSession(id),session.session_id);
    await paint();
    const late=page.waitForRequest(r=>r.url().endsWith("before=61"));
    await top();await late;
    await page.evaluate(id=>openSession(id),other.session_id);
    release();
    await page.getByText("기록 1000",{exact:true}).waitFor();
    await paint();
    assert.equal(await rows.count(),1);
    assert(!await retry.isVisible());
    short=true;
    await page.evaluate(id=>openSession(id),session.session_id);
    await paint();
    // With a landscape composer even one reply can exceed the available height.
    if (height < 500 && await rows.count() === 0 && await history.evaluate(h=>h.scrollHeight>h.clientHeight)) await top();
    await page.getByText("기록 1",{exact:true}).waitFor();
    await paint();
    assert.equal(await page.locator("#messages .message.assistant").count(),31);
    assert.deepEqual(cursors.slice(-2),[Number.MAX_SAFE_INTEGER,31]);
    assert.deepEqual(errors,[]);
    console.log("PASS",width,height,"30+30+30, stable anchor, single fetch, retry, end, stale response, general");
  } finally {release();await page.close();}
}

(async()=>{
  const browser=await chromium.launch();
  try {for(const [w,h] of [[1280,860],[390,844],[740,360]])await check(browser,w,h);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
