// Run from server/ with Playwright. LIVE=1 checks deployed assets. All session requests are mocked.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

async function check(browser, width, height, android, settings, large = false) {
  const page = await browser.newPage({
    ignoreHTTPSErrors:true, serviceWorkers:"block", viewport:{width,height},
    ...(android ? {hasTouch:true, isMobile:true,
      userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.15 MaruiAndroidRunnerFiles MaruiAndroidArtifactImages MaruiAndroidYouTube MaruiAndroidSkillImport MaruiAndroidFileDownloads MaruiAndroidNotifications MaruiAndroidThemeBars"} : {})
  });
  page.setDefaultTimeout(5000);
  const errors = [], posts = [];
  page.on("pageerror", e => errors.push(e.message));
  const instant = {session_id:"sess_"+"1".repeat(32),name:"Instant",instant:true,backend:"codex",model:"test",status:"active"};
  const sessions = Array.from({length:42}, (_,i) => ({...instant,session_id:"sess_"+String(200+i).padStart(32,"0"),instant:false,name:"대화 기록 "+(i+1)}));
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
    if(path==="/v1/browser/logout") {
      posts.push(req.method());
      await new Promise(resolve=>setTimeout(resolve,100));
      json={ok:true};
    }
    return route.fulfill({json});
  });
  await page.addInitScript(()=>{
    window.prompt=(name,value)=>name==="marui-system-mode"?"light":value;
  });
  const tap=sel=>android?page.tap(sel):page.click(sel);
  async function fixed(scroll,button,last,required) {
    const info=await page.evaluate(({scroll,button,last})=>{
      const pane=document.querySelector(scroll),btn=document.querySelector(button);
      function position(){
        const r=btn.getBoundingClientRect();
        return [r.x,r.y,r.width,r.height];
      }
      const start=position();
      pane.scrollTop=pane.scrollHeight;
      const end=position(), max=pane.scrollTop;
      const lastBottom=document.querySelector(last).getBoundingClientRect().bottom;
      const fits=pane.getBoundingClientRect().bottom<=end[1]+1 && lastBottom<=end[1]+1;
      const parent=btn.parentElement.getBoundingClientRect();
      const visible=btn.contains(document.elementFromPoint(end[0]+end[2]/2,end[1]+end[3]/2));
      return {start,end,max,fits,visible,parentEnd:parent.bottom,screen:innerHeight,over:btn.parentElement.scrollWidth-btn.parentElement.clientWidth};
    },{scroll,button,last});
    assert.deepEqual(info.start,info.end);
    assert(info.fits && info.visible && info.over<=1 && info.parentEnd<=info.screen+1,JSON.stringify(info));
    if(required) assert(info.max>0);
    assert(info.parentEnd-info.end[1]-info.end[3]<20);
    if(button==="#logout")assert(Math.abs(info.parentEnd-info.screen)<2);
  }
  try {
    await page.goto("https://localhost:5447/conversions");
    await page.waitForFunction(()=>!!selected?.session_id);
    if(large) await page.evaluate(()=>document.documentElement.style.fontSize="22px");
    await tap("#show-sessions");
    await page.waitForSelector("#session-list li:nth-child(42)");
    await page.waitForFunction(()=>document.querySelector("#sidebar").getBoundingClientRect().left>=-0.1);
    const shortcuts = page.locator(".chat-shortcuts button");
    assert.equal(await shortcuts.count(), 2);
    const original = await page.evaluate(()=>window.chatTheme.current());
    for (const theme of ["mono-stone","rosewood-amber"]) {
      await page.evaluate(id=>window.chatTheme.set(id), theme);
      const styles = await shortcuts.evaluateAll(buttons=>buttons.map(button=>{
        const s=getComputedStyle(button);
        const preset=window.chatTheme.presets.find(t=>t.id===document.documentElement.dataset.theme);
        const expected=preset.border.slice(1).match(/../g).map(hex=>parseInt(hex,16)).join(", ");
        return [s.backgroundColor,s.borderTopStyle,s.borderTopWidth,s.borderTopColor==="rgb("+expected+")"];
      }));
      for (const style of styles) assert.deepEqual(style,["rgba(0, 0, 0, 0)","solid","1px",true]);
      if(process.env.SHOTS) await page.locator(".chat-shortcuts").screenshot({path:"../shortcuts-"+theme+"-"+width+".png"});
    }
    for (const id of ["#open-general","#open-instant"]) {
      if (android) await tap(id);
      else {
        const button=page.locator(id);
        await button.hover();
        await page.mouse.down();
        try {
          assert.equal(await button.evaluate(el=>getComputedStyle(el).backgroundColor),"rgba(0, 0, 0, 0)");
        } finally {
          await page.mouse.up();
        }
      }
      await page.waitForFunction(id=>!document.querySelector("#sidebar").classList.contains("open")
        && (id==="#open-general" ? selected===null : selected?.instant),id);
      await tap("#show-sessions");
      await page.waitForFunction(()=>document.querySelector("#sidebar").getBoundingClientRect().left>=-0.1);
    }
    await page.evaluate(id=>window.chatTheme.set(id),original);
    await fixed(".sidebar-scroll","#logout","#service-sessions-title",true);
    const footerHeight = await page.locator(".sidebar-footer").evaluate(el=>el.clientHeight);
    assert(footerHeight < 80, "Footer wrapped at "+width+"px");
    if(process.env.SHOTS) await page.screenshot({path:"../drawer-"+width+".png"});
    if(settings){
      await tap("#show-chat-settings");
      await page.locator("#settings-logout").waitFor();
      await fixed(".settings-menu-scroll","#settings-logout","#tool-runner-settings-nav",height<600);
      if(process.env.SHOTS) await page.screenshot({path:"../settings-"+width+".png"});
    }
    const target=settings?"#settings-logout":"#logout";
    const reload=page.waitForEvent("framenavigated",f=>f===page.mainFrame());
    if(android)await tap(target);else await page.locator(target).press("Enter");
    await reload;
    assert.deepEqual(posts,["POST"]);
    assert.deepEqual(errors,[]);
    console.log("PASS", width,height,settings?"drawer and settings":"drawer",android?"WebView touch":"keyboard",large?"22px":"");
  } finally {await page.close();}
}
(async()=>{
  const browser=await chromium.launch();
  try {
    for(const spec of [[390,844,true,false],[740,360,true,true],[320,520,true,true,true],[1280,820,false,false],[1024,510,false,true]])await check(browser,...spec);
  } finally {await browser.close();}
})().catch(e=>{console.error(e); process.exitCode=1;});
