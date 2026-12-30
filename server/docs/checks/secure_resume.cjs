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
  for(const temporary of [null,{binding:"attachment",name:"긴파일명".repeat(16)+".xlsx",ref:tid+"/upload/0"}])
  for(const [width,height] of [[390,844],[740,360],[1280,850],[320,640]]){
   const page=await browser.newPage({viewport:{width,height},ignoreHTTPSErrors:true,
     ...width<900?{hasTouch:true,isMobile:true,userAgent:"Mozilla/5.0 (Linux; Android 15; wv) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36 MaruiAndroid/2.12 MaruiAndroidFileDownloads"}:{}});
   const errors=[];page.on("pageerror",e=>errors.push(e.message));
   page.setDefaultTimeout(6500);
   let saves=0,approvals=0,reads=0;
   if(!process.env.LIVE)await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/,r=>{
     const url=new URL(r.request().url()).pathname;
     const file=url==="/conversions"?"index.html":url.split("/").pop();
     return r.fulfill({path:"app/"+(url.startsWith("/keys/")?"key_web":"chat_web")+"/"+(file==="markdown-it.js"?"vendor/":"")+file});
   });
   await page.route("**/v1/**",async route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    let json={data:[],sessions:[],services:[],settings:{}};
    if(path==="/v1/capabilities")json={agent_backends:["codex"]};
    if(path==="/v1/sessions")json={data:[session],next_offset:null};
    if(path===root)json={...session,pending_turns:saves&&!approvals?[{turn_id:child,status:"running"}]:[]};
    if(path===root+"/history")json={data:[{turn_id:tid,status:"completed",notices:["library_edit:‘open_excel_attachment’ 실행 오류 · 자동 수정 1/3회 · 수정본 검증 및 저장 완료 · 실제 작업 재실행 없음","library_edit:‘open_excel_attachment’ 스킬을 개발합니다.","library_edit:‘open_excel_attachment’ 개발 제출 1 · 자동 수정 2/3회 · 설정 확인 필요 (invalid_secret_contract) · secret_fields[0].binding"],input:{content:"기기 조회"},
       message:{content:"계정 연결을 위해 보안 입력을 열어 주세요.",attachments:[file]}}],next_offset:null};
    if(path===root+"/history" && approvals)json.data.push({turn_id:child,status:"completed",message:{content:"모의 조회 완료"}});
    if(path===source.replace(/0$/,"1")+"/controls")json={actions:[]};
    if(path===source+"/controls")json={actions:[],secure:{temporary,name:tool.name,target:"test",stored:!!saves,resume_turn:saves?child:null}};
    if(path===source+"/secure/challenge")json={temporary,tool:{...tool,local_file:!!temporary},target:"test",nonce:"nonce",revision:"rev",items:[]};
    if(path===source+"/secure/deliver"){
      const body=req.postDataJSON();
      assert.equal(body.values.password,"synthetic-only");
      assert.equal(body.target,"test");
      assert(body.confirm);
      if(temporary){
        assert.equal(body.action,"temporary");
        for(const key of ["label","item","mode","scope","category"])assert(!(key in body));
      }
      saves++;
      if(width===740)return route.abort("failed");
      json={temporary,outcome:"stored",resume_turn:child};
    }else assert(!req.postData()?.includes("synthetic-only"));
    if(path===run){
      reads++;
      json=approvals?{status:"completed",message:{content:"모의 조회 완료"}}:
       {status:"running",approval_sequence:1,approvals:[{id:"once",scope:"general_other",title:"계정 사용 승인",details:"대상 test",single_use:true,...(temporary?{temporary_secret:true,vault_confirmation:true,execution:{mode:"ask",direct:false,operations:["gateway.file.input"]}}:{})}]};
    }
    if(path===run+"/approvals/once"){
     assert.equal(req.postDataJSON().decision,"allow");approvals++;json={ok:true};
    }
    assert.notEqual(path,root+"/chat");
    return route.fulfill({json});
   });
   await page.goto("https://localhost:5447/conversions?session="+sid);
   const box=page.locator(".secure-delivery"), button=name=>box.getByRole("button",{name,exact:true});
   const title=page.locator(".secure-title");
   await title.waitFor();
   const notice=page.locator(".turn-notices").filter({hasText:"자동 수정 2/3회"});
   await notice.waitFor();
   assert(!(await notice.innerText()).includes("개발합니다"));
   assert((await notice.innerText()).includes("실제 작업 재실행 없음"));
   assert(await notice.evaluate(n=>n.scrollWidth<=n.clientWidth+1));

   // Only the outer shell supplies the outline. Secure and approval bodies stay clear.
   const verifyFrames=async()=>await page.evaluate(()=>{
     const root=document.getElementById("messages");
     const shell=root.querySelector(".secure-title").closest(".preview-viewer");
     const approval=document.createElement("section");
     approval.className="tool-approval";
     root.append(approval);
     const clear=el=>getComputedStyle(el).backgroundColor==="rgba(0, 0, 0, 0)";
     for (const node of [shell,approval]){
       const style=getComputedStyle(node);
       if(!clear(node)||style.borderTopWidth!=="1px"||style.borderTopStyle!=="solid")
         throw Error("missing transparent outline "+node.className);
     }
     if(!clear(shell.querySelector(".preview-body"))||!clear(shell.querySelector(".secure-delivery")))
       throw Error("filled secure card");
     approval.remove();
   });
   await verifyFrames();
   assert.equal(await title.innerText(),"보안 입력");
   assert.equal(await title.locator("svg.secure-lock[aria-hidden=true]").count(),1);
   const card=page.locator(".preview-body").filter({has:title});
   const fits=async()=>assert(await card.evaluate(e=>e.scrollWidth<=e.clientWidth+1 && document.documentElement.scrollWidth<=innerWidth+1),"oversized at "+width);
   await fits();
   if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+"-secure-"+width+".png"});
   await button("보안 입력 열기").click();
   await fits();
   if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+"-form-"+width+".png"});
   if(temporary){
     await box.locator("input[type=password]").waitFor();
     // Connectivity is disclosed in the execution approval after enrollment.
     assert(await button("임시 연결하고 계속").isVisible());
     assert((await box.innerText()).includes(temporary.name));
     assert(!(await box.innerText()).includes("영구 저장"));
     assert.equal(await box.getByLabel("계정 별칭").count(),0);
     await button("취소").click();
     assert.equal(await box.locator("input[type=password]").count(),0);
     await button("입력 다시 열기").click();
   }else await box.getByLabel("계정 별칭").fill("fixture");
   await box.locator("input[type=password]").fill("synthetic-only");
   await title.press("Enter");
   await box.waitFor({state:"hidden"});
   await title.press("Enter");
   await box.waitFor();
   await page.evaluate(()=>{
     chatTheme.set("white-indigo-coral");
     for(const [id,value] of [["chat-card-width",40],["chat-card-font",24]]){
       const control=document.getElementById(id);
       control.value=value;control.dispatchEvent(new Event("input"));
     }
   });
   await fits();
   await verifyFrames();
   await page.locator(".preview-expand").click();
   await page.locator(".preview-viewer.is-full").waitFor();
   assert.equal(await page.locator(".is-full .preview-top strong").innerText(),"보안 입력");
   await page.getByRole("button",{name:"대화로 돌아가기"}).click();
   assert.equal(await box.locator("input[type=password]").inputValue(),"synthetic-only");
   await page.evaluate(()=>{for(const [key,value] of [["chat-card-width",80],["chat-card-font",16]]){
     const control=document.getElementById(key);control.value=value;control.dispatchEvent(new Event("input"));
   }});
   assert.equal(saves,0);
   await button(temporary?"임시 연결하고 계속":"저장하고 이어서 진행").click();
   // The resumed turn renders in the transcript, outside the secure form.
   const decision=name=>page.locator("#messages").getByRole("button",{name,exact:true});
   await decision("이번만 허용").waitFor();
   if(temporary)assert.equal(await decision("자동 승인").count(),0);
   assert.equal(await box.locator("input[type=password]").count(),0);
   assert.equal(saves,1);
   await page.reload();
   await notice.waitFor();
   await decision("이번만 허용").waitFor();
   if(temporary){
     const prompt=page.locator("#messages .tool-approval").filter({has:page.getByRole("button",{name:"이번만 허용"})});
     const summary=await prompt.innerText();
     assert(summary.includes("외부 및 내부 통신 차단"),summary);
     assert(!summary.includes("직접 연결 가능") && !summary.includes("gateway.file.input"));
     assert(summary.includes("임시 비밀값은 이번 실행에만 사용합니다."));
     await decision("기술 정보").click();
     assert((await prompt.innerText()).includes("gateway.file.input"));
     assert.equal(approvals,0);
     await decision("기술 정보").click();
   }
   await decision("이번만 허용").click();
   await page.locator("#messages").getByText("모의 조회 완료").waitFor();
   await page.reload();
   await page.locator("#messages").getByText("모의 조회 완료").waitFor();
   assert.equal(await title.count(),1);
   await fits();
   if(process.env.SHOTS)await page.screenshot({path:process.env.SHOTS+"-done-"+width+".png"});
   assert.equal(await page.locator("#messages article.assistant").count(),2);
   assert.equal(await box.count(),1);
   assert.equal(saves,1);assert.equal(approvals,1);assert(reads>=3);
   // The same file name without a verified secure control must not get a lock.
   await page.evaluate(file=>{
     const response=appendMessage("assistant","일반 도구");
     response.parentElement.id="ordinary-control";
     appendDownloads(response.parentElement,[{...file,url:file.url.replace(/0$/,"1")}]);
   },file);
   const other=page.locator("#ordinary-control");
   await other.locator(".card-files-toggle").waitFor();
   await other.locator(".control-loading").waitFor({state:"detached"});
   assert.equal(await other.locator(".secure-lock,.secure-title,.secure-delivery").count(),0);
   assert.deepEqual(errors,[]);
   console.log("PASS",width,height,{saves,approvals,reads});
   await page.close();
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
