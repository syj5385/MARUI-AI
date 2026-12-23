// From server/ with Playwright on NODE_PATH. LIVE=1 loads deployed assets only.
// History, tool jobs and chat responses are fixtures, including in live mode.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

async function check(browser, width, height, instant) {
  const mobile = width < 900;
  const page = await browser.newPage({viewport:{width,height}, isMobile:mobile, hasTouch:mobile,
    timezoneId:"Asia/Seoul", ignoreHTTPSErrors:true, serviceWorkers:"block",
    ...(mobile ? {userAgent:"Mozilla/5.0 (Linux; Android 15; wv) Chrome/144 Mobile MaruiAndroid/2.12 MaruiAndroidFileDownloads"} : {})});
  page.setDefaultTimeout(6000);
  const errors = [], writes = [];
  page.on("pageerror", err => errors.push(err.message));
  const sid = "sess_" + "1".repeat(32);
  const session = {session_id:sid, name:"뉴스", backend:"codex", model:"test", status:"active", instant};
  const date = minute => "2026-12-18T03:" + minute + ":00Z";
  const turn = (m, question, answer) => ({turn_id:"turn_"+String(m).repeat(16), status:"completed",
    input:{content:question}, message:{content:answer}, created_at:date(m), completed_at:date(m+1)});
  const first = turn(52,"오늘의 뉴스 찾아줘.","검색을 시작했어요."),
        next = turn(55,"다음 질문입니다.","두 번째 답변입니다."),
        last = turn(58,"새 질문입니다.","세 번째 답변입니다.");
  let history = [first, next], paged = false;
  const news = {job_id:"news", name:"news_search", turn_id:first.turn_id, created:date(53), status:"running"};
  const manual = {job_id:"manual", name:"직접 실행", turn_id:null, created:date(54), status:"completed", finished:date(57)};
  const late = {...news, job_id:"late", name:"추가 검색", created:date(56),
    question:{id:"answer",question:"대상 선택",fields:[{id:"name",label:"이름"}],choices:["확인"]}};
  let jobs = [late,news,manual];
  if (!process.env.LIVE) {
    await page.route(/\/(conversions|keys)(\/[^/?]+)?(\?.*)?$/, route => {
      const path = new URL(route.request().url()).pathname;
      const dir = path.startsWith("/keys/") ? "key_web" : "chat_web";
      const name = path === "/conversions" ? "index.html" : path.split("/").pop();
      return route.fulfill({path:"app/"+dir+"/"+(name==="markdown-it.js"?"vendor/":"")+name});
    });
  }
  await page.route("**/v1/**", async route => {
    const req = route.request(), url = new URL(req.url()), path = url.pathname;
    if (req.method() !== "GET") writes.push(path);
    let json = {data:[],next_offset:null,services:[],settings:{}};
    if (path === "/v1/capabilities") json={agent_backends:["codex"]};
    if (path === "/v1/models") json.data=[{id:"test",name:"test",default:true}];
    if (path === "/v1/sessions") json.data=[session];
    if (path.endsWith(sid) || path.endsWith("/instant")) json=session;
    if (path.endsWith("/history")) {
      if (mobile) await new Promise(resolve => setTimeout(resolve,100));
      json.data = paged ? (url.searchParams.get("before")==="2"?[first]:history.slice(1)) : history;
      if (paged && json.data[0]===next) json.before=2;
    }
    if (path.endsWith("/tool-jobs")) {
      if (!mobile) await new Promise(resolve => setTimeout(resolve,100));
      json={jobs};
    }
    if (path.endsWith("/chat")) { history.push(last); json=last; }
    if (path.endsWith("/events")) return route.fulfill({contentType:"text/event-stream",body:"event: turn.completed\ndata: {}\n\n"});
    if (path.endsWith(last.turn_id)) json=last;
    return route.fulfill({json});
  });
  await page.goto("https://localhost:5447/conversions?session="+sid);
  const card=page.locator('[data-job="news"]');
  const order=()=>page.locator("#messages > *").evaluateAll(nodes=>nodes.map(n=>n.dataset.job||n.classList[1]));
  const expected=["user","assistant","news","manual","late","user","assistant"];
  await page.getByText(next.message.content,{exact:true}).waitFor();
  await card.waitFor();
  assert.deepEqual(await order(),expected);
  const field=page.locator(".sdk-question input");
  await field.fill("테스트");
  Object.assign(news,{status:"completed",finished:date(57),result:{count:2},
    files:[{kind:"file",name:"뉴스.txt",url:"/v1/sessions/"+sid+"/turns/turn_"+"a".repeat(32)+"/artifacts/0"}]});
  jobs=[late,manual,news];
  await page.evaluate(()=>refreshToolJobs());
  await card.getByText("완료",{exact:true}).waitFor();
  assert.equal(await field.inputValue(),"테스트");
  const toggle=card.getByRole("button",{name:"첨부 파일",exact:true});
  assert.equal(await toggle.getAttribute("aria-expanded"),"false");
  await toggle.click();
  await card.getByText("뉴스.txt").waitFor();
  const summary=card.locator("summary");
  if (mobile) await summary.tap();
  else {await summary.focus(); await page.keyboard.press("Enter");}
  await card.locator("pre").waitFor();
  await page.fill("#prompt",last.input.content);
  await page.locator("#send").click();
  await page.getByText(last.message.content,{exact:true}).waitFor();
  expected.push("user","assistant");
  await page.evaluate(()=>refreshToolJobs());
  assert.deepEqual(await order(),expected);
  assert.equal(await card.locator("details[open]").count(),1);
  assert.equal(await field.inputValue(),"테스트");
  assert.equal(await toggle.getAttribute("aria-expanded"),"true");
  await toggle.click();
  jobs=[news];
  await page.evaluate(()=>refreshToolJobs());
  await page.locator('[data-job="late"]').waitFor({state:"detached"});
  if (process.env.SHOTS && !instant && height>500) {
    await summary.click();
    await page.screenshot({path:process.env.SHOTS+"/"+width+".png"});
  }
  paged=instant;
  if (paged) await page.addInitScript(() => {
    document.addEventListener("DOMContentLoaded", () => {
      document.getElementById("history").style.maxHeight = "180px";
    });
  });
  await page.reload();
  await page.getByText(last.message.content,{exact:true}).waitFor();
  if (paged) {
    await page.evaluate(()=>refreshToolJobs());
    assert.equal(await card.count(),0);
    await page.locator("#history").evaluate(history => { history.scrollTop = 0; });
  }
  await card.waitFor();
  assert.deepEqual(await order(),["user","assistant","news","user","assistant","user","assistant"]);
  assert.equal(await page.evaluate(()=>document.querySelector("#history").scrollWidth<=document.querySelector("#history").clientWidth+1),true);
  assert.deepEqual(writes.filter(path=>path.includes("/tool-jobs")),[]);
  assert.deepEqual(errors,[]);
  console.log("PASS",width,height,instant?"Instant":"general");
  await page.close();
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_BIN});
  try {
    for(const instant of [false,true]) for(const [w,h] of [[1280,860],[390,844],[740,360]]) await check(browser,w,h,instant);
  } finally { await browser.close(); }
})().catch(err=>{console.error(err); process.exitCode=1;});
