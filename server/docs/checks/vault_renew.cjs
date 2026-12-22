// From server/, set NODE_PATH to the Playwright installation. Synthetic chat and approvals only.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const sid='sess_'+'a'.repeat(32),tid='turn_'+'b'.repeat(32),root='/v1/sessions/'+sid,path=root+'/turns/'+tid;
const session={session_id:sid,model:'test',backend:'codex',status:'active',name:'테스트'};
const input={content:'도구 수정 후 조회'};
const approval={id:'renew',scope:'general_other',single_use:true,title:'비밀값 재승인',vault_review:{
 name:'device_check',version:'ab'.repeat(32),target:'긴대상'.repeat(18),target_field:'device',scope:'일반 · Instant',
 alias:'주방 계정',mode:'conditional',conditions:{field:'action',equals:'조회',channel:'instant'},
 fields:[{id:'password',label:'비밀번호',source:'pin',purpose:'기기 로그인'}]}};
const execution={id:'run',scope:'general_other',title:'도구 실행',details:[JSON.stringify({tool_id:"tool-id",version:"a".repeat(32),arguments:{device:"마루이방 에어컨",action:"온도 설정",temperature:24}}),
 JSON.stringify({"대상":"우리 집","계정 별칭":"LG ThinQ","허용 필드":["로그인 인증 정보"]})].join("\n"),single_use:true,
 execution:{mode:'ask',operations:['gateway.network']}};
const events=[['turn.started',{}],['approval.requested',{approval}],
 ['approval.resolved',{approval_id:'renew'}],['approval.requested',{approval:execution}],
 ['approval.resolved',{approval_id:'run'}],['turn.completed',{}]];
async function checkThemes(box,stage,width) {
  const checked=await box.evaluate(card=>{
    const result=[];
    const system=window.chatTheme.current();
    const technical=card.querySelector(".approval-technical button");
    const original=technical.getAttribute("aria-expanded");
    const effect=card.querySelector(".approval-effect");
    const primary=card.querySelector(".approval-primary");
    const secondary=card.querySelector(".approval-technical button");
    const rgb=hex=>"rgb("+hex.slice(1).match(/../g).map(pair=>parseInt(pair,16)).join(", ")+")";
    function lum(color){
      const [r,g,b]=color.match(/[0-9]+/g).map(value=>value/255).map(s=>s<=.04045?s/12.92:((s+.055)/1.055)**2.4);
      return .2126*r+.7152*g+.0722*b;
    }
    function check(e,bg){
      const a=lum(getComputedStyle(e).color), b=lum(rgb(bg));
      return (Math.max(a,b)+.05)/(Math.min(a,b)+.05)>=4.5;
    }
    for (const theme of window.chatTheme.presets) {
      window.chatTheme.set(theme.id);
      if (getComputedStyle(card).backgroundColor!==rgb(theme.surface) ||
          getComputedStyle(effect).backgroundColor!==rgb(theme.accentSoft) ||
          getComputedStyle(card).borderTopColor!==rgb(theme.border) ||
          !check(effect,theme.accentSoft) || !check(primary,theme.surface) || !check(secondary,theme.surface) ||
          !technical.isConnected || technical.getAttribute("aria-expanded")!==original ||
          card.scrollWidth>card.clientWidth+1) throw new Error("Approval palette or layout: "+theme.id);
      result.push(theme.id);
    }
    window.chatTheme.set(system);
    return result;
  });
  assert.equal(checked.length,20);
  if(process.env.CAPTURE && width===390){
    await box.evaluate((card,theme)=>{
      window.chatTheme.set(theme);
      const toggle=card.querySelector(".approval-technical button");
      if (toggle.getAttribute("aria-expanded")==="true")toggle.click();
    },{renew:"matcha-sage",run:"soft-lavender",reopen:"rosewood-amber"}[stage]);
    await box.screenshot({path:process.env.CAPTURE+"/"+stage+".png"});
  }
}

