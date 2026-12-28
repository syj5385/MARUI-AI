// Run from server/ with Playwright on NODE_PATH. All requests stay local.
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

async function check(browser, width) {
  const page = await browser.newPage({viewport:{width, height:840}, hasTouch:true, serviceWorkers:"block"});
  const errors = [], sent = [];
  page.setDefaultTimeout(5000);
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url()).pathname;
    const file = url === "/conversions" ? "chat_web/index.html"
      : url.replace("/conversions/", "chat_web/").replace("/keys/", "key_web/")
        .replace("chat_web/markdown-it.js", "chat_web/vendor/markdown-it.js");
    if (/^(chat_web|key_web)\/[\w.-]+(\/[\w.-]+)?$/.test(file) && fs.existsSync("app/"+file))
      return route.fulfill({path:path.resolve("app", file)});
    const turn = () => ({turn_id:"t"+sent.length, created_at:new Date().toISOString()});
    if (url.endsWith("/chat")) {
      sent.push(route.request().postDataJSON());
      return route.fulfill({status:202, json:{...turn(), status:"running"}});
    }
    if (url.includes("/turns/"))
      return route.fulfill({json:{...turn(), status:"completed", intent_parent:sent.at(-1).intent_parent,
        message:{content:"기기 확인 완료"}}});
    return route.fulfill({status:401, json:{error:"unauthorized"}});
  });
  await page.goto("http://localhost/conversions");
  await page.evaluate(() => {
    el("signin").hidden = el("signin-loading").hidden = true;
    el("app").hidden = false;
    selected = {session_id:"sess_"+"1".repeat(32), backend:"codex", model:"fake", status:"active"};
    models = [{backend:"codex", name:"테스트", id:"fake"}];
    clearTranscript();
    const make = (id,title,answer) => ({
      turn_id:id, input:{content:title+"해 줘"}, intent_chip:{title,icon:"home",keywords:["거실","오늘"]},
      status:"completed", created_at:new Date().toISOString(), message:{content:answer}
    });
    renderHistoryPage([make("a","거실 공기질 확인","공기청정기가 자동 모드로 작동 중이에요."),
      make("b","거실 실내 온도 확인","현재 온도는 18°C입니다.")],"s");
    updateControls();
    el("chat-settings").showModal();
    setSettingsView("conversation");
  });
  const click = selector => page.locator(selector).first().tap();
  const state = async (phase,focus="") => {
    await page.waitForFunction(([phase,focus]) => {
      const active = document.activeElement;
      return el("topic-sheet").dataset.phase === phase &&
        (active.tagName === "TEXTAREA" ? active.id || "thread" : "") === focus;
    },[phase,focus]);
    await page.evaluate(() => Promise.all(el("topic-sheet").getAnimations().map(a => a.finished)));
  };
  await click("#chat-style-trigger");
  await click("#chat-style-list .dropdown-item:nth-child(2)");
  await page.evaluate(() => {
    el("chat-settings").close();
    updateControls();
    el("history").scrollTop = 0;
  });
  await state("closed");
  const a = "[data-intent-id=a] .intent-field", b = "[data-intent-id=b] .intent-field";
  await click("[data-intent-id=a] .intent-title");
  assert.deepEqual(await page.evaluate(() => {
    const card = document.querySelector(".intent-card");
    const raw = card.querySelector(".intent-original .content"), action = card.querySelector(".intent-actions button");
    return [raw.getBoundingClientRect().bottom <= action.getBoundingClientRect().top,
      getComputedStyle(raw).fontSize === getComputedStyle(action).fontSize, getComputedStyle(raw).fontWeight];
  }), [true,true,"400"]);
  await click("[data-intent-id=a] .intent-title");
  async function toggleBoth() {
    for (const id of ["a","b"]) await click("[data-intent-id="+id+"] .intent-time");
  }
  await toggleBoth();
  assert.equal(await page.locator(".intent-group.is-folded").count(),2);
  const rails = await page.evaluate(() => Array.from(document.querySelectorAll(".intent-pin"),
    pin => getComputedStyle(pin,"::after").bottom));
  assert.equal(rails[0],rails[1]);
  await toggleBoth();

  await click(a);
  await page.fill(a,"첫 번째 초안");
  await page.goBack();
  await state("closed");
  await click("#topic-pen");
  await state("compact");
  await click("#send");
  await state("expanded","prompt");
  await page.goBack();
  await state("compact");
  await page.goBack();
  await state("closed");

  await click("#topic-pen");
  await state("compact");
  await click("#send");
  await page.fill("#prompt","새 질문 초안");
  await page.goBack();
  await state("expanded");
  await page.goBack();
  await state("closed");
  await click("#topic-pen");
  await state("expanded");
  assert.equal(await page.inputValue("#prompt"),"새 질문 초안");
  await click("#topic-close");
  await state("closed");

  await click(b);
  await page.fill(b,"그거 꺼 줘");
  await click("[data-intent-id=b] .intent-reply button");
  await page.waitForSelector("[data-intent-id=b] [data-intent-id=t1]");
  assert.equal(sent.length,1);
  assert.equal(sent[0].intent_parent,"b");
  assert.equal(await page.inputValue(a),"첫 번째 초안");
  assert.equal(await page.inputValue("#prompt"),"새 질문 초안");
  await click("#topic-pen");
  await state("expanded");
  await click("#send");
  await state("closed");
  assert.equal(sent.length,2);
  assert.equal(sent[1].show_intent,true);
  assert(!sent[1].intent_parent);
  assert(await page.evaluate(() => el("history").scrollWidth <= el("history").clientWidth));
  await page.evaluate(() => {
    el("chat-style").value = "original";
    el("chat-style").dispatchEvent(new Event("change"));
  });
  assert(await page.isHidden("#topic-pen"));
  assert(await page.isVisible("#prompt"));
  assert.equal(await page.locator(".intent-reply").count(),0);
  await page.fill("#prompt","기존 방식으로 질문");
  await click("#send");
  await page.waitForSelector('[data-turn-id="t3"]');
  assert.equal(sent.length,3);
  assert.equal(sent[2].message,"기존 방식으로 질문");
  assert(!("show_intent" in sent[2]) && !("intent_parent" in sent[2]));
  assert.deepEqual(errors,[]);
  await page.close();
  console.log(width,"passed");
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [390,1280,320]) await check(browser,width);
  } finally { await browser.close(); }
})();
