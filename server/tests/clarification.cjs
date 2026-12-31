// Local browser regression with synthetic sessions, clarification replies in both timelines.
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
 if(u.endsWith('/history'))return r.fulfill({json:{data:[{turn_id:"q",status:"completed",input:{content:"질문"},
    message:{content:"언제?",clarification:{question:"언제?",options:["내일","모레"]}}}]}})
 if(u.endsWith('/chat')){
    sent.push(r.request().postDataJSON())
    return r.fulfill({json:{turn_id:"answer",status:"queued",input:null}})
 }
 return r.fulfill({status:401,json:{error:'unauthorized'}})
 })
 await p.goto('http://localhost/conversions')
 await p.evaluate(async style=>{
 el('signin').hidden=true;el('signin-loading').hidden=true;el('app').hidden=false;selected={session_id:'sess_'+'1'.repeat(32),chat_style:style,backend:'codex',model:'fake',status:'active'};models=[{backend:'codex',name:'테스트',id:'fake'}];clearTranscript()
 await loadHistory();intentTimeline.enter();updateControls()
 },style)
 await p.waitForTimeout(350)
 const approval=await p.evaluate(()=>{
   const card=approvalCard('/turn',{id:'edit',title:'스킬 수정',single_use:true,skill_edit:true,
      sdk_expansion:true,details:'추가 SDK · gateway.network'})
   return card.querySelector('.approval-primary').textContent
 })
 assert.equal(approval,'수정 및 이후 실행 허용')
 const form=p.locator('.clarification')
 await form.getByText('내일').click()
 assert.equal(await form.locator('input:checked').count(),1)
 await form.getByRole('button',{name:'답변 보내기'}).click()
 await p.waitForSelector('.clarification',{state:'detached'})
 assert.equal(sent.length,1)
 assert.equal(sent[0].reply_to_clarification,'q')
 assert.equal(sent[0].message,'내일')
 assert.equal(await p.locator('#messages .user').filter({hasText:'내일'}).count(),0)
 assert.deepEqual(errors,[])
 await p.close()
}}finally{await br.close()}})()
