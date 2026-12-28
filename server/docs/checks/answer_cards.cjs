// Run from server/ with Playwright on NODE_PATH. LIVE=1 loads deployed assets.
// Conversation, service and file routes always use synthetic data.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const sid="sess_"+"1".repeat(32);
const id=n=>"turn_"+n.toString(16).padStart(32,"0");
const path="/v1/sessions/"+sid+"/turns/";
const file={name:"결과.csv",kind:"file",url:path+id(2)+"/artifacts/0"};
const summary="**에어컨 3대 중 1대가 켜져 있어요.**\n\n| 기기 | 전원 | 현재 온도 |\n| --- | --- | --- |\n| 거실 | 켜짐 | 25°C |\n| 안방 | 꺼짐 | 24°C |\n| 작업실 | 확인 불가 | — |";
const progress="연결된 기기를 확인할게요.\n\n";
const turn=(n,content,extra={})=>({turn_id:id(n),status:"completed",created_at:"2026-12-21T03:52:00Z",
 completed_at:"2026-12-21T03:52:02Z",input:{content:"질문 "+n},message:{content},...extra});
async function check(b,width,height) {
 const mobile=width<900;
 const p=await b.newPage({viewport:{width,height},hasTouch:mobile,isMobile:mobile,ignoreHTTPSErrors:true,
  ...(mobile?{userAgent:"Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36"}:{})});
 p.setDefaultTimeout(6500);
 const errors=[];p.on("pageerror",e=>errors.push(e.message));
 const session={session_id:sid,name:"테스트",status:"active",backend:"codex",model:"test"};
 const history=[turn(1,"네, 확인했습니다."),turn(2,"파일을 첨부했습니다.",{message:{content:"파일을 첨부했습니다.",attachments:[file]}}),
   turn(3,"두 가지를 확인했습니다.\n\n1. 첫 번째 결과입니다.\n\n2. 두 번째 결과입니다.",{plan:{phase:"done",step_statuses:["completed"],deliveries:[]}}),
   turn(4,"예약 결과",{schedule_result:{source_session_id:sid}})];
 const first={revision:1,items:[{label:"기기 상태 조회 · air_conditioner_status",status:"진행 중"}]};
 const work_history={revision:3,items:[{...first.items[0],status:"실행 완료"},
   {label:"진행 보고 · 에어컨 3대의 전원 상태를 확인했습니다."}]};
 const last=turn(5,"",{work_history,input:{content:"에어컨 상태를 다시 확인해줘"},message:{content:progress+summary,progress}});
 if(!process.env.LIVE)await p.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/,r=>{
   const path=new URL(r.request().url()).pathname,name=path==="/conversions"?"index.html":path.split("/").pop();
   return r.fulfill({path:"app/"+(path.startsWith("/keys/")?"key_web":"chat_web")+"/"+(name==="markdown-it.js"?"vendor/":"")+name});
 });
 let resume;
 const done=new Promise(r=>resume=r);
 await p.route("**/v1/**",async r=>{
   const u=new URL(r.request().url()).pathname;
   let json={data:[],sessions:[],next_offset:null,services:[],settings:{}};
   if(u.includes("/artifacts/"))return r.fulfill({contentType:"text/html",body:'<input id="draft">'});
   if(u==="/v1/capabilities")json={agent_backends:["codex"]};
   if(u==="/v1/sessions")json.data=[session];
   if(u.endsWith(sid)||u.endsWith("/latest-general"))json=session;
   if(u.endsWith("/history"))json.data=history;
   if(u.endsWith("/events"))return r.fulfill({contentType:"text/event-stream",body:'id: 1\nevent: turn.started\ndata: {}\n\nevent: work.history\ndata: '+JSON.stringify(first)+'\n\nid: 2\nevent: message.delta\ndata: '+JSON.stringify({delta:progress})+'\n\nid: 3\nevent: turn.completed\ndata: {}\n\n'});
   if(u===path+id(5)){await done;json=last;}
   return r.fulfill({json});
 });
 await p.route("**/sw.js*",r=>r.fulfill({contentType:"application/javascript",body:""}));
 await p.addInitScript(()=>Object.defineProperty(navigator,"clipboard",{value:{writeText:s=>window.copied=s}}));
 await p.goto("https://localhost:5447/conversions?session="+sid);
 const article=n=>p.locator('article.assistant[data-turn-id="'+id(n)+'"]');
 await article(3).locator(".answer-card").waitFor();
 assert.equal(await p.locator(".answer-card").count(),3);
 const checkSpacing=async()=> {
   const list=article(3).locator(".answer-card .content > ol");
   const [gap,line]=await list.evaluate(ol=>{
     const [first,second]=ol.children;
     return [second.getBoundingClientRect().top-first.getBoundingClientRect().bottom,
             parseFloat(getComputedStyle(second).lineHeight)];
   });
   assert(Math.abs(gap-line)<1, "Expected one blank line, got "+gap+"px for "+line+"px line height");
 };
 await checkSpacing();
 assert.equal(await p.locator(".preview-viewer,.preview-expand").count(),0);
 assert.equal(await p.locator(".message.user .answer-card,.schedule-result .answer-card").count(),0);
 assert.equal(await article(4).locator(".schedule-result").count(),1);
 const toggle=article(2).getByRole("button",{name:"첨부 파일",exact:true});
 assert.equal(await toggle.getAttribute("aria-expanded"),"false");
 await toggle.click();await article(2).locator(".attachment-link").waitFor();await toggle.click();
 await p.evaluate(([s,t])=>{void startBackgroundTurn(s,t,"running",{content:"에어컨 상태를 다시 확인해줘"});},[sid,id(5)]);
 const a=article(5);
 await a.getByText(progress.trim()).waitFor();
 assert.equal(await a.locator(".answer-card").count(),0);
 const button=a.locator(".work-history-toggle"), list=a.locator(".work-history ol");
 await button.waitFor();
 assert.equal(await button.innerText(),"작업 내역 1건");
 assert.equal(await button.getAttribute("aria-expanded"),"false");
 assert(!await list.isVisible());
 if(mobile)await button.tap();else await button.press("Enter");
 assert(await list.isVisible());
 assert.match(await list.innerText(),/진행 중/);
 resume();history.push(last);
 await a.locator(".answer-card .answer-table").waitFor();
 assert.equal(await button.innerText(),"작업 내역 2건");
 assert.equal(await button.getAttribute("aria-expanded"),"true");
 assert.equal(await list.locator("li").count(),2);
 assert.match(await list.innerText(),/실행 완료[\s\S]*진행 보고/);
 assert.equal(await article(1).locator(".work-history").count(),0);
 assert(await list.evaluate(n=>n.scrollWidth<=n.clientWidth+1));
 await button.scrollIntoViewIfNeeded();
 if(process.env.ANSWER_SCREENSHOT)await p.screenshot({path:process.env.ANSWER_SCREENSHOT+"-expanded-"+width+".png"});
 if(mobile)await button.tap();else await button.press("Space");
 assert(!await list.isVisible());
 assert.equal(await a.locator(".answer-progress").innerText(),progress.trim());
 assert(!(await a.locator(".answer-card").innerText()).includes(progress.trim()));
 assert.equal(await a.locator(".answer-card").count(),1);
 assert.equal(await a.locator("tbody tr").count(),3);
 assert.equal(await a.locator(".answer-card .content").evaluate(e=>messageSources.get(e)),summary);
 await p.evaluate(()=>{const h=document.getElementById("history");h.scrollTop=h.scrollHeight;});
 if(process.env.ANSWER_SCREENSHOT)await p.screenshot({path:process.env.ANSWER_SCREENSHOT+"-"+width+".png"});
 assert.equal(await a.locator(".preview-viewer,.preview-expand").count(),0);
 assert(await a.locator(".message-footer time").isVisible());
 await a.getByRole("button",{name:"답변 복사"}).click();
 assert.equal(await p.evaluate(()=>window.copied),summary);
 await p.evaluate(()=>{for(const [key,value] of [["chat-card-width",40],["chat-card-font",24]]){
   const slider=document.getElementById(key);slider.value=value;slider.dispatchEvent(new Event("input"));
 }});
 // Plain answers always use the available width. Only previews follow the card width slider.
 assert(await a.locator(".answer-card").evaluate(el=>Math.abs(el.clientWidth-el.parentNode.clientWidth+
   parseFloat(getComputedStyle(el.parentNode).paddingLeft)+parseFloat(getComputedStyle(el.parentNode).paddingRight))<2 &&
   getComputedStyle(el.querySelector(".content")).fontSize==="24px" &&
   el.querySelector(".content").scrollWidth<=el.querySelector(".content").clientWidth+1));
 await button.click();
 assert(await list.isVisible());
 await p.reload();await a.locator(".answer-card").waitFor();
 assert.equal(await button.getAttribute("aria-expanded"),"false");
 assert(!await list.isVisible());
 await button.click();
 assert.match(await list.innerText(),/air_conditioner_status/);
 await button.click();
 await checkSpacing();
 assert.equal(await a.locator(".answer-card").count(),1);
 assert.equal(await a.locator(".answer-progress").count(),1);
 assert.equal(await a.locator(".answer-card .content").evaluate(el=>getComputedStyle(el).fontSize),"24px");
 assert.equal(await p.locator(".preview-viewer,.preview-expand").count(),0);
 await p.evaluate(()=>{
   const target=appendMessage("assistant","처리 중");
   presentFinalAnswer(target,{status:"completed",plan:{phase:"approval"}});
   if(target.closest(".answer-card"))throw Error("approval wrapped");
   presentFinalAnswer(target,{status:"completed",service_forward:{status:"running"}});
   if(target.closest(".answer-card"))throw Error("pending route wrapped");
   presentFinalAnswer(target,{status:"completed",message:{clarification:{question:"선택"}}});
   if(target.closest(".answer-card"))throw Error("clarification wrapped");
   renderMessage(target,"서비스 결과");
   presentFinalAnswer(target,{status:"completed",service_forward:{status:"completed"}});
   if(!target.closest(".answer-card"))throw Error("missing service card");
 });
 const previews=[0,1].map(i=>({kind:"file",name:"chart.html",preview:"ui",url:path+id(6)+"/artifacts/"+i}));
 history.push(turn(6,"",{message:{content:"차트 두 개입니다.",attachments:previews}}));
 await p.reload();
 const charts=article(6), cards=charts.locator("li[data-preview-width]");
 await cards.last().waitFor();
 assert.equal(await charts.locator(".preview-expand").count(),2);
 assert.equal(await charts.locator(".message-footer .preview-expand").count(),0);
 for(const i of [0,1]){
   const card=cards.nth(i), field=card.frameLocator("iframe").locator("#draft");
   await field.fill("입력 "+i);
   assert(await card.evaluate(el=>Math.abs(el.clientWidth-el.parentNode.clientWidth*.4)<2));
   const expand=card.locator(".preview-expand");
   if(mobile)await expand.tap();else await expand.press("Enter");
   await card.locator("dialog:modal").waitFor();
   assert.equal(await charts.locator(".is-full").count(),1);
   assert.equal(await card.locator(".is-full .message-footer,.is-full .content").count(),0);
   await card.getByRole("button",{name:"대화로 돌아가기"}).click();
   await card.locator(".is-full").waitFor({state:"detached"});
 }
 for(const i of [0,1])assert.equal(await cards.nth(i).frameLocator("iframe").locator("#draft").inputValue(),"입력 "+i);
 assert.deepEqual(errors,[]);console.log("PASS",width,height);await p.close();
}
(async()=>{const browser=await chromium.launch();try{
 for(const args of [[390,844,true],[1280,850,false],[740,360,true],[320,640,false]])await check(browser,...args);
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
