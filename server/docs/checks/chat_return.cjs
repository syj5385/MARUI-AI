// Run from server/ with Playwright on NODE_PATH. All HTTP traffic is mocked.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const sid = "sess_"+"a".repeat(32), tid = "turn_"+"b".repeat(32);
const root = "/v1/sessions/"+sid, turn = root+"/turns/"+tid;
const session = {session_id:sid, model:"test", backend:"codex", status:"active", name:"복귀 테스트"};
const input = {content:"진행 중인 질문"};
const completed = {turn_id:tid, input, status:"completed", message:{content:"최신 답변"}};
(async () => {
 const browser = await chromium.launch();
 try {
  for (const mode of ["renew","expired","offline","stream","pending","status","retry","idle"]) {
   const mobile = mode !== "status";
   const page = await browser.newPage({serviceWorkers:"block", viewport:mobile?{width:390,height:844}:{width:1280,height:800},
    ...(mobile?{isMobile:true,hasTouch:true,userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.14"}:{})});
   const errors=[], writes=[];
   page.on("pageerror", e=>errors.push(e.message));
   page.setDefaultTimeout(4000);
   let count=0, attempts=0;
   const auth=Promise.withResolvers(), models=Promise.withResolvers(), pending=Promise.withResolvers();
   await page.route("**/*", async r=>{
    const req=r.request(), u=new URL(req.url()).pathname;
    if (!u.startsWith("/v1/")) {
     const file=u==="/conversions"?"index.html":u.split("/").pop();
     if(!/^[\w-]+\.(html|js|css)$/.test(file))return r.fulfill({status:204});
     const dir=u.startsWith("/keys/")?"key_web/":file==="markdown-it.js"?"chat_web/vendor/":"chat_web/";
     return r.fulfill({path:"app/"+dir+file});
    }
    let json={data:[],next_offset:null,unread:[],jobs:[]};
    if(u==="/v1/capabilities"){
     await auth.promise;
     if(mode==="expired")return r.fulfill({status:401,json:{}});
     if(mode==="offline" && !attempts++)return r.abort();
     json={agent_backends:["codex"]};
    }
    if(req.method()!=="GET") writes.push(u);
    if(u==="/v1/models"){await models.promise;json={data:[{id:"test",name:"Test",default:true}]};}
    if(u==="/v1/sessions/instant")json={...session,instant:true};
    if(u==="/v1/sessions"){json={data:[session],next_offset:null};}
    if(u===root)json={...session,instant:mobile,current_turn:["idle","offline"].includes(mode)?null:{turn_id:tid,status:"running",input}};
    if(u===turn+"/events"){
     if(["stream","pending","renew"].includes(mode))await pending.promise;
     return r.fulfill({contentType:"text/event-stream",body:""});
    }
    if(u===turn){
     count++;
     if(count===1 && mode==="retry")return r.fulfill({status:503,json:{}});
     if(mode==="renew" && !writes.includes(turn+"/approvals/link"))json={status:"running",approval_sequence:128,approvals:[{
      id:"link",scope:"general_other",single_use:true,title:"비밀값 재승인",
      vault_review:{name:"device_check",version:"a".repeat(32),target:"home",target_field:"device",
        scope:"이 대화",alias:"테스트 계정",mode:"auto",fields:[{id:"token",label:"연결",source:"token",purpose:"인증"}]}
     }]};
     else if(count===1 && mode==="status"){await pending.promise;json={...completed,message:{content:"이전 응답"}};}
     else if(mode==="pending" && count===1)json={status:"running"};
     else json=completed;
    }
    return r.fulfill({json});
   });
   await page.goto("https://chat.test/conversions");
   assert(await page.locator("#signin").isHidden());
   assert(await page.locator("#app").isHidden());
   auth.resolve();
   if(mode==="expired"||mode==="offline"){
    await page.locator(mode==="expired"?"#login-form":"#retry-connect").waitFor();
    assert.deepEqual(writes,[]);
    if(mode==="offline"){
     assert(await page.locator("#login-form").isHidden());
     models.resolve();
     await page.click("#retry-connect");
     await page.locator("#app").waitFor();
    }
   }else{
    await page.locator("#app").waitFor();
    if(mode!=="idle")await page.waitForFunction(()=>document.body.textContent.includes("진행 중인 질문")).catch(async e=>{console.log(errors,await page.locator("body").innerText(),writes);throw e;});
    models.resolve();
    await page.waitForFunction(()=>!document.getElementById("app").inert);
    if(mode==="retry")await page.getByText("연결을 다시 시도하는 중…").waitFor();
    if(mode==="status")assert.equal(count,1);
    await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
    if(mode==="renew"){
      const button=page.getByRole("button",{name:"재승인하고 계속"});
      await button.waitFor({timeout:1800});
      assert.deepEqual(writes,["/v1/sessions/instant"]);
      await button.tap();
     }
     if(mode==="idle")await page.waitForFunction(()=>performance.getEntriesByType("resource").filter(x=>x.name.includes("sessions?limit")).length>=2);
    else await page.getByText("최신 답변",{exact:true}).first().waitFor({timeout:["pending","renew"].includes(mode)?4500:1500});
    pending.resolve();
    await page.waitForTimeout(120);
    assert.equal(await page.getByText("이전 응답").count(),0);
    assert.equal(await page.getByText("연결을 다시 시도하는 중…").count(),0);
    assert.deepEqual(writes,["/v1/sessions/instant",...(mode==="renew"?[turn+"/approvals/link"]:[])]);
    assert.equal(count,mode==="idle"?0:mode==="stream"?1:2);
   }
   assert.deepEqual(errors,[]);
   console.log(mode,"ok");
   await page.close();
  }
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
