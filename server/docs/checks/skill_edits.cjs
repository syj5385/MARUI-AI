// Run against a local fixture with a disposable owner and a multi-version skill.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
(async()=>{
  const browser=await chromium.launch();
  try {
    for(const [width,height] of [[1280,820],[390,844],[800,375]]){
      const page=await browser.newPage({serviceWorkers:"block",viewport:{width,height},...(width<900?{
        hasTouch:true,isMobile:true,userAgent:"Mozilla/5.0 (Linux; Android 15; wv) AppleWebKit/537.36 Chrome/144 Mobile Safari/537.36 MaruiAndroid/2.12"
      }:{})});
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      page.on("response",r=>{if(r.status()>=400 && r.status()!==401)console.log(new URL(r.url()).pathname,r.status());});
      page.setDefaultTimeout(5000);
      try{
        await page.goto("http://127.0.0.1:36897/conversions");
        await page.locator("#login-form button:enabled").waitFor();await page.fill("#gateway-key","gw_local_test_"+width);
        await page.press("#gateway-key","Enter");
        await page.waitForSelector("#login-form",{state:"hidden"});
        if(!await page.isVisible("#show-chat-settings")) await page.click("#show-sessions");
        await page.click("#show-chat-settings");
        await page.click("#library-settings-nav");
        await page.click("#chat-skill-list button");
        await page.click("#skill-versions summary");
        assert.match(await page.innerText("#skill-versions"),/사용자 설치/);
        page.on("dialog",d=>d.accept());
        for(const selector of ["#chat-export-skill","#chat-backup-skill"]){
          const download=page.waitForEvent("download");
          await page.click(selector);
          assert.equal((await download).suggestedFilename().endsWith("-marui.zip"),selector.includes("backup"));
        }
        const restored=page.waitForResponse(r=>r.url().endsWith("/v1/skills")&&r.request().method()==="PUT");
        await page.locator("#skill-versions button").first().click();
        assert((await restored).ok());
        await page.locator("#chat-skills-status").filter({hasText:"복원했습니다"}).waitFor();
        await page.click("#chat-skill-back");
        if(await page.isVisible("#chat-settings-back")) await page.click("#chat-settings-back");
        await page.click("#library-settings-nav");
        await page.click("[data-library=health]");
        await page.click("#library-optimization summary");
        const option=page.getByLabel("이전 도구 버전 정리",{exact:true});
        const before=await option.isChecked();
        const saved=page.waitForResponse(r=>r.url().endsWith("/optimization")&&r.request().method()==="PUT");
        await option.click();
        assert((await saved).ok());
        if(await page.isVisible("#chat-settings-back")) await page.click("#chat-settings-back");
        if(await page.isVisible("#library-settings-nav")){
          await page.click("#library-settings-nav");
          await page.click("#chat-skill-list button");
          await page.click("#skill-versions summary");
          assert.match(await page.innerText("#skill-versions"),/v4/);
          await page.click("#chat-skill-back");
          if(await page.isVisible("#chat-settings-back"))await page.click("#chat-settings-back");
        }
        await page.click("#library-settings-nav");
        await page.click("[data-library=health]");
        await page.locator("#library-optimization summary").waitFor();
        if(!(await option.isVisible()))await page.click("#library-optimization summary");
        assert.equal(await option.isChecked(),!before);
        assert.equal(await page.getByLabel("재생성 가능한 미사용 환경 정리",{exact:true}).isChecked(),false);
        await page.click("[data-library=sessions]");
        await page.locator("#library-sessions .catalog-row").first().waitFor();
        assert.equal(await page.locator("#library-sessions .catalog-row").count(),2);
        assert.match(await page.innerText("#library-sessions"),/read_again, read_one/);
        await page.click("#library-sessions button");
        await page.locator("#library-promote:visible").waitFor();
        assert.match(await page.innerText("#library-source-body"),/SKILL.md/);
        await page.click("#library-source-close");
        await page.getByRole("button",{name:"지침 확인 및 라이브러리 등록"}).click();
        await page.locator("#library-promote:visible").waitFor();
        assert.match(await page.innerText("#library-source-body"),/회의 결과/);
        await page.fill("#library-source-body input","회의 정리");
        const promotion=page.waitForResponse(r=>r.url().endsWith("/tool-library/sessions")&&r.request().method()==="POST");
        await page.click("#library-promote");
        const response=await promotion;
        assert(response.ok());
        assert.equal((await response.json()).instructions_only,true);
        await page.locator("#library-source").waitFor({state:"hidden"});
        await page.click("[data-library=skills]");
        await page.locator("#chat-skill-list button").filter({hasText:"회의 정리"}).waitFor();
        await page.locator("#chat-skill-list button").filter({hasText:"날짜 변환"}).click();
        assert.equal(await page.locator("#skill-tools button").count(),2);
        await page.locator("#skill-tools button").first().click();
        await page.locator("#library-back:visible").waitFor();
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        assert.deepEqual(errors,[]);
        console.log(width,height,"passed");
      }catch(e){console.log(errors,(await page.locator("body").innerText()).slice(-480));throw e;}
      finally{await page.close();}
    }
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
