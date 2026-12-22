// From server/, run with Playwright on NODE_PATH. LIVE=1 uses the deployed web assets.
// All session requests are mocked, including in live mode.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const origin = "https://localhost:5447";
const chat = origin + "/conversions";
const session = (n, name, extra = {}) => ({
  session_id: "sess_" + String(n).repeat(32), name, status: "active",
  backend: "codex", model: "test", ...extra,
});
const instant = session(1, "Instant", { instant: true });
const first = session(2, "첫 대화"), second = session(3, "다음 대화");
const service = session(4, "서비스 기록", { channel_type: "managed_service" });
const sessions = [first, second, service];

async function check(browser, android) {
  const page = await browser.newPage({
    ignoreHTTPSErrors: true, serviceWorkers: "block",
    ...(android ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.13 MaruiAndroidFileDownloads" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const sent = [];
  let limit = 500, failSave = false;
  if (!process.env.LIVE) {
    await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/, route => {
      const path = new URL(route.request().url()).pathname;
      const dir = path.startsWith("/keys/") ? "key_web" : "chat_web";
      const name = path === "/conversions" ? "index.html" : path.split("/").pop();
      return route.fulfill({ headers: { "content-security-policy": "default-src 'none'; script-src 'self'; style-src 'self'; worker-src 'self'; manifest-src 'self'; img-src 'self' blob:; frame-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'" }, path: "app/" + dir + "/" + (name === "markdown-it.js" ? "vendor/" : "") + name });
    });
  }
  await page.route("**/v1/**", async route => {
    const path = new URL(route.request().url()).pathname;
    const item = [instant, ...sessions].find(s => path.split("/")[3] === s.session_id);
    let json = { data: [], next_offset: null, services: [], settings: {} };
    if (path === "/v1/settings/general/attachment-limit") {
      assert.equal(route.request().method(), "PUT");
      if (failSave) return route.fulfill({status:503, json:{error:{code:"busy"}}});
      limit = route.request().postDataJSON().attachment_limit_mib;
    }
    if (path.startsWith("/v1/settings/general")) json.attachment_limit_mib=limit;
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = [{ id: "test", name: "test", default: true, image_input:true }];
    if (path === "/v1/sessions") json = route.request().method() === "POST" ? first : { data: sessions, next_offset: null };
    if (path.endsWith("/chat") || path.endsWith("/turns/turn_test")) {
      if (path.endsWith("/chat")) {
        const req=route.request();
        if(req.headers()["content-type"]==="application/vnd.marui.chat") {
          const body=req.postDataBuffer();
          const split=body.indexOf(10);
          const files=JSON.parse(body.subarray(0,split).toString()).attachments;
          const bytes = files.flatMap(f=>f.frame_sizes || [f.binary_size || 0]).reduce((n,v)=>n+v,0);
          assert.equal(body.length-split-1,bytes);
          sent.push(files);
        } else sent.push(req.postDataJSON().attachments);
      }
      json = { turn_id: "turn_test", status: "completed", message: { content: item.name + " 새 응답" } };
    }
    if (path === "/v1/sessions/instant") json = instant;
    if (item && path.endsWith(item.session_id)) json = item;
    if (item && path.endsWith("/history")) json.data = [{ status: "completed", message: { content: item.name + " 답변" } }];
    return route.fulfill({ json });
  });
  const groups = {
    text: ["py","js","html","css","java","kt"], document: ["pdf","doc","docx","hwp","hwpx","xls","xlsx","ppt","pptx"],
    archive: ["rar","7z","tar.gz"], audio: ["mp3","wav","m4a"],
  };
  const all = Object.entries(groups).flatMap(([kind, extensions]) => extensions.map(ext => ({ext,kind})));
  await page.goto(chat);
  await page.getByText("Instant 답변", {exact:true}).waitFor();
  assert.equal(await page.locator("#file-input").getAttribute("accept"), null);
  const click = selector => android ? page.tap(selector) : page.click(selector);
  await click("#show-sessions");
  await click("#show-chat-settings");
  await click("#display-settings-nav");
  const slider = page.locator("#attachment-limit");
  await slider.waitFor();
  assert.equal(await slider.inputValue(), "500");
  await slider.press("Home");
  await page.getByText("저장했습니다.", {exact:true}).waitFor();
  assert.equal(limit,1);
  if (process.env.SHOT) await page.screenshot({path:process.env.SHOT+(android?"-mobile":"-pc")+".png"});
  failSave = true;
  await slider.press("End");
  await page.locator("#attachment-limit-status").filter({hasText:"저장하지 못했습니다"}).waitFor();
  assert.equal(await slider.inputValue(), "1");
  assert(await page.locator("#display-settings-panel").evaluate(p=>p.scrollWidth<=p.clientWidth+1));
  await click("#close-chat-settings");
  await page.reload();
  await page.getByText("Instant 답변", {exact:true}).waitFor();
  await page.locator("#file-input").setInputFiles([
    {name:"README",mimeType:"application/octet-stream",buffer:Buffer.alloc(524288)},
    {name:"data.bin",mimeType:"application/octet-stream",buffer:Buffer.alloc(524289)}
  ]);
  await page.getByText(/첨부 총용량은 메시지당 1 MB/).first().waitFor();
  assert.equal(await page.locator("#attachments li").count(),0);
  await page.locator("#file-input").setInputFiles([
    {name:"README",mimeType:"application/octet-stream",buffer:Buffer.alloc(524288)},
    {name:"data.bin",mimeType:"application/octet-stream",buffer:Buffer.alloc(524288)}
  ]);
  await page.locator("#attachments li").nth(1).waitFor({state:"attached"});
  await click("#send");
  await page.locator("#attachments li").first().waitFor({state:"detached"});
  assert.deepEqual(sent.pop().map(f=>f.kind),["file","file"]);
  const png = Buffer.from(await page.evaluate(()=>document.createElement("canvas").toDataURL().split(",")[1]),"base64");
  await page.locator("#media-input").setInputFiles(Array.from({length:7},(_,i)=>({
    name:i+".png", mimeType:"image/png", buffer:png
  })));
  await page.locator("#attachments li").nth(6).waitFor({state:"attached"});
  await click("#send");
  await page.locator("#attachments li").first().waitFor({state:"detached"});
  const images = sent.pop();
  assert.equal(images.length,7);
  assert(images.every(f=>f.source_size===png.length && f.frame_sizes.length===1));
  for (const media of [false,true]) {
    const value = await page.evaluate(async ({media,png})=>{
      applyAttachmentLimit({attachment_limit_mib:500});
      const large = new File([new Uint8Array(png),new Uint8Array(51*1024*1024)],media?"a.png":"a.bin",{type:media?"image/png":"application/octet-stream"});
      const item=await prepareAttachment(large,media?"media":"text");
      return [item.kind,attachmentBytes([item])];
    },{media,png:Array.from(png)});
    assert.deepEqual(value,[media?"image":"file",png.length+51*1024*1024]);
  }
  for (let i=0; i<all.length; i+=4) {
    if (android && i===12) await page.setViewportSize({width:740,height:360});
    const batch=all.slice(i,i+4);
    const data=ext=>ext==="xlsx" ? require("node:fs").readFileSync("tests/locked-sample.xlsx") : Buffer.from("파일 "+i);
    await page.locator("#attach-picker").click();
    const chooser=page.waitForEvent("filechooser");
    await page.locator("#attach-file").click();
    await (await chooser).setFiles(batch.map(({ext})=>({
      name:"검증."+ext.toUpperCase(), mimeType:"application/octet-stream", buffer:data(ext),
    })));
    await page.locator("#attachments li:visible").first().waitFor();
    assert.equal(await page.locator("#attachments li").count(),batch.length);
    if (batch.length===4) await page.locator(".draft-files-toggle").click();
    await page.locator("#prompt").fill("첨부 검사 "+i);
    await page.locator("#send").click();
    await page.locator("#attachments li").first().waitFor({state:"detached"});
    assert.deepEqual(sent.at(-1),batch.map(({kind,ext})=>({
      name:"검증."+ext.toUpperCase(),kind,...(kind==="text"?{text:data(ext).toString()}:{data:data(ext).toString("base64")}),
    })));
  }
  assert.equal(sent.flat().length,21);
  await page.locator("#file-input").setInputFiles(Array.from({length:13},(_,i)=>({
    name:i+".txt",mimeType:"text/plain",buffer:Buffer.alloc(i?10:160000,97)
  })));
  await page.locator("#attachments li").nth(12).waitFor({state:"attached"});
  await page.locator("#send").click();
  await page.locator("#attachments li").first().waitFor({state:"detached"});
  assert.equal(sent.at(-1).length,13);
  assert.equal(sent.at(-1)[0].binary_size,160000);
  assert.deepEqual(errors, []);
  console.log("PASS", android ? "Android WebView UA" : "Desktop");
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const android of [false, true]) await check(browser, android);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
