// Run with Node and Playwright Chromium. All HTTP traffic is intercepted.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function verify(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 550 }, serviceWorkers: "block" });
  page.setDefaultTimeout(5000);
  const pins = [];
  let memoryAnswer;
  const session = { session_id: "demo", name: "예제", chat_style: "intent", backend: "codex" };
  await page.route("**/*", route => {
    const url = new URL(route.request().url()).pathname;
    if (url === "/v1/sessions/demo/tool-jobs") {
      return route.fulfill({json:{jobs: memoryAnswer ? [] : [{job_id:"memory",turn_id:"test",name:"회의록",
        status:"running",created:"2026-12-31T08:30:00Z",question:{id:"one",kind:"memory_consent",
          question:"기억문서 삭제 승인", choices:["이번만 허용","항상 승인","취소"]}}]}});
    }
    if (url === "/v1/sessions/demo/tool-jobs/memory/answer") {
      memoryAnswer = route.request().postDataJSON();
      return route.fulfill({json:{accepted:true}});
    }
    if (url === "/v1/settings/memory/search-folders") {
      const {path, enabled} = route.request().postDataJSON();
      assert.equal(path, "meetings/");
      return route.fulfill({json:{search_folders:[
        {path, enabled}, {path:"meetings/2026/",enabled:true,inherited:!enabled}
      ]}});
    }
    if (url === "/v1/sessions/demo/pin") {
      assert.equal(route.request().method(), "POST");
      const value = route.request().postDataJSON().pinned;
      pins.push(value);
      session.pinned_at = value ? "2026-12-01T00:00:00Z" : null;
      return route.fulfill({ json: session });
    }
    if (url === "/v1/sessions") return route.fulfill({ json: {data: [session], next_offset: null} });
    if (url.endsWith("/controls")) return route.fulfill({ json: { secure: { name: "예제", target: "대상" } } });
    if (url.endsWith("/secure/challenge")) return route.fulfill({ json: {
      target: "대상", items: [], tool: { name: "예제", target: "대상",
        fields: [{ id: "sample", label: "입력", purpose: "테스트" }] }
    } });
    const file = url === "/conversions" ? "chat_web/index.html" : url.replace("/conversions/", "chat_web/")
      .replace("/keys/", "key_web/").replace("chat_web/markdown-it.js", "chat_web/vendor/markdown-it.js");
    const asset = path.join(__dirname, "../app", file);
    if (/^(chat|key)_web\//.test(file) && !file.includes("..") && fs.existsSync(asset) && fs.statSync(asset).isFile())
      return route.fulfill({ path: asset });
    return route.fulfill({ status: 401, json: { error: { code: "unauthorized" } } });
  });
  await page.goto("http://localhost/conversions");
  await page.locator("#signin").waitFor({ state: "visible" });
  await page.evaluate(() => {
    const tree = document.createElement("ul");
    tree.id = "test-memory";
    el("signin").append(tree);
    renderMemoryTree(tree, ["meetings/empty/", "meetings/notes.md"], null, () => {});
  });
  const memory = page.locator("#test-memory");
  for (const name of ["meetings", "empty"])
    await memory.locator("button.memory-tree-folder").filter({hasText:name}).evaluate(b => b.click());
  assert.ok(await memory.getByText("빈 폴더").isVisible());
  assert.ok(await memory.getByText("notes.md").isVisible());
  await memory.evaluate(t => t.remove());
  await page.evaluate(() => {
    const panel = el("memory-search");
    el("signin").append(panel);
    drawSearchFolders([{path:"meetings/",enabled:true},{path:"meetings/2026/",enabled:true}]);
    panel.open = true;
  });
  const parentFolder = page.locator("#memory-search input").first();
  const childFolder = page.locator("#memory-search input").last();
  assert.ok(await parentFolder.isChecked());
  await parentFolder.evaluate(b=>b.click());
  await page.waitForFunction(()=>document.querySelectorAll("#memory-search input:disabled").length===1);
  assert.ok(!await childFolder.isChecked());
  await parentFolder.evaluate(b=>b.click());
  await page.waitForFunction(()=>document.querySelectorAll("#memory-search input:checked:not(:disabled)").length===2);
  await page.locator("#memory-search").evaluate(panel=>panel.hidden=true);
  await page.evaluate(() => {
    el("signin").hidden = true;
    el("app").hidden = false;
    selected = { chat_style: "intent", session_id: "demo", backend: "codex" };
    const attachment = { name: "secure-input.marui.json", kind: "file", preview_has_html: false,
      preview: "interactive", url: "/v1/sessions/sess_" + "1".repeat(32) + "/turns/turn_" + "2".repeat(32) + "/artifacts/0" };
    renderHistoryPage([{ turn_id: "test", status: "completed", input: { content: "계정 연결" },
      message: { content: "보안 입력", attachments: [attachment] } }], selected.session_id);
  });
  await page.evaluate(()=>changeJobSession("demo"));
  const consent=page.locator(".memory-consent");
  await consent.waitFor();
  assert.deepEqual(await consent.locator("button").allTextContents(),["이번만 허용","항상 승인","취소"]);
  await consent.getByRole("button",{name:"취소",exact:true}).click();
  await consent.waitFor({state:"detached"});
  assert.equal(memoryAnswer.choice,"취소");
  assert.equal(memoryAnswer.id,"one");
  await page.getByText("보안 입력 열기", { exact: true }).click();
  const mode = page.locator(".secure-delivery .dropdown-trigger").nth(1);
  await mode.click();
  const auto = page.getByRole("option", { name: "자동 승인", exact: true });
  // Check before Playwright can scroll a covered item into view.
  const hit = await auto.evaluate(async item => {
    await Promise.all(item.parentElement.getAnimations().map(a => a.finished));
    const r = item.getBoundingClientRect();
    return document.elementFromPoint(r.x + r.width/2, r.y + r.height/2) === item;
  });
  assert.ok(hit);
  await auto.click();
  assert.equal(await mode.innerText(), "자동 승인");
  await mode.click();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  assert.equal(await mode.innerText(), "조건부 승인");
  if (width > 640) {
    const [left, right] = await page.evaluate(() => {
      el("chat-settings").showModal();
      const menu = document.querySelector(".settings-menu-scroll");
      const box = menu.querySelector(".card-list").getBoundingClientRect();
      return [box.left - menu.parentElement.getBoundingClientRect().left,
        menu.getBoundingClientRect().left + menu.clientWidth - box.right];
    });
    assert.ok(left >= 16 && Math.abs(left - right) < 1);
  }
  await page.evaluate(() => {
    el("chat-settings").close();
    clearTranscript();
    selected.chat_style = "original";
    renderHistoryPage([{turn_id: "answer", status: "completed",
      input: {content: "질문\\n둘째 줄"}, message: {content: "답변\\n둘째 줄"}}], selected.session_id);
    remember({...selected, name: "예제"});
  });
  const heights = () => page.evaluate(() => ["assistant","user"].map(role =>
    parseFloat(getComputedStyle(document.querySelector("#messages ." + role + " .content")).lineHeight)));
  const spacing = (role, percent) => page.evaluate(([name,value]) => {
    const slider = el("chat-" + name + "-spacing");
    slider.value = value;
    slider.dispatchEvent(new Event("input", { bubbles: true }));
  }, [role,percent]);
  const baseline = await heights();
  await spacing("answer",150);
  assert.ok((await heights()).every((h,i) => Math.abs(h - baseline[i] * [1.5,1][i]) < .01));
  await spacing("request",125);
  assert.ok((await heights()).every((h,i) => Math.abs(h - baseline[i] * [1.5,1.25][i]) < .01));
  for (const label of ["상단에 고정","고정 해제"]) {
    await page.locator('.session-row button[aria-label="' + label + '"]').first().evaluate(button => button.click());
    await page.waitForFunction(expected => !!document.querySelector("#pinned-session-list li") === expected, label === "상단에 고정");
  }
  assert.deepEqual(pins, [true,false]);
  await page.reload();
  assert.equal(await page.locator("#chat-answer-spacing").inputValue(), "150");
  assert.equal(await page.locator("#chat-request-spacing").inputValue(), "125");
  await page.locator("#chat-spacing-reset").evaluate(button => button.click());
  assert.equal(await page.locator("#chat-request-spacing").inputValue(), "100");
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [390, 1220]) await verify(browser, width);
  } finally { await browser.close(); }
})();
