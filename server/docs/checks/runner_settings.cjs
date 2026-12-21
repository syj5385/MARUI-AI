// From server/ with Playwright on NODE_PATH. LIVE=1 checks deployed assets with mocked APIs.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
async function check(browser,width,height) {
  const touch=width<1000,narrow=width<=640;
  const page=await browser.newPage({viewport:{width,height},ignoreHTTPSErrors:true,serviceWorkers:"block",
    ...(touch?{isMobile:true,hasTouch:true,userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.12 MaruiAndroidFileDownloads"}:{})});
  page.setDefaultTimeout(4500);
  const errors=[],calls=[],fileOps=[];
  page.on("pageerror",e=>{errors.push(e.message);console.log(e.message)});
  if (!process.env.LIVE) await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/,route=>{
    const path=new URL(route.request().url()).pathname;
    const dir=path.startsWith("/keys/")?"key_web":"chat_web";
    const file=path==="/conversions"?"index.html":path.split("/").pop();
    return route.fulfill({path:"app/"+dir+"/"+(file==="markdown-it.js"?"vendor/":"")+file});
  });
  const session={session_id:"sess_"+"1".repeat(32),name:"테스트",status:"active",backend:"codex",model:"test0"};
  const instant={...session,session_id:"sess_"+"2".repeat(32),instant:true};
  let occupied=2,offline=false,enabled=true,diskOffline=false,rejectSave=false;
  const channels={general:true,instant:false},writes=[];
  await page.route("**/v1/**",route=>{
    const req=route.request(),url=new URL(req.url()),path=url.pathname,params=url.searchParams;
    calls.push(req.method()+" "+path+url.search);
    let json={data:[],services:[],settings:{}};
    if(path==="/v1/capabilities")json={agent_backends:["codex"]};
    if(path==="/v1/models")json.data=[{id:"test0",name:"모델",default:true}];
    if(path==="/v1/sessions")json={data:[session],next_offset:null};
    if(path.endsWith("/instant")||path.endsWith(instant.session_id))json=instant;
    if(path==="/v1/tool-library")json={tools:[{id:"t",kind:"native",name:"test",version:"abcd",bindings:[]}],configuration:{retries:1},optimization:{policy:{}},issues:[],skill_count:2};
    if(path.endsWith("/diagnostics"))json={items:[{tool_id:"t",status:"declared",version:"abcd"}],running:false};
    if(path.endsWith("/shares"))json={items:[]};
    if(path.endsWith("/runner/files")){
      if(req.method()==="POST"){
        const op=req.postDataJSON();
        if(op.action==="usage"){
          if(op.channel==="instant")return route.fulfill({status:403,json:{error:{code:"runner_file_access_required"}}});
          json={groups:{projects:16384},other:0};
        }else{
          fileOps.push(op);
          if(op.action==="inspect")json={tree:"hash",folders:0,files:1,bytes:2048};
          else if(op.action==="read")json={content:"dGVzdA=="};
          else if(op.action==="download")json={url:"/v1/mock-download"};
          else return route.fulfill({status:409,json:{error:{code:"invalid_runner_request"}}});
        }
      }else{
        const folder=params.get("path"),bin=params.get("trash")==="true";
        const files=(bin?["old.txt"]:folder?["notes.txt","bundle.zip","자료"]:["projects"]).map(name=>({
          name,directory:["projects","자료"].includes(name),path:folder?folder+"/"+name:name,
          token:"token",trash:bin?"abc":undefined,size:2048,modified:1700000000}));
        json={manage:params.get("channel")==="general",files,count:files.length,used:1024,free:8192};
      }
    }
    if(path==="/v1/mock-download")return route.fulfill({body:"test",contentType:"application/octet-stream"});
    if(path.endsWith("/runner/channels"))json={enabled,channels};
    if(path.endsWith("/runner/storage")){
      if(diskOffline)return route.fulfill({status:409,json:{error:{code:"runner_disconnected"}}});
      json={enabled,channels,capacity:enabled && (channels.general||channels.instant)?
        {total:128*2**30,used:78*2**30,free:48*2**30}:null};
    }
    if(req.method()==="PUT" && path.includes("/runner/")){
      const channel=path.split("/").pop(),{connected}=req.postDataJSON();
      assert(Object.hasOwn(channels,channel));
      assert.equal(typeof connected,"boolean");
      writes.push([channel,connected]);
      if(rejectSave)return route.fulfill({status:403,json:{error:{code:"runner_disabled"}}});
      channels[channel]=connected;
      json={channel,connected};
    }
    if(path.endsWith("/runner/execution")){
      if(offline)return route.fulfill({status:409,json:{error:{code:"isolation_unavailable"}}});
      json={slots:5,occupied,waiting:occupied===5?3:0,oldest_seconds:occupied===5?122:null};
    }
    return route.fulfill({json});
  });
  const press=selector=>touch?page.tap(selector):page.click(selector);
  const fit=async s=>assert(await page.locator(s).evaluate(e=>e.scrollWidth<=e.clientWidth+1),s+" overflow "+width);
  const shot=async name=>{if(process.env.SHOTS && [390,1280,320,740,641,820].includes(width))await page.screenshot({path:process.env.SHOTS+"/"+name+width+".png"})};
  const menu=async()=>{if(narrow)await press("#chat-settings-back")};
  await page.goto("https://localhost:5447/conversions");
  await press("#show-sessions");await press("#show-chat-settings");await press("#library-settings-nav");await press("[data-library=list]");
  await page.locator("#library-search").waitFor();
  await fit("#library-settings-panel");
  await shot("library");
  assert.equal(await page.locator("#library-runner, #storage-nav").count(),0);
  const check=await page.locator("#diagnose-all").boundingBox(),refresh=await page.locator("#library-refresh").boundingBox();
  const bar=await page.locator(".library-bar").last().boundingBox();
  assert(check.width>=44 && refresh.x-check.x-check.width<6 && Math.abs(bar.x+bar.width-refresh.x-refresh.width)<2);
  for(const name of ["전체 검증","새로고침"])assert(await page.getByRole("button",{name,exact:true}).locator("svg").isVisible());
  await press("#diagnose-all");await page.getByText("등록 확인 1개").waitFor();
  await press("#library-refresh");await page.getByText("미검증 1개").waitFor();
  await press("[data-library=shares]");await page.getByText("서버 공용 도구 · 0").waitFor();
  assert(!calls.some(x=>x.includes("/runner/")));
  const visible=s=>page.locator(s).isVisible();
  const runnerBack=()=>press("#chat-settings-back");
  const split=async (tab,pane)=>{
    assert(!await visible(".session-settings-nav"));
    assert(await visible("#chat-settings-back"));
    assert(await visible(tab+'[aria-current="page"]'));
    const left=await page.locator(tab).boundingBox(),right=await page.locator(pane).boundingBox();
    assert(left.x+left.width<right.x);
    await fit(pane);
  };
  await menu();await press("#task-runner-settings-nav");
  if(narrow){
    assert(!await visible("#runner-content"));
    await shot("task");
    await press("#runner-status-tab");
  }
  await page.locator("#runner-disk progress").waitFor();
  if(!narrow)await split("#runner-status-tab","#runner-content");
  assert(!calls.some(x=>x.includes("/runner/files")));
  assert.equal(await page.locator(".disk-meter").evaluate(el=>el.value/el.max),78/128);
  assert((await page.locator("#runner-disk").innerText()).includes("48.00 GiB"));
  assert(!await visible("#runner-controls"));
  await fit("#runner-disk");await page.locator("#runner-disk").evaluate(e=>Promise.all(e.getAnimations({subtree:true}).map(a=>a.finished)));
  await shot("disk");
  assert.equal(await page.locator("#general-settings-panel #general-runner,#general-settings-panel #instant-runner").count(),0);
  const checkSwitch=async (channel,on,disabled=false)=>{
    const input=page.locator("#"+channel+"-runner"),state=page.locator("#"+channel+"-runner-state");
    await page.waitForFunction(([name,on,disabled])=>{
      const toggle=document.getElementById(name+"-runner");
      return toggle.checked===on && toggle.disabled===disabled &&
        document.getElementById(name+"-runner-state").textContent===(on?"연결 켜짐":"연결 꺼짐");
    },[channel,on,disabled]);
    const a=await state.boundingBox(),b=await input.boundingBox();
    assert(a.x+a.width<=b.x && Math.abs(a.y+a.height/2-b.y-b.height/2)<3);
    assert.equal(await input.getAttribute("role"),"switch");
  };
  await checkSwitch("general",true);await checkSwitch("instant",false);
  await press("#general-runner");await checkSwitch("general",false);
  await page.getByText(/연결하면 저장공간이 표시됩니다/).waitFor();
  assert(!await visible(".disk-meter"));await checkSwitch("instant",false);
  await page.locator("#instant-runner").focus();await page.keyboard.press("Space");
  await checkSwitch("instant",true);await checkSwitch("general",false);
  await page.locator(".disk-meter").waitFor();
  rejectSave=true;
  await press("#general-runner");await page.getByText(/연결 설정 저장 실패/).waitFor();
  await checkSwitch("general",false);await checkSwitch("instant",true);
  rejectSave=false;diskOffline=true;
  await press("#runner-disk button");await page.getByText(/선택한 채널의 Ubuntu Runner 연결을 확인하세요/).waitFor();
  await checkSwitch("instant",true);await press("#instant-runner");await checkSwitch("instant",false);
  diskOffline=false;enabled=false;await press("#runner-disk button");
  await page.getByText(/키 설정에서 Ubuntu Runner 사용을 허용/).waitFor();
  await checkSwitch("general",false,true);await checkSwitch("instant",false,true);
  enabled=true;await press("#runner-disk button");await checkSwitch("general",false);
  await press("#general-runner");await checkSwitch("general",true);
  await page.locator(".disk-meter").waitFor();
  assert.deepEqual(writes,[["general",false],["instant",true],["general",true],["instant",false],["general",true]]);
  if(narrow)await runnerBack();
  await press("#runner-explore");
  await page.locator("#runner-items button").first().waitFor();
  if(!narrow)await split("#runner-explore","#runner-content");
  assert(!await visible("#runner-manager"));
  await fit("#runner-content .decision-body");await fit("#runner-content .decision-actions");
  if(await page.locator("#runner-channel").inputValue()!=="general"){
    await press("#runner-channel-trigger");await page.getByRole("option",{name:"일반 대화",exact:true}).click();
    await page.locator("#runner-bin").waitFor();
  }
  await shot("files");
  const sortButton=page.locator("#runner-sort-trigger"),sortList=page.locator("#runner-sort-list");
  async function openSort(selected){
    await press("#runner-sort-trigger");
    await sortList.evaluate(el=>Promise.all(el.getAnimations().map(a=>a.finished)));
    assert.equal(await sortButton.getAttribute("aria-expanded"),"true");
    assert.equal(await sortButton.locator("svg").count(),1);
    assert.equal(await sortButton.textContent(),"");
    assert.deepEqual(await sortList.getByRole("option").allTextContents(),["이름순","큰 파일순","최근 수정순"]);
    assert.equal(await sortList.locator('[aria-selected=true]').textContent(),selected);
    assert((await sortButton.getAttribute("title")).includes(selected));
    const trigger=await sortButton.boundingBox(), list=await sortList.boundingBox();
    const bounds=await page.locator("#runner-browser").boundingBox();
    assert(list.y>=trigger.y+trigger.height && list.y+list.height<=height+1);
    assert(list.x>=bounds.x-1 && list.x+list.width<=bounds.x+bounds.width+1);
    assert.equal(await sortList.evaluate(e=>getComputedStyle(e).fontSize),
      await page.locator("#runner-channel-trigger").evaluate(e=>getComputedStyle(e).fontSize));
  }
  assert.equal(await page.locator("#runner-controls .dropdown-trigger").count(),1);
  assert(await page.locator("#runner-order + #runner-bin").isVisible());
  const binBox=await page.locator("#runner-bin").boundingBox(), sortBox=await sortButton.boundingBox();
  assert(sortBox.x+sortBox.width<=binBox.x && sortBox.width>=44 && Math.abs(sortBox.y-binBox.y)<1);
  await openSort("이름순");await shot("sort");
  await press('#runner-sort-list [role=option]:nth-child(2)');
  await page.waitForFunction(()=>document.getElementById("runner-sort").value==="size");
  await page.locator("#runner-items button").first().waitFor();
  assert(calls.some(x=>x.includes("/runner/files?") && x.includes("sort=size")));
  await openSort("큰 파일순");await page.keyboard.press("Escape");
  assert.equal(await sortButton.getAttribute("aria-expanded"),"false");
  assert(await visible("#runner-browser"));
  await openSort("큰 파일순");await page.keyboard.press("End");await page.keyboard.press("Enter");
  await page.waitForFunction(()=>document.getElementById("runner-sort").value==="modified");
  await press("#runner-channel-trigger");await page.getByRole("option",{name:"Instant"}).click();
  await page.getByText(/목록 조회 전용/).waitFor();
  assert(calls.some(x=>x.includes("channel=instant")&&x.includes("sort=modified")));
  assert(!await visible("#runner-home"));
  assert.equal(await page.locator("#runner-actions button,#runner-items [aria-haspopup=menu]").count(),0);
  assert(!await visible("#runner-bin"));
  await openSort("최근 수정순");await press("#runner-path");
  assert.equal(await sortButton.getAttribute("aria-expanded"),"false");
  await press("#runner-items button");await page.getByText("notes.txt",{exact:false}).first().waitFor();
  if(width===820){
    await page.locator("#runner-query").fill("notes");
    const before=calls.filter(x=>x.includes("/runner/")).length;
    for(const w of [390,820]){
      await page.setViewportSize({width:w,height});
      await page.waitForFunction(v=>document.querySelector("#chat-settings").dataset.runnerView===v,w===390?"detail":"split");
      await page.waitForFunction(v=>history.state.modal===v,w===390?"runner-detail":"chat-settings-panel");
      assert.equal(await page.locator("#runner-query").inputValue(),"notes");
      assert.equal(await page.locator("#runner-channel").inputValue(),"instant");
      assert.equal(await page.locator("#runner-sort").inputValue(),"modified");
      assert.equal(await page.locator("#runner-path").textContent(),"/workspace/projects");
    }
    assert.equal(calls.filter(x=>x.includes("/runner/")).length,before);
  }
  if(narrow){
    await page.goBack();await page.locator("#runner-explore").waitFor();
  }else{
    await press("#runner-channel-trigger");await page.getByRole("option",{name:"일반 대화",exact:true}).click();
    await page.locator("#runner-actions input").waitFor();
  }
  await press("#runner-usage");
  if(await page.locator("#runner-channel").inputValue()==="instant"){
    await page.getByText("키 관리에서 Runner 파일 관리 권한을 허용하세요.").waitFor();
    await press("#runner-channel-trigger");await page.getByRole("option",{name:"일반 대화",exact:true}).click();
  }
  await page.getByText("프로젝트 · 16 KiB").waitFor();
  if(!narrow)await split("#runner-usage","#runner-content");
  assert(!await visible("#runner-sort-trigger"));await shot("usage");
  await press("#runner-storage button:last-child");await page.getByText("/workspace/projects").waitFor();
  if(!narrow)await split("#runner-explore","#runner-content");
  const tools=page.locator("#runner-actions .runner-tools");
  const tool=name=>tools.locator('[aria-label="'+name+'"]');
  const row=n=>page.locator("#runner-items .runner-row").nth(n);
  const menuItem=name=>page.getByRole("menuitem",{name,exact:true});
  const expectMenu=async()=>{
    await page.locator("#runner-menu").waitFor();
    await fit("#runner-menu-list");
    const box=await page.locator("#runner-menu").boundingBox();
    assert(box.x>=0 && box.y>=0 && box.x+box.width<=width+1 && box.y+box.height<=height+1,JSON.stringify(box));
  };
  const icons=["폴더 생성","파일 업로드","다운로드","수정","복사","이동","ZIP 압축","대화에 첨부","삭제"];
  await tool("다운로드").waitFor();
  assert.deepEqual(await tools.locator("button").evaluateAll(list=>list.map(b=>b.title)),icons);
  assert.equal(await tools.locator("svg path[d]").count(),9);
  assert.equal(await tools.locator("button:disabled").count(),7);
  await fit("#runner-actions");
  const first=row(0).locator(".settings-nav-item");
  await first.scrollIntoViewIfNeeded();
  if(touch){
    const cdp=await page.context().newCDPSession(page);
    const {x,y,width:w,height:h}=await first.boundingBox();
    const point={x:x+w/2,y:y+h/2};
    const send=(type,points)=>cdp.send("Input.dispatchTouchEvent",{type,touchPoints:points});
    if(width===390){
      await send("touchStart",[point]);
      await send("touchMove",[{...point,y:point.y-36}]);
      await send("touchEnd",[]);
      await page.waitForTimeout(550);
      assert(!await visible("#runner-menu"));
      await first.scrollIntoViewIfNeeded();
      const moved=await first.boundingBox();
      point.y=moved.y+moved.height/2;
    }
    await send("touchStart",[point]);
    await page.waitForTimeout(620);
    await send("touchEnd",[]);
    await page.waitForTimeout(120);
    await cdp.detach();
  }else await first.click({button:"right"});
  await expectMenu();
  assert.equal(await page.locator("#runner-menu-title").textContent(),"notes.txt");
  assert(await row(0).locator("input").isChecked());
  assert.equal(await tools.locator("button:disabled").count(),0);
  assert(await menuItem("대화에 첨부").isVisible());
  assert(!await menuItem("ZIP 압축 풀기").count());
  assert.equal(fileOps.length,0);
  await shot("rowmenu");
  await menuItem("복사").click();
  await page.locator("#runner-decision").waitFor();
  assert.equal(await page.locator("#runner-question").textContent(),"복사");
  await press("#runner-cancel");
  await page.waitForFunction(()=>!document.getElementById("runner-browser").inert);
  await page.locator("#runner-actions").scrollIntoViewIfNeeded();await shot("actions");
  await row(1).locator("input").check();
  assert(await tool("다운로드").isDisabled() && await tool("수정").isDisabled());
  await row(0).locator("[aria-haspopup=menu]").click();
  await expectMenu();
  assert.equal(await page.locator("#runner-menu-title").textContent(),"2개 선택");
  assert.equal(await menuItem("이름 변경").count(),0);
  await menuItem("삭제").click();
  await page.locator("#runner-decision").waitFor();
  assert.equal(await page.locator("#runner-question").textContent(),"휴지통으로 이동");
  assert((await page.locator("#runner-info").textContent()).includes("projects/bundle.zip"));
  await press("#runner-cancel");
  await page.waitForFunction(()=>!document.getElementById("runner-browser").inert);
  assert(fileOps.every(item=>item.action==="inspect"));
  await row(2).locator(".settings-nav-item").press("Shift+F10");
  await expectMenu();
  assert.equal(await page.locator("#runner-menu-title").textContent(),"자료");
  assert.equal(await page.locator("#runner-items input:checked").count(),1);
  assert.equal(await menuItem("대화에 첨부").count(),0);
  await page.keyboard.press("End");
  assert.equal(await page.evaluate(()=>document.activeElement.textContent),"삭제");
  await page.goBack();await page.locator("#runner-menu").waitFor({state:"hidden"});
  assert(await visible("#runner-browser"));
  await row(1).locator("[aria-haspopup=menu]").click();
  await expectMenu();
  assert.equal(await menuItem("수정").count(),0);
  await menuItem("ZIP 압축 풀기").click();
  await page.locator("#runner-decision").waitFor();
  await press("#runner-cancel");
  await page.waitForFunction(()=>!document.getElementById("runner-browser").inert);
  await first.click({button:"right"});await expectMenu();
  await page.keyboard.press("Escape");await page.locator("#runner-menu").waitFor({state:"hidden"});
  await tool("ZIP 압축").click();await page.locator("#runner-decision").waitFor();
  await press("#runner-cancel");
  await page.waitForFunction(()=>!document.getElementById("runner-browser").inert);
  if(width===1280 || width===390){
    await first.click({button:"right"});await expectMenu();
    const download=page.waitForEvent("download");
    await menuItem("다운로드").click();
    assert.equal((await download).suggestedFilename(),"notes.txt");
    await first.click({button:"right"});await expectMenu();
    const chooser=page.waitForEvent("filechooser");
    await menuItem("파일 업로드").click();
    await (await chooser).setFiles([]);
    await page.waitForFunction(()=>!document.getElementById("runner-browser").inert);
    await row(0).locator("input").check();
    await tool("이동").click();
    await page.locator("#runner-decision").waitFor();
    assert.equal(await page.locator("#runner-question").textContent(),"이동");
    await press("#runner-cancel");
    await page.waitForFunction(()=>!document.getElementById("runner-browser").inert);
    await tool("수정").click();
    await page.locator("#fullscreen-editor").waitFor();
    await page.goBack();await page.locator("#fullscreen-editor").waitFor({state:"hidden"});
    await row(0).locator("input").check();
    await tool("대화에 첨부").click();
    await page.locator("#runner-decision").waitFor();
    assert.equal(await page.locator("#runner-question").textContent(),"첨부할 대화 선택");
    await press("#runner-cancel");
    await page.waitForFunction(()=>!document.getElementById("runner-browser").inert);
    await press("#runner-bin");
    await tool("복원").waitFor();
    await row(0).locator("[aria-haspopup=menu]").click();await expectMenu();
    assert.equal(await menuItem("영구 삭제").count(),1);
    assert.equal(await menuItem("삭제").count(),0);
    await press("#runner-menu-close");await press("#runner-up");
    await tool("폴더 생성").waitFor();
  }
  await page.getByRole("button",{name:"폴더 생성",exact:true}).click();
  await page.locator("#runner-decision").waitFor();
  await page.goBack();await page.locator("#runner-decision").waitFor({state:"hidden"});
  assert(await visible("#runner-content"));
  if(narrow)await runnerBack();
  await runnerBack();await press("#tool-runner-settings-nav");
  const pie=page.locator(".slot-pie");
  const checkPie=async n=>{
    await page.getByRole("img",{name:"공용 슬롯 5개 중 "+n+"개 사용 중"}).waitFor();
    assert.equal(await pie.evaluate(e=>e.style.getPropertyValue("--used")),n*20+"%");
    assert(await pie.evaluate(e=>getComputedStyle(e).backgroundImage.includes("conic-gradient")));
  };
  await checkPie(2);
  assert.equal(await page.locator("#runner-env-tab,#runner-environments").count(),0);
  if(!narrow)await split("#runner-jobs-tab","#runner-jobs");
  await fit("#runner-jobs");await shot("jobs");
  occupied=5;await press(narrow?"#runner-jobs button":"#runner-jobs-tab");await checkPie(5);
  await page.getByText("2분 2초",{exact:true}).waitFor();
  await shot("busy");
  offline=true;await press("#runner-jobs button");
  await page.getByText("격리 실행 제어기에 연결할 수 없습니다.").waitFor();
  assert(!await pie.isVisible());
  offline=false;occupied=0;await press("#runner-jobs button");await checkPie(0);
  if(width===820){
    await page.evaluate(()=>window.chatTheme.set("midnight-slate"));await shot("dark");
    occupied=3;await page.getByRole("img",{name:"공용 슬롯 5개 중 3개 사용 중"}).waitFor({timeout:12500});
    await checkPie(3);
  }
  assert(!calls.some(x=>x.includes("/runner/environments")||x.startsWith("DELETE")));
  await page.evaluate(()=>window.runnerFiles.open("general",()=>{}));
  await page.locator("#runner-items button").first().waitFor();
  assert(!await page.locator("#runner-channel-trigger").isVisible());
  assert.equal(await page.locator("#runner-actions .plain-icon,#runner-items [aria-haspopup=menu]").count(),0);
  assert(await page.locator("#runner-sort-trigger").isVisible());
  await openSort("이름순");await page.keyboard.press("Escape");
  await press("#runner-close");
  await page.goBack();await page.locator("#schedule-settings-nav").waitFor();
  await press("#schedule-settings-nav");await page.locator("#schedule-tabs").waitFor();
  await page.goBack();await page.locator("#task-runner-settings-nav").waitFor();
  await press("#task-runner-settings-nav");
  await press("#runner-explore");
  await page.locator("#runner-items button").first().waitFor();
  await press("#close-chat-settings");await page.waitForFunction(()=>!history.state?.modal);
  await press("#show-sessions");await press("#show-chat-settings");
  await page.locator("#task-runner-settings-nav").waitFor();
  assert(!await visible("#runner-content"));
  assert.deepEqual(errors,[]);
  await page.close();console.log("PASS",width,height);
}
(async()=>{
  const browser=await chromium.launch();
  try{for(const size of [[1280,850],[390,844],[320,640],[740,360],[641,840],[640,840],[820,980]])await check(browser,...size)}
  finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
