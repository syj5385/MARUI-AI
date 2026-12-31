// Local browser regression with synthetic sessions, including overlapping scroll requests.
const {chromium}=require("playwright")
const fs=require("node:fs"),assert=require("node:assert/strict"),base=require("node:path").join(__dirname,"../app/")
;(async()=>{const br=await chromium.launch()
try{for(const width of [390,1280])for(const style of ['original','intent']){
 const p=await br.newPage({viewport:{width,height:840},hasTouch:true,serviceWorkers:"block"})
 const errors=[],sent=[]
 p.setDefaultTimeout(2300)
 p.on("pageerror",e=>{errors.push(e.message);console.log('error',e.message)})
 await p.route('**/*',async r=>{
 const u=new URL(r.request().url()).pathname
 const f=u==='/conversions'?'chat_web/index.html':u.replace('/conversions/','chat_web/').replace('/keys/','key_web/').replace('chat_web/markdown-it.js','chat_web/vendor/markdown-it.js')
 if (/^(chat|key)_web\//.test(f)&&!f.includes('..')&&fs.existsSync(base+f)&&fs.statSync(base+f).isFile())return r.fulfill({path:base+f})
 if(u.endsWith('/history')){
   const q=new URL(r.request().url()).searchParams
   sent.push([q.get('recent'),q.get('limit'),q.get('cursor')])
   const end=Number(q.get('cursor')||65)
   const turns=[]
   for(let i=Math.max(1,end-29);i<=end;i++){
     const make=(key,extra={})=>({turn_id:key,status:'completed',input:{content:key},message:{content:'answer '+key},created_at:new Date().toISOString(),...extra})
     turns.push(make('q'+i))
     if(style==='intent')turns.push(make('r'+i,{intent_parent:'q'+i}))
   }
   await new Promise(resolve=>setTimeout(resolve,50))
   return r.fulfill({json:{data:turns,next_cursor:end>30?String(end-30):null}})
 }
 return r.fulfill({status:401,json:{error:'unauthorized'}})
 })
 await p.goto('http://localhost/conversions')
 await p.evaluate(async style=>{
 el('signin').hidden=true;el('signin-loading').hidden=true;el('app').hidden=false;selected={session_id:'sess_'+'1'.repeat(32),chat_style:style,backend:'codex',model:'fake',status:'active'};models=[{backend:'codex',name:'테스트',id:'fake'}];clearTranscript()
 await loadHistory();intentTimeline.enter();updateControls()
 },style)
 await p.waitForTimeout(350)
 const query=style==='intent'?'#messages > .intent-group':'#messages > .user'

 assert.equal(await p.locator(query).count(),30)
 assert.deepEqual(sent,[[style==='intent'?'topics':'turns','30',null]])
 for (const count of [60,65]) {
 const pos=await p.evaluate(q=>{
   const h=el('history');h.scrollTop=0
   window.anchor=document.querySelector(q)
   for(let n=0;n<3;n++) h.dispatchEvent(new WheelEvent('wheel',{deltaY:-100}))
   return window.anchor.getBoundingClientRect().top
 },query)
 await p.waitForFunction(({query,count})=>document.querySelectorAll(query).length===count,{query,count})
 await p.waitForTimeout(350)
 const after=await p.evaluate(()=>[anchor.getBoundingClientRect().top,el('history').scrollTop])

 assert(Math.abs(after[0]-pos)<5)
 if(style==='intent')assert.equal(await p.locator('.intent-follow').count(),count)
 }
 await p.evaluate(()=>{el('history').scrollTop=0;el('history').dispatchEvent(new WheelEvent('wheel',{deltaY:-100}))})
 await p.waitForTimeout(100)
 assert.equal(sent.length,3);assert.deepEqual(errors,[])
 await p.close()
}}finally{await br.close()}})()
