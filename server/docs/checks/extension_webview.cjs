// Run on the MaruiAndroid debug WebView. No live form, password, API request, navigation or screenshot.
const {execFileSync}=require("node:child_process"),fs=require("node:fs"),assert=require("node:assert/strict");
const adb=(...args)=>execFileSync("adb",args,{encoding:"utf8"}).trim();
const pid=adb("shell","pidof","local.llmgateway.marui");
assert(/^\d+$/.test(pid));
const port=adb("forward","tcp:0","localabstract:webview_devtools_remote_"+pid);
const js=fs.readFileSync("app/chat_web/app.js","utf8");
const css=["key_web/style.css","chat_web/style.css"].map(p=>fs.readFileSync("app/"+p,"utf8")).join("\n");
(async()=>{
 let socket;
 try {
  const page=(await (await fetch("http://127.0.0.1:"+port+"/json/list")).json()).find(t=>t.type==="page" && ["/conversions","/keys","/marui","/guides","/"].includes(new URL(t.url).pathname));
  assert(page,"Marui chat is not open");
  socket=new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((ok,fail)=>{socket.onopen=ok;socket.onerror=fail});
  let i=0;
  const call=(method,params={})=>new Promise((ok,fail)=>{
   const id=++i;
   socket.onmessage=e=>{const r=JSON.parse(e.data);if(r.id===id)r.error?fail(Error(r.error.message)):ok(r.result);};
   socket.send(JSON.stringify({method,params,id}));
  });
  const frameId=(await call("Page.getFrameTree")).frameTree.frame.id;
  const {executionContextId}=await call("Page.createIsolatedWorld",{frameId,worldName:"marui-extension-layout"});
  const expression=`(async()=>{
    const host=document.createElement("div");
    host.inert=true;
    host.setAttribute("aria-hidden","true");
    const rule=new CSSStyleSheet();
    rule.replaceSync(":host{position:fixed!important;left:-2000px!important;top:0!important;visibility:hidden!important;width:320px!important;pointer-events:none!important;}");
    const shadow=host.attachShadow({mode:"closed"});
    const styles=new CSSStyleSheet();styles.replaceSync(${JSON.stringify(css)});
    shadow.adoptedStyleSheets=[styles,rule];
    const article=document.createElement("article");shadow.append(article);
    document.body.append(host);
    try {
     const selected={session_id:"test"},viewToken=1;
     const api=async()=>{throw Error("Network disabled")};
     ${js.slice(js.indexOf("function node(tag"),js.indexOf("function sessionAge("))}
     ${js.slice(js.indexOf("const extensionEndpoint"),js.indexOf("function extensionReview("))}
     extensionCard(article,{revision:1,state:"requested",label:"개발 승인 대기",reason:"합성 시험",tool:"example",capability:"gateway."+"a".repeat(68),actions:["reject","develop"]},"test");
     const card=article.querySelector(".extension-card");
     return {width:card.clientWidth,overflow:card.scrollWidth-card.clientWidth,buttons:card.querySelectorAll("button").length,
       entries:shadow.querySelectorAll("input").length,webView:navigator.userAgent.includes("wv")};
    } finally {host.remove();}
   })()`;
  const value=await call("Runtime.evaluate",{expression,contextId:executionContextId,returnByValue:true,awaitPromise:true});
  if(value.exceptionDetails)throw Error(value.exceptionDetails.exception?.description || "layout failed");
  const result=value.result.value;
  console.log(result);
  assert(result.webView && result.width>0 && result.width<=320 && result.overflow<=1 && result.buttons===3 && !result.entries);
 }finally{socket?.close();adb("forward","--remove","tcp:"+port);}
})().catch(error=>{console.error(error.message);process.exitCode=1});
