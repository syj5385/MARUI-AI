"use strict";
(() => {
  const panel=el("calendar"), toggle=el("show-calendar"), editor=el("cal-editor");
  const form=el("cal-form"), f=form.elements, status=el("cal-status");
  const personal=el("cal-personal"), tools=el("cal-tools");
  const send=body=>api(sessionsAPI+"/automation/calendar","POST",body);
  const plus=(d,n)=>new Date(Date.parse(d+"T00:00Z")+n*86400000).toISOString().slice(0,10);
  const today=()=>new Date(Date.now()+32400000).toISOString().slice(0,10);
  const states={active:"예정",paused:"일시정지",completed:"완료",failed:"실패",waiting:"준비 중",
    checking:"확인 중",ready:"실행 대기",running:"실행 중",unknown:"결과 미확인",cancelled:"취소",
    expired:"만료",rejected:"거절",timed_out:"시간 초과",queued:"대기 중",skipped:"건너뜀"};
  let day=today(), data, generation=0, editing, timer, saving=false, filtering=false;
  const month=()=>day.slice(0,7);
  const matches=(x,d)=>x.kind==="personal" ? personal.checked && x.start.slice(0,10)<=d && x.end>d+"T00:00"
    : tools.checked && x.start.startsWith(d);
  const entries=d=>(data?.items||[]).filter(x=>matches(x,d));
  function options(show) {
    el("cal-options").hidden=!show;
    el("cal-add").setAttribute("aria-expanded",String(show));
  }
  function close(fromBack=false) {
    if (panel.inert) return;
    clearInterval(timer);
    generation++;
    options(false);
    panel.classList.remove("open");
    el("calendar-shade").classList.remove("open");
    panel.inert=true;
    document.querySelector(".chat-main").inert=false;
    toggle.setAttribute("aria-expanded","false");
    if (!fromBack) popModalHistoryFor(["calendar"]);
    toggle.focus({preventScroll:true});
  }
  function open() {
    if (!panel.inert) return close();
    day=today();
    data=null;
    replaceSidebarOrPush("calendar");
    panel.inert=false;
    panel.classList.add("open");
    el("calendar-shade").classList.add("open");
    document.querySelector(".chat-main").inert=true;
    toggle.setAttribute("aria-expanded","true");
    el("cal-close").focus({preventScroll:true});
    panel.querySelector(".cal-scroll").scrollTop=0;
    draw();
    refresh();
    timer=setInterval(()=>{if (!document.hidden && !document.querySelector("dialog[open]")) refresh();},10000);
  }
  async function refresh() {
    if(panel.inert || filtering) return;
    const id=++generation;
    if(!data) {status.textContent="불러오는 중…"; personal.disabled=tools.disabled=true;}
    try {
      const value=await send({action:"list",month:month()});
      if(id!==generation) return;
      if(value.error || !value.items) throw new Error();
      status.textContent="";
      if(JSON.stringify(value)===JSON.stringify(data)) return;
      data=value;
      personal.disabled=tools.disabled=false;
      personal.checked=value.personal;
      tools.checked=value.tools;
      draw();
    } catch(e) {
      if(id===generation) status.textContent="캘린더를 불러오지 못했습니다. 잠시 후 다시 시도합니다.";
    }
  }
  async function filter() {
    generation++;
    personal.disabled=tools.disabled=filtering=true;
    draw();
    try {
      const value=await send({action:"filters",personal:personal.checked,tools:tools.checked});
      if(!value.saved) throw new Error();
      if(data) Object.assign(data,{personal:personal.checked,tools:tools.checked});
    } catch(e) {
      personal.checked=data?.personal??true;
      tools.checked=data?.tools??true;
      draw();
      status.textContent="표시 설정을 저장하지 못했습니다.";
    } finally {
      personal.disabled=tools.disabled=filtering=false;
      if(!data) refresh();
    }
  }
  function select(d) {
    const changed=!d.startsWith(month());
    day=d;
    if(changed) data=null;
    draw();
    if(changed) refresh();
  }
  function move(n) {
    const date=new Date(month()+"-01T00:00Z");
    date.setUTCMonth(date.getUTCMonth()+n);
    select(date.toISOString().slice(0,10));
  }
  function draw() {
    const grid=el("cal-days"), first=month()+"-01", weekday=new Date(first).getUTCDay();
    const focused=grid.contains(document.activeElement);
    el("cal-month").textContent=day.slice(0,4)+"년 "+Number(day.slice(5,7))+"월";
    el("cal-prev").disabled=month()==="2000-01";
    el("cal-next").disabled=month()==="2099-12";
    grid.replaceChildren(...[..."일월화수목금토"].map(s=>node("span","",s)));
    for(let i=0;i<weekday;i++) grid.append(node("span"));
    for(let d=first;d.startsWith(month());d=plus(d,1)) {
      const list=entries(d), b=node("button","cal-day");
      b.setAttribute("aria-label",d+" 일정 "+list.length+"건");
      b.setAttribute("aria-pressed",String(day===d));
      if(d===today()) b.setAttribute("aria-current","date");
      b.append(node("span","",Number(d.slice(-2))));
      const dots=node("span","cal-dots");
      for(const kind of ["personal","tool"]) if(list.some(x=>x.kind===kind)) dots.append(node("i",kind));
      b.append(dots);
      const target=d;
      b.onclick=()=>select(target);
      grid.append(b);
    }
    if(focused) grid.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    el("cal-date").textContent=Number(day.slice(5,7))+"월 "+Number(day.slice(-2))+"일 · "+"일월화수목금토"[new Date(day).getUTCDay()]+"요일";
    const agenda=el("cal-agenda"), list=entries(day);
    agenda.replaceChildren();
    if(data&&!list.length) agenda.append(node("p","muted",personal.checked||tools.checked?"표시할 일정이 없습니다.":"표시할 항목을 선택하세요."));
    for(const x of list) {
      const row=node("div","cal-row "+x.kind), text=node("div"), isTool=x.kind==="tool";
      const time=x.event?.all_day?"종일":x.start.startsWith(day)?x.start.slice(11):"계속";
      const b=node("button","plain-button",x.title);
      b.onclick=()=>isTool?showTool(x,row):edit(x);
      text.append(b);
      const detail=isTool?[states[x.status]||x.status,x.repeat_label,x.count>1?x.interval+"분 간격 · "+x.count+"회":"",
        x.delivery==="failed"?"전달 실패":"",x.detail]:[x.event.location,x.event.repeat!=="once"?"반복":"",
        x.event.reminder!=null?(x.event.reminder?x.event.reminder+"분 전 알림":"시작 시 알림"):"",x.event.notes];
      text.append(node("small","muted",detail.filter(Boolean).join(" · ")));
      row.append(node("span","cal-time",time),text);
      if(x.session_id) {
        const link=window.actionIcon(node("button"),"chat","원본 대화 열기");
        link.onclick=()=>{close();void run(()=>openSession(x.session_id));};
        row.append(link);
      }
      agenda.append(row);
    }
  }
  async function showTool(x,row) {
    if(x.history) return window.alert([x.title,states[x.status]||x.status,x.detail].filter(Boolean).join("\n"));
    const actions=row.querySelector(".schedule-actions");
    if(actions) return actions.remove();
    try {
      const all=await api(sessionsAPI+"/automation/overview");
      const item=all.data.find(v=>v.schedule_id===x.schedule_id);
      if(item && row.isConnected) window.scheduleUI.actions(row,item);
      else refresh();
    } catch(e) {status.textContent=describe(e);}
  }
  function sync() {
    f.until.parentElement.hidden=f.repeat.value==="once";
    for(const s of [f.scope,f.repeat]) dropdowns.get(s)?.();
  }
  function times(start,end,all) {
    f.all_day.checked=all;
    f.start.type=f.end.type=all?"date":"datetime-local";
    f.start.value=start.slice(0,all?10:16);
    f.end.value=all?plus(end.slice(0,10),-1):end.slice(0,16);
  }
  function scope() {
    const v=editing.event, all=f.scope.value==="all";
    times(all?v.start:editing.start,all?v.end:editing.end,v.all_day);
    f.repeat.value=f.scope.value==="one"?"once":v.repeat;
    f.repeat.disabled=f.scope.value==="one";
    sync();
  }
  function edit(x) {
    options(false);
    editing=x;
    form.reset();
    el("cal-heading").textContent=x?"개인 일정 수정":"개인 일정 추가";
    el("cal-error").textContent="";
    el("cal-delete").hidden=!x;
    f.scope.closest("label").hidden=!x||x.event.repeat==="once";
    f.scope.value=x&&x.event.repeat!=="once"?"one":"all";
    f.repeat.disabled=false;
    if(x) {
      for(const k of ["title","location","notes","reminder","until"]) f[k].value=x.event[k]??"";
      scope();
    } else times(day+"T09:00",day+"T10:00",false);
    editor.showModal();
    editor.querySelector(".decision-body").scrollTop=0;
    sync();
    pushModalHistory("cal-editor");
  }
  async function save(remove) {
    if(saving || (remove&&!confirm("선택한 범위의 일정을 삭제할까요?"))) return;
    const all=f.all_day.checked;
    const body={action:remove?"delete":editing?"update":"create",session_id:selected?.session_id||null};
    if(editing) {
      const {event_id,revision,occurrence}=editing;
      body.change={event_id,revision,occurrence,scope:f.scope.value};
    }
    if(!remove && (!f.title.value.trim() || (all ? f.start.value>f.end.value : f.start.value>=f.end.value))) {
      el("cal-error").textContent="제목과 시작·종료 시각을 확인하세요."; return;
    }
    if(!remove) body.event={title:f.title.value.trim(),location:f.location.value,notes:f.notes.value,repeat:f.repeat.value,
      all_day:all,start:f.start.value+(all?"T00:00":""),end:all?plus(f.end.value,1)+"T00:00":f.end.value,
      reminder:f.reminder.value===""?null:Number(f.reminder.value),until:f.repeat.value==="once"?null:f.until.value||null};
    saving=true;
    const buttons=form.querySelectorAll("footer button");
    buttons.forEach(b=>b.disabled=true);
    try {
      let result=await send(body);
      if(result.overlap&&confirm(result.error)) result=await send({...body,allow_overlap:true});
      if(result.error) {el("cal-error").textContent=result.error;return;}
      if(!result.event_id&&!result.deleted) throw new Error();
      editor.close();
      if(result.start&&(!editing||body.change.scope!=="all"||editing.event.repeat==="once")) select(result.start.slice(0,10));
      refresh();
    } catch(e) {el("cal-error").textContent="저장 여부를 확인할 수 없습니다. 날짜와 입력값을 확인한 뒤 목록을 다시 조회하세요.";}
    finally {saving=false;buttons.forEach(b=>b.disabled=false);}
  }
  toggle.onclick=open;
  el("cal-close").onclick=el("calendar-shade").onclick=()=>close();
  el("cal-add").onclick=()=>options(el("cal-options").hidden);
  el("cal-new").onclick=()=>edit(null);
  el("cal-tool").onclick=async()=>{
    options(false);
    try {await window.scheduleUI.edit(null,selected?.session_id,day+"T09:00");}
    catch(e) {status.textContent=describe(e);}
  };
  el("cal-prev").onclick=()=>move(-1);
  el("cal-next").onclick=()=>move(1);
  el("cal-today").onclick=()=>select(today());
  personal.onchange=tools.onchange=filter;
  f.scope.onchange=scope;
  f.repeat.onchange=sync;
  f.all_day.onchange=()=>{
    const d=f.start.value.slice(0,10)||day, end=f.end.value.slice(0,10)||d;
    if(f.all_day.checked) times(d,plus(end,1),true);
    else times(d+"T09:00",end+"T10:00",false);
  };
  form.onsubmit=e=>{e.preventDefault();save(false);};
  el("cal-delete").onclick=()=>save(true);
  el("cal-cancel").onclick=()=>editor.close();
  editor.onclose=()=>popModalHistoryFor(["cal-editor"]);
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape"&&!panel.inert&&!document.querySelector("dialog[open]")) close();
  });
  document.addEventListener("click",e=>{
    const owner=panes.modalOwner;
    if(!owner||top.history.state?.modal!=="calendar"||owner.document.querySelector("dialog:modal")) return;
    if(owner===window&&e.target.closest("#calendar,#show-calendar")) return;
    e.preventDefault();
    e.stopPropagation();
    owner.calendarUI.close();
  },true);
  dismissOnSwipe(panel,1,()=>close());
  window.calendarUI={close,refresh,back(tag){
    if(tag==="calendar") close(true);
    else el(tag==="cal-editor"?"cal-editor":"schedule-editor").close();
  }};
})();
