// Runs inside the sandbox. Only a focus flag crosses the frame boundary.
(() => {
  const fields = 'input:not([type=hidden],[type=button],[type=submit],[type=reset],[type=checkbox],[type=radio]),textarea,select,[contenteditable=true]';
  const style = document.createElement('style');
  style.textContent = `
    @font-face{font-family:MaruiPretendard;src:url(https://preview.marui.invalid/fonts/pretendard.ttf)}
    @font-face{font-family:MaruiNoto;src:url(https://preview.marui.invalid/fonts/noto_sans_kr.ttf)}
    @font-face{font-family:MaruiNanum;src:url(https://preview.marui.invalid/fonts/nanum_regular.ttf)}
    html[data-marui-mode] :is(input:not([type=hidden],[type=radio],[type=checkbox],[type=range],[type=color],[type=button],[type=reset],[type=submit]),textarea,select) {
      caret-color:var(--marui-text)!important;
      border:1px solid var(--marui-border)!important;
    }
    html[data-marui-mode] body[data-marui-picking] {min-height:340px!important}
    html[data-marui-mode] :is(${fields}):focus {
      outline:2px solid var(--marui-accent)!important;outline-offset:-2px!important;
    }`;
  document.head.append(style);
  let picker;
  function report() {
    const active = document.hasFocus() && (!!picker || document.activeElement?.matches(fields));
    parent.postMessage({type:'marui-field-focus',active:!!active},'*');
  }
  for (const type of ['focusin','focusout','focus','blur'])
    window.addEventListener(type,()=>queueMicrotask(report),true);

  // WPF can activate the composition surface on the same click as the HTML input.
  document.addEventListener('mousedown',event=>{
    const field=event.target;
    if (event.isTrusted && event.button===0 && field.matches(fields) && !field.matches(':disabled'))
      field.focus({preventScroll:true});
  },true);

  // Chromium rejects scripted date pickers in opaque-origin frames. Keep the calendar
  // inside this document and commit through the original input's validation and events.
  function calendar(input) {
    if (picker || input.readOnly || input.matches(':disabled') || !input.isConnected) return;
    const dialog=document.createElement('dialog');
    picker=dialog;
    dialog.setAttribute('aria-label','날짜 선택');
    dialog.style.cssText='box-sizing:border-box;width:min(21rem,96vw);max-width:96vw;max-height:94vh;overflow:auto;padding:.6rem;margin:auto;border:1px solid var(--marui-border);border-radius:12px;background:var(--marui-surface);color:var(--marui-text);font:inherit';
    const header=document.createElement('div'), grid=document.createElement('div');
    header.style.cssText='display:flex;align-items:center;justify-content:space-between';
    grid.style.cssText='display:grid;grid-template-columns:repeat(7,minmax(0,1fr));text-align:center';
    function button(label,action) {
      const node=document.createElement('button');
      node.type='button';
      node.textContent=label;
      node.style.cssText='padding:2px;min-width:0;min-height:32px!important;font:inherit;cursor:pointer;border:0;background:none;color:inherit';
      node.onclick=action;
      return node;
    }
    const date=input.valueAsDate, now=new Date();
    let year=date?.getUTCFullYear()??now.getFullYear(), month=date?.getUTCMonth()??now.getMonth();
    const title=document.createElement('strong');
    const test=input.cloneNode(false);
    const pad=n=>String(n).padStart(2,'0');
    function render(delta) {
      const first=new Date(0);
      first.setUTCFullYear(year,month+delta,1);
      if (first.getUTCFullYear()<1 || first.getUTCFullYear()>9999) return;
      year=first.getUTCFullYear();
      month=first.getUTCMonth();
      title.textContent=year+'년 '+(month+1)+'월';
      grid.replaceChildren();
      for (const day of '일월화수목금토') {
        const label=document.createElement('span');
        label.textContent=day;
        grid.append(label);
      }
      for (let i=0;i<first.getUTCDay();i++) grid.append(document.createElement('span'));
      for (let day=1;day<=31;day++) {
        const value=String(year).padStart(4,'0')+'-'+pad(month+1)+'-'+pad(day);
        test.value=value;
        if (!test.value) break;
        const item=button(day,()=>{
          if (input.readOnly || input.matches(':disabled') || !input.isConnected) return dialog.close();
          const changed=input.value!==value;
          input.value=value;
          dialog.close();
          if (changed) for (const type of ['input','change']) input.dispatchEvent(new Event(type,{bubbles:true}));
        });
        item.disabled=!test.validity.valid;
        item.setAttribute('aria-label',value);
        if (item.disabled) item.style.opacity='.4';
        if (value===input.value) item.style.textDecoration='underline';
        grid.append(item);
      }
    }
    header.append(button('이전',()=>render(-1)),title,button('다음',()=>render(1)));
    dialog.append(header,grid,button('취소',()=>dialog.close()));
    dialog.onclose=()=>{
      picker=null;
      dialog.remove();
      delete document.body.dataset.maruiPicking;
      report();
    };
    document.body.dataset.maruiPicking="";
    document.body.append(dialog);
    render(0);
    dialog.showModal();
    // Keep the calendar visible even in a long card with a scrolling viewport.
    dialog.scrollTop=0;
    report();
  }
  const native=HTMLInputElement.prototype.showPicker;
  function show() {
    if (this.type!=='date' || !navigator.userActivation.isActive) return native?.call(this);
    if (native) {
      try { return native.call(this); }
      catch (error) { if (error.name!=='SecurityError') throw error; }
    }
    calendar(this);
  }
  HTMLInputElement.prototype.showPicker=show;
  document.addEventListener('click',event=>{
    const input=event.target;
    if (!event.isTrusted || !input.matches('input[type=date]:enabled:not([readonly])')) return;
    event.preventDefault();
    show.call(input);
  },true);
})();
