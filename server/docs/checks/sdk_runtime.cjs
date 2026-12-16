// Run on the production UI fragments with synthetic API data.
const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright');
const read=n=>fs.readFileSync('app/'+n,'utf8'),chat=read('chat_web/app.js'),keys=read('key_web/app.js');
const section=(s,a,b)=>s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  for(const [width,height] of [[360,740],[740,360],[1200,800]]){
   const page=await browser.newPage({viewport:{width,height}});
   const errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   page.setDefaultTimeout(4000);
   await page.setContent('<main id="library-body"></main>'+read("key_web/index.html").match(/<dialog id="sdk-dialog"[\s\S]*?<\/dialog>/)[0]);
   for(const file of ["key_web/style.css","chat_web/style.css"])await page.addStyleTag({content:read(file)});
   await page.addScriptTag({content:read("key_web/actions.js")});
   await page.addScriptTag({content:[
     'const el=id=>document.getElementById(id),libraryGeneration=1,describe=e=>e.message;',
     'const item={name:"gateway.fixture",state:"deployed",kind:"extension",transport:"none",enabled:false,digest:"f".repeat(64),contract:"Sample",references:["demo"],packages:["b".repeat(64)]};',
     'let calls=0;async function api(url,method){if(method==="PUT"){calls++;return {enabled:true};} if(url.endsWith("/sdk"))return {items:[item]}; if(url.endsWith("/packages"))return {items:[{digest:"b".repeat(64),name:"sample",version:"1.0",reason:"demo",source:"https://example.invalid",tests:"ok"}]};return {requests:[],connections:[]};}',
     section(chat,"function node(tag","function sessionAge("),
     section(chat,"function sdkLibraryPanel","async function loadToolLibrary"),
     section(keys,"function message(","function renderMarkdownPreview"),
     section(keys,"async function showSdk(","\n}")+"\n}",
     'el("library-body").append(sdkLibraryPanel(1));'
   ].join("\n")});
   assert.deepEqual(errors,[]);
   await page.locator(".sdk-library > summary").click();
   await page.locator(".sdk-library .library-group summary").first().click();
   await page.getByRole("button",{name:"이 키에서 사용 허용"}).focus();
   await page.keyboard.press("Enter");
   await page.getByRole("button",{name:"이 키에서 사용 중지"}).waitFor();
   assert.equal(await page.evaluate(()=>calls),1);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await page.evaluate(()=>showSdk({purpose:"fixture",owner_id:"demo"}));
   await page.locator("#sdk-dialog details summary").first().click();
   await page.getByRole("button",{name:"패키지 승인"}).waitFor();
   assert(await page.evaluate(()=>{
     const dialog=document.getElementById("sdk-dialog"),area=dialog.querySelector(".decision-body");
     area.scrollTop=area.scrollHeight;
     const footer=dialog.querySelector(".decision-actions").getBoundingClientRect();
     return area.scrollWidth<=area.clientWidth+1 && footer.bottom<=innerHeight+1 &&
       !dialog.querySelector('[value="bearer"]') && area.getBoundingClientRect().bottom<=footer.top+1;
   }));
   assert.deepEqual(errors,[]);
   await page.evaluate(()=>el("sdk-dialog").close());
   // Real browser JPEG decoding, simulated frame endpoint, no camera or credentials.
   await page.addScriptTag({content:[
     section(chat,"function cardButton(","function approveCard("),
     section(chat,"async function watchToolMedia(","function approvalCard("),
     "const liveHost=document.createElement('div');document.body.append(liveHost);",
     "const probe=document.createElement('canvas');probe.width=640;probe.height=360;",
     "const jpeg=probe.toDataURL('image/jpeg').split(',')[1];let stopped=false,posts=[];",
     "api=async(url,method)=>{if(method==='POST'){posts.push(url);stopped=true;return {}};return stopped?{active:false}:{active:true,job:'fixture',frame:jpeg}};",
     "const path='/v1/sessions/fixture/turns/test';void watchToolMedia(path,liveHost);void watchToolMedia(path,liveHost);"
   ].join("\n")});
   await page.waitForFunction(()=>liveHost.querySelector("img")?.naturalWidth===640);
   assert(await page.evaluate(()=>liveHost.querySelectorAll("img").length===1 &&
     liveHost.querySelector("img").getBoundingClientRect().right<=innerWidth+1 && !posts.length));
   await page.getByRole("button",{name:"미리보기 종료",exact:true}).click();
   await page.waitForFunction(()=>!liveHost.dataset.watching && !liveHost.children.length);
   assert.deepEqual(await page.evaluate(()=>posts),["/v1/sessions/fixture/tool-jobs/fixture/cancel"]);
   assert.deepEqual(errors,[]);
   await page.close();
   console.log(width,height,"passed");
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
