// Exercise production approval components using only synthetic tool and API data.
const fs=require("node:fs"), assert=require("node:assert/strict"), {chromium}=require("playwright");
const app=fs.readFileSync("app/chat_web/app.js","utf8");
function part(start,end){
  const a=app.indexOf(start),b=app.indexOf(end,a+start.length);
  assert(a>=0 && b>a,start);
  return app.slice(a,b);
}
(async()=>{
 const browser=await chromium.launch();
 try {
  for(const [width,height] of [[360,740],[740,360],[1200,800]]){
   const mobile=width<1000;
   const page=await browser.newPage({viewport:{width,height},hasTouch:mobile,isMobile:mobile});
   page.setDefaultTimeout(3500);
   const errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   await page.setContent('<meta name="viewport" content="width=device-width,initial-scale=1"><main id="demo"></main><dialog id="settings"><section class="decision-body"><div class="library-modes" id="group"></div><p id="status"></p></section></dialog>');
   for (const file of ["app/key_web/style.css","app/chat_web/style.css"]) await page.addStyleTag({content:fs.readFileSync(file,"utf8")});
   await page.addStyleTag({content:"body{display:block;overflow:auto}#demo{max-width:540px;padding:.5rem}#settings{width:min(92vw,600px)}.decision-body{height:75dvh;overflow:auto}"});
   await page.addScriptTag({content:[
     part("function node(tag","function sessionAge("),
     part("function svgIcon(","function renderMarkdownPreview("),
     part("function approvalDetails(","async function watchToolMedia("),
     part("const executionLabels =", "const progressStages ="),
     part("function bindDropdown(", "// The composer keeps"),
     part("function settingChoice(", "function optionCheck("),
     part("function executionSettings(", "function libraryModes("),
     'const el=id=>document.getElementById(id),compactSettings=matchMedia("(max-width:750px)"),libraryListeners=new AbortController(),libraryGeneration=1,describe=e=>e.message,newRequestId=()=>String(Math.random());',
     'function updateLibrarySummary(){}',
     'const posts=[],tool={id:"skill.demo",version:"ab".repeat(32),operations:[],execution:{stamp:"123",revision:"",default:"ask",inherited:"auto",mode:"ask",selected:"inherit",activation:1}};',
     'async function api(url,method,body){posts.push({url,method,body});return {...tool.execution,mode:body.mode,selected:body.mode,revision:"new"}}',
     'function show(extra){el("demo").replaceChildren(approvalCard("/turns/test",{id:"one",scope:"general_other",single_use:true,title:"검증된 도구 실행 · camera_mock_boundary_check",details:"a".repeat(320),...extra}))}',
     'show({execution:{library:false,mode:"ask",operations:[]}});'
   ].join("\n")});
   const tap=async locator=>mobile?locator.tap():locator.click();
   const button=name=>page.getByRole("button",{name,exact:true});
   assert.deepEqual(errors,[]);
   await page.evaluate(()=>show({
     execution:{library:false,mode:"ask",operations:["gateway.network","gateway.file.delete"]},
     details:[JSON.stringify({tool_id:"internal-tool",version:"a".repeat(32),arguments:{action:"온도 설정",temperature:24,options:{code:"rawValue"}}}),
       JSON.stringify({"대상":"마루이방","계정 별칭":"우리 집","허용 필드":["로그인 정보"]}),
       "도구와 패키지가 허용 필드 원문을 받아 외부·LAN으로 전송할 수 있습니다."].join("\n")
   }));
   const demo=page.locator("#demo");
   assert.doesNotMatch(await demo.innerText(),/internal-tool|aaaaaaa|rawValue|gateway\.|tool_id|\{/);
   for(const word of ["우리 집","마루이방","온도 설정","24","로그인 정보","휴지통","네트워크"])assert((await demo.innerText()).includes(word),word);
   await tap(button("기술 정보"));
   assert.match(await demo.innerText(),/internal-tool/);
   assert.match(await demo.innerText(),/rawValue/);
   await tap(button("기술 정보"));
   assert.equal(await page.evaluate(()=>posts.length),0);
   assert.equal(await page.locator("#demo .tool-approval-actions button").count(),3);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await page.evaluate(()=>show({
     execution:{mode:"ask",operations:["gateway.network"],direct:true},
     details:[JSON.stringify({tool_id:"internal",arguments:{account:"smartthings-home",mode:"list"}}),
       JSON.stringify({"대상":"smartthings-home","계정 별칭":"smartthings","허용 필드":["인증 정보"]})].join("\n")
   }));
   const summary=await demo.innerText();
   assert.match(summary,/목록 조회/);
   assert.doesNotMatch(summary,/account|\blist\b/);
   assert.equal(summary.split("smartthings-home").length,2);
   await tap(button("기술 정보"));
   assert.match(await demo.innerText(),/"account":"smartthings-home","mode":"list"/);
   await tap(button("기술 정보"));
   await tap(button("자동 승인"));
   assert.equal(await page.evaluate(()=>posts[0].body.decision),"tool_auto");
   await page.evaluate(()=>show({repeat_read:true}));
   assert.equal(await page.locator("#demo button").count(),3);
   await tap(button("이번 요청에서 같은 조회 계속 허용"));
   assert.equal(await page.evaluate(()=>posts[1].body.decision),"read_turn");
   await page.evaluate(()=>show({scope:"service_terminal",details:JSON.stringify({language:"bash",source:"echo hidden"})}));
   assert.doesNotMatch(await demo.innerText(),/echo hidden/);
   assert.match(await demo.innerText(),/파일을 변경/);
   await tap(button("기술 정보"));
   assert.match(await demo.innerText(),/echo hidden/);
   await page.evaluate(()=>show({}));
   assert.equal(await page.locator("#demo button").count(),2);
   await page.evaluate(()=>{
     el("settings").showModal();
     executionSettings(el("group"),tool,"test-",1,el("status"));
   });
   await tap(page.locator("#test-execution-trigger"));
   await page.getByRole("option",{name:"조건부 승인",exact:true}).focus();
   await page.keyboard.press("Enter");
   await page.getByText("이 도구의 실행 승인 설정을 저장했습니다.").waitFor();
   assert.equal(await page.evaluate(()=>posts[2].body.mode),"conditional");
   assert(await page.evaluate(()=>el("group").scrollWidth<=el("group").clientWidth+1));
   assert.deepEqual(errors,[]);
   console.log(width,height,"approved, limited GET, sensitive single use and settings passed");
   await page.close();
  }
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
