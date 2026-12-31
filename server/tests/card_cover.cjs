// Local browser regression with synthetic sessions, collapsed previews in both timelines.
const {chromium}=require("playwright")
const fs=require("node:fs"),assert=require("node:assert/strict"),base=require("node:path").join(__dirname,"../app/")
;(async()=>{const br=await chromium.launch()
try{for(const width of [390,1280])for(const style of ['original','intent']){
 const p=await br.newPage({viewport:{width,height:840},hasTouch:true})
 const errors=[],sent=[]
 p.setDefaultTimeout(5000)
 p.on("pageerror",e=>{errors.push(e.message);console.log('error',e.message)})
 await p.route('**/*',async r=>{
 const u=new URL(r.request().url()).pathname
 const f=u==='/conversions'?'chat_web/index.html':u.replace('/conversions/','chat_web/').replace('/keys/','key_web/').replace('chat_web/markdown-it.js','chat_web/vendor/markdown-it.js')
 if (/^(chat|key)_web\//.test(f)&&!f.includes('..')&&fs.existsSync(base+f)&&fs.statSync(base+f).isFile())return r.fulfill({path:base+f})
 const id = "sess_"+"1".repeat(32)
 const basePath="/v1/sessions/"+id+"/turns/turn_"+"2".repeat(32)+"/artifacts/"
 if(u.endsWith('/history'))return r.fulfill({json:{data:[{turn_id:"q",created_at:"2026-12-30T06:25:00Z",completed_at:"2026-12-30T06:29:00Z",status:"completed",input:{content:"문서 보기"},
    message:{content:"완료",attachments:["메모.marui.json","마루 AI 의도 칩(Intent Chip) 4종 디자인 쇼케이스.html"].map((name,i)=>({
      name,url:basePath+i,kind:"file",preview:i?"ui":"interactive",inline:!i,preview_has_html:true
    }))}}]}})
 if(u.startsWith(basePath)){
   sent.push(u)
   return r.fulfill({contentType:'text/html',body:'<input><script>parent.postMessage({type:"marui-preview-height",height:230,ready:true},"*")</script>'})
 }
 return r.fulfill({status:401,json:{error:'unauthorized'}})
 })
 await p.goto('http://localhost/conversions')
 await p.evaluate(async style=>{
 el('signin').hidden=true;el('signin-loading').hidden=true;el('app').hidden=false;selected={session_id:'sess_'+'1'.repeat(32),chat_style:style,backend:'codex',model:'fake',status:'active'};models=[{backend:'codex',name:'테스트',id:'fake'}];clearTranscript()
 await loadHistory();intentTimeline.enter();updateControls()
 },style)
 await p.waitForTimeout(350)
 const covers=p.locator('#messages .card-cover:visible')
 const entries=p.locator('#messages [data-preview-width]')
 assert.equal(await covers.count(),2)
 assert.equal(sent.length,0)
 const first=entries.first()
 const second=entries.last()
 const open=first.getByRole('button',{name:'메모 열기'})
 await open.waitFor()
 const cover=first.locator('.card-cover')
 async function checkCover(target) {
   assert.equal(await target.locator("time").textContent(),"12월 30일 오후 3:29")
   assert(await target.evaluate(e=>{
     const rect=sel=>e.querySelector(sel).getBoundingClientRect()
     const style=getComputedStyle(e), bounds=e.getBoundingClientRect()
     return style.backgroundColor==="rgb(255, 255, 255)" && style.borderTopColor==="rgb(0, 0, 0)" &&
       style.borderTopWidth==="1px" && rect("svg").right<rect(".card-cover-name").left &&
       rect("time").top>=rect(".card-cover-name").bottom && rect("button").top>=rect("time").bottom &&
       bounds.right-rect("button").right<=14 && bounds.bottom-rect("button").bottom<=8 &&
       e.scrollWidth===e.clientWidth
   }))
 }
 await checkCover(cover)
 await first.locator('.preview-expand').click()
 const input=first.frameLocator('iframe').locator('input')
 await input.fill("보존")
 await first.locator('.preview-top button').click()
 await open.waitFor()
 assert.equal(await covers.count(),2)
 await open.click()
 assert.equal(await input.inputValue(),'보존')
 assert.equal(await covers.count(),1)
 await first.locator('.preview-expand').click()
 await first.locator('.preview-top button').click()
 await p.evaluate(()=>chatTheme.set(chatTheme.presets.find(t=>t.id!==chatTheme.current()).id))
 assert.equal(await input.inputValue(),'보존')
 await checkCover(second.locator(".card-cover"))
 assert.equal(sent.length,1)
 assert.equal(await second.locator('.card-cover').isVisible(),true)
 await p.evaluate(()=>loadHistory())
 assert.equal(await covers.count(),1)
 await p.evaluate(()=>{clearTranscript();return loadHistory()})
 assert.equal(await covers.count(),2)
 assert.deepEqual(errors,[])
 await p.close()
}}finally{await br.close()}})()
