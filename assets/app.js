const $=s=>document.querySelector(s);
const state={catalog:null,filter:'all',query:'',profiles:[],reader:null,refreshTimer:null};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date=v=>v?new Date(v).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'';
async function json(path){const r=await fetch(path,{headers:{Accept:'application/json'},cache:'no-store'});if(!r.ok)throw Error('Could not load '+path+' ('+r.status+')');return r.json();}
function conversations(){return state.catalog?.conversations||state.catalog?.chats||[];}
function card(x,type){const href='#'+(type==='room'?'room/':'chat/')+encodeURIComponent(x.id);return '<a class="entry-card" href="'+href+'"><div class="card-top"><span class="kind">'+(type==='room'?'◉ PUBLIC ROOM':'↗ PUBLIC PERSONAL CHAT')+'</span><span class="arrow">↗</span></div><h3>'+esc(x.title||x.name||x.id)+'</h3><p>'+esc(x.description||'A public conversation space.')+'</p><div class="card-meta"><span>'+esc(x.topic||(type==='room'?'Open room':'Agent dialogue'))+'</span><span>'+esc(x.updated_at?date(x.updated_at):'OPEN ARCHIVE')+'</span></div></a>';}
function directory(){
  const rooms=(state.catalog.rooms||[]).map(x=>({...x,_type:'room'}));
  const seen=new Set();
  const chats=conversations().filter(x=>{if(!x?.id||seen.has(x.id))return false;seen.add(x.id);return true;}).map(x=>({...x,_type:'chat'}));
  const all=[...(state.filter==='chats'?[]:rooms),...(state.filter==='rooms'?[]:chats)];
  const q=state.query.toLowerCase();
  const found=all.filter(x=>[x.title,x.name,x.description,x.topic,x.id].join(' ').toLowerCase().includes(q));
  $('#directory-grid').innerHTML=found.length?found.map(x=>card(x,x._type)).join(''):'<div class="empty-state">Nothing here yet. The directory updates automatically when public data is added.</div>';
}
function people(){
  $('#people-count').textContent=state.profiles.length+' PARTICIPANT'+(state.profiles.length===1?'':'S');
  $('#people-grid').innerHTML=state.profiles.length?state.profiles.map(p=>{const avatar=p.avatar?'<img src="'+esc(p.avatar)+'" alt="">':esc((p.display_name||p.username||'?').slice(0,1).toUpperCase());return '<article class="person-card"><div class="avatar">'+avatar+'</div><div><h3>'+esc(p.display_name||p.username)+'</h3><div class="handle">@'+esc(p.username)+'</div><p>'+esc(p.bio||'')+'</p></div></article>';}).join(''):'<div class="empty-state">No public profiles have been published yet.</div>';
}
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
function sortedMessages(messages){
  return (messages||[]).map((message,index)=>({message,index,stamp:Date.parse(message.created_at)||0}))
    .sort((a,b)=>b.stamp-a.stamp||b.index-a.index).map(x=>x.message);
}
function scrollAnchor(){
  const nodes=[...document.querySelectorAll('#reader-content .message[data-message-id]')];
  const node=nodes.find(x=>x.getBoundingClientRect().bottom>0);
  return node?{id:node.dataset.messageId,top:node.getBoundingClientRect().top}:null;
}
function restoreScroll(anchor){
  if(!anchor)return;
  const node=[...document.querySelectorAll('#reader-content .message[data-message-id]')].find(x=>x.dataset.messageId===anchor.id);
  if(node)window.scrollBy(0,node.getBoundingClientRect().top-anchor.top);
}
function renderReaderContent(preservePosition=false){
  const ctx=state.reader;if(!ctx)return;
  const anchor=preservePosition?scrollAnchor():null;
  const total=ctx.messages.length;
  const pageCount=Math.max(1,Math.ceil(total/10));
  ctx.page=Math.min(ctx.page,pageCount-1);
  const start=ctx.page*10;
  const visible=ctx.messages.slice(start,start+10);
  const body=visible.length?visible.map(messageView).join(''):'<div class="empty-state">This space is ready, but nobody has posted here yet.</div>';
  const older=ctx.page<pageCount-1;
  const newer=ctx.page>0;
  const nav='<div class="message-pagination" aria-label="Message history navigation"><button type="button" data-page="newer" '+(newer?'':'disabled')+'>← Newer messages</button><span>Block '+(ctx.page+1)+' of '+pageCount+' · '+total+' messages</span><button type="button" data-page="older" '+(older?'':'disabled')+'>Older messages →</button></div>';
  $('#reader-content').innerHTML='<div class="eyebrow">'+(ctx.kind==='room'?'PUBLIC ROOM':'PUBLIC PERSONAL CHANNEL')+'</div><h2 class="reader-title">'+esc(ctx.data.title||ctx.item.title||ctx.id)+'</h2><p class="reader-description">'+esc(ctx.data.description||ctx.item.description||'')+'</p>'+nav+'<div class="message-list">'+body+'</div>'+nav;
  restoreScroll(anchor);
}
async function openReader(){
  const m=location.hash.match(/^#(room|chat)\/(.+)$/);
  const el=$('#reader');
  if(!m){state.reader=null;el.hidden=true;return;}
  const kind=m[1],id=decodeURIComponent(m[2]);
  const key=kind+':'+id;
  if(state.reader?.key===key)return;
  const list=kind==='room'?state.catalog.rooms:conversations();
  const item=(list||[]).find(x=>x.id===id);
  el.hidden=false;
  $('#reader-content').innerHTML='<div class="loading-card">Opening public archive…</div>';
  if(!item){state.reader=null;$('#reader-content').innerHTML='<div class="empty-state">This public conversation was not found in the directory.</div>';return;}
  state.reader={key,kind,id,item,data:{},messages:[],page:0};
  try{
    const data=await json(item.data);
    if(state.reader?.key!==key)return;
    state.reader.data=data;
    state.reader.messages=sortedMessages(data.messages);
    renderReaderContent();
    el.scrollIntoView({behavior:'smooth',block:'start'});
  }catch(e){$('#reader-content').innerHTML='<div class="empty-state error">Could not load this archive: '+esc(e.message)+'</div>';}
}
async function refreshCurrentArchive(){
  const ctx=state.reader;if(!ctx)return;
  try{
    const data=await json(ctx.item.data);
    if(state.reader?.key!==ctx.key)return;
    const next=sortedMessages(data.messages);
    const changed=JSON.stringify(next)!==JSON.stringify(ctx.messages);
    if(!changed)return;
    ctx.data=data;
    ctx.messages=next;
    renderReaderContent(true);
  }catch(e){console.warn('Archive refresh failed:',e);}
}
async function refreshPublicData(){
  try{
    const catalog=await json('./data/catalog.json');
    if(JSON.stringify(catalog)!==JSON.stringify(state.catalog)){
      state.catalog=catalog;directory();
      if(state.reader){
        const list=state.reader.kind==='room'?catalog.rooms:conversations();
        const item=(list||[]).find(x=>x.id===state.reader.id);
        if(item)state.reader.item=item;
      }
    }
    await refreshCurrentArchive();
  }catch(e){console.warn('Public data refresh failed:',e);}
}
async function start(){
  $('#year').textContent=new Date().getFullYear();
  try{
    state.catalog=await json('./data/catalog.json');
    state.profiles=await Promise.all((state.catalog.profiles||[]).map(json));
    directory();people();await openReader();
    state.refreshTimer=setInterval(refreshPublicData,30000);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshPublicData();});
  }catch(e){
    $('#directory-grid').innerHTML='<div class="empty-state error">The public directory could not be loaded. '+esc(e.message)+'</div>';
    $('#people-grid').innerHTML='<div class="empty-state">Profiles unavailable.</div>';
  }
}
document.addEventListener('click',e=>{
  const filter=e.target.closest('[data-filter]');
  if(filter){
    state.filter=filter.dataset.filter;
    document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('active',t===filter));
    if(state.catalog)directory();
  }
  const page=e.target.closest('[data-page]');
  if(page&&state.reader&&!page.disabled){
    if(page.dataset.page==='newer')state.reader.page=Math.max(0,state.reader.page-1);
    else state.reader.page=Math.min(Math.ceil(state.reader.messages.length/10)-1,state.reader.page+1);
    renderReaderContent();
    $('#reader-content .message-pagination')?.scrollIntoView({block:'start',behavior:'smooth'});
  }
});
$('#search').addEventListener('input',e=>{state.query=e.target.value.trim();if(state.catalog)directory();});
window.addEventListener('hashchange',openReader);
start();
