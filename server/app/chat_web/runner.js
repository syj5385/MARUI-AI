"use strict";

window.runnerFiles=(()=>{
  const manager=el("runner-manager"), decision=el("runner-decision"), storage=el("runner-storage");
  const browser=el("runner-browser"), view=el("runner-items"), report=el("runner-report");
  const controls=el("runner-controls"), order=el("runner-order"), query=el("runner-query"), status=el("runner-status");
  const tree=el("runner-actions"), info=el("runner-info");
  const menu=el("runner-menu"), menuList=el("runner-menu-list"), bin=el("runner-bin");
  const fmt=formatRunnerSize, base="/v1/settings/general/runner/";
  const settings=el("chat-settings"), content=el("runner-content");
  const fileBody=manager.querySelector(".decision-body"), fileFooter=manager.querySelector(".decision-actions");
  const explore=el("runner-explore"), usage=el("runner-usage");
  const statusTab=el("runner-status-tab"), jobsTab=el("runner-jobs-tab");
  const disk=el("runner-disk"), jobs=el("runner-jobs");
  const tabs=[statusTab,explore,usage,jobsTab];
  const embedded=()=>settings.open && settings.dataset.runnerView && currentSettingsPanel==="task-runner";
  const active=()=>manager.open || (embedded() && settings.dataset.runnerView!=="menu");
  let selectedTab;
  const updates=window.BroadcastChannel ? new BroadcastChannel("marui-runner-refresh") : null;
  let picker,channel,sort,controller,path,trash,offset,serial=0,rows=[],chosen=new Set(),busy=false,manage=false;
  const ref=row=>({path:row.path,token:row.token,trash:row.trash});
  const join=(folder,name)=>folder?folder+"/"+name:name;
  const requestFile=(action,fields={})=>api(base+(action==="upload"?"upload":"files"),"POST",{channel:channel.value,action,...fields});
  const message=(text)=>{status.textContent=text;};
  function button(parent,title,fn,kind="",icon="") {
    const b=node("button",kind,icon?"":title);
    b.type="button";
    if (icon) window.actionIcon(b,icon,title);
    b.onclick=()=>runAction(fn,true);
    parent.append(b);
    return b;
  }
  // Keep the active channel and folder stable during multi-step file operations.
  let fileOperation=false;
  function guardNavigation(value) {
    if (fileOperation===value) return;
    fileOperation=value;
    el("chat-settings-back").disabled=el("close-chat-settings").disabled=value;
  }
  settings.addEventListener("cancel",event=>{if (fileOperation) event.preventDefault();});
  async function runAction(fn,protect=false) {
    if (busy || !active()) return;
    const signal=controller.signal;
    if (embedded()) {
      statusTab.disabled=explore.disabled=usage.disabled=true;
      if (protect) guardNavigation(true);
    }
    busy=true;
    browser.inert=true;
    storage.inert=true;
    controls.inert=true;
    el("runner-home").disabled=true;
    el("runner-close").disabled=true;
    try {await fn();}
    catch(e) {if (!signal.aborted) message(describe(e));}
    finally {if (!signal.aborted) unlock();}
  }
  function unlock() {
    guardNavigation(false);
    statusTab.disabled=explore.disabled=usage.disabled=false;
    busy=false;
    browser.inert=storage.inert=controls.inert=false;
    el("runner-home").disabled=false;
    el("runner-close").disabled=false;
  }
  function ask(title,body,accept="확인",initial) {
    const ok=el("runner-accept");
    el("runner-question").textContent=title;
    info.replaceChildren(typeof body==="string"?node("p","",body):body);
    let field;
    if (initial!==undefined) {
      field=node("input");field.value=initial;field.maxLength=1200;
      field.setAttribute("aria-label",title);info.append(field);
    }
    ok.textContent=accept;
    ok.classList.toggle("danger",["영구 삭제","휴지통으로 이동"].includes(accept));
    el("runner-cancel").textContent=accept?"취소":"닫기";
    ok.hidden=!accept;
    decision.returnValue="";
    decision.showModal();
    pushModalHistory("runner-decision");
    if (field) {field.focus();field.select();}
    return new Promise(resolve=>{
      decision.onclose=()=>{
        popModalHistoryFor(["runner-decision"]);
        resolve(decision.returnValue==="yes"?(field?field.value:true):null);
      };
    });
  }
  el("runner-cancel").onclick=()=>decision.close();
  el("runner-accept").onclick=()=>decision.close("yes");
  async function storageView() {
    const ticket=++serial;
    storage.hidden=false;browser.hidden=true;el("runner-home").hidden=true;
    storage.replaceChildren();report.replaceChildren();
    if (embedded()) selectTab(usage);
    else {
      el("runner-title").textContent="폴더별 용량";
      button(storage,"파일 탐색기",()=>navigate(""),"settings-nav-item");
    }
    storage.append(node("p","muted","현재 키의 /workspace를 관리합니다. 대화에 저장한 첨부파일은 별도로 보관됩니다."));
    message("용량 확인 중…");
    const result=await requestFile("usage");
    if (ticket!==serial) return;
    if (result.other) button(storage,"최상위 파일 · "+fmt(result.other),()=>navigate(""),"settings-nav-item");
    for (const [key,size] of Object.entries(result.groups)) {
      const bin=key===".marui-trash";
      const label=bin?"휴지통":key==="projects"?"프로젝트":key;
      button(storage,label+" · "+fmt(size),()=>navigate(bin?"":key,bin),"settings-nav-item");
    }
    message(result.skipped?"링크나 한도 초과 항목은 집계에서 제외했습니다.":"용량을 확인했습니다.");
  }

  function metric(label,value,kind="") {
    const item=node("div","monitor-metric "+kind);
    item.append(node("span","muted",label),node("strong","",value));
    return item;
  }

  const channels=["general","instant"];
  let channelSave=null;
  function noticeChannel(message="") {
    const feedback=el("runner-channel-feedback");
    feedback.textContent=message;
    feedback.hidden=!message;
  }
  function displayChannels(data) {
    for (const channel of channels) {
      const toggle=el(channel+"-runner");
      const on=Boolean(data?.enabled && data.channels[channel]);
      toggle.checked=on;
      toggle.disabled=!data?.enabled;
      el(channel+"-runner-state").textContent=data?(on?"● 연결 켜짐":"● 연결 꺼짐"):"확인 중";
      toggle.closest("label").classList.toggle("connected",on);
    }
  }

  async function maintenance(mode,connection,trigger) {
    const reset=mode==="reset", word=reset?"완전 초기화":"비우기", title=reset?"러너 완전 초기화":"워크스페이스 비우기";
    const notice=disk.querySelector(".monitor-notice");
    const params={mode,channel:connection};
    trigger.disabled=true;
    try {
      const data=await api(base+"maintenance","POST",params);
      const summary=reset?
        "이 키의 Ubuntu 디스크 전체("+data.disk_gib+" GiB)를 새로 만듭니다. 프로젝트·설치 패키지·휴지통을 포함해 복구할 수 없습니다. 대화와 예약은 유지합니다. 파일을 직접 참조하는 예약은 일시정지됩니다. 그 외 예약도 설치 환경을 다시 확인하세요.":
        "최상위 "+data.count+"개("+fmt(data.bytes)+")를 휴지통으로 이동합니다. 연결된 프로젝트·예약 파일·보호 파일은 건너뜁니다. 휴지통을 비워야 공간이 확보됩니다.";
      const entered=await ask(title,summary+" 대상 키 예약 "+data.schedules+"건. "+data.linked.join(", ")+" 계속하려면 ‘"+word+"’ 입력",title,"");
      if(entered===null)return;
      if(entered!==word){notice.textContent="확인 문구가 일치하지 않습니다.";return;}
      notice.textContent=reset?"새 환경을 준비하고 연결하는 중…":"휴지통으로 이동 중…";
      const result=await api(base+"maintenance","POST",{...params,ticket:data.ticket,confirm:entered});
      if(reset)renderDisk(disk.querySelector(".monitor-chart"),{enabled:true,manage:true,capacity:result.capacity});
      notice.textContent=reset?"초기화 및 재연결 완료 · 파일 예약 "+result.paused+"건 일시정지":"이동 "+result.moved+"개 · 제외 "+result.skipped+"개";
    } catch(e){notice.textContent=describe(e)+" 상태와 파일을 다시 확인하세요.";}
    finally{trigger.disabled=false;}
  }

  function renderDisk(chart,{enabled,capacity,manage:allowed}) {
    if (!capacity) {
      chart.replaceChildren(node("p","muted",enabled?
        "아래에서 일반 대화 또는 Instant를 연결하면 저장공간이 표시됩니다.":"키 설정에서 Ubuntu Runner 사용을 허용해 주세요."));
      return;
    }
    const {used,total,free}=capacity;
    const ratio=used/total;
    const percent=new Intl.NumberFormat("ko-KR",{style:"percent",maximumFractionDigits:1}).format(ratio);
    const head=node("div","disk-head");
    head.append(node("strong","tabular",percent),node("span","muted tabular","총 "+fmt(total)));
    const meter=node("progress","disk-meter");
    meter.max=total;meter.value=used;
    meter.setAttribute("aria-label","Ubuntu Runner 저장공간 사용률");
    meter.setAttribute("aria-valuetext",percent+" 사용");
    const sizes=node("div","monitor-pair");
    sizes.append(metric("사용 중",fmt(used),"in-use"),metric("사용 가능",fmt(free),"available"));
    chart.replaceChildren(head,meter,sizes);
    const reserved=total-used-free;
    if (reserved>0) chart.append(node("small","muted","시스템 예약 공간 "+fmt(reserved)+" 제외"));
    if(allowed){
      const connection=channels.find(k=>el(k+"-runner").checked);
      const box=node("div","runner-action-row");
      for(const [label,mode,cls] of [["파일 관리","files","btn-outline"],["비우기","empty","btn-danger"],["완전 초기화","reset","btn-danger"]]){
        const b=node("button",cls,label);b.type="button";
        b.onclick=()=>mode==="files"?locationView(connection,false):maintenance(mode,connection,b);
        box.append(b);
      }
      chart.append(box);
    }
  }

  function elapsed(seconds) {
    if (seconds>=3600) return Math.floor(seconds/3600)+"시간 "+Math.floor(seconds%3600/60)+"분";
    if (seconds>=60) return Math.floor(seconds/60)+"분 "+seconds%60+"초";
    return seconds+"초";
  }

  function renderJobs(chart,{slots,occupied,waiting,oldest_seconds}) {
    const overview=node("div","slot-overview");
    const pie=node("div","slot-pie");
    pie.setAttribute("role","img");
    pie.setAttribute("aria-label","공용 슬롯 "+slots+"개 중 "+occupied+"개 사용 중");
    pie.style.setProperty("--used",100*occupied/slots+"%");
    pie.style.setProperty("--slice",360/slots+"deg");
    const center=node("div","slot-center"), value=node("strong","",occupied);
    value.append(node("span","muted"," / "+slots));
    center.append(value,node("small","muted","사용 중"));
    pie.append(center);
    const legend=node("div","slot-legend");
    legend.append(metric("사용 중",occupied+"개","in-use"),metric("빈 슬롯",slots-occupied+"개","available"));
    overview.append(pie,legend);
    const queue=node("div","monitor-pair monitor-queue");
    queue.append(metric("내 대기 작업",waiting+"건"),metric("최장 대기",waiting?elapsed(oldest_seconds):"—"));
    chart.replaceChildren(overview,queue);
  }

  let stopMonitor=()=>{};
  function monitor(panel,endpoint,render) {
    stopMonitor();
    const button=panel.querySelector("button"), notice=panel.querySelector(".monitor-notice");
    const chart=panel.querySelector(".monitor-chart"), time=panel.querySelector(".monitor-time");
    const auto=panel===jobs;
    let timer,revision=0,closed=false;
    async function update() {
      if (closed || document.hidden) return;
      const ticket=++revision;
      clearTimeout(timer);
      button.disabled=true;
      if (!chart.childElementCount) notice.textContent="확인 중…";
      let config;
      try {
        if (panel===disk) {
          // A slow or offline guest must not block the connection switches.
          if (channelSave) await channelSave;
          if (closed || ticket!==revision) return;
          config=await api(base+"channels");
          if (closed || ticket!==revision) return;
          displayChannels(config);
        }
        const disconnected=config && (!config.enabled || !channels.some(c=>config.channels[c]));
        const data=disconnected?config:await api(base+endpoint);
        if (closed || ticket!==revision) return;
        if (panel===disk) displayChannels(data);
        render(chart,data);
        notice.textContent="";
        const stamp=new Date().toLocaleTimeString("ko-KR",{hour12:false});
        time.textContent=stamp+" 기준"+(auto?" · 10초마다 갱신":"");
      } catch(e) {
        if (closed || ticket!==revision) return;
        chart.replaceChildren();
        time.textContent="";
        notice.textContent=describe(e);
        if (panel===disk && !config) {
          displayChannels(null);
          for (const channel of channels) el(channel+"-runner-state").textContent="확인 실패";
        }
      } finally {
        if (!closed && ticket===revision) {
          button.disabled=false;
          if (auto && !document.hidden) timer=setTimeout(update,10000);
        }
      }
    }
    if (panel===disk) {
      displayChannels(null);
      noticeChannel();
      for (const channel of channels) {
        const toggle=el(channel+"-runner");
        toggle.onchange=async()=>{
          const connected=toggle.checked;
          revision++;
          for (const c of channels) el(c+"-runner").disabled=true;
          button.disabled=true;
          el(channel+"-runner-state").textContent="저장 중";
          noticeChannel();
          // Reopening the panel waits for this write, without ever repeating it.
          const save=api(base+channel,"PUT",{connected});
          channelSave=save.catch(()=>{});
          try {
            await save;
          } catch(e) {
            if (!closed) {
              toggle.checked=!connected;
              noticeChannel("연결 설정 저장 실패 · "+describe(e));
            }
          } finally {
            channelSave=null;
            if (!closed) void update();
          }
        };
      }
    }
    function visibility() {
      if (document.hidden) clearTimeout(timer);
      else void update();
    }
    button.onclick=()=>{
      if (panel===disk) noticeChannel();
      void update();
    };
    document.addEventListener("visibilitychange",visibility);
    stopMonitor=()=>{
      closed=true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange",visibility);
      button.onclick=null;
      if (panel===disk) {
        for (const channel of channels) el(channel+"-runner").onchange=null;
      }
      button.disabled=false;
      chart.replaceChildren();
      notice.textContent=time.textContent="";
      stopMonitor=()=>{};
    };
    panel.scrollTop=0;
    void update();
  }

  settings.addEventListener("close",reset);
  async function navigate(folder,bin=false) {
    guardNavigation(false);
    path=folder;trash=bin;offset=0;query.value="";report.replaceChildren();
    await load();
  }
  async function load() {
    const ticket=++serial;
    clearHold();
    menu.close();
    bin.hidden=true;
    if (embedded()) selectTab(explore);
    else el("runner-title").textContent=trash?"휴지통":"파일 탐색기";
    storage.hidden=true;browser.hidden=false;el("runner-home").hidden=false;
    el("runner-path").textContent=trash?"휴지통":"/workspace/"+path;
    el("runner-up").hidden=!path && !trash;
    view.replaceChildren();tree.replaceChildren();message("확인 중…");
    chosen.clear();
    const params=new URLSearchParams({channel:channel.value,path,sort:sort.value,q:query.value,offset,trash});
    const data=await api(base+"files?"+params);
    if (ticket!==serial || !active()) return;
    manage=data.manage;rows=data.files;
    bin.hidden=!manage || trash || Boolean(picker);
    el("runner-home").hidden=!manage;
    if (offset && !rows.length) {offset=0;return load();}
    message(data.count+"개 · 사용 "+fmt(data.used)+" · 여유 "+fmt(data.free)+(manage?"":" · 목록 조회 전용"));
    const checks=new Map();
    const all=manage?optionCheck(tree,"전체 선택",false):null;
    const tools=node("div",picker || trash?"runner-tools":"runner-tools primary-tools");
    tools.setAttribute("role","group");
    tools.setAttribute("aria-label",trash?"휴지통 작업":"파일 작업");
    if (all) {
      tree.append(tools);
      all.disabled=!rows.length;
      all.onchange=()=>{
        chosen=new Set(all.checked?rows:[]);
        syncSelection();
      };
    }
    function syncSelection() {
      all.checked=rows.length>0 && chosen.size===rows.length;
      all.indeterminate=chosen.size>0 && !all.checked;
      for (const [row,input] of checks) {
        input.checked=chosen.has(row);
        input.closest(".runner-row").classList.toggle("selected",input.checked);
      }
      tools.replaceChildren();
      const items=[...chosen];
      if (picker) {
        if (items.length===1 && !items[0].directory)
          button(tools,"도구 입력으로 선택",()=>pickFile(items[0]),"settings-nav-item");
        else tools.append(node("span","muted","도구에 전달할 파일 한 개를 선택하세요."));
        return;
      }
      for (const action of fileActions(items)) {
        if (action.menuOnly) continue;
        const b=button(tools,action.label,action.run,action.danger?"danger-text":"",action.icon);
        b.disabled=!action.enabled;
      }
    }
    for (const row of rows) {
      const line=node("div","runner-row");
      if (manage) {
        const input=optionCheck(line,"",false);
        input.setAttribute("aria-label",row.name+" 선택");
        checks.set(row,input);
        input.onchange=()=>{
          if (input.checked) chosen.add(row); else chosen.delete(row);
          syncSelection();
        };
      }
      const name=trash?row.path:row.name;
      const label=name+(row.directory?"/":"")+(row.protected?" · 보호":"")+(row.busy?" · 작업 중":"");
      const b=button(line,label,row.directory && !trash?()=>navigate(row.path):()=>details(row),"settings-nav-item");
      b.disabled=!manage && (trash || !row.directory);
      b.append(node("small","muted",(row.directory?"폴더":fmt(row.size))+" · "+new Date(row.modified*1000).toLocaleString("ko-KR")+
        (row.project?" · "+row.project:"")));
      if (manage && !picker) {
        const more=window.actionIcon(node("button"),"more",name+" 작업 메뉴");
        more.type="button";
        more.setAttribute("aria-haspopup","menu");
        more.setAttribute("aria-controls","runner-menu");
        line.append(more);
        bindRowMenu(line,more,(x,y)=>{
          if (busy || menu.open || ticket!==serial || !line.isConnected || !active() || !browser.getClientRects().length) return;
          if (!chosen.has(row)) {
            chosen=new Set([row]);
            syncSelection();
          }
          openMenu([...chosen],more,x,y);
        });
      } else if (manage && row.directory && !trash) {
        button(line,"상세 정보",()=>details(row),"","expand");
      }
      view.append(line);
    }
    if (!rows.length) view.append(node("p","muted","표시할 항목이 없습니다."));
    if (offset) button(view,"이전 목록",()=>{offset-=100;return load();},"settings-nav-item");
    if (offset+100<data.count) button(view,"다음 목록",()=>{offset+=100;return load();},"settings-nav-item");
    if (manage) syncSelection();
  }

  async function pickFile(only) {
    if (only.size>96000) throw Error("도구 입력은 96,000바이트까지 가능합니다.");
    const field=await ask("입력 필드","도구 입력 스키마의 문자열 필드 이름을 입력하세요. 같은 이름의 값은 실행 JSON에서 빼 주세요.","다음","text");
    if (!field) return;
    const body=node("div");
    body.append(node("p","","실행을 누를 때 선택한 버전을 확인해 복사합니다. 원본 경로는 도구에 전달되지 않습니다."));
    const encoded=optionCheck(body,"바이너리 데이터를 Base64로 전달",false);
    if (!await ask("입력 파일 확인",body,"선택")) return;
    picker({item:ref(only),field,encoding:encoded.checked?"base64":"text"});
    manager.close();
  }

  // Both entry points capture the same file references and use the same checks and confirmations.
  function fileActions(items) {
    const any=items.length>0, only=items.length===1?items[0]:null;
    const file=only && !only.directory;
    const zip=file && /\.zip$/i.test(only.name);
    if (trash) return [
      {label:"복원",icon:"restore",enabled:any,run:()=>batch("restore",items)},
      {label:"영구 삭제",icon:"remove",enabled:any,danger:true,run:()=>batch("purge",items)}
    ];
    return [
      {label:"폴더 생성",icon:"folderAdd",enabled:true,run:async()=>{
        const name=await ask("폴더 생성","현재 위치에 만들 폴더 이름을 입력하세요.","생성","");
        if (name) await commit("mkdir",{target:join(path,name)});
      }},
      {label:"파일 업로드",icon:"upload",enabled:true,run:()=>el("runner-upload").click()},
      {label:"다운로드",icon:"save",enabled:file,run:()=>download(only)},
      {label:"수정",icon:"edit",enabled:file && !zip,run:()=>edit(only)},
      {label:"복사",icon:"copy",enabled:any,run:()=>batch("copy",items)},
      {label:"이동",icon:"move",enabled:any,run:()=>batch("move",items)},
      {label:"ZIP 압축",icon:"archive",enabled:any,run:async()=>{
        const target=await targetPath("ZIP으로 압축",join(path,"archive.zip"));
        if (target) await commit("zip",{items:items.map(ref),target});
      }},
      {label:"대화에 첨부",icon:"chat",enabled:any && items.every(r=>!r.directory),run:()=>attach(items)},
      {label:"이름 변경",icon:"rename",enabled:only,menuOnly:true,run:()=>batch("rename",items)},
      {label:"ZIP 압축 풀기",icon:"unpack",enabled:zip,menuOnly:true,run:async()=>{
        const target=await targetPath("압축 풀기",only.path.slice(0,-4));
        if (target) await commit("unzip",{item:ref(only),target});
      }},
      {label:"상세 정보",icon:"info",enabled:only,menuOnly:true,run:()=>details(only)},
      {label:"삭제",icon:"remove",enabled:any,danger:true,run:()=>batch("trash",items)}
    ];
  }

  let hold;
  function clearHold() {
    clearTimeout(hold?.timer);
    hold=null;
  }
  function bindRowMenu(line,more,open) {
    line.classList.add("has-menu");
    more.onclick=()=>open();
    line.oncontextmenu=event=>{
      event.preventDefault();
      clearHold();
      if (event.clientX || event.clientY) open(event.clientX,event.clientY);
      else open();
    };
    line.onkeydown=event=>{
      if (event.key==="ContextMenu" || (event.shiftKey && event.key==="F10")) {
        event.preventDefault();
        open();
      }
    };
    line.onpointerdown=event=>{
      clearHold();
      if (event.pointerType==="mouse" || !event.isPrimary || event.button!==0) return;
      const {pointerId,clientX:x,clientY:y}=event;
      hold={pointerId,x,y,timer:setTimeout(()=>{
        clearHold();
        open(x,y);
      },500)};
    };
    line.onpointermove=event=>{
      if (hold && (event.pointerId!==hold.pointerId ||
        Math.hypot(event.clientX-hold.x,event.clientY-hold.y)>10)) clearHold();
    };
    line.onpointerup=line.onpointercancel=line.onlostpointercapture=clearHold;
  }

  function openMenu(items,anchor,x,y) {
    const rect=anchor.getBoundingClientRect();
    el("runner-menu-title").textContent=items.length===1?(trash?items[0].path:items[0].name):items.length+"개 선택";
    menuPressed=false;
    menuList.replaceChildren();
    for (const action of fileActions(items)) {
      if (!action.enabled) continue;
      const b=window.actionIcon(node("button","settings-nav-item"),action.icon,action.label);
      b.type="button";
      b.classList.remove("plain-icon");
      b.setAttribute("role","menuitem");
      if (action.danger) b.classList.add("danger-text");
      b.append(node("span","",action.label));
      b.onclick=()=>{
        menu.close();
        void runAction(action.run,true);
      };
      menuList.append(b);
    }
    anchor.focus({preventScroll:true});
    menu.showModal();
    menu.style.left=compactSettings.matches?"":Math.max(8,Math.min(x??rect.right,innerWidth-menu.offsetWidth-8))+"px";
    menu.style.top=compactSettings.matches?"":Math.max(8,Math.min(y??rect.bottom,innerHeight-menu.offsetHeight-8))+"px";
    menuList.scrollTop=0;
    menuList.firstElementChild.focus({preventScroll:true});
  }

  // Releasing the long press must never trigger an action under the finger.
  let menuPressed=false;
  menu.onpointerdown=()=>{menuPressed=true;};
  menu.addEventListener("click",event=>{
    if (event.detail && !menuPressed) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
    menuPressed=false;
  },true);
  menu.oncontextmenu=event=>event.preventDefault();
  menu.onclick=event=>{if (outsideHelp(event)) menu.close();};
  el("runner-menu-close").onclick=()=>menu.close();
  menu.onclose=()=>{
    if (!menu.open) menuList.replaceChildren();
  };
  menuList.onkeydown=event=>{
    const options=[...menuList.children],i=options.indexOf(document.activeElement);
    const index={ArrowDown:i+1,ArrowUp:i-1,Home:0,End:options.length-1}[event.key];
    if (!Number.isInteger(index)) return;
    event.preventDefault();
    options[(index+options.length)%options.length].focus();
  };
  fileBody.addEventListener("scroll",clearHold,{passive:true});
  window.addEventListener("blur",clearHold);
  window.addEventListener("resize",()=>{clearHold();if (menu.open) menu.close();});
  const targetPath=(title,value)=>ask(title,"/workspace 아래의 상대 경로를 입력하세요. 같은 이름은 덮어쓰지 않습니다.","적용",value);
  async function commit(action,fields) {
    await requestFile(action,fields);
    updates?.postMessage("refresh");
    await load();
  }
  async function details(row) {
    const detail=await requestFile("inspect",{item:ref(row)});
    const body=node("div");
    body.append(node("p","",row.path+" · "+fmt(detail.bytes)+" · 파일 "+detail.files+"개 · 폴더 "+detail.folders+"개"),
      node("p","",(detail.project||"미분류")+" · 생성 도구 미확인 · 연결된 대화 "+(detail.links||0)+"개"+
        (detail.busy?" · 작업 중":"")+(row.protected?" · 자동 정리 제외":"")+(detail.project?" · 프로젝트 자동 보호":"")));
    let url;
    try {
      if (!trash && !row.directory && /\.(png|jpe?g|gif|webp|pdf)$/i.test(row.name) && row.size<=16777216) {
        const raw=await bytes(row),head=String.fromCharCode(...raw.slice(0,12));
        const pdf=head.startsWith("%PDF-");
        const mime=pdf?"application/pdf":head.startsWith("\x89PNG")?"image/png":head.startsWith("\xff\xd8")?"image/jpeg":
          head.startsWith("GIF8")?"image/gif":head.endsWith("WEBP")?"image/webp":"";
        if (mime) {
          const preview=node(pdf?"iframe":"img","runner-preview");
          preview.title=row.name;
          if (pdf) preview.setAttribute("sandbox","");
          url=URL.createObjectURL(new Blob([raw],{type:mime}));preview.src=url;body.append(preview);
        }
      }
      if (await ask("상세 정보",body,trash?"":row.protected?"자동 정리 제외 해제":"자동 정리에서 제외")) {
        await commit("protect",{item:ref(row),protected:!row.protected});
      }
    } finally {if (url) URL.revokeObjectURL(url);}
  }
  async function bytes(row,session) {
    const response=await requestFile("read",{item:ref(row),session});
    const str=atob(response.content),raw=new Uint8Array(str.length);
    for(let i=0;i<str.length;i++) raw[i]=str.charCodeAt(i);
    return raw;
  }
  async function edit(row) {
    if (row.size>1048576) throw Error("편집은 1 MiB 이하 텍스트만 지원합니다.");
    const raw=await bytes(row);
    let text;
    try { text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(raw);if(text.includes("\0")) throw Error(); }
    catch { throw Error("UTF-8 텍스트만 편집할 수 있습니다."); }
    const crlf=text.includes("\r\n");
    showFullscreenEditor({title:row.name,text,mono:true,maxLength:1048576,onSave:async content=>{
      await commit("edit",{item:ref(row),content:crlf?content.replace(/\r?\n/g,"\r\n"):content});
    }});
  }
  async function download(row) {
    if (row.size>16777216) throw Error("다운로드 한도는 16 MiB입니다.");
    const {url}=await requestFile("download",{item:ref(row)});
    if (navigator.userAgent.includes("MaruiAndroidRunnerFiles")) {
      top.location.assign("/conversions/file-action?"+new URLSearchParams({file:url}));return;
    }
    const link=node("a");
    link.href=URL.createObjectURL(await (await request(url)).blob());link.download=row.name;
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  }
  async function attach(items) {
    checkChatDraft(items);
    const list=node("div","settings-group");
    const all=[...sessions];
    let next=nextOffset;
    while (next!=null && next>0) {
      const page=await api(sessionsAPI+"?limit=50&offset="+next);
      all.push(...page.data);
      if (!page.next_offset || page.next_offset<=next) break;
      next=page.next_offset;
    }
    const targets=all.filter(s=>!isServiceChannel(s) && !s.service_id && ["active","idle"].includes(s.status));
    if (!targets.length) throw Error("먼저 일반 대화나 Instant를 열어 주세요.");
    let sid;
    for (const s of targets) {
      const b=node("button","settings-nav-item",s.instant?"Instant":s.name||"이름 없는 대화 · "+s.session_id.slice(-6));
      b.type="button";b.onclick=()=>{sid=s.session_id;decision.close("yes");};list.append(b);
    }
    if (!await ask("첨부할 대화 선택",list,"") || !sid) return;
    const prepared=[];
    for (const item of items) {
      const media=/\.(png|jpe?g|gif|webp|heic|heif|avif|mp4|mov|m4v|webm)$/i.test(item.name);
      prepared.push(await prepareAttachment(new File([await bytes(item,sid)],item.name),media?"media":"text"));
    }
    const check=files=>checkChatDraft(files.concat(prepared));
    check(sid===selected?.session_id?attachments:sessionDrafts.get(sid)?.files||[]);
    if (currentSettingsPanel==="skill" && !window.chatSkillsPanel.canLeave()) return;
    if (sid!==selected?.session_id) await openSession(sid);
    if (sid!==selected?.session_id || !active() || isServiceChannel()) return;
    attachments=check(attachments);
    setPromptCollapsed(false);drawAttachments();updateControls();
    if (manager.open) manager.close();
    settings.close();el("prompt").focus();
  }
  async function batch(action,items) {
    const title={move:"이동",rename:"이름 변경",copy:"복사",trash:"휴지통으로 이동",purge:"영구 삭제",restore:"복원"}[action];
    const inspections=[];
    for (const row of items) inspections.push(await requestFile("inspect",{item:ref(row)}));
    const linked=[...new Set(inspections.flatMap(i=>i.schedules||[]))];
    if(linked.length && ["trash","move","rename"].includes(action))
      return message("다음 예약에서 사용하는 파일입니다. 예약을 먼저 변경하거나 삭제하세요. "+linked.join(", "));
    const sum=k=>inspections.reduce((n,item)=>n+(item[k]||0),0);
    let summary="하위 항목 포함 · 폴더 "+sum("folders")+"개 · 파일 "+sum("files")+"개 · "+fmt(sum("bytes"))+
      "\n"+items.map((row,i)=>row.path+(inspections[i].project?" · 프로젝트":"")+(row.protected?" · 보호":"")+(inspections[i].busy?" · 작업 중":"")).join("\n");
    if (sum("links") && ["trash","move","rename"].includes(action)) summary+="\n프로젝트 경로 변경 시 선택한 대화 연결을 해제합니다. 확인된 연결 "+sum("links")+"개.";
    summary+="\n임의 코드의 경로 참조는 확인할 수 없습니다.";
    if (action==="trash") summary+="\n휴지통에서 복원할 수 있습니다. 이동해도 디스크 공간은 늘어나지 않습니다.";
    if (action==="purge") summary+="\n영구 삭제 후에는 복구할 수 없습니다.";
    const folder=["move","copy"].includes(action);
    if (folder) summary+="\n목적지 폴더를 입력하세요. 비우면 /workspace입니다.";
    const value=await ask(title,summary,title,folder?path:action==="rename"?items[0].name:undefined);
    if (value===null) return;
    if (action==="rename" && (!value || value.includes("/"))) throw Error("새 이름만 입력하세요.");
    const failed=[];
    report.replaceChildren();
    for (const [i,row] of items.entries()) {
      const fields={item:ref(row),tree:inspections[i].tree,unlink:true};
      if (action==="purge") fields.confirm="permanent";
      if (folder) fields.target=join(value,row.name);
      if (action==="rename") fields.target=join(path,value);
      if (action==="restore") fields.target=row.path;
      try {
        let result;
        try {result=await requestFile(action==="rename"?"move":action,fields);}
        catch(e) {
          if (action!=="restore" || !["runner_conflict","runner_changed"].includes(e.code)) throw e;
          const fresh=await targetPath("다른 위치에 복원",row.path);
          if (!fresh) throw e;
          result=await requestFile(action,{...fields,target:fresh});
        }
        report.append(node("p","",row.name+" · "+title+" 완료"+(action==="purge"?" · 여유 공간 증가 "+fmt(result.freed):"")));
      } catch(e) {
        failed.push(row);report.append(node("p","danger",row.name+" · "+describe(e)));
      }
    }
    if (failed.length) button(report,"실패한 항목만 다시 시도",()=>batch(action,failed),"settings-nav-item");
    updates?.postMessage("refresh");await load();report.scrollIntoView({block:"nearest"});
  }
  el("runner-upload").onchange=event=>{
    const files=Array.from(event.target.files);event.target.value="";
    void runAction(async ()=>{
      report.replaceChildren();
      for (const file of files) {
        try {
          if (file.size>16777216) throw Error("파일당 16 MiB까지 올릴 수 있습니다.");
          const content=await new Promise((resolve,reject)=>{
            const reader=new FileReader();
            reader.onload=()=>resolve(reader.result.split(",")[1]);
            reader.onerror=()=>reject(reader.error);reader.readAsDataURL(file);
          });
          await requestFile("upload",{target:join(path,file.name),content});
          report.append(node("p","",file.name+" · 업로드 완료"));
        } catch(e) {report.append(node("p","danger",file.name+" · "+describe(e)));}
      }
      updates?.postMessage("refresh");await load();
    },true);
  };
  bin.onclick=()=>runAction(()=>navigate("",true));
  el("runner-up").onclick=()=>runAction(()=>navigate(path.split("/").slice(0,-1).join("/")));
  el("runner-reload").onclick=()=>runAction(()=>load());
  el("runner-home").onclick=()=>runAction(storageView);
  el("runner-close").onclick=()=>manager.close();
  manager.addEventListener("cancel",e=>{if (busy) e.preventDefault();});
  // A blur can be the first half of a click on a tab or dropdown.
  // Leave navigation interactive while the read-only search is pending.
  query.onchange=()=>{
    if (!active() || busy) return;
    offset=0;
    // Clearing rows on blur must not move the channel button before its click arrives.
    const dialog=query.closest("dialog");
    dialog.style.height=dialog.getBoundingClientRect().height+"px";
    const result=load(), ticket=serial;
    result.catch(e=>{if (ticket===serial) message(describe(e));})
      .finally(()=>dialog.style.removeProperty("height"));
  };
  query.onkeydown=e=>{if (e.key==="Enter") {e.preventDefault();query.blur();}};
  function releaseFiles() {
    clearHold();
    menu.close();
    picker=null;serial++;controller?.abort();controller=null;
    unlock();
    chosen.clear();rows=[];
    for (const area of [view,tree,report,storage,controls,order]) area.replaceChildren();
    message("");
    fileBody.scrollTop=0;
  }
  manager.onclose=()=>{
    releaseFiles();
    popModalHistoryFor(["runner-manager"]);
  };
  const refresh=()=>{
    if (active() && selectedTab!==statusTab && !busy && !decision.open && !el("fullscreen-editor").open && !browser.hidden && !chosen.size)
      void runAction(()=>load());
  };
  updates?.addEventListener("message",refresh);
  window.addEventListener("focus",refresh);
  function setupFiles(connection,onPick) {
    picker=onPick;
    controller=new AbortController();
    controls.replaceChildren();
    channel=settingChoice(controls,"runner-channel","접속 채널",{general:"일반 대화",instant:"Instant"},
      connection||(selected?.instant?"instant":"general"),controller.signal).select;
    controls.hidden=Boolean(picker);
    channel.disabled=Boolean(picker);
    sort=node("select");
    sort.id="runner-sort";
    sort.setAttribute("aria-label","파일 정렬");
    sort.add(new Option("이름순","name"));
    sort.add(new Option("큰 파일순","size"));
    sort.add(new Option("최근 수정순","modified"));
    order.replaceChildren(sort);
    bindDropdown(sort,controller.signal,"sort");
    channel.onchange=()=>runAction(()=>storage.hidden?navigate(""):storageView());
    sort.onchange=()=>runAction(()=>{offset=0;return load();});
  }

  // Tool and schedule pickers keep their own modal and fixed channel.
  function open(connection,onPick) {
    setupFiles(connection,onPick);
    manager.showModal();
    pushModalHistory("runner-manager");
    void runAction(()=>navigate(""));
  }

  function selectTab(tab) {
    selectedTab=tab;
    for (const button of tabs) {
      if (button===tab) button.setAttribute("aria-current","page");
      else button.removeAttribute("aria-current");
    }
    const detail=settings.dataset.runnerView==="detail";
    el("chat-settings-title").textContent=detail?tab.textContent:settingsTitles[currentSettingsPanel];
    el("chat-settings-back").setAttribute("aria-label",detail?"Task Runner 메뉴로 돌아가기":"설정 목록으로 돌아가기");
    if (embedded()) {
      disk.hidden=tab!==statusTab;
      fileBody.hidden=fileFooter.hidden=tab===statusTab;
    }
  }

  function showFiles(tab) {
    if (busy) return;
    clearHold();
    if (settings.dataset.runnerView==="menu") {
      pushModalHistory("runner-detail");
      settings.dataset.runnerView="detail";
      el("chat-settings-back").focus();
    }
    if (tab===statusTab) {
      serial++;
      selectTab(tab);
      return monitor(disk,"storage",renderDisk);
    }
    stopMonitor();
    if (!controller) setupFiles();
    fileBody.scrollTop=0;
    void runAction(tab===usage?storageView:()=>navigate(""));
  }

  function syncLayout() {
    const compact=compactSettings.matches;
    const previous=settings.dataset.runnerView;
    if (currentSettingsPanel==="tool-runner") {
      settings.dataset.runnerView=compact?"overview":"split";
      selectTab(jobsTab);
      return;
    }
    // A fold or rotation changes only the layout of an open explorer.
    if (compact && previous==="split") pushModalHistory("runner-detail");
    if (!compact && previous==="detail") popModalHistoryFor(["runner-detail"]);
    const menu=compact && (!previous || previous==="menu");
    settings.dataset.runnerView=compact?(menu?"menu":"detail"):"split";
    if (!compact && !selectedTab) showFiles(statusTab);
    else selectTab(selectedTab);
  }

  function enter(panel) {
    if (panel==="task-runner") content.append(fileBody,fileFooter);
    syncLayout();
    el("chat-settings-title").focus({preventScroll:true});
    if (panel==="tool-runner") monitor(jobs,"execution",renderJobs);
  }

  function reset() {
    if (!settings.dataset.runnerView) return;
    delete settings.dataset.runnerView;
    if (fileBody.parentElement===content) {
      releaseFiles();
      fileBody.hidden=fileFooter.hidden=false;
      manager.append(fileBody,fileFooter);
    }
    stopMonitor();
    selectedTab=null;
    for (const tab of tabs) tab.removeAttribute("aria-current");
    el("chat-settings-back").setAttribute("aria-label","설정 목록으로 돌아가기");
  }

  function back(fromHistory) {
    const detail=settings.dataset.runnerView==="detail";
    const entry=detail?"runner-detail":"chat-settings-panel";
    if (fileOperation) {
      if (fromHistory) pushModalHistory(entry);
      return;
    }
    if (!fromHistory) popModalHistoryFor([entry]);
    if (detail) {
      stopMonitor();
      releaseFiles();
      settings.dataset.runnerView="menu";
      const previous=selectedTab;
      selectTab(null);
      previous.focus();
      return;
    }
    const panel=currentSettingsPanel;
    reset();
    if (compactSettings.matches) setSettingsView(null);
    else void showChatSettingsPanel(defaultSettingsPanel);
    el(panel+"-settings-nav").focus();
  }

  for (const name of ["task-runner","tool-runner"]) {
    el(name+"-settings-nav").onclick=()=>void showChatSettingsPanel(name);
  }
  for (const tab of [statusTab,explore,usage]) tab.onclick=()=>showFiles(tab);
  jobsTab.onclick=()=>jobs.querySelector("button").click();
  function locationView(connection,bin) {
    if(!connection){showFiles(statusTab);return;}
    stopMonitor();
    if(!controller)setupFiles(connection);
    channel.value=connection;
    if(settings.dataset.runnerView==="menu"){pushModalHistory("runner-detail");settings.dataset.runnerView="detail";}
    selectTab(explore);
    void runAction(()=>navigate("",bin));
  }
  return {open,enter,back,syncLayout,location:locationView};
})();
