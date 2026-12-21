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
const pageContent='<!doctype html><meta charset="utf-8"><style>body{margin:0;padding:16px}input{width:100%}#legacy{font-size:14px}section{padding:1rem 0;border-bottom:1px solid #8883}</style><strong>이번 주 사용 내역</strong><span id="legacy">항목</span><span id="note" style="font-size:12px">설명</span><div style="overflow:auto;max-height:30px"><div style="height:100px">목록</div></div><svg viewBox="0 0 600 300" width="600" height="300"></svg><p><label>항목 <input id="entry"></label></p>'+Array.from({length:16},(_,i)=>'<section>확인 항목 '+(i+1)+'</section>').join('')+'<button onclick="this.textContent=String(+this.textContent+1)" id="last">0</button>'+layout;
(async()=>{
const b=await chromium.launch();
try{
for(const [width,height,android] of [[390,844,true],[740,360,true],[1280,850,false],[320,640,true]]){
 const page=await b.newPage({viewport:{width,height},ignoreHTTPSErrors:true,hasTouch:android,isMobile:android,...(android?{userAgent:'Mozilla/5.0 (Linux; Android 15; wv) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36 MaruiAndroid/2.12 MaruiAndroidFileDownloads MaruiAndroidArtifactImages'}:{})});
 const errors=[];page.on("pageerror",e=>errors.push(e.message));page.setDefaultTimeout(4900);let loads=0;
 if(!process.env.LIVE)for(const name of ["app.js","schedules.js","style.css","index.html"])await page.route(name==="index.html"?"**/conversions*":"**/conversions/"+name+"*",route=>route.fulfill({path:"app/chat_web/"+name}));
 await page.route('**/v1/**',async route=>{
 const u=new URL(route.request().url()),path=u.pathname;
 if(path.startsWith(base)&&u.searchParams.has('preview')){
 if(path.endsWith('/3'))return route.fulfill({contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="1200"><rect width="640" height="1200" fill="blue"/></svg>'});
 if(path.endsWith('/4'))return route.fulfill({status:204});
 if(path.endsWith('/0'))loads++;
 return route.fulfill({contentType:'text/html; charset=utf-8',body:pageContent,headers:{"Content-Security-Policy":policy}});}
 let json={data:[],sessions:[],services:[],settings:{}};
 if(path===base+"5/controls")json={actions:[]};
 if(path==='/v1/capabilities')json={agent_backends:['codex']};
 if(path==='/v1/sessions')json={data:[session],next_offset:null};
 if(path.endsWith(sid))json=session;
 if(path.endsWith('/history'))json={data:[{turn_id:tid,status:'completed',input:{content:'내역 확인'},message:{content:'이번 주 내역입니다.',attachments:[card('medium',0),{kind:'file',name:'결과표.xlsx',url:base+6}]}}],next_offset:null};
 return route.fulfill({json});
 });
 await page.goto("https://localhost:5447/conversions?session="+sid);
 const article=page.locator('#messages article:has(.preview-expand)').first(), expand=article.locator('.preview-expand');
 await expand.waitFor();
 await page.evaluate(files=>{for(const f of files){const a=document.createElement("article");a.className='message assistant';a.id=f.preview_width;appendDownloads(a,[f]);document.querySelector("#messages").append(a);}},[card('small',1),card('wide',2)]);
 const frame=article.frameLocator('iframe');await frame.locator('#entry').fill('보존할 입력');await page.waitForTimeout(200);
 for(const iframe of await page.locator('iframe.reply-preview').all()) {
  await iframe.scrollIntoViewIfNeeded();
  await iframe.contentFrame().locator("#last").waitFor();
  await page.waitForFunction(f=>f.clientHeight>800,await iframe.elementHandle());
  const metrics=await iframe.contentFrame().locator("body").evaluate(body=>{
   const rect=body.querySelector('svg').getBoundingClientRect();
   const inner=body.querySelector("div");
   return {bottom:body.querySelector("#last").getBoundingClientRect().bottom, height:innerHeight,
      overflow:document.documentElement.scrollWidth-innerWidth, inner:inner.scrollHeight-inner.clientHeight,
      ratio:rect.width/rect.height};
  });
  assert(metrics.bottom<=metrics.height+1 && metrics.overflow<=1 && metrics.inner<=1 && Math.abs(metrics.ratio-2)<.05,JSON.stringify(metrics));
 }
 assert(await page.locator(".preview-body").evaluateAll(nodes=>nodes.every(n=>n.scrollHeight<=n.clientHeight+1 && getComputedStyle(n).overflowY==="visible")));
 const sizes=await page.locator('.preview-body').evaluateAll(xs=>xs.map(x=>[x.offsetWidth,x.clientHeight,x.scrollWidth,x.closest('ul').clientWidth]));
 console.log(width,height,sizes);
 assert.equal(sizes.length,3);
 for(const [i,[w,h,scroll,parent]] of sizes.entries()){
  assert(Math.abs(w-parent*.8)<=1);assert(h>height/2);assert(scroll<=w+1);
 }
 // A trailing list margin can collapse through section and body. Check successive
 // frames since a single sample can catch the larger of two alternating heights.
 const wide=page.locator('#wide iframe');
 const chart=wide.contentFrame().locator('body');
 await chart.evaluate(body=>{
   body.style.padding="0";
   for(const el of [...body.children])if(!el.matches('style,script'))el.remove();
   body.insertAdjacentHTML('afterbegin','<section style="padding:0;border:0">'+
     '<canvas width="450" height="300" style="display:block;width:100%"></canvas>'+
     '<ul style="display:grid;margin:1em 0">'+ '<li>항목</li>'.repeat(11) +'</ul></section>'+
     '<section hidden>상세</section>');
 });
 async function stableHeight(){
   await wide.evaluate(f=>f.scrollIntoView());
   const values=await wide.evaluate(async frame=>{
     const heights=[];
     for(let i=0;i<18;i++){
       await new Promise(requestAnimationFrame);
       if(i>=6)heights.push(frame.clientHeight);
     }
     return heights;
   });
   assert.equal(new Set(values).size,1,JSON.stringify(values));
   const bottom=await chart.locator('ul').evaluate(list=>
     list.getBoundingClientRect().bottom+parseFloat(getComputedStyle(list).marginBottom));
   assert(values[0]>=bottom-1,JSON.stringify({values,bottom}));
   return values[0];
 }
 const overview=await stableHeight();
 const toggle=()=>chart.evaluate(body=>body.querySelectorAll('section').forEach(s=>s.hidden=!s.hidden));
 await toggle();
 assert(await stableHeight()<overview/2);
 await toggle();
 assert.equal(await stableHeight(),overview);
 async function openSettingsMenu(){
   await page.locator("#show-chat-settings").click();
   await page.locator("#common-settings-nav").waitFor();
   assert.equal(await page.locator("#chat-settings-title").textContent(),"설정");
   assert.equal(await page.evaluate(()=>history.state?.modal),"chat-settings");
   assert(await page.locator("#chat-settings-back").isHidden());
   const selected=page.locator('.session-settings-nav [aria-current="page"]');
   if(width<=640){
     assert.equal(await selected.count(),0);
     assert.equal(await page.locator("#chat-settings .settings-panel:visible").count(),0);
   }else{
     assert.equal(await selected.getAttribute("id"),"common-settings-nav");
     assert(await page.locator("#common-settings-panel").isVisible());
   }
 }
 // Resize existing cards through the settings UI. Keep the active frame mounted.
 await page.locator("#show-sessions").click();
 await openSettingsMenu();
 const nav=page.locator('[aria-labelledby="settings-group-display"] #conversation-settings-nav');
 if(android) await nav.tap(); else await nav.click();
 const slider=page.getByRole("slider",{name:"대화창 카드 가로 최대 크기 비율",exact:true});
 await slider.waitFor();
 assert.equal(await slider.inputValue(),"80");
 const panel=page.locator("#conversation-settings-panel");
 assert(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
 if(width<=640)assert.equal(await page.locator("#chat-settings-title").textContent(),"채팅창");
 async function checkRatio(ratio){
   assert.equal(await slider.inputValue(),String(ratio));
   assert.equal(await page.locator("#chat-card-width-value").textContent(),ratio+"%");
   const ok=await page.evaluate(r=>{
    const pane=document.querySelector(".card-width-sample");
    return Math.abs(pane.firstElementChild.offsetWidth-pane.clientWidth*r/100)<=1 &&
     [...document.querySelectorAll(".preview-body")].every(el=>Math.abs(el.offsetWidth-el.closest("ul").clientWidth*r/100)<=1);
   },ratio);
   assert(ok, "sample or card width mismatch");
 }
 await checkRatio(80);
 const cardFont=page.getByRole("slider",{name:"카드 글자 크기",exact:true});
 const reset=page.locator("#chat-card-font-reset");
 assert.equal(await cardFont.inputValue(),"16");
 assert(await reset.isDisabled());
 async function checkFont(px, screen) {
   await frame.locator('html[style*="font-size: '+px+'px"]').waitFor({state:'attached'});
   assert.equal(await page.locator("#chat-card-font-value").textContent(),px+" px");
   assert.equal(await page.locator(".card-width-sample span").evaluate(n=>getComputedStyle(n).fontSize),px+"px");
   assert.equal(await page.locator("html").evaluate(n=>getComputedStyle(n).fontSize),screen+"px");
   assert.equal(await frame.locator("body").evaluate(n=>getComputedStyle(n).fontSize),px+"px");
   assert(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
 }
 await cardFont.scrollIntoViewIfNeeded();
 if(android) {
   const area=await cardFont.boundingBox();
   await page.touchscreen.tap(area.x+area.width*.82,area.y+area.height/2);
   assert(+await cardFont.inputValue()>16);
 }
 await cardFont.press("End");await checkFont(24,16);
 assert.deepEqual(await frame.locator("#legacy,#note").evaluateAll(ns=>ns.map(n=>getComputedStyle(n).fontSize)),["21px","18px"]);
 assert.equal(await frame.locator("#entry").inputValue(),"보존할 입력");
 assert.equal(loads,1);
 await cardFont.press("Home");await checkFont(12,16);
 await cardFont.press("ArrowRight");await checkFont(13,16);
 await reset.click();await checkFont(16,16);
 assert.equal(await page.evaluate(()=>localStorage.getItem("marui-chat-card-font")),null);
 await slider.scrollIntoViewIfNeeded();
 if(process.env.CARD_SCREENSHOT)await page.screenshot({path:process.env.CARD_SCREENSHOT+"-"+width+".png"});
 if(android){
   const track=await slider.boundingBox();
   await page.touchscreen.tap(track.x+track.width*.35,track.y+track.height/2);
   assert(+await slider.inputValue()<80);
 }
 await slider.press("Home");await checkRatio(40);
 await slider.press("End");await checkRatio(100);
 await slider.fill("80");await slider.press("ArrowRight");await checkRatio(81);
 if(width<=640){
   await page.locator("#chat-settings-back").click();
   await nav.waitFor();
 }else{
   await page.locator("#theme-settings-nav").click();
   assert(await panel.isHidden());
   await nav.click();
   await checkRatio(81);
 }
 await page.locator("#close-chat-settings").click();
 await page.waitForFunction(()=>!history.state?.modal);
 assert.equal(await frame.locator("#entry").inputValue(),"보존할 입력");
 await article.locator(".card-files-toggle").click();assert(await article.locator('.attachment-link').first().isVisible());
 await expand.scrollIntoViewIfNeeded();
 const previous=await page.locator('#history').evaluate(e=>e.scrollTop);
 for(const method of ['button','history','escape']){
  if(android)await expand.tap();else{await expand.focus();await expand.press("Enter");}
  const full=page.locator(".preview-viewer.is-full");await full.waitFor();
  const box=await full.boundingBox(),back=full.getByRole('button',{name:"대화로 돌아가기"});
  const pos=await back.boundingBox();
  assert(box.width>=width-1&&box.height>=height-1&&pos.x<12&&pos.y<12,JSON.stringify({box,pos}));
  assert.equal(await frame.locator('#entry').inputValue(),'보존할 입력');
  if(method==='button'){await frame.locator('#last').click();assert.equal(await frame.locator('#last').textContent(),'1');await back.click();}
  if(method==='history')await page.goBack();
  if(method==='escape'){await back.focus();await page.keyboard.press("Escape");}
  await full.waitFor({state:'detached'});await page.waitForTimeout(150);
  assert.equal(await frame.locator('#entry').inputValue(),'보존할 입력');
  assert.equal(await frame.locator('#last').textContent(),'1');
  assert.equal(loads,1);assert(await article.locator('.attachment-link').first().isVisible());
  const y=await page.locator('#history').evaluate(e=>e.scrollTop);
  assert(Math.abs(y-previous)<3,JSON.stringify({y,previous}));
  assert(await page.evaluate(()=>modalHistoryStack.length===0));
 }
 await page.evaluate(prefix=>{
  for(const [i,type] of [[3,"image"],[4,"video"],[5,"interactive"]]){
   const a=document.createElement("article");a.className='message assistant';a.id=type;
   appendDownloads(a,[{kind:'file',preview:type,preview_width:"wide",name:type+'.sample',url:prefix+i,preview_has_html:false}]);
   document.querySelector("#messages").append(a);
  }
 },base);
 for(const type of ["image","video","interactive"]){
  const sample=page.locator("#messages #"+type);
  const size=await sample.locator(".preview-body").boundingBox();
  const parent=await sample.locator(".message-downloads").evaluate(e=>e.clientWidth);
  assert(Math.abs(size.width-parent*.81)<=1,JSON.stringify({type,size}));
  if(type==="image"){
    const image=sample.locator("img");
    await image.scrollIntoViewIfNeeded();
    await image.evaluate(el=>el.decode());
    const box=await image.boundingBox();
    assert(Math.abs(box.height-box.width*1200/640)<2);
  }
  const view=sample.locator(".preview-viewer");
  if(type==='interactive'){
   await sample.locator("summary").click();
   const log=sample.locator(".interactive-result");
   await log.evaluate(e=>{e.textContent="result".repeat(1000)});
   assert(await log.evaluate(e=>e.clientHeight>500 && e.scrollHeight<=e.clientHeight+1 && e.scrollWidth<=e.clientWidth+1));
  }
  await view.evaluate(v=>{window.originalNode=v.querySelector('img,video,details')});
  await sample.locator(".preview-expand").click();
  await sample.locator(".is-full").waitFor();
  if(type==='interactive' && width===390){
    await page.setViewportSize({width:844,height:390});
    assert.equal(Math.round((await view.boundingBox()).width),844);
    await page.setViewportSize({width,height});
  }
  await page.goBack();await sample.locator(".is-full").waitFor({state:"detached"});
  assert(await view.evaluate(v=>window.originalNode===v.querySelector('img,video,details')));
  if(type==='interactive')assert(await sample.locator("details").evaluate(d=>d.open));
 }
 // Moving the thumb must not resize the page or any existing card until release.
 await page.locator("#show-sessions").click();
 await openSettingsMenu();
 const display=page.locator('[aria-labelledby="settings-group-display"]').getByRole("button",{name:"일반 옵션"});
 if(android) await display.tap(); else await display.click();
 if(width<=640)assert.equal(await page.locator("#chat-settings-title").textContent(),"일반 옵션");
 assert.equal(await page.locator('#common-settings-panel #font-size').count(),0);
 const font=page.getByRole('slider',{name:'화면 글자 크기',exact:true});
 assert.equal(await font.inputValue(),"16");
 const cardRoot=frame.locator("html");
 await cardRoot.evaluate(()=>{window.themeChanges=0;window.addEventListener("marui-theme-change",()=>window.themeChanges++);});
 const settings=()=>page.evaluate(()=>[document.documentElement.style.fontSize,
   document.documentElement.style.getPropertyValue("--reading-height"),localStorage.getItem("marui-font")]);
 const before=await settings();
 await font.scrollIntoViewIfNeeded();
 const track=await font.boundingBox();
 const touch=android && await page.context().newCDPSession(page);
 async function drag(type,ratio){
   const x=track.x+track.width*ratio,y=track.y+track.height/2;
   if(touch)await touch.send("Input.dispatchTouchEvent",{type,touchPoints:type==="touchEnd"?[]:[{x,y}]});
   else if(type==="touchEnd")await page.mouse.up();
   else {
     await page.mouse.move(x,y);
     if(type==="touchStart")await page.mouse.down();
   }
 }
 await drag("touchStart",.25);
 for(const position of [.5,.75,.99]){
   await drag("touchMove",position);
   const value=await font.inputValue();
   assert(+value>16);
   assert.equal(await page.locator("#font-value").textContent(),value+" px");
   assert.deepEqual(await settings(),before);
   assert.equal(await cardRoot.evaluate(()=>window.themeChanges),0);
 }
 await drag("touchEnd",.99);
 await frame.locator('html[style*="font-size: 22px"]').waitFor({state:'attached'});
 const [applied,lineHeight,saved]=await settings();
 assert.equal(applied,"22px");
 assert.notEqual(lineHeight,before[1]);
 assert.equal(saved,"22");
 assert.deepEqual(await cardRoot.evaluate(el=>[el.style.fontSize,window.themeChanges]),["22px",1]);
 assert.equal(await frame.locator("#entry").inputValue(),"보존할 입력");
 assert(await page.locator("#display-settings-panel").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
 if(process.env.FONT_SCREENSHOT)await page.screenshot({path:process.env.FONT_SCREENSHOT+"-"+width+".png"});
 await font.press("ArrowLeft");
 assert.equal((await settings())[0],"21px");
 await page.reload();
 await expand.waitFor();
 assert.equal(await page.locator('#font-size').inputValue(),'21');
 assert.equal(await page.locator('html').evaluate(el=>el.style.fontSize),'21px');
 assert.equal(await page.locator('#chat-card-width').inputValue(),'81');
 assert(await article.locator('.preview-body').evaluate(el=>Math.abs(el.offsetWidth-el.closest('ul').clientWidth*.81)<=1));
 assert.equal(await page.locator("#chat-card-font").inputValue(),"21");
 await frame.locator("#entry").fill("크기 유지");
 await page.locator("#show-sessions").click();
 await openSettingsMenu();
 await nav.click();
 await cardFont.fill("18");await checkFont(18,21);
 assert.equal(await page.evaluate(()=>localStorage.getItem("marui-chat-card-font")),"18");
 await page.locator("#close-chat-settings").click();
 await page.waitForFunction(()=>!history.state?.modal);
 await expand.click();
 await article.locator(".preview-viewer.is-full").waitFor();
 assert.equal(await frame.locator("#entry").inputValue(),"크기 유지");
 assert.equal(await frame.locator("body").evaluate(n=>getComputedStyle(n).fontSize),"18px");
 await page.goBack();
 await page.reload();
 await expand.waitFor();
 await checkFont(18,21);
 await page.locator("#show-sessions").click();await openSettingsMenu();
 await display.click();await font.press("ArrowLeft");await checkFont(18,20);
 if(width<=640)await page.locator("#chat-settings-back").click();
 await nav.click();await reset.click();await checkFont(20,20);
 assert.equal(await frame.locator("#legacy").evaluate(n=>getComputedStyle(n).fontSize),"14px");
 assert.deepEqual(errors,[]);console.log('PASS',width,android);await page.close();
}
}finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
