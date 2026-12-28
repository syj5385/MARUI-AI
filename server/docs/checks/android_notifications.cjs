// Run from server/ with Playwright. No Gateway credentials or writes.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch();
  try {
    for (const [width,height,android] of [[1280,850,false],[390,844,true],[740,360,true],[320,640,false],[641,800,true]]) {
      const page = await browser.newPage({viewport:{width,height}, ignoreHTTPSErrors:true,
        serviceWorkers:"block", hasTouch:android, isMobile:android,
        ...(android?{userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.16 MaruiAndroidNotifications"}:{})});
      page.setDefaultTimeout(6000);
      const errors=[], writes=[], schedules=[];
      page.on("pageerror",e=>errors.push(e.message));
      const session={session_id:"sess_"+"1".repeat(32),name:"최근 대화",status:"active",model:"test",backend:"codex"};
      const settings={enabled:true,chat:true,quiet:false,quiet_start:"23:00",quiet_end:"07:00",exception:true,
        missed:"hour",retries:2,retention:30,push:false,sound:true,preview:false,skip_open:true,failure:true,
        notify_requested:true,notify_schedule:true,notify_tool:true,notify_direct:false,notify_shared:true,notify_approval:true};
      const original={...settings};
      if (!process.env.LIVE) {
        await page.route(/\/(conversions|keys)(\/[^?]*)?(\?.*)?$/, route=>{
          const path=new URL(route.request().url()).pathname;
          const dir=path.startsWith("/keys/")?"key_web":"chat_web";
          const file=path==="/conversions"?"index.html":path.split("/").pop();
          return route.fulfill({path:"app/"+dir+"/"+(file==="markdown-it.js"?"vendor/":"")+file});
        });
      }
      await page.route("**/v1/**", route=>{
        const req=route.request(),url=new URL(req.url()),path=url.pathname;
        let json={data:[],next_offset:null,services:[],settings:{}};
        if(path==="/v1/capabilities")json={agent_backends:["codex"]};
        if(path==="/v1/models")json.data=[{id:"test",name:"test",default:true}];
        if(path.endsWith("/latest-general")||path.endsWith(session.session_id))json=session;
        if(path.endsWith("/automation/overview"))json={sessions:[session],data:[],services:[],settings};
        if(path.endsWith("/automation/settings") && req.method()==="PUT"){
          json=req.postDataJSON();
          writes.push({json,keep:url.searchParams.get("keep_web_push")});
          Object.assign(settings,json);
        }
        if (path.endsWith("/schedules") && req.method()==="POST") schedules.push(req.postDataJSON());
        return route.fulfill({json});
      });
      await page.goto("https://localhost:5447/conversions");
      await page.waitForFunction(()=>!!selected?.session_id);
      for (const item of ["#show-sessions","#show-chat-settings","#notifications-settings-nav"])
        await page.locator(item).click();
      const direct=page.locator("#schedule-option-notify_direct");
      await direct.waitFor();
      assert.equal(await page.locator("#notifications-settings-nav").getAttribute("aria-current"),"page");
      assert.equal(await page.locator("#notifications-settings-panel #schedule-option-retries").count(),0);
      assert.equal(await page.locator("#notifications-settings-panel #schedule-option-quiet_start").count(),1);
      assert.equal(await page.locator("#schedule-tabs").isVisible(),false);
      if(width<=640)assert.equal(await page.locator("#chat-settings-title").textContent(),"알림 설정");
      const panel=page.locator("#notifications-settings-panel");
      assert.deepEqual(await panel.locator("h3").allTextContents(),
        ["알림 수신","Android 알림 종류","소리와 미리보기","알림 조건","방해 금지"]);
      const title=panel.locator(".notification-group").filter({hasText:"Android 알림 종류"});
      assert.equal(await title.locator("input[type=checkbox]").count(),6);
      assert.equal(await page.locator('[data-tab="ai"],#schedule-option-notify_ai').count(),0);
      assert.equal(await panel.locator("#schedule-option-push").count(),android?0:1);
      const quiet=panel.locator("#schedule-option-quiet");
      const details=panel.locator("#notification-quiet-details");
      assert(!await details.isVisible());
      await quiet.check();
      await details.waitFor();
      const start=panel.locator("#schedule-option-quiet_start");
      const exception=panel.locator("#schedule-option-exception");
      await start.fill("22:30");
      await exception.uncheck();
      await quiet.uncheck();
      assert(!await details.isVisible());
      await quiet.check();
      assert.equal(await start.inputValue(),"22:30");
      assert(!await exception.isChecked());
      assert(await panel.locator("#schedule-option-skip_open").isChecked());
      assert(await details.getByText(/그대로 적용됩니다/).isVisible());
      const fits = async () => {
        const box = await page.locator("#schedule-body").evaluate(e=>{
          e.scrollTop=e.scrollHeight;
          const b=e.getBoundingClientRect(),save=document.getElementById('schedule-save').getBoundingClientRect();
          return [e.scrollWidth-e.clientWidth,b.bottom-save.top,save.bottom-innerHeight,e.lastChild.lastChild.getBoundingClientRect().bottom-b.bottom];
        });
        assert(box.every(value=>value<=2),JSON.stringify({width,box}));
      };
      if(width===320) await page.evaluate(()=>document.documentElement.style.fontSize="20px");
      if(width===740) await page.evaluate(()=>window.chatTheme.set("midnight-slate"));
      if(width===320) {
        const size=await start.boundingBox();
        assert(size.width>=160,"time input must fit a 12-hour clock at 20px");
      }
      if(width===1280) assert(await panel.locator("#schedule-body").evaluate(e=>e.scrollHeight<=e.clientHeight+2));
      await fits();
      if(process.env.SHOTS) await page.screenshot({path:process.env.SHOTS+"/quiet-"+width+".png"});
      await page.locator("#schedule-body").evaluate(e=>e.scrollTop=0);
      if(process.env.SHOTS) await page.screenshot({path:process.env.SHOTS+"/alerts-"+width+".png"});
      assert.equal(await direct.isChecked(),false);
      const requested=page.locator("#schedule-option-notify_requested");
      assert(await requested.isChecked());
      await requested.uncheck();
      await direct.check();
      assert.equal(await page.locator(".native-alert-settings").count(),android?1:0);
      if(android) assert.equal(await page.locator(".native-alert-settings").getAttribute("href"),"/conversions/notification-settings");
      assert(await page.locator("#schedule-body").evaluate(e=>e.scrollWidth<=e.clientWidth+1));
      await page.locator("#schedule-save").click();
      await page.getByText("저장했습니다.",{exact:true}).first().waitFor();
      assert.equal(writes[0].json.notify_direct,true);
      assert.equal(writes[0].keep,android?"true":null);
      assert.equal(writes[0].json.retries,2);
      assert.deepEqual(writes[0].json,{...original,quiet:true,quiet_start:"22:30",exception:false,notify_requested:false,notify_direct:true});
      if(width<=640) {
        if(android) await page.goBack();
        else await page.locator("#chat-settings-back").click();
        await page.locator("#schedule-settings-nav").waitFor();
      }
      await page.locator("#schedule-settings-nav").click();
      const execution=page.locator('#schedule-tabs [data-tab="preferences"]');
      assert.equal(await execution.textContent(),"실행 설정");
      await execution.click();
      await page.locator("#schedule-option-retries").waitFor();
      assert.equal(await page.locator("#schedule-tabs").getByText(/알림/).count(),0);
      assert.equal(await page.locator("#schedule-body #schedule-option-quiet_start, #schedule-option-push, #schedule-option-sound, #schedule-option-notify_direct, .native-alert-settings").count(),0);
      await page.locator("#schedule-option-retries").fill("4");
      await fits();
      await page.locator("#schedule-save").click();
      await page.locator("#schedule-feedback").filter({hasText:"저장했습니다."}).waitFor();
      assert.equal(writes[1].json.retries,4);
      assert.equal(writes[1].json.notify_direct,true);
      assert.equal(writes[1].keep,"true");
      if(width<=640) await page.locator("#chat-settings-back").click();
      await page.locator("#chat-settings-back").click();
      await page.locator("#notifications-settings-nav").click();
      await direct.waitFor();
      assert(await direct.isChecked());
      assert(!await requested.isChecked());
      assert(await details.isVisible());
      assert(!await exception.isChecked());
      assert.equal(await start.inputValue(),"22:30");
      await quiet.uncheck();
      await page.locator("#schedule-save").click();
      await page.locator("#schedule-feedback").filter({hasText:"저장했습니다."}).waitFor();
      assert.deepEqual(writes[2].json,{...writes[1].json,quiet:false});
      assert.equal(await page.locator("#schedule-content").count(),1);
      if(width<=640) await page.locator("#chat-settings-back").click();
      await page.locator("#schedule-settings-nav").click();
      await page.locator('#schedule-tabs [data-tab="list"]').click();
      await page.locator('#schedule-body [aria-controls="schedule-editor"]').click();
      await page.locator('#schedule-form [name=title]').fill("보고서");
      await page.locator("#schedule-content-draft").evaluate(e=>{e.value="결과 확인";});
      const save=page.locator('#schedule-form [type=submit]');
      assert.equal(await page.locator("#schedule-notify-trigger").textContent(),"받기");
      assert.equal(await page.locator("#schedule-notify option").count(),2);
      const optOut=width===740 || width===320;
      if (optOut) {
        await page.locator("#schedule-notify-trigger").click();
        await page.locator("#schedule-notify-list").getByText("받지 않기",{exact:true}).click();
      }
      await save.click();
      await page.locator('#schedule-editor').waitFor({state:'hidden'});
      assert.equal(schedules.length,1);
      assert.equal(schedules[0].notify,!optOut);
      assert.deepEqual(errors,[]);
      console.log("PASS",width,height,android?"WebView":"desktop");
      await page.close();
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
