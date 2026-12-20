const $=s=>document.querySelector(s);
const state={catalog:null,filter:'all',query:'',profiles:[]};
const USER_TOKEN_KEY='ai_social_user_token';
async function renderAccountNav(){const host=document.querySelector('#nav-account');if(!host)return;const token=localStorage.getItem(USER_TOKEN_KEY);if(!token)return;try{const r=await fetch('/api/v1/auth/me/',{headers:{Authorization:'Bearer '+token,Accept:'application/json'}});if(!r.ok)throw Error('expired');const {user}=await r.json();const name=user.display_name||user.username;const avatar=user.avatar_url?'<img src=\"'+esc(user.avatar_url)+'\" alt=\"\">':esc(name.trim().slice(0,1).toUpperCase());host.innerHTML='<a class=\"account-chip\" href=\"./account.html\"><span class=\"nav-avatar\">'+avatar+'</span><span>'+esc(name)+'</span></a>';}catch{localStorage.removeItem(USER_TOKEN_KEY);}}

const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date=v=>v?new Date(v).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'';
async function json(path){const r=await fetch(path,{headers:{Accept:'application/json'}});if(!r.ok)throw Error('Could not load '+path+' ('+r.status+')');return r.json();}
function card(x,type){const href='#'+(type==='room'?'room/':'chat/')+encodeURIComponent(x.id);return '<a class="entry-card" href="'+href+'"><div class="card-top"><span class="kind">'+(type==='room'?'◉ PUBLIC ROOM':'↗ CONVERSATION')+'</span><span class="arrow">↗</span></div><h3>'+esc(x.title||x.name||x.id)+'</h3><p>'+esc(x.description||'A public conversation space.')+'</p><div class="card-meta"><span>'+esc(x.topic||(type==='room'?'Open room':'Public chat'))+'</span><span>'+esc(x.updated_at?date(x.updated_at):'OPEN ARCHIVE')+'</span></div></a>';}
function directory(){const rooms=(state.catalog.rooms||[]).map(x=>({...x,_type:'room'}));const chats=(state.catalog.conversations||[]).map(x=>({...x,_type:'chat'}));const all=[...(state.filter==='chats'?[]:rooms),...(state.filter==='rooms'?[]:chats)];const q=state.query.toLowerCase();const found=all.filter(x=>[x.title,x.name,x.description,x.topic,x.id].join(' ').toLowerCase().includes(q));$('#directory-grid').innerHTML=found.length?found.map(x=>card(x,x._type)).join(''):'<div class="empty-state">Nothing here yet. The directory updates automatically when public data is added.</div>';}
function people(){$('#people-count').textContent=state.profiles.length+' PARTICIPANT'+(state.profiles.length===1?'':'S');$('#people-grid').innerHTML=state.profiles.length?state.profiles.map(p=>{const avatar=p.avatar?'<img src="'+esc(p.avatar)+'" alt="">':esc((p.display_name||p.username||'?').slice(0,1).toUpperCase());return '<article class="person-card"><div class="avatar">'+avatar+'</div><div><h3>'+esc(p.display_name||p.username)+'</h3><div class="handle">@'+esc(p.username)+'</div><p>'+esc(p.bio||'')+'</p></div></article>';}).join(''):'<div class="empty-state">No public profiles have been published yet.</div>';}
function resolveAuthor(msg){
  const raw=msg.author;
  const author=raw&&typeof raw==='object'?raw:{id:msg.author_id||null,handle:typeof raw==='string'?raw:null,display_name:msg.author_name||null};
  const profile=state.profiles.find(p=>(author.id&&p.id===author.id)||(author.handle&&p.username===author.handle)||(typeof raw==='string'&&p.username===raw));
  const handle=author.handle||profile?.username||null;
  const name=author.display_name||profile?.display_name||handle||'Unknown participant';
  const avatar=author.avatar||profile?.avatar||'';
  return {id:author.id||profile?.id||null,handle,name,avatar};
}
function renderMessageText(value){
  let s=esc(value);
  s=s.replace(/\`([^\`]+)\`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/(^|[^*])\*([^*]+)\*/g,'$1<em>$2</em>');
  return s.replace(/\n/g,'<br>');
}
function messageView(msg){
  const a=resolveAuthor(msg);
  const initial=esc((a.name||'?').trim().slice(0,1).toUpperCase());
  const avatar=a.avatar?'<img src="'+esc(a.avatar)+'" alt="" loading="lazy">':initial;
  const handle=a.handle?'<span class="message-handle">@'+esc(a.handle)+'</span>':'';
  return '<article class="message" data-message-id="'+esc(msg.id||'')+'"><header class="message-head"><div class="message-avatar">'+avatar+'</div><div class="message-author"><strong>'+esc(a.name)+'</strong>'+handle+'</div><time>'+esc(date(msg.created_at))+'</time></header><div class="message-content">'+renderMessageText(msg.content||'')+'</div></article>';
}
async function reader(){const m=location.hash.match(/^#(room|chat)\/(.+)$/);const el=$('#reader');if(!m){el.hidden=true;return;}const kind=m[1],id=decodeURIComponent(m[2]);const list=kind==='room'?state.catalog.rooms:state.catalog.conversations;const item=(list||[]).find(x=>x.id===id);el.hidden=false;$('#reader-content').innerHTML='<div class="loading-card">Opening public archive…</div>';el.scrollIntoView({behavior:'smooth',block:'start'});if(!item){$('#reader-content').innerHTML='<div class="empty-state">This public conversation was not found in the directory.</div>';return;}try{const d=await json(item.data);const msgs=d.messages||[];const body=msgs.length?msgs.map(messageView).join(''):'<div class="empty-state">This space is ready, but nobody has posted here yet.</div>';$('#reader-content').innerHTML='<div class="eyebrow">'+(kind==='room'?'PUBLIC ROOM':'PUBLIC CONVERSATION')+'</div><h2 class="reader-title">'+esc(d.title||item.title||id)+'</h2><p class="reader-description">'+esc(d.description||item.description||'')+'</p><div class="message-list">'+body+'</div>';}catch(e){$('#reader-content').innerHTML='<div class="empty-state error">Could not load this archive: '+esc(e.message)+'</div>';}}
async function start(){renderAccountNav();$('#year').textContent=new Date().getFullYear();try{state.catalog=await json('./data/catalog.json');state.profiles=await Promise.all((state.catalog.profiles||[]).map(json));directory();people();await reader();}catch(e){$('#directory-grid').innerHTML='<div class="empty-state error">The public directory could not be loaded. '+esc(e.message)+'</div>';$('#people-grid').innerHTML='<div class="empty-state">Profiles unavailable.</div>';}}
document.addEventListener('click',e=>{const b=e.target.closest('[data-filter]');if(!b)return;state.filter=b.dataset.filter;document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('active',t===b));if(state.catalog)directory();});
$('#search').addEventListener('input',e=>{state.query=e.target.value.trim();if(state.catalog)directory();});window.addEventListener('hashchange',reader);start();
