// Run in Playwright Chromium against the local key UI. No real credentials or requests.
const {chromium} = require("playwright");
const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict");

async function verify(browser,width) {
  const page = await browser.newPage({viewport:{width,height:690}, serviceWorkers:"block"});
  page.setDefaultTimeout(4500);
  const changes = [];
  const key = {owner_id:"example",purpose:"예제",display_name:"연습",role:"user",backends:["codex"],
    runner_enabled:false,runner_ram_gib:4,tool_runner_ram_gib:2,runner_disk_gib:8,enabled:true,created_at:"2026-12-31T00:00:00Z"};
  await page.route("**/*", r => {
    const u = new URL(r.request().url()).pathname;
    if (u.startsWith("/v1/admin/keys")) {
      if (r.request().method() === "GET") return r.fulfill({json:{data:[key]}});
      changes.push(r.request().postDataJSON());
      return r.fulfill({json:key});
    }
    const file = u === "/keys" ? "key_web/index.html" : u.replace("/keys/","key_web/")
      .replace("/conversions/","chat_web/").replace("chat_web/markdown-it.js","chat_web/vendor/markdown-it.js");
    const asset = path.join(__dirname,"../app",file);
    if (/^(key|chat)_web\//.test(file) && !file.includes("..") && fs.existsSync(asset) && fs.statSync(asset).isFile())
      return r.fulfill({path:asset});
    return r.fulfill({status:404});
  });
  await page.goto("http://localhost/keys");
  await page.locator("#open-issue").click();
  const radios = form => page.locator("#"+form+"-form input[name=tool_runner_ram_gib]");
  assert.equal(await radios("issue").count(),3);
  assert.ok(await radios("issue").first().isChecked());
  await page.fill("#display-name","연습");
  await page.fill("#purpose","시험");
  await radios("issue").nth(2).locator("..").click();
  await page.locator("#issue-form button[type=submit]").click();
  await page.locator("#issued").waitFor();
  assert.equal(changes[0].tool_runner_ram_gib,3);
  await page.keyboard.press("Escape");
  await page.locator("#keys").getByRole("button",{name:"키 수정",exact:true}).click();
  assert.ok(await radios("edit").nth(1).isChecked());
  await radios("edit").first().locator("..").click();
  await page.locator("#edit-form button[type=submit]").click();
  await page.locator("#key-dialog").waitFor({state:"hidden"});
  assert.equal(changes[1].tool_runner_ram_gib,1);
  assert.equal(changes[1].runner_ram_gib,4);
  await page.close();
}
(async()=>{const browser=await chromium.launch();try{for(const width of [390,1220])await verify(browser,width);}finally{await browser.close();}})();
