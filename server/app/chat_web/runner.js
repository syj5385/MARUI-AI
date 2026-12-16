"use strict";

window.runnerFiles=(()=>{
  const manager=el("runner-manager"), decision=el("runner-decision"), storage=el("runner-storage");
  const browser=el("runner-browser"), view=el("runner-items"), report=el("runner-report");
  const controls=el("runner-controls"), query=el("runner-query"), status=el("runner-status");
  const tree=el("runner-actions"), info=el("runner-info");
  const fmt=formatRunnerSize, base=runnerSettingsPath;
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
    b.onclick=()=>runAction(fn);
    parent.append(b);
    return b;
  }
  async function runAction(fn) {
    if (busy || !manager.open) return;
    busy=true;
    browser.inert=true;
    storage.inert=true;
    controls.inert=true;
    el("runner-home").disabled=true;
    el("runner-close").disabled=true;
    try {await fn();}
    catch(e) {message(describe(e));}
    finally {
      busy=false;
      browser.inert=storage.inert=controls.inert=false;
      el("runner-home").disabled=false;
      el("runner-close").disabled=false;
    }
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
    ok.classList.toggle("danger",["영구 삭제","휴지통으로 이동","환경 삭제"].includes(accept));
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
    el("runner-title").textContent="실행 환경 및 저장공간";
    button(storage,"Runner 파일 탐색기",()=>navigate(""),"settings-nav-item");
    storage.append(node("p","muted","현재 키의 /workspace를 관리합니다. 대화에 저장한 첨부파일은 별도로 보관됩니다."));
    const groups=node("div","settings-group");storage.append(groups);
    button(groups,"폴더별 용량 확인",async ()=>{
      message("용량 확인 중…");
      const result=await requestFile("usage");
      if (ticket!==serial) return;
      groups.replaceChildren();
      if (result.other) button(groups,"최상위 파일 · "+fmt(result.other),()=>navigate(""),"settings-nav-item");
      for (const [key,size] of Object.entries(result.groups)) {
        const bin=key===".marui-trash";
        const label=bin?"휴지통":key==="projects"?"프로젝트":key;
        button(groups,label+" · "+fmt(size),()=>navigate(bin?"":key,bin),"settings-nav-item");
      }
      message(result.skipped?"링크나 한도 초과 항목은 집계에서 제외했습니다.":"용량을 확인했습니다.");
    },"settings-nav-item");
    message("");
    try {
      const data=await api(base+"environments");
      if (ticket!==serial) return;
      storage.append(node("h3","","도구 실행 환경"),node("p","muted","Python · 동시 "+data.max_jobs+"개 · 작업당 "+fmt(data.memory)+
        " · 환경 "+fmt(data.environments.reduce((n,e)=>n+e.bytes,0))+" / "+fmt(data.budget)+" · 호스트 여유 "+fmt(data.free)));
      if(data.occupied)storage.append(node("p","muted","일반·개발 "+data.occupied.offline+" / "+data.offline+
        "개 사용 중 · 네트워크 "+data.occupied.network+" / "+data.network+"개 사용 중"));
      for(const item of data.waiting||[])storage.append(node("p","muted",item.name+" · "+(item.network?"네트워크 전용":"격리 실행")+" 자리 대기"));
      for (const env of data.environments) {
        const box=node("div","runner-row");
        box.append(node("span","",env.id.slice(0,12)+" · "+fmt(env.bytes)+" · "+(env.tools.join(", ")||"연결 도구 없음")+
          (env.packages.length?" · 패키지 "+env.packages.map(p=>p.slice(0,12)).join(", "):"")));
        if (data.manage && env.ready && !env.tools.length) button(box,"미사용 환경 삭제",async ()=>{
          if (!await ask("가상환경을 삭제할까요?","환경 전체가 삭제됩니다. 이후 사용 시 다시 구성합니다.","환경 삭제")) return;
          await api(base+"environments/"+env.id,"DELETE");await storageView();
        },"","remove");
        storage.append(box);
      }
    } catch {if (ticket===serial) storage.append(node("p","muted","실행 환경을 확인할 수 없습니다."));}
  }
  async function navigate(folder,bin=false) {
    path=folder;trash=bin;offset=0;query.value="";report.replaceChildren();
    await load();
  }
  async function load() {
    const ticket=++serial;
    el("runner-title").textContent=trash?"휴지통":"Runner 파일 탐색기";
    storage.hidden=true;browser.hidden=false;el("runner-home").hidden=false;
    el("runner-path").textContent=trash?"휴지통":"/workspace/"+path;
    el("runner-up").hidden=!path && !trash;
    view.replaceChildren();tree.replaceChildren();message("확인 중…");
    chosen.clear();
    const params=new URLSearchParams({channel:channel.value,path,sort:sort.value,q:query.value,offset,trash});
    const data=await api(base+"files?"+params);
    if (ticket!==serial || !manager.open) return;
    manage=data.manage;rows=data.files;
    if (offset && !rows.length) {offset=0;return load();}
    message(data.count+"개 · 여유 "+fmt(data.free)+(manage?"":" · 목록 조회 전용"));
    if (manage) {
      const all=optionCheck(tree,"전체 선택",false);
      all.onchange=()=>{chosen=new Set(all.checked?rows:[]);drawRows();};
    }
    function drawRows() {
      view.replaceChildren();
      for (const row of rows) {
        const line=node("div","runner-row");
        if (manage) {
          const input=optionCheck(line,"",chosen.has(row));
          input.setAttribute("aria-label",row.name+" 선택");
          input.onchange=()=>{
            if (input.checked) chosen.add(row); else chosen.delete(row);
            tree.querySelector("input").checked=chosen.size===rows.length;
            actions();
          };
        }
        const name=trash?row.path:row.name;
        const label=name+(row.directory?"/":"")+(row.protected?" · 보호":"")+(row.busy?" · 작업 중":"");
        const detail=()=>details(row);
        const b=button(line,label,row.directory && !trash?()=>navigate(row.path):detail,"settings-nav-item");
        b.disabled=!manage && (trash || !row.directory);
        b.append(node("small","muted",(row.directory?"폴더":fmt(row.size))+" · "+new Date(row.modified*1000).toLocaleString("ko-KR")+
          (row.project?" · "+row.project:"")));
        if (row.directory && manage && !trash) button(line,"상세 정보",detail,"","expand");
        view.append(line);
      }
      if (!rows.length) view.append(node("p","muted","표시할 항목이 없습니다."));
      if (offset) button(view,"이전 목록",()=>{offset-=100;return load();},"settings-nav-item");
      if (offset+100<data.count) button(view,"다음 목록",()=>{offset+=100;return load();},"settings-nav-item");
      actions();
    }
    drawRows();
  }
  function actions() {
    tree.querySelectorAll("button").forEach(b=>b.remove());
    tree.querySelectorAll(".muted").forEach(label=>label.remove());
    if (!manage) return;
    const selectedRows=[...chosen],only=selectedRows.length===1?selectedRows[0]:null;
    if (picker) {
      if (selectedRows.length!==1 || only.directory) {
        tree.append(node("span","muted","도구에 전달할 파일 한 개를 선택하세요."));
        return;
      }
    } else if (!trash) {
      button(tree,"파일 업로드",()=>el("runner-upload").click());
      button(tree,"폴더 생성",async ()=>{
        const name=await ask("폴더 생성","현재 위치에 만들 폴더 이름을 입력하세요.","생성","");
        if (name) await commit("mkdir",{target:join(path,name)});
      });
      button(tree,"휴지통",()=>navigate("",true));
    }
    if (!selectedRows.length) return;
    if (trash) {
      button(tree,"복원",()=>batch("restore",selectedRows));
      button(tree,"영구 삭제",()=>batch("purge",selectedRows),"danger");
      return;
    }
    if (only) {
      button(tree,"이름 변경",()=>batch("rename",selectedRows));
      if (!only.directory) {
        if (picker) return button(tree,"도구 입력으로 선택",async ()=>{
          if (only.size>96000) throw Error("도구 입력은 96,000바이트까지 가능합니다.");
          const field=await ask("입력 필드","도구 입력 스키마의 문자열 필드 이름을 입력하세요. 같은 이름의 값은 실행 JSON에서 빼 주세요.","다음","text");
          if (!field) return;
          const body=node("div");
          body.append(node("p","","실행을 누를 때 선택한 버전을 확인해 복사합니다. 원본 경로는 도구에 전달되지 않습니다."));
          const encoded=optionCheck(body,"바이너리 데이터를 Base64로 전달",false);
          if (!await ask("입력 파일 확인",body,"선택")) return;
          picker({item:ref(only),field,encoding:encoded.checked?"base64":"text"});
          manager.close();
        });
        button(tree,"내려받기",()=>download(only),"","save");
        if (/\.zip$/i.test(only.name)) button(tree,"압축 풀기",async ()=>{
          const target=await targetPath("압축 풀기",only.path.slice(0,-4));
          if (target) await commit("unzip",{item:ref(only),target});
        });
        else button(tree,"텍스트 편집",()=>edit(only),"","edit");
      }
    }
    if (selectedRows.every(r=>!r.directory)) button(tree,"대화에 첨부",()=>attach(selectedRows));
    button(tree,"복사",()=>batch("copy",selectedRows),"","copy");
    button(tree,"이동",()=>batch("move",selectedRows));
    button(tree,"ZIP으로 압축",async ()=>{
      const target=await targetPath("ZIP으로 압축",join(path,"archive.zip"));
      if (target) await commit("zip",{items:selectedRows.map(ref),target});
    });
    button(tree,"휴지통으로 이동",()=>batch("trash",selectedRows),"danger","remove");
  }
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
      location.assign("/conversions/file-action?"+new URLSearchParams({file:url}));return;
    }
    const link=node("a");
    link.href=URL.createObjectURL(await (await request(url)).blob());link.download=row.name;
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  }
  async function attach(items) {
    if (items.length>4) throw Error("한 번에 파일 4개까지 첨부할 수 있습니다.");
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
      if (item.size>(media?16777216:96000)) throw Error("대화 첨부 용량 한도를 초과했습니다.");
      prepared.push(await prepareAttachment(new File([await bytes(item,sid)],item.name),media?"media":"text"));
    }
    const check=files=>{
      const pending=files.concat(prepared);
      if (pending.length>4 || pending.reduce((n,f)=>n+(f.frames?.length||0),0)>4 || new Blob([JSON.stringify(pending)]).size>=2097152)
        throw Error("기존 초안을 포함한 첨부 한도를 초과했습니다.");
      return pending;
    };
    check(sid===selected?.session_id?attachments:sessionDrafts.get(sid)?.files||[]);
    if (currentSettingsPanel==="skill" && !window.chatSkillsPanel.canLeave()) return;
    if (sid!==selected?.session_id) await openSession(sid);
    if (sid!==selected?.session_id || !manager.open || isServiceChannel()) return;
    attachments=check(attachments);
    setPromptCollapsed(false);drawAttachments();updateControls();
    manager.close();el("chat-settings").close();el("prompt").focus();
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
    });
  };
  el("runner-up").onclick=()=>runAction(()=>navigate(path.split("/").slice(0,-1).join("/")));
  el("runner-reload").onclick=()=>runAction(()=>load());
  el("runner-home").onclick=()=>runAction(storageView);
  el("runner-close").onclick=()=>manager.close();
  manager.addEventListener("cancel",e=>{if (busy) e.preventDefault();});
  query.onchange=()=>runAction(()=>{offset=0;return load();});
  query.onkeydown=e=>{if (e.key==="Enter") {e.preventDefault();query.blur();}};
  manager.onclose=()=>{
    picker=null;serial++;controller?.abort();popModalHistoryFor(["runner-manager"]);
    chosen.clear();rows=[];view.replaceChildren();tree.replaceChildren();report.replaceChildren();
  };
  const refresh=()=>{
    if (manager.open && !busy && !decision.open && !el("fullscreen-editor").open && !browser.hidden && !chosen.size)
      void runAction(()=>load());
  };
  updates?.addEventListener("message",refresh);
  window.addEventListener("focus",refresh);
  function open(connection,onPick) {
    picker=onPick;
    controller=new AbortController();
    controls.replaceChildren();
    channel=settingChoice(controls,"runner-channel","연결",{general:"일반 대화",instant:"Instant"},
      connection||(selected?.instant?"instant":"general"),controller.signal).select;
    sort=settingChoice(controls,"runner-sort","정렬",{name:"이름순",size:"큰 파일순",modified:"최근 수정순"},"name",controller.signal).select;
    if (picker) {channel.disabled=true;channel.parentElement.hidden=true;}
    channel.onchange=()=>runAction(()=>storage.hidden?navigate(""):storageView());
    sort.onchange=()=>runAction(()=>storage.hidden?load():storageView());
    manager.showModal();pushModalHistory("runner-manager");
    void runAction(()=>connection?navigate(""):storageView());
  }
  el("storage-nav").onclick=()=>open();
  return {open};
})();
