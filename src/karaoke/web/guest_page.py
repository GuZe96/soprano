"""La pagina che si apre sul telefono: fra quanto tocca a te, la coda, i brani, le canzoni da far scaricare al PC."""
from __future__ import annotations

import html
import json
import re

from karaoke.i18n import language, tr

# @@testo@@ nell'HTML, %%testo%% nel JavaScript: tradotti da page()
PAGE = """<!doctype html><html lang="@@lang@@"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#a9161c">
<title>Soprano</title>
<style>
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:#a9161c;color:#fff;font:600 17px/1.3 Archivo,Arial,sans-serif;-webkit-text-size-adjust:100%}
.wrap{max-width:520px;margin:auto;padding:16px 20px 110px}
.logo{position:relative;padding-left:28px;font:900 26px/34px Archivo,"Arial Black",Arial,sans-serif;font-stretch:112%}
.logo svg{position:absolute;left:0;top:2px}
h1{margin:18px 0 6px;font:900 clamp(38px,13vw,60px)/1.05 Archivo,"Arial Black",Arial,sans-serif;font-stretch:78%;
overflow-wrap:anywhere}
.big{font-weight:900;font-stretch:108%;font-size:23px;line-height:1.1;overflow-wrap:anywhere}.sub{font-size:22px;margin:0}
h2{font:900 21px/1.2 Archivo,"Arial Black",Arial,sans-serif;margin:26px 0 8px}
label{display:block;margin:16px 0 5px}
input{width:100%;height:52px;padding:0 14px;border:0;border-radius:0;background:#fbfaf3;color:#141414;font:600 18px Archivo,Arial,sans-serif}
button{min-height:48px;border:0;border-radius:0;padding:8px 16px;background:#141414;color:#fff;cursor:pointer;
font:900 17px Archivo,"Arial Black",Arial,sans-serif}
input:focus-visible,button:focus-visible{outline:3px solid #8fd8ea;outline-offset:2px}
.wire{position:relative;padding:0 0 1px 56px}.wire:before{content:"";position:absolute;left:16px;top:110px;bottom:0;width:8px;background:#fff}
.mic{position:relative;min-height:112px;margin-left:-56px;padding:18px 0 0 164px}.mic svg{position:absolute;left:0;top:0}
.wait{position:relative;margin-bottom:22px}.wait svg{position:absolute;left:-68px;top:8px}
.strip{display:flex;width:100%;min-height:84px;padding:0;margin:8px 0;background:#fbfaf3;color:#141414;text-align:center}
.strip i{flex:0 0 64px;display:flex;align-items:center;justify-content:center;background:#141414;color:#fff;font:900 25px Archivo,"Arial Black",Arial,sans-serif}
.strip div{flex:1;min-width:0;display:flex;flex-direction:column;justify-content:center}
.strip b{padding:10px 8px;font-weight:900;font-stretch:104%;font-size:20px;line-height:1.1;overflow-wrap:anywhere}
.strip span{border:solid #c8141b;border-width:3px 0;padding:3px 8px;font:700 16px/1.2 Archivo,Arial,sans-serif;margin-bottom:5px}
button.strip:active{background:#8fd8ea}
.card{background:#fbfaf3;color:#141414;padding:12px;margin:10px 0}.card .head{display:flex;gap:12px;width:100%;padding:0;
background:none;color:inherit;text-align:left;font:600 16px/1.25 Archivo,Arial,sans-serif;align-items:center}
.card img{flex:0 0 112px;width:112px;height:63px;object-fit:cover;background:#141414}.card small{display:block;color:#5d5a50;font-size:15px}
.card input{border:2px solid #141414}.card button.go{width:100%;margin-top:14px;background:#c8141b}
.bar{height:10px;background:#d9d5c9;margin:10px 0}.bar div{height:10px;background:#c8141b}
.foot{position:fixed;left:0;right:0;bottom:0;background:#a9161c}.foot div{max-width:520px;margin:auto;padding:10px 20px 20px}
.foot button{width:100%;min-height:56px;background:#fbfaf3;color:#141414;font-size:20px}
.kinds{display:flex;gap:8px}.kinds button{flex:1}.kinds [aria-pressed=true]{background:#8fd8ea;color:#141414}
.wide{width:100%;margin-top:10px}p{margin:10px 0}
#msg{position:fixed;left:0;right:0;bottom:0;padding:22px 20px;background:#8fd8ea;color:#141414;font-weight:800;text-align:center;z-index:2}
</style></head><body><div class="wrap">
<div class="logo" role="img" aria-label="Soprano"><svg aria-hidden="true" width="31" height="31" viewBox="0 0 107 107"><path d="M82 25C77 11 65 7 51 7C32 7 19 14 19 26C19 38 33 41 50 43C72 45.5 88 51 88 69C88 86 72 93 50 93L24 93C3 93 1 73 18 71" fill="none" stroke="#fff" stroke-width="12.5" stroke-linecap="round" stroke-linejoin="round"/><g transform="translate(18 71) rotate(-5)"><path d="M0 -6.2L27 -8.5V8.5L0 6.2Z" fill="#fff"/><path d="M29.5 -9.5h4v19h-4z" fill="#8fd8ea"/><circle cx="42" r="11.5" fill="#8fd8ea"/></g></svg>oprano</div>
<main id="turn" hidden><h1 id="when"></h1><p class="sub" id="about"></p>
<div id="coming"></div>
<div class="wire"><div class="mic"><svg aria-hidden="true" width="160" height="118" viewBox="20 258 160 118"><path d="M58 322C26 330 40 340 40 356L40 380" fill="none" stroke="#fff" stroke-width="8" stroke-linecap="round"/><g transform="translate(56 322) rotate(-24) scale(1.4)"><path d="M0 -4.6L57 -8.6V8.6L0 4.6Z" fill="#fff"/><path d="M0 1.6L57 3.2V8.6L0 4.6Z" fill="#d9d4c9"/><rect x="35" y="-3.4" width="9" height="4" rx="2" fill="#a9161c"/><path d="M59 -9.6h5v19.2h-5z" fill="#4fa9c1"/><circle cx="74" r="12.5" fill="#8fd8ea"/><path d="M61.5 0A12.5 12.5 0 0 0 86.5 0Q74 11 61.5 0Z" fill="#68bfd5"/></g></svg>
<div class="big" id="singer"></div><div id="singing"></div></div><div id="queue"></div></div></main>
<main id="pick"><label for="name">@@Il tuo nome@@</label><input id="name" maxlength="30" autocomplete="off">
<label for="q">@@Cerca un brano o un artista…@@</label><input id="q" type="search" autocomplete="off" enterkeyhint="search">
<div id="list"></div><button class="wide" id="online"></button><div id="found" aria-live="polite"></div></main></div>
<div class="foot"><div><button id="flip"></button></div></div><div id="msg" role="status" hidden></div>
<script>
const k=encodeURIComponent(new URLSearchParams(location.search).get('k')||''),$=id=>document.getElementById(id);
new FontFace('Archivo','url(/font?k='+k+')',{weight:'100 900',stretch:'62% 125%'}).load().then(f=>document.fonts.add(f),()=>{});
let d={now:{},queue:[],coming:[]},view='',timer,hide;
$('name').value=localStorage.getItem('name')||'';
const me=()=>$('name').value.trim(),same=s=>!!s&&s.trim().toLowerCase()===me().toLowerCase();
const fill=(t,...v)=>v.reduce((s,x)=>s.replace('{}',()=>x),t);
function say(t){$('msg').textContent=t;$('msg').hidden=false;clearTimeout(hide);hide=setTimeout(()=>$('msg').hidden=true,3500)}
function add(parent,tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text)e.textContent=text;parent.append(e);return e}
async function api(path,body){const r=await fetch(path+(path.includes('?')?'&':'?')+'k='+k,body&&{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||%%Errore%%);return j}
function named(){if(me()){localStorage.setItem('name',me());return true}say(%%Scrivi prima il tuo nome%%);$('name').focus();return false}
function strip(parent,tag,s){const b=add(parent,tag,'strip');add(b,'i','',s.code);const x=add(b,'div');add(x,'b','',s.title);
 if(s.artist)add(x,'span','',s.artist);return b}

async function search(){const q=$('q').value.trim();try{const r=await api('/api/songs?q='+encodeURIComponent(q));
 if(q!==$('q').value.trim())return;const l=$('list');l.textContent='';
 for(const s of r.songs)strip(l,'button',s).onclick=async()=>{if(!named())return;
  try{await api('/api/queue',{song_id:s.id,singer:me()});say(%%Aggiunto in coda!%%);show('turn');load()}catch(e){say(e.message)}};
 if(!r.songs.length)add(l,'p','',%%Nessun brano trovato%%);
 if(r.more)add(l,'p','',%%Ce ne sono altri: scrivi cosa cerchi%%);
 $('found').textContent='';$('online').hidden=!q;$('online').textContent=fill(%%Cerca «{}» su YouTube%%,q)}catch(e){say(e.message)}}

$('online').onclick=async()=>{const q=$('q').value.trim(),l=$('found');l.textContent='';add(l,'p','',%%Cerco…%%);$('online').hidden=true;
 try{const r=await api('/api/online?q='+encodeURIComponent(q));if(q!==$('q').value.trim())return;l.textContent='';
  if(!r.found.length)add(l,'p','',%%Nessun risultato.%%);
  else{add(l,'p','',%%Scegli la versione: il PC la scarica e ti mette in coda. Solo canzoni che hai il diritto di scaricare.%%);versions(l,r.found)}
  }catch(e){l.textContent='';$('online').hidden=false;say(e.message)}};
function versions(l,found){const w=add(l,'div','kinds'),cards=add(l,'div');
 const pick=i=>{[...w.children].forEach((b,n)=>b.setAttribute('aria-pressed',String(n===i)));cards.textContent='';
  const some=found.filter(v=>v.karaoke===!i);for(const v of some)card(cards,v);if(!some.length)add(cards,'p','',%%Nessun risultato.%%)};
 [%%Versione karaoke%%,%%Originale%%].forEach((name,i)=>add(w,'button','',name).onclick=()=>pick(i));
 pick(found.some(v=>v.karaoke)?0:1)}
function card(l,v){const c=add(l,'div','card'),h=add(c,'button','head');h.setAttribute('aria-expanded','false');
 if(v.thumb){const i=add(h,'img');i.alt='';i.loading='lazy';i.src=v.thumb}
 const t=add(h,'span','',v.video);add(t,'small','',(v.karaoke?%%Versione karaoke%%:%%Originale%%)+' · '+v.length+' · '+v.channel);
 const f=add(c,'div');f.hidden=true;
 const field=(name,value)=>{const b=add(f,'label','',name),i=add(b,'input');i.value=value;i.maxLength=80;return i};
 const artist=field(%%Artista%%,v.artist),title=field(%%Titolo%%,v.title);
 if(!v.karaoke)add(f,'p','',%%Le parole le cerca il PC.%%);
 h.onclick=()=>{f.hidden=!f.hidden;h.setAttribute('aria-expanded',String(!f.hidden))};
 const go=add(f,'button','go',%%Scaricala sul PC%%);
 go.onclick=async()=>{if(!named())return;go.disabled=true;
  try{await api('/api/download',{id:v.id,artist:artist.value,title:title.value,singer:me()});
   say(%%Il PC la scarica, poi sei in coda%%);$('q').value='';search();show('turn');setTimeout(load,400)}
  catch(e){say(e.message)}go.disabled=false}}

function coming(l,x){const c=add(l,'div','card');add(c,'div','big',x.title);add(c,'div','',[x.singer,x.artist].filter(Boolean).join(' · '));
 const text={queued:%%aspetta il suo turno%%,running:fill(%%il PC la scarica: {}%%%,x.done),done:%%cerco le parole…%%}[x.state]||x.note||%%fermata%%;
 if(x.state==='running')add(add(c,'div','bar'),'div').style.width=x.done+'%';
 add(c,'p','',text);
 if(x.mine&&x.state!=='done')add(c,'button','',%%Non la voglio più%%).onclick=async()=>{try{await api('/api/cancel',{id:x.id});setTimeout(load,300)}catch(e){say(e.message)}}}

const loop='<svg aria-hidden="true" width="40" height="32" viewBox="8 368 40 32"><path d="M40 368V376L38.3 383.8L33.5 389.9L27 393L20.5 392.6L15.7 389.2L14 384L15.7 378.8L20.5 375.4L27 375L33.5 378.1L38.3 384.2L40 392V400" fill="none" stroke="#fff" stroke-width="8" stroke-linejoin="round"/></svg>';
function draw(){const n=d.queue.findIndex(x=>same(x.singer)),now=d.now||{},mine=same(now.singer);
 const w=mine?%%{}, canta!%%:n<0?'':n===0?(now.title?%%{}, sei il prossimo%%:%%{}, tocca a te!%%):n===1?%%{}, tocca a te fra una canzone%%:%%{}, tocca a te fra {} canzoni%%;
 $('when').textContent=w?fill(w,me(),n):%%In coda adesso%%;
 $('about').textContent=!mine&&n>0?fill(%%circa {} minuti%%,n*4):'';
 $('singer').textContent=now.singer||(now.title?'':%%Microfono libero%%);
 $('singing').textContent=now.title?(now.singer?fill(%%canta {}%%,now.title):now.title):'';
 const l=$('queue');l.textContent='';
 d.queue.forEach((x,i)=>{const r=add(l,'div','wait');r.innerHTML=loop;const own=same(x.singer);
  const b=add(r,'div','big',own?fill(%%{}, tu%%,x.singer):x.singer||x.title);if(own)b.style.color='#8fd8ea';
  if(own)strip(r,'div',x);else add(r,'div','',x.singer?x.title:x.artist)});
 if(!d.queue.length)add(l,'p','',now.title?%%Dopo non c'è nessuno: tocca a te!%%:%%Nessuno in coda: tocca a te!%%);
 const c=$('coming');c.textContent='';d.coming.forEach(x=>coming(c,x));
 if(!view)show(me()&&(mine||n>=0||d.coming.some(x=>x.mine))?'turn':'pick');else label()}
function label(){$('flip').textContent=view==='turn'?(d.queue.some(x=>same(x.singer))?%%Scegline un'altra%%:%%Scegli una canzone%%):fill(%%Guarda la coda ({})%%,d.queue.length+d.coming.length)}
function show(v){view=v;$('turn').hidden=v!=='turn';$('pick').hidden=v==='turn';label();scrollTo(0,0)}
async function load(){try{d=await api('/api/queue');draw()}catch(e){if(!view)say(e.message)}}
$('flip').onclick=()=>show(view==='turn'?'pick':'turn');
$('name').onchange=()=>{localStorage.setItem('name',me());draw()};
$('q').oninput=()=>{clearTimeout(timer);timer=setTimeout(search,250)};
search();load();setInterval(load,4000);
</script></body></html>"""


def texts() -> set[str]:
    """I testi italiani della pagina, per il controllo delle traduzioni."""
    return set(re.findall(r"@@(.+?)@@", PAGE) + re.findall(r"%%(.+?)%%(?!%)", PAGE)) - {"lang"}


def page() -> str:
    """La pagina nella lingua del programma."""
    out = re.sub(r"%%(.+?)%%(?!%)", lambda m: json.dumps(tr(m[1]), ensure_ascii=False).replace("</", "<\\/"), PAGE)
    return re.sub(r"@@(.+?)@@", lambda m: language() if m[1] == "lang" else html.escape(tr(m[1])), out)
