(() => {
'use strict';
// Home data reads reuse the owner/instance-bound, source-revalidated receipts.
const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const home = {group:'',feedSequence:0,feedPromise:null,modelStarted:false,models:[],files:[],filesConfig:null,busy:false,lastTask:null,history:[]};
const examples=['WiFi 8 有哪些新技術？','最近有哪些測試報告？','如何分析吞吐量異常？','設備儀器的使用規範？'];
const groups=[['','全部'],['external','外部技術資訊'],['csit_report','測試報告'],['csit_document','技術文件']];
async function api(url, options={}) {
 const response=await fetch(url,{credentials:'same-origin',cache:'no-store',...options,headers:{Accept:'application/json',...options.headers}});
 const data=await response.json().catch(()=>({}));
 if(!response.ok){if(response.status===401)location.replace('/login.html?next=%2Fhub%2F');throw Error(window.KMWorkspace.errorMessage(typeof data.detail==='object'?data.detail.message:data.detail)||`目前無法完成操作 (${response.status})`);}
 return data;
}
const documentList=()=>'/hub/'+(home.group?'?source_group='+encodeURIComponent(home.group):'')+'#documents';
function originalLink(value){try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:'';}catch(_){return '';}}

// The home UI uses the existing zone agent, temporary files and citation renderer.
function renderRoute() {
 window.KMWorkspace.navigation('hub');window.KMWorkspace.header();
 const documents=location.hash==='#documents';$('#hub-body').hidden=!documents;
 if(documents){if(!$('#hub-body .kb-browser'))window.KMKnowledgeBrowser.mount($('#hub-body'),{zone:'all'});}
 else {$('#hub-body').textContent='';if(!home.modelStarted){home.modelStarted=true;loadModels();}if(!home.feedPromise)loadUpdates();}
 $('#app').setAttribute('aria-busy','false');
}
function feedTabs(){
 $('#hub-news-tabs').innerHTML=groups.map(([id,label])=>`<button type="button" role="tab" data-group="${id}" aria-selected="${home.group===id}" class="${home.group===id?'active':''}">${label}</button>`).join('');
 $('#hub-news-all').href=documentList();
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
async function loadModels() {
 const select=$('#hub-model');
 try {
  const data=await api('/api/llm/profiles?zone=hub&purpose=zone_answer');home.models=data.profiles || [];
  select.innerHTML=home.models.map(p=>`<option value="${esc(p.id)}" ${p.available?'':'disabled'}>${esc(p.label)}${p.available?'':'（不可用）'}</option>`).join('');
  if(home.models.some(p=>p.id===data.default&&p.available))select.value=data.default;
  else if(home.models.some(p=>p.available))select.value=home.models.find(p=>p.available).id;
  else{select.innerHTML='<option value="">目前沒有可用模型</option>';select.disabled=true;}
 }catch(error){$('#hub-model-status').textContent='模型清單暫時無法讀取，送出時仍依伺服器政策檢查。';}
}
function renderFiles(){
 $('#hub-files').innerHTML=home.files.map(f=>`<span>${esc(f.name || f.filename || '附件')}<button type="button" data-remove="${esc(f.file_id)}" aria-label="移除 ${esc(f.name || f.filename || '附件')}">×</button></span>`).join('');
}
async function uploadFiles(files) {
 const status=$('#hub-file-status'),button=$('#hub-attach');if(home.busy)return;home.uploading=true;button.disabled=true;$('#hub-send').disabled=true;
 try {
  await window.KMWorkspace.ready;
  if(!home.filesConfig)home.filesConfig=await api('/api/zones/hub/files/config');
  const config=home.filesConfig;if(!config.enabled)throw Error('目前未開放附加檔案');
  home.files=(await api('/api/zones/hub/files')).files || [];
  for(const file of files){
   if(home.files.length>=config.max_files)throw Error(`最多同時附加 ${config.max_files} 個檔案`);
   const extension=(file.name.match(/\.[^.]+$/)||[''])[0].toLowerCase();
   if(!config.extensions.includes(extension))throw Error('不支援此檔案類型：'+file.name);
   if(file.size>config.max_bytes)throw Error('檔案超過大小上限：'+file.name);
   status.textContent='正在處理附件…';const form=new FormData();form.append('file',file);
   home.files.push(await api('/api/zones/hub/files',{method:'POST',headers:{'x-km-wifi8-userfile':'1'},body:form}));
  }
  status.textContent='附件暫存於目前帳號與資料區；到期後自動失效。';
 }catch(error){status.textContent=error.message;}finally{renderFiles();home.uploading=false;button.disabled=false;$('#hub-send').disabled=home.busy;}
}
function showAnswer(value) {
 const box=$('#hub-answer');
 box.innerHTML=`<h3>回答與引用</h3><div class="home-answer-text"></div>${window.KMKnowledgeBrowser.answerEvidence(value)}<ul class="home-citations">${(value.citations || []).map(c=>`<li>${esc(c.ref)} · ${esc(c.source)} · ${esc(c.location_label || '位置未提供')}</li>`).join('')}</ul>`;
 box.querySelector('.home-answer-text').textContent=value.answer_main || value.answer || '目前沒有足夠的來源證據。';
 const followups=value.followups || value.extended?.followups || [];
 if(followups.length){const row=document.createElement('div');row.className='home-followups';for(const text of followups){const b=document.createElement('button');b.type='button';b.className='secondary-button';b.textContent=text;b.onclick=()=>{$('#hub-ask-input').value=text;$('#hub-ask-input').focus();};row.append(b);}box.append(row);}
 if(value.llm){const note=document.createElement('p');note.className='kb-note';note.textContent='回答模型：'+(value.llm.label || value.llm.profile || value.llm.id);box.append(note);}
}
async function result(task) {
 const value=await api('/api/zones/hub/agent/'+encodeURIComponent(task));
 if(value.status==='failed')throw Error(value.error || '來源驗證失效或回答暫時無法產生');
 return value;
}
async function ask(event) {
 event.preventDefault();if(home.busy||home.uploading)return;
 const input=$('#hub-ask-input'),question=input.value.trim();if(!question){input.focus();return;}
 const model=home.models.find(p=>p.id===$('#hub-model').value);
 if(model?.external&&model.experimental&&!window.confirm('此模型會將問題、已授權來源節錄及附件內容送往外部算力。確定使用？'))return;
 home.busy=true;$('#hub-send').disabled=true;$('#hub-attach').disabled=true;$('#hub-answer').textContent='正在規劃查詢並確認來源權限…';$('#hub-answer').hidden=false;
 try {
  await window.KMWorkspace.ready;
  const started=await api('/api/zones/hub/agent',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question,llm:$('#hub-model').value || null,history:home.history.slice(-6),file_ids:home.files.map(f=>f.file_id)})});
  home.lastTask=started.task_id;
  for(let i=0;i<90;i++){
   if(document.visibilityState==='hidden')return;
   const value=await result(started.task_id);
   if(document.visibilityState==='hidden')return;
   if(value.status==='completed'){
    showAnswer(value);home.history.push({role:'user',content:question.slice(0,4000)},{role:'assistant',task_id:started.task_id,content:String(value.answer_main || '').slice(0,4000)});return;
   }
   await new Promise(resolve=>setTimeout(resolve,1500));
  }
  throw Error('回答尚未完成；未自動重送工作，請稍後按「查看回答」。');
 }catch(error){$('#hub-answer').textContent=error.message;}finally{home.busy=false;$('#hub-send').disabled=!!home.uploading;$('#hub-attach').disabled=!!home.uploading;$('#hub-check-answer').hidden=!home.lastTask;}
}
$('#hub-faq-list').innerHTML=examples.map(q=>`<button type="button" class="home-example">${esc(q)}</button>`).join('');
$('#hub-faq-list').onclick=event=>{const b=event.target.closest('.home-example');if(b){$('#hub-ask-input').value=b.textContent;$('#hub-ask-input').focus();}};
$('#hub-ask-form').onsubmit=ask;
$('#hub-attach').onclick=()=>$('#hub-file-input').click();
$('#hub-file-input').onchange=event=>{const files=[...event.target.files];event.target.value='';uploadFiles(files);};
$('#hub-files').onclick=async event=>{const b=event.target.closest('[data-remove]');if(!b)return;try{await api('/api/zones/hub/files/'+encodeURIComponent(b.dataset.remove),{method:'DELETE',headers:{'x-km-wifi8-userfile':'1'}});home.files=home.files.filter(f=>f.file_id!==b.dataset.remove);renderFiles();}catch(error){$('#hub-file-status').textContent=error.message;}};
$('#hub-check-answer').onclick=async()=>{try{const value=await result(home.lastTask);if(value.status==='completed')showAnswer(value);else $('#hub-answer').textContent='回答仍在處理中，請稍後再查看。';}catch(error){$('#hub-answer').textContent=error.message;}};
$('#hub-news-tabs').onclick=event=>{const b=event.target.closest('[data-group]');if(b&&b.dataset.group!==home.group){home.group=b.dataset.group;$('#hub-news-list').textContent='';loadUpdates();}};
$('#nav-toggle').onclick=()=>{const nav=$('#primary-nav');nav.classList.toggle('open');$('#nav-toggle').setAttribute('aria-expanded',String(nav.classList.contains('open')));};
$('#refresh-page').onclick=async event=>{const button=event.currentTarget;button.disabled=true;try{if(location.hash==='#documents')await $('#hub-body .kb-browser')?.kmRefresh?.();else await loadUpdates(true);}finally{button.disabled=false;}};
window.addEventListener('hashchange',renderRoute);
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'){$('#hub-answer').textContent='';$('#hub-news-list').textContent='';}else if(location.hash!=='#documents'){$('#hub-news-list').textContent='';loadUpdates();if(home.lastTask)$('#hub-check-answer').click();}});
renderRoute();

})();
