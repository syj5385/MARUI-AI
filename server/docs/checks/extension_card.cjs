// Run with Playwright on NODE_PATH. Host controls use the production renderer and CSS.
const {chromium}=require("playwright"), fs=require("node:fs"), assert=require("node:assert/strict");
const read=file=>fs.readFileSync("app/"+file,"utf8");
const source=read("chat_web/app.js");
(async()=>{
 const browser=await chromium.launch({headless:true});
 try {
  for (const [width,height] of [[360,740],[740,360],[1200,800]]) {
   const page=await browser.newPage({viewport:{width,height}});
   page.setDefaultTimeout(3500);
   const errors=[];
   page.on("pageerror",e=>errors.push(e.message));
   await page.setContent('<body><main id="messages"><article class="assistant"></article></main></body>');
   for(const css of ["key_web/style.css","chat_web/style.css"]) await page.addStyleTag({content:read(css)});
   await page.addScriptTag({content:`
    let selected={session_id:"original"},viewToken=3,calls=0;
    const api=async(url,method,body)=>{
       if(body.password!=="fixture" || body.release!=="r".repeat(64)) throw Error("unexpected request");
       if(body.action==="deploy"?body.execution_mode!=="conditional":"execution_mode" in body) throw Error("bad mode");
       calls++;return {...pending,revision:3,actions:[],label:body.action==="deploy"?"배포 승인 완료":"반려됨"};
    };
    const describe=e=>e.message;
    ${source.slice(source.indexOf("function node(tag"),source.indexOf("function sessionAge("))}
    ${source.slice(source.indexOf("const extensionEndpoint"),source.indexOf("function showTurnOutcome("))}
    ${source.slice(source.indexOf("const executionLabels ="),source.indexOf(";",source.indexOf("const executionLabels ="))+1)}
    const pending={request_id:"ext_test",reason:"<img src=x>","revision":2,actions:["deploy","decline"],
      label:"검토",tool:"sample",capability:"gateway.sample",release:"r".repeat(64),
      review:{direct:true,changes:"긴 변경 내용 ".repeat(450),environment:"없음",impact:"합성 시험",tests:"통과",rollback:"a".repeat(64)}};
    function mount(){document.querySelector("article").replaceChildren();extensionCard(document.querySelector("article"),pending,"tid");}
    mount();
   `});
   for(const action of ["닫기","반려","배포 승인"]) {
    await page.evaluate(()=>mount());
    await page.locator(".extension-actions button").first().click();
    assert.equal(await page.locator("img").count(),0);
    assert.equal(await page.getByRole("radio").count(),3);
    assert(await page.getByRole("radio",{name:"수동 승인"}).isChecked());
    await page.getByRole("radio",{name:"조건부 승인"}).check();
    const entry=page.locator("dialog input[type=password]");
    await entry.fill("fixture");
    await page.evaluate(()=>document.documentElement.dataset.theme="dark");
    assert.equal(await entry.inputValue(),"fixture");
    assert(await page.evaluate(()=> {
      const body=document.querySelector(".decision-body"),footer=document.querySelector(".decision-actions");
      body.scrollTop=body.scrollHeight;
      return body.scrollWidth<=body.clientWidth+1 && footer.getBoundingClientRect().bottom<=innerHeight &&
        body.querySelector("input[type=password]").getBoundingClientRect().bottom<=footer.getBoundingClientRect().top+1;
    }));
    await page.getByRole("button",{name:action,exact:true}).click();
    await page.waitForSelector(".extension-review",{state:"detached"});
    assert.equal(await page.locator(".extension-card").count(),1);
    assert.equal(await page.evaluate(()=>calls),["닫기","반려","배포 승인"].indexOf(action));
   }
   assert.deepEqual(errors,[]);
   await page.close();
   console.log(width,height,"passed");
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
