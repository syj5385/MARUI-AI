const {chromium}=require("playwright")
const assert=require("node:assert/strict"), fs=require("node:fs"), path=require("node:path")
;(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH})
  try {
    const p=await browser.newPage({viewport:{width:390,height:844},hasTouch:true,serviceWorkers:"block"})
    p.setDefaultTimeout(3500)
    await p.route("**/*",route=>{
      const url=new URL(route.request().url()).pathname
      const file=url==="/conversions"?"chat_web/index.html":url.replace("/conversions/","chat_web/").replace("/keys/","key_web/").replace("chat_web/markdown-it.js","chat_web/vendor/markdown-it.js")
      const asset=path.join(__dirname,"../app",file)
      if(/^(chat|key)_web\//.test(file)&&!file.includes("..")&&fs.existsSync(asset)&&fs.statSync(asset).isFile())
        return route.fulfill({path:asset})
      return route.fulfill({status:401,json:{error:"unauthorized"}})
    })
    await p.goto("http://localhost/conversions")
    await p.evaluate(()=>{el("signin").hidden=true;el("app").hidden=false;el("show-chat-settings").click()})
    await p.locator("#display-settings-nav").click()
    for(const [width,height,split] of [[390,844,false],[600,700,true],[674,748,true],[748,674,true],[610,390,false],[611,690,true],[390,844,false]]) {
      await p.setViewportSize({width,height})
      const nav=p.locator(".session-settings-nav"),panel=p.locator("#display-settings-panel")
      await nav.waitFor({state:split?"visible":"hidden"})
      await panel.waitFor({state:"visible"})
      if(split) {
        const left=await nav.boundingBox(),right=await panel.boundingBox()
        assert(left.x+left.width<=right.x && right.width>=300, JSON.stringify({width,left,right}))
        await p.locator("#theme-settings-nav").click()
        await p.locator("#theme-settings-panel").waitFor()
        const theme=p.locator('#theme-options .theme-option[aria-checked="false"]').first()
        const choice=await theme.getAttribute("data-choice")
        await theme.click()
        assert.equal(await p.locator('#theme-options .theme-option[aria-checked="true"]').getAttribute("data-choice"),choice)
        await p.locator("#display-settings-nav").click()
      }
      assert(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1),String(width))
    }
    console.log("Fold settings passed at seven sizes")
  } finally {await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
