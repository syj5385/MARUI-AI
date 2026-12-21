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
      userAgent: "Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.12 MaruiAndroidFileDownloads" } : {}),
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const sent = [];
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
    if (path === "/v1/capabilities") json = { agent_backends: ["codex"] };
    if (path === "/v1/models") json.data = [{ id: "test", name: "test", default: true }];
    if (path === "/v1/sessions") json = route.request().method() === "POST" ? first : { data: sessions, next_offset: null };
    if (path.endsWith("/chat") || path.endsWith("/turns/turn_test")) {
      if (path.endsWith("/chat")) {
        const req=route.request();
        if(req.headers()["content-type"]==="application/vnd.marui.chat") {
          const body=req.postDataBuffer();
          const split=body.indexOf(10);
          const files=JSON.parse(body.subarray(0,split).toString()).attachments;
          assert.equal(files.length,10);
          assert.equal(files[0].binary_size,160000);
          assert.equal(body.length-split-1,160000);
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
  const accept = (await page.locator("#file-input").getAttribute("accept")).split(",");
  for (const {ext} of all) assert.ok(accept.includes("."+ext));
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
  await page.locator("#file-input").setInputFiles(Array.from({length:10},(_,i)=>({
    name:i+".txt",mimeType:"text/plain",buffer:Buffer.alloc(i?10:160000,97)
  })));
  await page.locator("#attachments li").nth(9).waitFor({state:"attached"});
  await page.locator("#send").click();
  await page.locator("#attachments li").first().waitFor({state:"detached"});
  assert.equal(sent.at(-1).length,10);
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
