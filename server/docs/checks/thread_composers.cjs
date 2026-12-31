// Run from server/ with Playwright on NODE_PATH. All requests stay local.
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

async function check(browser, width) {
  const page = await browser.newPage({viewport:{width, height:width===740?360:width===393?852:840}, hasTouch:true, isMobile:width===393});
  const errors = [], sent = [], edits = [];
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
    if (url.endsWith("/turns/a/intent-chip")) {
      assert.equal(route.request().method(),"PUT");
      edits.push(route.request().postDataJSON());
      if (edits.length === 1) return route.fulfill({status:503,json:{error:{code:"unavailable"}}});
      return route.fulfill({json:{intent_chip:{...edits.at(-1),icon:"home",edited:true}}});
    }
    if (url.includes("/turns/"))
      return route.fulfill({json:{...turn(), status:"completed", intent_parent:sent.at(-1).intent_parent,
        message:{content:"기기 확인 완료"}}});
    return route.fulfill({status:401, json:{error:"unauthorized"}});
  });
  await page.goto("http://localhost/conversions");
  // Wait for the mocked 401 before replacing the sign-in screen.
  await page.waitForSelector("#signin:visible");
  const layoutOnly = process.argv.includes("--layout");
  await page.evaluate(layoutOnly => {
    el("signin").hidden = el("signin-loading").hidden = true;
    el("app").hidden = false;
    el("signed-out-nav").hidden = true;
    el("show-sessions").hidden = false;
    syncVisualViewport();    selected = {session_id:"sess_"+"1".repeat(32), backend:"codex", model:"fake", status:"active"};
    models = [{backend:"codex", name:"테스트", id:"fake"}];
    clearTranscript();
    const make = (id,title,answer) => ({
      turn_id:id, input:{content:title+"해 줘"}, intent_chip:{title,icon:"home",keywords:["거실","오늘"]},
      status:"completed", created_at:new Date().toISOString(), message:{content:answer}
    });
    if (layoutOnly) {
      selected.chat_style="intent";
      intentTimeline.enter();
      renderHistoryPage([make("a","거실 공기질 확인","확인했습니다."),
        {...make("b","다시 확인","자동 모드입니다."),intent_parent:"a"}],"s");
      updateControls();
      return;
    }
    renderHistoryPage([make("a","거실 공기질 확인","공기청정기가 자동 모드로 작동 중이에요."),
      make("b","거실 실내 온도 확인","현재 온도는 18°C입니다.")],"s");
    updateControls();
    el("chat-settings").showModal();
    setSettingsView("conversation");
  }, layoutOnly);
  if (layoutOnly) {
    const root=page.locator('[data-intent-id="a"]');
    await root.locator(".intent-follow").waitFor();
    await root.locator(".intent-chevron").first().click();
    await root.locator(".intent-original").first().waitFor();
    await root.evaluate(group=>{
      const card=group.querySelector(".intent-card");
      for (const {id} of chatTheme.presets) {
        chatTheme.set(id);
        const box=card.getBoundingClientRect(), bounds=group.getBoundingClientRect();
        const rem=parseFloat(getComputedStyle(document.documentElement).fontSize);
        const marker=group.querySelector(".intent-mark").getBoundingClientRect();
        if (Math.abs(box.left-bounds.left-2.3*rem)>1 || Math.abs(bounds.right-box.right-1.05*rem)>1 ||
            Math.abs(marker.left+marker.width/2-bounds.left-1.05*rem)>1 || marker.right>=box.left ||
            getComputedStyle(group,"::before").width!=="2px" ||
            getComputedStyle(group.querySelector(".intent-pin"),"::after").width!=="2px")
          throw Error(id+" unexpected timeline gutter");
        for (const selector of [".message.assistant .content", ".intent-follow .message.user .content", ".intent-follow .message.assistant .content"]) {
          if (!group.querySelector(selector)) throw Error(selector+" missing "+Array.from(group.querySelectorAll(".content"), c=>c.parentElement.className));
          const rect=group.querySelector(selector).getBoundingClientRect();
          const indent=selector.includes(".user") ? .6*rem+3 : 0;
          if (Math.abs(rect.left-box.left-indent)>1 || Math.abs(rect.right-box.right)>1)
            throw Error(id+" misaligned "+selector+" "+JSON.stringify({rect,box}));
        }
      }
    });
    const title=root.locator(".intent-title").first(), answer=root.locator(".intent-answer").first();
    const mark=root.locator(".intent-mark path").first();
    assert.equal(await mark.getAttribute("d"),"M5 12h14");
    await title.click();
    assert(!await answer.isVisible());
    assert.equal(await mark.getAttribute("d"),"M5 12h14M12 5v14");
    await title.click();
    assert.equal(await mark.getAttribute("d"),"M5 12h14");
    assert(await answer.isVisible());
    assert.deepEqual(errors,[]);
    await page.close();
    console.log(width,"layout passed");
    return;
  }
  const click = async selector => {
    const target = page.locator(selector).first();
    await target.waitFor({state:"visible"});
    await target.tap();
  };
  const state = async (phase,focus="") => {
    await page.waitForFunction(([phase,focus]) => {
      const active = document.activeElement;
      return el("topic-sheet").dataset.phase === phase &&
        (active.tagName === "TEXTAREA" ? active.id || "thread" : "") === focus;
    },[phase,focus]);
    await page.evaluate(() => Promise.all(el("topic-sheet").getAnimations().map(a => a.finished)));
  };
  if(width>=900) {
    assert(await page.evaluate(()=>{
      const menu=document.querySelector(".settings-menu-scroll");
      menu.scrollTop=menu.scrollHeight;
      const gap=menu.getBoundingClientRect().right-menu.firstElementChild.getBoundingClientRect().right;
      const scrolled=menu.scrollTop>0;
      menu.scrollTop=0;
      return scrolled && gap>=12;
    }), "settings scrollbar clearance");
    await click("#theme-settings-nav");
    assert.equal(await page.locator(".theme-option").count(),11);
    await click('[data-choice="white-olive-amber"]');
    assert.equal(await page.evaluate(()=>localStorage.getItem("marui-chat-theme")),"white-olive-amber");
    await click('[data-choice="pure-white"]');
    await page.evaluate(()=>setSettingsView("conversation"));
  }
  await page.evaluate(()=>setSettingsView("theme"));
  const hex=page.locator("#chip-background-hex");
  await hex.fill("xyz");
  await hex.press("Enter");
  assert.equal(await hex.getAttribute("aria-invalid"),"true");
  await hex.fill("#ABCDEF");
  await hex.press("Enter");
  assert.equal(await page.locator("#chip-background-color").inputValue(),"#abcdef");
  await page.locator("#chip-background-color").fill("#234567");
  assert.equal(await hex.inputValue(),"#234567");
  assert.equal(await page.evaluate(()=>localStorage.getItem("marui-intent-background")),"#234567");
  assert(await page.locator(".chip-background-settings").evaluate(e=>e.scrollWidth<=e.clientWidth+1));
  await click("#chip-background-reset");
  assert.equal(await hex.inputValue(),"#F4F5F7");
  await hex.fill("234567");
  await hex.press("Enter");
  await page.evaluate(()=>setSettingsView("conversation"));
  const spacing=await page.evaluate(()=>{
    const label=document.querySelector('#conversation-settings-panel label strong').getBoundingClientRect();
    return el("chat-style-trigger").getBoundingClientRect().top-label.bottom;
  });
  assert(spacing>=0 && spacing<=24, "Style dropdown gap "+spacing);
  await click("#chat-style-trigger");
  await click("#chat-style-list .dropdown-item:nth-child(2)");
  await page.evaluate(() => {
    el("chat-settings").close();
    updateControls();
    el("history").scrollTop = 0;
  });
  assert(await page.evaluate(()=>["attach-picker","plan-toggle","settings-picker"].every(id=>
    getComputedStyle(el(id)).backgroundColor==="rgba(0, 0, 0, 0)") &&
    getComputedStyle(document.querySelector("#composer .send-btn")).backgroundColor!=="rgba(0, 0, 0, 0)"));
  async function checkDrawer() {
    await click("#show-sessions");
    await page.waitForFunction(()=>el("sidebar").classList.contains("open") &&
      Math.abs(el("sidebar").getBoundingClientRect().left)<1);
    await page.evaluate(()=>Promise.all(el("sidebar").getAnimations().map(a=>a.finished)));
    const above=await page.evaluate(()=>{
      const main=document.querySelector(".chat-main");
      // Inert elements are painted but excluded from hit testing. Sample their actual stacking order.
      const covered=main.inert;
      main.inert=false;
      try {
        return covered && ["topic-sheet","topic-close","topic-pen"].every(id=>{
          const node=el(id);
          if (node.hidden || getComputedStyle(node).visibility==="hidden") return true;
          const r=node.getBoundingClientRect();
          const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
          return hit && (hit.closest("#sidebar") || hit.id==="drawer-backdrop");
        });
      } finally { main.inert=covered; }
    });
    assert(above,"Composer covers the drawer");
    assert(await page.evaluate(()=>getComputedStyle(el("sidebar")).backgroundColor ===
      getComputedStyle(document.querySelector(".sidebar-footer")).backgroundColor));
    assert(await page.evaluate(()=>{
      const probe=document.createElement("span");
      probe.style.backgroundColor=document.querySelector('meta[name="theme-color"]').content;
      document.body.append(probe);
      const color=getComputedStyle(probe).backgroundColor;
      probe.remove();
      return color===getComputedStyle(document.querySelector(".chat-topbar")).backgroundColor &&
        color===getComputedStyle(el("sidebar")).backgroundColor;
    }), "Status bar, header and conversation list should match");
    await page.goBack();
    await page.waitForFunction(()=>!el("sidebar").classList.contains("open"));
    await page.evaluate(()=>Promise.all(el("sidebar").getAnimations().map(a=>a.finished)));
  }
  await state("closed");
  assert(!await page.locator("#topic-sheet").isVisible());
  await click("#topic-pen");
  await state("compact");
  assert(await page.evaluate(()=>{
    const sheet=el("topic-sheet"), box=sheet.getBoundingClientRect();
    const pane=sheet.parentElement.getBoundingClientRect();
    return Math.abs((box.left-pane.left)-(pane.right-box.right))<=1;
  }), "topic composer must be centered");
  assert(await page.evaluate(()=>{
    const card=document.querySelector(".intent-card");
    const title=card.querySelector(".intent-title b");
    const colors=new Set();
    for(const {id} of chatTheme.presets) {
      chatTheme.set(id);
      if(getComputedStyle(title).color!=="rgb(0, 0, 0)") return false;
      const black="rgb(0, 0, 0)";
      if(getComputedStyle(card).borderColor!==black || getComputedStyle(card).borderWidth!=="1px" ||
         getComputedStyle(card.closest(".intent-group"),"::before").backgroundColor!==black ||
         getComputedStyle(card.closest(".intent-pin"),"::after").backgroundColor!==black) return false;
      colors.add(getComputedStyle(card).backgroundColor);
    }
    chatTheme.set("pure-white");
    chatTheme.setPureWhiteAccent("#265A55");
    const tinted=getComputedStyle(card).backgroundColor;
    chatTheme.setPureWhiteAccent("#1F2937");
    if(colors.size!==1 || tinted!=="rgb(35, 69, 103)" ||
       tinted!==getComputedStyle(card).backgroundColor) return false;
    chatTheme.setChipBackground(null);
    return getComputedStyle(card).backgroundColor==="rgb(244, 245, 247)";
  }), "chip colors and custom accent");
  const gap=await page.evaluate(()=>{
    const pane=el("history");
    pane.scrollTop=0;
    return document.querySelector(".intent-card").getBoundingClientRect().top-pane.getBoundingClientRect().top;
  });
  assert(await page.evaluate(()=>{
    const pane=el("history").getBoundingClientRect(), card=document.querySelector(".intent-card").getBoundingClientRect();
    const mark=document.querySelector(".intent-mark").getBoundingClientRect();
    return pane.left<=mark.left && mark.right<card.left && card.right<pane.right;
  }), "marker should sit before the chip");
  assert(gap>0 && gap<=14, "chip gap "+gap);
  await checkDrawer();
  await page.goBack();
  await state("closed");
  await checkDrawer();
  const a = "[data-intent-id=a] .intent-field", b = "[data-intent-id=b] .intent-field";
  assert(!await page.locator("[data-intent-id=a] .intent-tools").isVisible());
  await click("[data-intent-id=a] .intent-chevron");
  assert(await page.locator("[data-intent-id=a] .intent-original").isVisible());
  assert(await page.locator("[data-intent-id=a] .intent-answer").isVisible());
  assert.deepEqual(await page.evaluate(() => {
    const card = document.querySelector(".intent-card");
    const raw = card.querySelector(".intent-original .content"), action = card.querySelector(".intent-actions button");
    return [raw.getBoundingClientRect().bottom <= action.getBoundingClientRect().top,
      Math.abs(parseFloat(getComputedStyle(raw).fontSize) - parseFloat(getComputedStyle(document.documentElement).fontSize)*.94)<.1, getComputedStyle(raw).fontWeight];
  }), [true,true,"400"]);
  async function toggleBoth() {
    for (const id of ["a","b"]) await click("[data-intent-id="+id+"] .intent-title");
  }
  await toggleBoth();
  assert.equal(await page.locator(".intent-group.is-folded").count(),2);
  assert.equal(await page.locator(".intent-mark:visible").count(),2);
  await toggleBoth();

  const reply = page.locator("[data-intent-id=a] .intent-reply").first();
  const submit = reply.locator("button");
  const normal = await reply.evaluate(host=>host.offsetHeight);
  assert(await submit.isVisible() && await submit.isDisabled());
  assert(normal >= 40);
  await click(a);
  assert(await submit.isVisible() && await submit.isDisabled());
  assert.equal(await reply.evaluate(host=>host.offsetHeight),normal);
  const thumb=reply.locator(".intent-scroll-thumb");
  assert(!await thumb.isVisible());
  const longDraft=Array.from({length:18},(_,i)=>(i+1)+"번째 질문 내용").join("\n");
  await page.fill(a,longDraft);
  const touch=await page.evaluate(()=>matchMedia("(pointer:coarse)").matches);
  assert(await page.locator(a).evaluate(field=>{
    field.scrollTop=0;
    return field.scrollHeight>field.clientHeight && getComputedStyle(field).overflowY==="auto";
  }));
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  if(touch) assert(await thumb.isVisible());
  const beforeScroll=await thumb.evaluate(el=>el.style.transform);
  await page.locator(a).evaluate(field=>field.scrollTop=field.scrollHeight);
  await page.waitForFunction(before=>document.querySelector(".intent-scroll-thumb").style.transform!==before,beforeScroll);
  if (process.env.FOLLOW_SHOT) await reply.screenshot({path:process.env.FOLLOW_SHOT+"scroll-"+width+".png"});
  await page.goBack();
  await state("closed");
  assert(!await thumb.isVisible());
  await click(a);
  assert.equal(await page.inputValue(a),longDraft);
  await page.fill(a,"첫 번째 초안\n다음 줄");
  assert(!await thumb.isVisible());
  assert(await submit.isEnabled());
  await page.goBack();
  await state("closed");
  assert(await submit.isVisible() && await submit.isEnabled());
  assert(await reply.evaluate(host=>host.offsetHeight)>=normal);
  await click(a);
  assert.equal(await page.inputValue(a),"첫 번째 초안\n다음 줄");
  await page.fill(a,"첫 번째 초안");
  await page.goBack();
  await state("closed");
  const chip = page.locator("[data-intent-id=a]");
  const edit = chip.locator(".intent-edit");
  const editor = page.locator("#intent-editor");
  const name = editor.locator("#intent-edit-title");
  const word1 = editor.locator("#intent-edit-first"), word2 = editor.locator("#intent-edit-second");
  const save = editor.locator("#intent-edit-save");
  await chip.locator(".intent-chevron").tap();
  const checkToolbar = () => chip.locator(".intent-card").first().evaluate(row=>{
    const words=row.querySelector(".intent-words"), tags=words.getBoundingClientRect();
    const actions=row.querySelector(".intent-actions").getBoundingClientRect();
    const bounds=row.getBoundingClientRect(), style=getComputedStyle(row);
    return Math.abs(bounds.right-parseFloat(style.paddingRight)-actions.right)<1 &&
      (!words.childElementCount || (Math.abs(tags.left-bounds.left-parseFloat(style.paddingLeft))<1 &&
      tags.bottom<=row.querySelector(".intent-title").getBoundingClientRect().top && tags.bottom<=actions.top));
  });
  assert(await checkToolbar());
  const actions=chip.locator(".intent-actions button");
  assert.deepEqual(await actions.evaluateAll(buttons=>buttons.map(b=>b.getAttribute("aria-label"))),
    ["원문 복사","다시 보내기","편집"]);
  assert(await actions.evaluateAll(buttons=>buttons.every(b=>b.title===b.getAttribute("aria-label") &&
    !b.textContent && b.querySelector("svg path") && b.offsetWidth>=36 && b.offsetHeight===b.offsetWidth)));
  await page.evaluate(()=>Object.defineProperty(navigator,"clipboard",{configurable:true,
    value:{writeText:async text=>window.copiedQuestion=text}}));
  await actions.first().tap();
  assert.equal(await page.evaluate(()=>window.copiedQuestion),"거실 공기질 확인해 줘");
  await edit.tap();
  assert.equal(await name.inputValue(),"거실 공기질 확인");
  assert.equal(await word1.inputValue(),"거실");
  assert.equal(await word2.inputValue(),"오늘");
  assert(await editor.evaluate(d=>d.scrollWidth<=d.clientWidth+1 && d.getBoundingClientRect().bottom<=innerHeight));
  if (process.env.CHIP_SHOTS) await page.screenshot({path:process.env.CHIP_SHOTS+width+".png"});
  await name.fill("취소할 내용");
  await word2.fill("내일");
  assert.match(await editor.locator("#intent-preview").innerText(), /#거실.*#내일.*취소할 내용/s);
  await editor.locator("#intent-clear").tap();
  assert.equal(await name.inputValue(),"");
  await editor.locator("#intent-restore").tap();
  assert.equal(await name.inputValue(),"거실 공기질 확인");
  assert.equal(await word2.inputValue(),"오늘");
  await name.fill("취소할 내용");
  await editor.locator("#intent-edit-cancel").tap();
  await page.waitForFunction(()=>!history.state?.modal);
  assert.equal(edits.length,0);
  await edit.tap();
  assert.equal(await name.inputValue(),"거실 공기질 확인");
  await name.fill("  ");
  await save.tap();
  await editor.locator("#intent-edit-error").waitFor();
  assert.equal(edits.length,0);
  await name.fill("오후 공기질");
  await word1.fill("거실");
  await word2.fill("미세먼지");
  await save.tap();
  await page.waitForFunction(()=>!el("intent-edit-save").disabled && !el("intent-edit-error").hidden);
  assert.equal(edits.length,1);
  assert.equal(await name.inputValue(),"오후 공기질");
  await save.tap();
  await editor.waitFor({state:"hidden"});
  await page.waitForFunction(()=>!history.state?.modal);
  assert.equal(await chip.locator(".intent-title b").innerText(),"오후 공기질");
  assert.deepEqual(await chip.locator(".intent-words span").allTextContents(),["#거실","#미세먼지"]);
  assert.equal(await page.inputValue(a),"첫 번째 초안");
  assert.equal(sent.length,0);
  await edit.tap();
  await word1.fill("");
  await word2.fill("");
  await save.tap();
  await editor.waitFor({state:"hidden"});
  await page.waitForFunction(()=>!history.state?.modal);
  assert.deepEqual(edits.at(-1),{title:"오후 공기질",keywords:[]});
  assert.equal(await chip.locator(".intent-words span").count(),0);
  assert(await checkToolbar());
  await edit.tap();
  await page.goBack();
  await editor.waitFor({state:"hidden"});
  assert.equal(edits.length,3);
  await chip.locator(".intent-chevron").tap();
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
  await checkDrawer();
  assert.equal(await page.inputValue("#prompt"),"새 질문 초안");
  await click("#topic-close");
  await state("closed");

  await click(b);
  await page.fill(b,"그거 꺼 줘");
  if (process.env.FOLLOW_SHOT) await page.screenshot({path:process.env.FOLLOW_SHOT+"expanded-"+width+".png"});
  await click("[data-intent-id=b] .intent-reply button");
  await page.waitForSelector("[data-intent-id=b] [data-intent-id=t1]");
  assert.equal(sent.length,1);
  assert.equal(sent[0].intent_parent,"b");
  if (process.env.FOLLOW_SHOT) {
    await page.locator("[data-intent-id=t1]").scrollIntoViewIfNeeded();
    await page.screenshot({path:process.env.FOLLOW_SHOT+width+".png"});
  }
  const follow = page.locator("[data-intent-id=t1].intent-follow");
  assert.equal(await follow.locator(".message-author").innerText(),"나");
  assert(await follow.locator(".message-copy").first().isVisible());
  assert(await follow.evaluate(e=>{
    const question=e.querySelector(".intent-original");
    const user=question.querySelector(".message.user");
    return getComputedStyle(question).borderLeftWidth==="3px" &&
      getComputedStyle(e).borderLeftWidth==="0px" &&
      getComputedStyle(user).backgroundColor==="rgba(0, 0, 0, 0)" &&
      parseFloat(getComputedStyle(user.querySelector(".content")).fontWeight)>=600 &&
      question.getBoundingClientRect().bottom<=e.querySelector(".intent-answer").getBoundingClientRect().top+1;
  }));
  assert.equal(await page.inputValue(a),"첫 번째 초안");
  assert.equal(await page.inputValue("#prompt"),"새 질문 초안");
  await click("#topic-pen");
  await state("expanded");
  await click("#send");
  await state("closed");
  assert.equal(sent.length,2);
  assert.equal(sent[1].show_intent,true);
  assert(!sent[1].intent_parent);
  await click("[data-intent-id=a] .intent-title");
  await page.locator("[data-intent-id=a]").getByRole("button",{name:"다시 보내기",exact:true}).tap();
  await state("expanded","prompt");
  assert.equal(await page.inputValue("#prompt"),"거실 공기질 확인해 줘");
  assert.equal(sent.length,2);
  await page.fill("#prompt","");
  await page.goBack();
  await state("compact");
  await click("#topic-close");
  await state("closed");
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
  // Render real sandbox layout code and verify natural height and full-width responsive layout.
  const layout = require("node:child_process").execFileSync(process.env.PYTHON || ".venv/bin/python",
    ["-B","-c","from app.reply_views import PREVIEW_LAYOUT;print(PREVIEW_LAYOUT.decode())"],{encoding:"utf8"});
  await page.route("**/artifacts/*",r=>r.fulfill({contentType:"text/html",body:
    '<style>body{margin:0}#chart{height:980px;background:#888}</style>'+
    '<main data-marui-content><div id="chart">차트</div></main>'+
    '<footer data-marui-controls><input id="draft"><button id="act" onclick="this.textContent=String(+this.textContent+1);document.querySelector(\'#chart\').style.height=\'1600px\'">0</button></footer>'+layout}));
  await page.evaluate(()=>{
    el("chat-style").value="intent";
    el("chat-style").dispatchEvent(new Event("change"));
    clearTranscript();
    const sid=selected.session_id;
    const make=(id,status,parent)=>({turn_id:id,status,intent_parent:parent,input:{content:id},
      created_at:new Date().toISOString(),message:{content:"기존 내용"}});
    renderHistoryPage([make("r","completed"),make("f","cancelled","r"),make("s","failed")],sid);
    const article=appendMessage("assistant","시각화").parentElement;
    const base="/v1/sessions/"+sid+"/turns/turn_"+"a".repeat(32)+"/artifacts/";
    appendDownloads(article,[{name:"기기.html",kind:"file",preview:"ui",url:base+"1"},
      {name:"가계부.xlsx",kind:"file",purpose:"delivery",url:base+"4"}]);
  });
  const failed = page.locator('[data-intent-id="s"]');
  assert.equal(await page.locator(".failed-row").count(),0);
  assert(await failed.evaluate(e=>e.classList.contains("is-folded")));
  assert(await page.locator('[data-intent-id="r"] [data-intent-id="f"] .intent-recovery').isVisible());
  await failed.locator(".intent-delete").click();
  assert(await failed.isHidden());
  await click(".intent-undo");
  assert(await failed.isVisible());
  const retry={turn_id:"r2",intent_parent:"r",intent_attempts:[{turn_id:"f",status:"cancelled",created_at:1}]};
  let retryCount=0;
  await page.route("**/turns/f/retry",r=>{
    retryCount++;
    assert.equal(r.request().headers()["idempotency-key"],"retry-f");
    return r.fulfill({status:202,json:{...retry,status:"running"}});
  });
  await page.route("**/turns/r2",r=>r.fulfill({json:{...retry,status:"completed",message:{content:"완료"}}}));
  page.once("dialog",d=>d.accept());
  await click('[data-intent-id=f] .intent-recovery button');
  await page.waitForSelector('[data-intent-id=r] .intent-follow[data-intent-id=r2] .attempt-log');
  assert.equal(retryCount,1);
  assert.equal(await page.locator('[data-intent-id=f]').count(),0);
  const frame=page.frameLocator("iframe.reply-preview");
  const chart=frame.locator("#chart");
  await chart.waitFor();
  await page.waitForTimeout(450);
  const height=async loc=>(await loc.boundingBox()).height;
  assert.equal(await height(chart),490);
  assert(await chart.evaluate(e=>Math.abs(e.getBoundingClientRect().width-innerWidth)<2));
  const article=page.locator("article:has(iframe[title='기기.html'])");
  assert(await article.evaluate(el=>{
    const box=s=>el.querySelector(s).getBoundingClientRect();
    const viewer=box(".preview-viewer"), frame=box("iframe");
    return !el.innerText.includes("기기.html") && box(".preview-expand").bottom<=viewer.top+1 &&
      Math.abs(viewer.width-frame.width-26)<=1 && Math.abs(viewer.height-frame.height-26)<=1 &&
      Math.abs(frame.left-viewer.left-13)<=1 && Math.abs(frame.top-viewer.top-13)<=1 &&
      box(".card-files-toggle").top>=box(".message-footer").bottom-1;
  }));
  assert(await height(frame.locator("#act"))>=43);
  await frame.locator("#draft").fill("입력 유지");
  await frame.locator("#act").click();
  await page.waitForTimeout(250);
  assert.equal(await height(chart),800);
  await article.locator(".card-files-toggle").click();
  const links=article.locator(".attachment-link");
  assert.deepEqual(await links.allTextContents(),["기기.html","가계부.xlsx"]);
  assert.equal(await links.locator("svg").count(),2);
  assert.equal(await links.last().getAttribute("download"),"가계부.xlsx");
  for (const theme of ["white-plum-gold","pure-white"]) {
    const mode="light";
    await page.evaluate(id=>chatTheme.set(id),theme);
    await frame.locator("html[data-marui-mode="+mode+"]").waitFor({state:"attached"});
    assert((await links.first().getAttribute("href")).endsWith("?save_theme="+mode));
    assert(!(await links.last().getAttribute("href")).includes("save_theme"));
    assert(await frame.locator("body").evaluate(body=>[body,body.parentNode,body.querySelector("main")].every(
      e=>getComputedStyle(e).backgroundColor==="rgba(0, 0, 0, 0)")));
    assert(await article.evaluate(a=>[".preview-viewer",".preview-body","iframe"].every(
      s=>getComputedStyle(a.querySelector(s)).backgroundColor==="rgba(0, 0, 0, 0)")));
  }
  assert(await links.evaluateAll(([a,b])=>b.offsetTop>=a.offsetTop+a.offsetHeight-1 && b.offsetTop-a.offsetTop<40));
  await page.route("**/artifacts/4", route=>route.fulfill({contentType:"application/octet-stream",body:"mock"}));
  const download=page.waitForEvent("download");
  await links.last().click();
  assert.equal((await download).suggestedFilename(),"가계부.xlsx");
  await article.locator(".card-files-toggle").click();
  assert.equal(await frame.locator("#draft").inputValue(),"입력 유지");
  assert(await page.locator(".html-preview .preview-body").evaluate(e=>e.scrollHeight<=e.clientHeight+2));
  await click(".preview-expand");
  await page.waitForTimeout(220);
  assert(await height(chart)>=1599);
  assert.equal(await frame.locator("#draft").inputValue(),"입력 유지");
  await page.goBack();
  await page.waitForTimeout(220);
  assert.equal(await frame.locator("#act").textContent(),"1");
  assert.equal(await height(chart),800);
  // Legacy forms also stay at their readable size and remain interactive.
  await page.route("**/artifacts/2*",r=>r.fulfill({contentType:"text/html",body:
    '<style>svg{display:block}</style><h2>생활비</h2><table><tr><td>지출</td><td>273,064원</td></tr></table>'+
    '<div style="height:700px"></div><svg viewBox="0 0 300 300" width="300">'+
    '<circle cx="150" cy="150" r="149" fill="blue"/></svg>'+layout}));
  await page.route("**/artifacts/3*",r=>r.fulfill({contentType:"text/html",body:
    '<div style="height:1400px"></div><button onclick="this.textContent=1">0</button>'+layout}));
  await page.evaluate(()=>{
    const article=appendMessage("assistant","생활비").parentElement;
    appendDownloads(article,[2,3].map(i=>({name:"legacy"+i+".html",kind:"file",preview:"ui",
      url:"/v1/sessions/"+selected.session_id+"/turns/turn_"+"b".repeat(32)+"/artifacts/"+i})));
  });
  const legacy=page.frameLocator('iframe[title="legacy2.html"]');
  await legacy.locator("circle").waitFor();
  await page.waitForSelector(".html-preview iframe[title='legacy3.html']:visible");
  await page.waitForTimeout(350);
  assert(await legacy.locator("circle").evaluate(c=>c.getBoundingClientRect().bottom<=innerHeight+1));
  assert(await legacy.locator("svg").evaluate(svg=>{
    const box=svg.getBoundingClientRect();
    return Math.abs(box.width-Math.min(300,innerWidth)/2)<=1 && Math.abs(box.bottom-innerHeight)<=1;
  }));
  assert.equal(await height(legacy.locator("div")),350);
  const mixed=page.frameLocator('iframe[title="legacy3.html"]');
  assert.equal(await height(mixed.locator("div")),1400);
  assert(await height(mixed.locator("button"))>=43);
  await click("li:has(> .html-preview iframe[title='legacy3.html']) > .preview-expand");
  await page.waitForSelector(".is-full iframe[title='legacy3.html']");
  await mixed.locator("button").click();
  await page.goBack();
  await page.waitForSelector(".html-preview:not(.is-full) iframe[title='legacy3.html']:visible");
  assert.equal(await mixed.locator("button").textContent(),"1");
  // A dismissed turn can sit between the root and its grouped follow-up in history.
  await page.evaluate(()=>{
    clearTranscript();
    const turn=(id,status,parent)=>({turn_id:id,status,intent_parent:parent,input:{content:id},
      created_at:new Date().toISOString(),message:{content:"답변"}});
    renderHistoryPage([turn("base","completed"),turn("middle","cancelled"),turn("child","completed","base")],"s");
  });
  await click('[data-intent-id="middle"] .intent-delete');
  const root=page.locator('[data-intent-id="base"]');
  await root.locator(".intent-follow").waitFor();
  assert.equal(await root.locator(".intent-mark:visible").count(),1);
  await click(".intent-undo");
  await page.locator('[data-intent-id="middle"]').waitFor();
  // A mobile browser may enlarge paragraphs independently of the chat font controls.
  await page.evaluate(()=>{
    clearTranscript();
    const turn=(id,parent)=>({turn_id:id,status:"completed",intent_parent:parent,
      input:{content:parent?"아일랜드 조명 2분 동안 켜자":"스탠드 켜기"},
      created_at:new Date().toISOString(),message:{content:"조명을 확인하고 2분 동안 켜지도록 설정할게요.\n\n".repeat(22)}});
    renderHistoryPage([turn("lamp"),turn("island","lamp")],"s");
    followLatest=false;
    el("history").style.overflowAnchor="none";
    el("history").scrollTop=0;
    el("messages").style.webkitTextSizeAdjust="150%";
    el("messages").style.textSizeAdjust="150%";
    el("chat-card-font-reset").click();
  });
  for (const size of [null,12,24]) {
    const result=await page.evaluate(async size=>{
      if (size) {
        const slider=el("chat-card-font");
        slider.value=size;
        slider.dispatchEvent(new Event("input"));
      }
      const history=el("history"), root=document.querySelector('[data-intent-id="lamp"]');
      const pin=root.querySelector(".intent-pin"), follow=root.querySelector(".intent-follow .intent-original");
      const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
      // Wait for reflow after changing the text size, then align the author under the chip.
      await frame();
      await frame();
      history.scrollTop+=follow.getBoundingClientRect().top-history.getBoundingClientRect().top-28;
      await frame();
      await frame();
      const rect=follow.getBoundingClientRect();
      return {
        top:rect.top, pinTop:pin.getBoundingClientRect().top,
        hit:document.elementFromPoint(rect.left+20,rect.top+12)?.className,
        covered:pin.contains(document.elementFromPoint(rect.left+20,rect.top+12)),
        sizes:[follow.querySelector(".content"),root.querySelector(".intent-follow .message.assistant .content")]
          .map(node=>getComputedStyle(node).fontSize),
        expected:(size || el("font-size").value)+"px"
      };
    },size);
    assert(result.covered,JSON.stringify({width,size,result}));
    assert.deepEqual(result.sizes,[result.expected,result.expected]);
  }
  await page.evaluate(()=>{ clearTranscript(); selected=null; intentTimeline.enter(); });
  await state("compact");
  assert(!await page.locator("#topic-pen").isVisible());
  assert.deepEqual(errors,[]);
  await page.close();
  console.log(width,"passed");
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [1280,320,393,740,390]) await check(browser,width);
  } finally { await browser.close(); }
})();
