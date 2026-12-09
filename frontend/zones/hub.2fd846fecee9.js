(() => {
'use strict';
// Home data reads reuse the owner/instance-bound, source-revalidated receipts.
const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const home = {group:'',feedSequence:0,feedPromise:null,busy:false,guideSequence:0,guideController:null};
const examples=['WiFi 8 有哪些新技術？','如何比較測試報告？','設備借用規範是什麼？','5G Handover 如何測試？'];
const groups=[['','全部'],['external','外部技術資訊'],['csit_report','測試報告'],['csit_document','技術文件']];
async function api(url, options={}) {
 const response=await fetch(url,{credentials:'same-origin',cache:'no-store',...options,headers:{Accept:'application/json',...options.headers}});
 const data=await response.json().catch(()=>({}));
 if(!response.ok){if(response.status===401)location.replace('/login.html?next=%2Fhub%2F');throw Error(window.KMWorkspace.errorMessage(typeof data.detail==='object'?data.detail.message:data.detail)||`目前無法完成操作 (${response.status})`);}
 return data;
}
const documentList=()=>'/hub/'+(home.group?'?source_group='+encodeURIComponent(home.group):'')+'#documents';
function originalLink(value){try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:'';}catch(_){return '';}}

// Restore the historical keeper guide; keep the latest updates independent.
async function renderRoute() {
 try{await window.KMWorkspace.ready;window.KMWorkspace.requireFeature('hub');}catch(error){$('#hub-body').hidden=false;$('#hub-body').innerHTML=window.KMWorkspace.errorPanel(error);return;}
 window.KMWorkspace.navigation('hub');window.KMWorkspace.header();
 const documents=location.hash==='#documents';$('#hub-body').hidden=!documents;
 if(documents){if(!$('#hub-body .kb-browser'))window.KMKnowledgeBrowser.mount($('#hub-body'),{zone:'all'});}
 else {$('#hub-body').textContent='';if(!home.feedPromise)loadUpdates();}
 $('#app').setAttribute('aria-busy','false');
}
function feedTabs(){
 $('#hub-news-tabs').innerHTML=groups.map(([id,label])=>`<button type="button" role="tab" data-group="${id}" aria-selected="${home.group===id}" class="${home.group===id?'active':''}">${label}</button>`).join('');
 $('#hub-news-all').href=documentList();$('#hub-news-all').hidden=!window.KMWorkspace.requireFeature('hub').all_documents;
}
async function loadUpdates(force=false) {
 const sequence=++home.feedSequence;feedTabs();
 const box=$('#hub-news-list'),note=$('#hub-news-status');note.textContent='正在更新知識動態…';
 if(!box.children.length)box.innerHTML=window.KMWorkspace.skeleton();
 const draw=data=>{
  if(sequence!==home.feedSequence || document.visibilityState==='hidden')return;
  const unavailable=Object.values(data.source_status || {}).filter(s=>s.status&&!['ok','not_selected','not_configured'].includes(s.status));
  note.textContent=unavailable.length?unavailable.map(s=>s.label || '部分來源暫時無法讀取').join('；'):'';
  const items=data.items || [];
  const link=(d,i,label,style)=>originalLink(d.origin_url)?`<a class="${style}" href="${esc(originalLink(d.origin_url))}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`:`<button type="button" class="${style}" data-update="${i}">${esc(label)}</button>`;
  box.innerHTML=items.length?'<ul class="home-update-list">'+items.map((d,i)=>`<li><div>${link(d,i,d.title,'home-update-title')}<p>${esc(d.source_label)} · ${esc(d.zone_label)} · <time title="${esc(d.updated_at || '')}">${esc(d.updated_at?String(d.updated_at).slice(0,10):'日期未提供')}</time></p></div>${link(d,i,d.origin_url?'查看原文':'查看文件','secondary-button')}</li>`).join('')+'</ul>':window.KMWorkspace.emptyPanel(unavailable.length?'來源狀態尚未確認，目前無法提供知識動態。':'目前沒有最新知識動態。');
  box.querySelectorAll('[data-update]').forEach(button=>button.onclick=()=>window.KMKnowledgeBrowser.openDocument(items[Number(button.dataset.update)]));
  window.KMWorkspace.updated();
 };
 const failed=error=>{if(sequence!==home.feedSequence)return;note.textContent='來源暫時無法讀取';box.innerHTML=window.KMWorkspace.errorPanel(error);};
 const path='/api/knowledge/updates?limit=10'+(home.group?'&source_group='+home.group:'');
 const pending=window.KMWorkspace.catalog(path,{force,onUpdate:draw,onError:failed}).then(draw).catch(failed);
 home.feedPromise=pending;await pending;if(home.feedPromise===pending)home.feedPromise=null;
}
// Adapted from the historical initAsk/zoneCard/plain guide, not a new router.
const plain = text => String(text || '').replace(/座島/g,'個專區').replace(/的島/g,'的專區').replace(/各島/g,'各專區').replace(/這些島/g,'這些專區').replace(/島上的專家/g,'該專區的專家').replace(/不同的島（專區）/g,'不同的專區').replace(/島主/g,'導覽助理');
function destination(id, question, capability) {
 const zone=window.KMWorkspace.zones.find(z=>z[0]===id&&window.KMWorkspace.allowed(id));
 return zone ? zone[3]+'?q='+encodeURIComponent(question.slice(0,300))+(capability?.id?'&keeper_capability='+encodeURIComponent(capability.id):'')+'#/ai' : null;
}
async function guide(event) {
 event.preventDefault();if(home.busy)return;
 const question=$('#hub-ask-input').value.trim();if(!question){$('#hub-ask-input').focus();return;}
 const sequence=++home.guideSequence,box=$('#hub-guide-result'),button=$('#hub-guide-start');
 home.busy=true;button.disabled=true;box.hidden=false;box.textContent='正在判斷適合的知識專區…';
 const controller=new AbortController();home.guideController=controller;const timer=setTimeout(()=>controller.abort(),35000);
 try {
  await window.KMWorkspace.ready;
  const res=await api('/api/keeper/route',{method:'POST',signal:controller.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify({question})});
  if(sequence!==home.guideSequence || document.visibilityState==='hidden')return;
  const authorized=new Set(Array.isArray(res.authorized_zones)?res.authorized_zones:[]);
  const valid=items=>(Array.isArray(items)?items:[]).filter(z=>authorized.has(z.id)&&destination(z.id,question));
  const suggested=valid(res.zones),choices=suggested.length?suggested:valid(res.all_zones);
  if(res.intent==='route'&&!res.clarify&&suggested.length===1){location.assign(destination(suggested[0].id,question,res.capability));return;}
  const message=document.createElement('p');message.textContent=plain(res.answer || '目前沒有符合意圖且獲准使用的目的專區，請補充查詢目標。');box.replaceChildren(message);
  if(choices.length){const list=document.createElement('div');list.className='home-guide-choices';for(const z of choices){const choice=document.createElement('button');choice.type='button';choice.className='secondary-button home-guide-choice';const name=document.createElement('strong'),reason=document.createElement('span');name.textContent=z.name;reason.textContent=plain(z.reason);choice.append(name,reason);choice.onclick=()=>location.assign(destination(z.id,question,res.capability));list.append(choice);}box.append(list);}
  if(res.mode==='fallback'&&choices.length){const note=document.createElement('small');note.textContent='目前使用操作意圖備援導引。';box.append(note);}
 }catch(error){if(sequence===home.guideSequence)box.textContent=error.name==='AbortError'?'導引逾時，請稍後再試。':error.message;}
 finally{clearTimeout(timer);if(sequence===home.guideSequence){home.busy=false;button.disabled=false;home.guideController=null;}}
}
$('#hub-faq-list').innerHTML=examples.map(q=>`<button type="button" class="home-example">${esc(q)}</button>`).join('');
$('#hub-faq-list').onclick=event=>{const b=event.target.closest('.home-example');if(b){$('#hub-ask-input').value=b.textContent;$('#hub-ask-input').focus();}};
$('#hub-ask-form').onsubmit=guide;
$('#hub-news-tabs').onclick=event=>{const b=event.target.closest('[data-group]');if(b&&b.dataset.group!==home.group){home.group=b.dataset.group;$('#hub-news-list').textContent='';loadUpdates();}};
$('#nav-toggle').onclick=()=>{const nav=$('#primary-nav');nav.classList.toggle('open');$('#nav-toggle').setAttribute('aria-expanded',String(nav.classList.contains('open')));};
$('#refresh-page').onclick=async event=>{const button=event.currentTarget;button.disabled=true;try{if(location.hash==='#documents')await $('#hub-body .kb-browser')?.kmRefresh?.();else await loadUpdates(true);}finally{button.disabled=false;}};
window.addEventListener('hashchange',renderRoute);
document.addEventListener('visibilitychange',()=>{
 if(document.visibilityState==='hidden'){home.guideSequence++;home.guideController?.abort();home.guideController=null;home.busy=false;$('#hub-guide-start').disabled=false;$('#hub-guide-result').textContent='';$('#hub-guide-result').hidden=true;$('#hub-news-list').textContent='';}
 else if(location.hash!=='#documents'){$('#hub-news-list').textContent='';loadUpdates();}
});
renderRoute();

})();
