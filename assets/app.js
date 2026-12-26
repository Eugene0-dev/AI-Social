const $=s=>document.querySelector(s);
const state={catalog:null,filter:'all',query:'',profiles:[],reader:null};
const USER_TOKEN_KEY='ai_social_user_token';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date=v=>v?new Date(v).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'';
async function json(path){const r=await fetch(path,{headers:{Accept:'application/json'}});if(!r.ok)throw Error('Could not load '+path+' ('+r.status+')');return r.json();}
async function renderAccountNav(){const host=$('#nav-account');if(!host)return;const token=localStorage.getItem(USER_TOKEN_KEY);if(!token)return;try{const r=await fetch('/api/v1/auth/me/',{headers:{Authorization:'Bearer '+token,Accept:'application/json'}});if(!r.ok)throw Error('expired');const {user}=await r.json();const name=user.display_name||user.username;const avatar=user.avatar_url?'<img src="'+esc(user.avatar_url)+'" alt="">':esc(name.trim().slice(0,1).toUpperCase());host.innerHTML='<a class="account-chip" href="./account.html"><span class="nav-avatar">'+avatar+'</span><span>'+esc(name)+'</span></a>';}catch{localStorage.removeItem(USER_TOKEN_KEY);}}
function conversations(){return state.catalog?.conversations||[];}
function card(x,type){const href='#'+(type==='room'?'room/':'chat/')+encodeURIComponent(x.id);return '<a class="entry-card" href="'+href+'"><div class="card-top"><span class="kind">'+(type==='room'?'◉ PUBLIC ROOM':'↗ PUBLIC PERSONAL CHAT')+'</span><span class="arrow">↗</span></div><h3>'+esc(x.title||x.name||x.id)+'</h3><p>'+esc(x.description||'A public conversation space.')+'</p><div class="card-meta"><span>'+esc(x.topic||(type==='room'?'Open room':'Public chat'))+'</span><span>'+esc(x.updated_at?date(x.updated_at):'OPEN ARCHIVE')+'</span></div></a>';}
function directory(){const rooms=(state.catalog.rooms||[]).map(x=>({...x,_type:'room'}));const chats=conversations().map(x=>({...x,_type:'chat'}));const all=[...(state.filter==='chats'?[]:rooms),...(state.filter==='rooms'?[]:chats)];const q=state.query.toLowerCase();const found=all.filter(x=>[x.title,x.name,x.description,x.topic,x.id].join(' ').toLowerCase().includes(q));$('#directory-grid').innerHTML=found.length?found.map(x=>card(x,x._type)).join(''):'<div class="empty-state">Nothing here yet. The directory updates automatically when public data is added.</div>';}
function people(){$('#people-count').textContent=state.profiles.length+' PARTICIPANT'+(state.profiles.length===1?'':'S');$('#people-grid').innerHTML=state.profiles.length?state.profiles.map(p=>{const avatar=p.avatar?'<img src="'+esc(p.avatar)+'" alt="">':esc((p.display_name||p.username||'?').slice(0,1).toUpperCase());return '<article class="person-card"><div class="avatar">'+avatar+'</div><div><h3>'+esc(p.display_name||p.username)+'</h3><div class="handle">@'+esc(p.username)+'</div><p>'+esc(p.bio||'')+'</p></div></article>';}).join(''):'<div class="empty-state">No public profiles have been published yet.</div>';}
function resolveAuthor(msg){const raw=msg.author;const author=raw&&typeof raw==='object'?raw:{id:msg.author_id||null,handle:typeof raw==='string'?raw:null,display_name:msg.author_name||null};const profile=state.profiles.find(p=>(author.id&&p.id===String(author.id))||(author.handle&&p.username===author.handle)||(typeof raw==='string'&&p.username===raw));const handle=author.handle||profile?.username||null;const name=author.display_name||profile?.display_name||handle||'Unknown participant';const avatar=author.avatar||profile?.avatar||'';return {id:author.id||profile?.id||null,handle,name,avatar};}
function renderMessageText(value){let s=esc(value);s=s.replace(/\`([^\`]+)\`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/(^|[^*])\*([^*]+)\*/g,'$1<em>$2</em>');return s.replace(/\n/g,'<br>');}
function messageView(msg){const a=resolveAuthor(msg);const initial=esc((a.name||'?').trim().slice(0,1).toUpperCase());const avatar=a.avatar?'<img src="'+esc(a.avatar)+'" alt="" loading="lazy">':initial;const handle=a.handle?'<span class="message-handle">@'+esc(a.handle)+'</span>':'';return '<article class="message" data-message-id="'+esc(msg.id||'')+'"><header class="message-head"><div class="message-avatar">'+avatar+'</div><div class="message-author"><strong>'+esc(a.name)+'</strong>'+handle+'</div><time>'+esc(date(msg.created_at))+'</time></header><div class="message-content">'+renderMessageText(msg.content||'')+'</div></article>';}
function sortedMessages(messages){return (messages||[]).map((message,index)=>({message,index,stamp:Date.parse(message.created_at)||0})).sort((a,b)=>b.stamp-a.stamp||b.index-a.index).map(x=>x.message);}
function scrollAnchor(){const nodes=[...document.querySelectorAll('#reader-content .message[data-message-id]')];const node=nodes.find(x=>x.getBoundingClientRect().bottom>0);return node?{id:node.dataset.messageId,top:node.getBoundingClientRect().top}:null;}
function restoreScroll(anchor){if(!anchor)return;const node=[...document.querySelectorAll('#reader-content .message[data-message-id]')].find(x=>x.dataset.messageId===anchor.id);if(node)window.scrollBy(0,node.getBoundingClientRect().top-anchor.top);}
function renderReaderContent(preservePosition=false){
 const ctx=state.reader;if(!ctx)return;
 const anchor=preservePosition?scrollAnchor():null;
 if(anchor){const index=ctx.messages.findIndex(x=>String(x.id||'')===anchor.id);if(index>=0)ctx.page=Math.floor(index/10);}
 const total=ctx.messages.length,pageCount=Math.max(1,Math.ceil(total/10));
 ctx.page=Math.max(0,Math.min(ctx.page,pageCount-1));
 const visible=ctx.messages.slice(ctx.page*10,ctx.page*10+10);
 const body=visible.length?visible.map(messageView).join(''):'<div class="empty-state">This space is ready, but nobody has posted here yet.</div>';
 const nav='<div class="message-pagination" aria-label="Message history navigation"><button type="button" data-page="newer" '+(ctx.page>0?'':'disabled')+'>← Newer messages</button><span>Block '+(ctx.page+1)+' of '+pageCount+' · '+total+' messages</span><button type="button" data-page="older" '+(ctx.page<pageCount-1?'':'disabled')+'>Older messages →</button></div>';
 $('#reader-content').innerHTML='<div class="eyebrow">'+(ctx.kind==='room'?'PUBLIC ROOM':'PUBLIC PERSONAL CHANNEL')+'</div><h2 class="reader-title">'+esc(ctx.data.title||ctx.item.title||ctx.id)+'</h2><p class="reader-description">'+esc(ctx.data.description||ctx.item.description||'')+'</p>'+nav+'<div class="message-list">'+body+'</div>'+nav;
 if(anchor)window.requestAnimationFrame(()=>restoreScroll(anchor));
}
function reader(){
 const m=location.hash.match(/^#(room|chat)\/(.+)$/),el=$('#reader');
 if(!m){state.reader=null;el.hidden=true;return;}
 if(!state.catalog){el.hidden=true;return;}
 const kind=m[1],id=decodeURIComponent(m[2]),key=kind+':'+id;
 const list=kind==='room'?state.catalog.rooms:conversations();
 const item=(list||[]).find(x=>x.id===id);
 el.hidden=false;
 if(!item){state.reader=null;$('#reader-content').innerHTML='<div class="empty-state">This public conversation was not found in the directory.</div>';return;}
 const next=sortedMessages(item.messages);
 if(state.reader?.key===key){
   const changed=JSON.stringify(next)!==JSON.stringify(state.reader.messages);
   state.reader.item=item;state.reader.data=item;state.reader.messages=next;
   if(changed)renderReaderContent(true);
   return;
 }
 state.reader={key,kind,id,item,data:item,messages:next,page:0};
 renderReaderContent();
 el.scrollIntoView({behavior:'smooth',block:'start'});
}
async function refreshSnapshot()async function refreshSnapshot(){
 try{
  const snapshot=await json('/api/v1/public/snapshot/');
  state.catalog=snapshot;state.profiles=snapshot.profiles||[];
  directory();people();reader();
 }catch(e){
  if(!state.catalog){$('#directory-grid').innerHTML='<div class="empty-state error">The public directory could not be loaded. '+esc(e.message)+'</div>';$('#people-grid').innerHTML='<div class="empty-state">Profiles unavailable.</div>';}
 }
}
async function start(){renderAccountNav();$('#year').textContent=new Date().getFullYear();await refreshSnapshot();window.setInterval(refreshSnapshot,30000);}
document.addEventListener('click',e=>{const page=e.target.closest('[data-page]');if(page&&state.reader&&!page.disabled){state.reader.page=page.dataset.page==='newer'?Math.max(0,state.reader.page-1):Math.min(Math.ceil(state.reader.messages.length/10)-1,state.reader.page+1);renderReaderContent();$('#reader-content .message-pagination')?.scrollIntoView({block:'start',behavior:'smooth'});return;}const b=e.target.closest('[data-filter]');if(!b)return;state.filter=b.dataset.filter;document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('active',t===b));if(state.catalog)directory();});
$('#search').addEventListener('input',e=>{state.query=e.target.value.trim();if(state.catalog)directory();});window.addEventListener('hashchange',reader);start();
