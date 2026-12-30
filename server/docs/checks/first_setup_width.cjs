// Run from server/ with Playwright on NODE_PATH. No real keys or network requests.
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

async function check(browser, width, height, font, ratio, later) {
  const page = await browser.newPage({viewport: {width, height}, hasTouch: width < 800});
  const errors = [], saves = [];
  page.setDefaultTimeout(5000);
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url()).pathname;
    const file = url === "/conversions" ? "chat_web/index.html"
      : url.replace("/conversions/", "chat_web/").replace("/keys/", "key_web/")
        .replace("chat_web/markdown-it.js", "chat_web/vendor/markdown-it.js");
    if (/^(chat_web|key_web)\/[\w.-]+(\/[\w.-]+)?$/.test(file) && fs.existsSync("app/" + file))
      return route.fulfill({path: path.resolve("app", file)});
    if (url === "/v1/settings/first-setup") {
      if (route.request().method() === "POST") {
        saves.push(route.request().postDataJSON());
        return route.fulfill({json: {reply: "첫 설정 완료"}});
      }
      return route.fulfill({json: {defaults: {name: "마루이", address: "사용자", personality: "친절하고 상냥하게"}}});
    }
    return route.fulfill({status: 401, json: {error: "unauthorized"}});
  });
  await page.goto("http://localhost/conversions");
  await page.waitForSelector("#signin:visible");
  await page.evaluate(([font, ratio]) => {
    el("signin").hidden = el("signin-loading").hidden = true;
    el("app").hidden = false;
    el("signed-out-nav").hidden = true;
    for (const [id, value] of [["chat-card-font", font], ["chat-card-width", ratio]]) {
      el(id).value = value;
      el(id).dispatchEvent(new Event("input"));
    }
    syncVisualViewport();
    newSession();
  }, [font, ratio]);
  const form = page.locator("#messages .first-setup");
  const size = await form.evaluate(f => {
    const pane = f.parentElement.getBoundingClientRect();
    const box = f.getBoundingClientRect();
    const inputs = Array.from(f.querySelectorAll("input"), e => e.getBoundingClientRect());
    return {
      width: box.width, expected: Math.min(pane.width, parseFloat(getComputedStyle(f).maxWidth)),
      offset: (box.left - pane.left) - (pane.right - box.right),
      overflow: f.scrollWidth - f.clientWidth,
      narrowest: Math.min(...inputs.map(r => r.width)),
      columns: inputs[0].top === inputs[1].top ? 2 : 1,
      font: parseFloat(getComputedStyle(f).fontSize)
    };
  });
  assert(Math.abs(size.width - size.expected) <= 1 && Math.abs(size.offset) <= 1, JSON.stringify(size));
  assert(size.overflow <= 1 && size.narrowest >= 200, JSON.stringify(size));
  assert.equal(size.font, font);
  assert.equal(size.columns, width >= 740 && font === 16 ? 2 : 1);
  await form.locator('[name="name"]').fill("모아");
  await form.locator('[name="address"]').fill("사용자");
  await form.locator('[name="personality"]').fill("간결하게");
  const action = form.getByRole("button", {name: later ? "다음에 하기" : "제출"});
  if (width < 800) await action.tap();
  else await action.press("Enter");
  await page.getByText("첫 설정 완료", {exact: true}).waitFor();
  assert.deepEqual(saves, [later ? {later:true, session_id:null}
    : {name:"모아", address:"사용자", personality:"간결하게", session_id:null}]);
  assert.deepEqual(errors, []);
  console.log(width, font, ratio, Math.round(size.width), size.columns, later ? "later" : "submit");
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const args of [[1280,840,16,80,false], [390,844,16,80,false], [390,844,16,40,true],
        [320,640,24,40,false], [740,360,16,100,true], [1024,768,24,80,true]])
      await check(browser, ...args);
  } finally { await browser.close(); }
})();
