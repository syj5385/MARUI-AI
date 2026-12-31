// No live services. Exercise the actual administrator panel at narrow and wide widths.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function check(browser,width,height) {
  const page=await browser.newPage({viewport:{width,height},serviceWorkers:"block"});
  page.setDefaultTimeout(4500);
  let requested=false;
  await page.route("**/*",route=>{
    const url=new URL(route.request().url()).pathname;
    if(url==="/v1/admin/keys")return route.fulfill({json:{data:[{owner_id:"example",purpose:"sample",
      created_at:"2026-12-31T00:00:00Z",enabled:true,backends:["codex"]}]}});
    if(url.endsWith("/memory-grants"))requested=true;
    if(url.endsWith("/packages"))return route.fulfill({json:{items:[]}});
    const file=url==="/keys"?"key_web/index.html":url.replace("/keys/","key_web/")
      .replace("/conversions/","chat_web/").replace("chat_web/markdown-it.js","chat_web/vendor/markdown-it.js");
    const asset=path.join(__dirname,"../app",file);
    if(/^(chat|key)_web\//.test(file)&&!file.includes("..")&&fs.existsSync(asset)&&fs.statSync(asset).isFile())
      return route.fulfill({path:asset});
    return route.fulfill({status:404});
  });
  await page.goto("http://localhost/keys");
  await page.getByRole("button",{name:"키 도구 연결 관리"}).click();
  await page.getByText("서버 공통 패키지 검토").click();
  await page.getByText("패키지 승인 대기 · 0개").waitFor();
  assert.equal(requested,false);
  assert.equal(await page.locator(".memory-tool").count(),0);
  assert.ok(await page.locator("#sdk-dialog .decision-body").evaluate(n=>n.scrollWidth<=n.clientWidth+1));
  await page.locator("#sdk-done").click();
  await page.close();
}

(async()=>{
  const browser=await chromium.launch();
  try {for(const [w,h] of [[360,720],[720,360],[1280,800]])await check(browser,w,h);}
  finally {await browser.close();}
})();
