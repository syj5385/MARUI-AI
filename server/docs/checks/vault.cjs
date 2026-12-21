// Exercise the production vault controls with synthetic data only.
const fs=require("node:fs"), assert=require("node:assert/strict"),{chromium}=require("playwright");
const source=fs.readFileSync("app/chat_web/app.js","utf8");
function fragment(a,b){
  const pos=source.indexOf(a),end=source.indexOf(b,pos+1);
  assert(pos>=0 && end>pos,a);
  return source.slice(pos,end);
}
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  for(const width of [360,740,1200]){
    const page=await browser.newPage({viewport:{width,height:width===740?360:760}});
    page.setDefaultTimeout(4000);
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.setContent('<main style="max-width:650px;margin:auto"></main>');
    for(const name of ["key_web","chat_web"])await page.addStyleTag({content:fs.readFileSync("app/"+name+"/style.css","utf8")});
    await page.addScriptTag({content:[
      fragment("function node(tag","function sessionAge"),
      fragment("function cardButton","function approveCard"),
      fragment("function bindDropdown","// The composer keeps"),
      fragment("const vaultPath=","function approvedPackagesPanel"),
      'const compactSettings=matchMedia("(max-width:40rem)"),describe=e=>e.message;',
      'const tool={name:"Device",version:"1".repeat(64),id:"t",target:"device",scopes:[{id:"chat",name:"일반 · Instant"}],fields:[{label:"Password",kind:"password",purpose:"인증",required:true,id:"password"}]};',
      'const data={revision:"one",tools:[tool],items:[],links:[],schedules:[]};let calls=0;',
      'async function api(path,method,body){if(method==="POST"){if(body.mode!=="auto"||body.values.password!=="synthetic")throw Error("wrong values");calls++;}return data;}',
      'document.querySelector("main").append(vaultPanel("t"));'
    ].join("\n")});
    await page.locator(".vault-panel summary").click();
    await page.getByText("Device 계정 연결").click();
    const form=page.locator("form");
    const inputs=form.locator('input:not([type="password"])');
    await inputs.nth(0).fill("device1");
    await inputs.nth(1).fill("fixture");
    await form.locator('input[type="password"]').fill("synthetic");
    await form.getByRole("button",{name:"비밀값 사용 수동 승인"}).click();
    await form.getByRole("option",{name:"자동 승인"}).click();
    await form.locator("button[type=submit]").click();
    await page.waitForFunction(()=>calls===1);
    assert.equal(await page.locator('input[type=password]').count(),0);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.evaluate(()=>vaultBind(document.querySelector("main"),data,tool,async()=>{}, {card:true,target:"device1"}));
    assert.equal(await page.locator("form input[readonly]").inputValue(),"device1");
    await page.getByRole("button",{name:"비밀값 사용 수동 승인"}).click();
    await page.keyboard.press("End");
    await page.keyboard.press("Enter");
    assert.equal(await page.locator("select").last().inputValue(),"");
    assert.deepEqual(errors,[]);
    console.log(width,"vault settings and card OK");
    await page.close();
  }
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