(async()=>{
 const browser=await chromium.launch();
 try {
  for(const [width,height] of [[320,640],[390,844],[740,360],[1280,850]]){
   const page=await browser.newPage({viewport:{width,height},ignoreHTTPSErrors:true,
    ...(width<1000?{isMobile:true,hasTouch:true,userAgent:'Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.13'}:{})});
   page.setDefaultTimeout(10000);
   const errors=[],writes=[],decisions=[];
   let expired=false,renewed=false;
   const link={id:"renew",turn_id:tid,session_id:sid,name:"device_check",target:approval.vault_review.target};
   page.on('pageerror',e=>errors.push(e.message));
   if(!process.env.LIVE) for(const file of ['index.html','app.js','style.css','theme.js'])
     await page.route(file==='index.html'?'**/conversions*':'**/conversions/'+file+'*',r=>r.fulfill({path:'app/chat_web/'+file}));
   await page.route('**/v1/**',async r=>{
    const req=r.request(),u=new URL(req.url()).pathname;
    let json={data:[],sessions:[],settings:{},services:[]};
    if(u==='/v1/capabilities')json={agent_backends:['codex']};
    if(u==='/v1/sessions')json={data:[session],next_offset:null};
    if(u===root)json={...session,current_turn:{turn_id:tid,input,status:'running'}};
    if(u===root+'/history')json={data:[],next_offset:null};
    if(u===root+'/tool-jobs')json={jobs:[]};
    if (expired && u===root) json=session;
    if (expired && u===root+"/history") json={data:[{turn_id:tid,input,status:"completed",message:{content:"저장 완료"},
      notices:["approval_timed_out"],expired_vault_reviews:[{...link,renewed}]}],next_offset:null};
    if(u===path+"/vault-reviews/renew"){
      const body=req.postDataJSON();
      decisions.push(body);
      if(body.action==="renew")renewed=true;
      return r.fulfill({json:body.action==="open"?{vault_review:approval.vault_review,nonce:"fresh"}:
        body.action==="cancel"?{cancelled:true}:{renewed:true,executed:false}});
    }
    if(u===path+'/events'){
     const start=Number(req.headers()['last-event-id']||0);
     const body=events.slice(start,2+2*writes.length).map(([type,payload],i)=>
      'id: '+(start+i+1)+'\nevent: '+type+'\ndata: '+JSON.stringify(payload)+'\n\n').join('');
     return r.fulfill({contentType:'text/event-stream',body});
    }
    if(req.method()==='POST'&&u!=='/v1/sessions/instant')writes.push([u,req.postDataJSON()]);
    if(u===path)json={turn_id:tid,input,...(writes.length===2?{status:'completed',message:{content:'조회 완료'}}:{status:'running'})};
    return r.fulfill({json});
   });
   await page.goto('https://localhost:5447/conversions?session='+sid);
   const box=page.getByRole('region',{name:'비밀값 재승인'});
   await box.waitFor();
   if(width===320){await page.reload();await box.waitFor();}
   const technical=box.getByRole('button',{name:"기술 정보"});
   assert.doesNotMatch(await box.innerText(),/pin → password|abababab|gateway\.|action =/);
   assert.match(await box.innerText(),/기기 로그인/);
   assert.match(await box.innerText(),/Instant.*조회/);
   await technical.press("Enter");
   assert.match(await box.innerText(),/pin → password/);
   assert.match(await box.innerText(),/abababab/);
   assert.equal(await technical.getAttribute('aria-expanded'),'true');
   await checkThemes(box,"renew",width);
   if(await technical.getAttribute("aria-expanded")==="true")await technical.click();
   assert.equal(await technical.getAttribute('aria-expanded'),'false');
   assert.match(await box.innerText(),/주방 계정/);
   assert.equal(await box.locator('input').count(),0);
   assert(await box.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
   assert.equal(writes.length,0);
   const approve=box.getByRole('button',{name:'재승인하고 계속'});
   if(width<1000)await approve.tap();else await approve.press('Enter');
   const allow=page.getByRole('button',{name:'이번만 허용'});
   await allow.waitFor();
   await checkThemes(page.getByRole("region",{name:"도구 실행 승인"}),"run",width);
   assert.deepEqual(writes,[[path+'/approvals/renew',{decision:'vault_renew'}]]);
   await allow.click();
   await page.getByText('조회 완료',{exact:true}).first().waitFor();
   assert.deepEqual(writes,[[path+'/approvals/renew',{decision:'vault_renew'}],[path+'/approvals/run',{decision:'allow'}]]);
   assert.equal(await page.locator('#messages article.assistant').count(),1);
   expired=true;
   await page.reload();
   const open=box.getByRole("button",{name:"새 재승인 카드 열기"});
   await open.waitFor();
   assert.equal(decisions.length,0);
   await open.click();
   await box.getByRole("button",{name:"연결만 재승인"}).waitFor();
   assert.match(await box.innerText(),/주방 계정/);
   assert.equal(await approve.count(),0);
   assert.doesNotMatch(await box.innerText(),/pin → password|abababab/);
   await technical.click();
   assert.match(await box.innerText(),/pin → password/);
   await box.getByRole("button",{name:"취소"}).click();
   await open.click();
   await box.getByRole("button",{name:"연결만 재승인"}).waitFor();
   assert.doesNotMatch(await box.innerText(),/pin → password|abababab/);
   assert(await box.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
   const confirm=box.getByRole("button",{name:"연결만 재승인"});
   await checkThemes(box,"reopen",width);
   if(width<1000)await confirm.tap();else await confirm.press("Enter");
   await box.getByText(/계정 연결만 갱신했습니다/).waitFor();
   await page.reload();
   await box.getByText(/계정 연결만 갱신했습니다/).waitFor();
   assert.equal(await box.getByRole("button").count(),0);
   assert.deepEqual(decisions,[{action:"open"},{action:"cancel",nonce:"fresh"},{action:"open"},{action:"renew",nonce:"fresh"}]);
   assert.equal(writes.length,2);
   assert.deepEqual(errors,[]);
   console.log('PASS',width,height);
   await page.close();
  }
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
