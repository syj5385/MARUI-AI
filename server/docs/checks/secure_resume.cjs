// Run from server with Playwright on NODE_PATH. All chat API calls use synthetic data.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const sid="sess_"+"1".repeat(32), tid="turn_"+"2".repeat(32), child="turn_"+"3".repeat(32);
const root="/v1/sessions/"+sid, source=root+"/turns/"+tid+"/artifacts/0", run=root+"/turns/"+child;
const session={session_id:sid,name:"테스트",status:"active",model:"test",backend:"codex"};
const tool={id:"tool",name:"조회 도구",version:"ab".repeat(32),target:"device",fields:[
  {id:"password",kind:"password",label:"테스트 키",purpose:"인증",required:true}]};
const file={kind:"file",name:"secure-input.marui.json",url:source,preview:"interactive",preview_has_html:false};
(async()=>{
 const browser=await chromium.launch();
 try{
  for(const [width,height] of [[390,844],[740,360],[1280,850]]){
   const page=await browser.newPage({viewport:{width,height},ignoreHTTPSErrors:true,
     ...width<900?{hasTouch:true,isMobile:true,userAgent:"Mozilla/5.0 (Linux; Android 15; wv) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36 MaruiAndroid/2.12 MaruiAndroidFileDownloads"}:{}});
   const errors=[];page.on("pageerror",e=>errors.push(e.message));
   page.setDefaultTimeout(6500);
   let saves=0,approvals=0,reads=0;
   if(!process.env.LIVE)for(const name of ["app.js","style.css","index.html"])
    await page.route(name==="index.html"?"**/conversions*":"**/conversions/"+name+"*",r=>r.fulfill({path:"app/chat_web/"+name}));
   await page.route("**/v1/**",async route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    let json={data:[],sessions:[],services:[],settings:{}};
    if(path==="/v1/capabilities")json={agent_backends:["codex"]};
    if(path==="/v1/sessions")json={data:[session],next_offset:null};
    if(path===root)json=session;
    if(path===root+"/history")json={data:[{turn_id:tid,status:"completed",input:{content:"기기 조회"},
       message:{content:"보안 입력",attachments:[file]}}],next_offset:null};
    if(path===source+"/controls")json={actions:[],secure:{name:tool.name,target:"test",stored:!!saves,resume_turn:saves?child:null}};
    if(path===source+"/secure/challenge")json={tool,target:"test",nonce:"nonce",revision:"rev",items:[]};
    if(path===source+"/secure/deliver"){
      const body=req.postDataJSON();
      assert.equal(body.values.password,"synthetic-only");
      assert.equal(body.target,"test");
      assert(body.confirm);
      saves++;
      if(width===740)return route.abort("failed");
      json={outcome:"stored",resume_turn:child};
    }else assert(!req.postData()?.includes("synthetic-only"));
    if(path===run){
      reads++;
      json=approvals?{status:"completed",message:{content:"모의 조회 완료"}}:
       {status:"running",approvals:[{id:"once",scope:"general_other",title:"계정 사용 승인",details:"대상 test",single_use:true}]};
    }
    if(path===run+"/approvals/once"){
     assert.equal(req.postDataJSON().decision,"allow");approvals++;json={ok:true};
    }
    assert.notEqual(path,root+"/chat");
    return route.fulfill({json});
   });
   await page.goto("https://localhost:5447/conversions?session="+sid);
   const box=page.locator(".secure-delivery"), button=name=>box.getByRole("button",{name,exact:true});
   await button("보안 입력 열기").click();
   await box.getByLabel("계정 별칭").fill("fixture");
   await box.locator("input[type=password]").fill("synthetic-only");
   await button("저장하고 이어서 진행").click();
   await button("이번만 허용").waitFor();
   assert.equal(await box.locator("input[type=password]").count(),0);
   assert.equal(saves,1);
   await page.reload();
   await button("이번만 허용").click();
   await box.getByText("모의 조회 완료").waitFor();
   await page.reload();
   await box.getByText("모의 조회 완료").waitFor();
   assert.equal(await page.locator("#messages article.assistant").count(),1);
   assert.equal(await box.count(),1);
   assert.equal(saves,1);assert.equal(approvals,1);assert(reads>=3);
   assert.deepEqual(errors,[]);
   console.log("PASS",width,height,{saves,approvals,reads});
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
