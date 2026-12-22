"""Run with python3 app/src/test/browser/preview_check.py PATH_TO_CHROMIUM [PATH_TO_REPLY_VIEWS]."""
import ast
from html import escape
from pathlib import Path
import json
import subprocess
import sys
import tempfile

src = Path(__file__).resolve().parents[2]
server = Path(sys.argv[2]) if len(sys.argv) > 2 else src.parents[2] / 'app/reply_views.py'
assets = {n.targets[0].id: ast.literal_eval(n.value).decode()
          for n in ast.parse(server.read_text()).body
          if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
          and n.targets[0].id in ('PREVIEW_LAYOUT','CARD_SCRIPT')}
html = '<!doctype html><meta charset="utf-8">' + assets['CARD_SCRIPT'] + """
<body><input value="original"><div style="height:310px"></div>
<script>
const field=document.querySelector('input');
let changed=false;
window.addEventListener('marui-theme-change',async()=>{
 if (document.documentElement.dataset.maruiMode==='light' && !changed){
   changed=true;
   let blocked=false;
   try { parent.document.querySelector('body') } catch {blocked=true}
   if(!blocked)return;
   parent.postMessage("before-connect","*");
   try { await fetch('https://blocked.invalid/test'); return } catch {}
   field.value="retained";
   const state=await marui.loadState();
   if(state.n===17)await marui.saveState({n:18});
 }else if(document.documentElement.dataset.maruiMode==='dark' && field.value==='retained'){
   parent.postMessage('theme-ok','*');
 }
});
</script>
""" + assets['PREVIEW_LAYOUT'] + '</body>'
script = r"""
<script>
const c=new MessageChannel(), out=document.createElement('output');
document.body.append(out);
let theme={type:'marui-card-theme',mode:'light',colors:{surface:'#abcdef'},font:'sans-serif',size:'16px',customSize:true};
let checks=new Set;
function ok(k){checks.add(k);out.textContent=checks.size===6?'PASSED':Array.from(checks).join(',');}
function send(x){c.port1.postMessage(JSON.stringify(x))}
window.addEventListener("message",e=>{
 if(e.origin!=='null')return;
 if(e.data==='theme-ok')ok('theme');
 if(e.data==='before-connect'){
   ok('independent-render');
   setTimeout(()=>window.postMessage('connect','*',[c.port2]),150);
 }
});
c.port1.onmessage=({data})=>{
 const m=JSON.parse(data);

 if(m.method==='ready')ok('ready');
 if(m.method==='height'&&m.height>300)ok('height');
 if(m.method==='load'){ok('load');send({sequence:m.sequence,result:{value:{n:17}}});}
 if(m.method==='save'&&m.payload.n===18){
   ok('save');send({sequence:m.sequence,result:{value:true}});
   send({...theme,mode:'dark'});
 }
};
</script>
"""
theme = dict(type="marui-card-theme", mode="light", colors={"surface":"#fafafa"},
             font="sans-serif", size="16px", customSize=True)
shell = (src/'main/assets/preview.html').read_text()
shell = shell.replace('</body>',script+'</body>').replace('__INLINE__','true')
shell = shell.replace('__THEME__',escape(json.dumps(theme))).replace('__DOCUMENT__',escape(html))
with tempfile.TemporaryDirectory() as tmp:
    file=Path(tmp)/'card.html'
    file.write_text(shell)
    result=subprocess.run([sys.argv[1],'--headless','--disable-gpu','--disable-background-networking',
                           '--user-data-dir='+tmp+'/profile','--host-resolver-rules=MAP * ~NOTFOUND',
                           '--dump-dom','--virtual-time-budget=5000',file.as_uri()],
                          check=True,stdout=subprocess.PIPE,text=True,timeout=25)
    if '<output>PASSED</output>' not in result.stdout:
        raise SystemExit('Preview check failed '+result.stdout.split('<output>')[-1][-180:])
    print('PASS: content before native connection, sandbox, theme, retained input, height, queued state round trip')
