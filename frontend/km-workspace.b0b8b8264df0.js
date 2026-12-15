/* Shared KM navigation and receipt-only, source-revalidated session views. */
(() => {
  'use strict';
  const zones = [
    ['wifi','WiFi 知識專區','⌁','/wifi8/','技術類'],
    ['mobile','行動通訊知識專區','◌','/zones/mobile/','技術類'],
    ['broadband','固網寬頻知識專區','≋','/zones/broadband/','技術類'],
    ['csit','產品驗證專區','◈','/zones/csit/','測試與認證類'],
    ['cert','認證知識專區','✦','/zones/cert/','測試與認證類'],
    ['integrations','Confluence / Jira / TestRail 查詢專區','⌕','/zones/integrations/','測試與認證類'],
    ['equipment','設備儀器專區','▣','/zones/equipment/','資源與管理類'],
    ['lab','實驗室管理專區','⚗','/zones/lab/','資源與管理類'],
    ['admin','部門與公司文管專區','▤','/zones/admin/','資源與管理類'],
  ];
  const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pending = new Map(); let identity;
  const prefix = 'km.catalog.receipt.v1:';
  function purge() {
    pending.clear();
    try { for (let i=sessionStorage.length-1;i>=0;i--) {const key=sessionStorage.key(i);if(key.startsWith(prefix))sessionStorage.removeItem(key);} } catch (_) { /* storage may be disabled */ }
  }
  let loginStarted=false;
  function login(rejectedPath) {
    if(loginStarted)return;loginStarted=true;
    purge();window.dispatchEvent(new CustomEvent('km-auth-blocked',{detail:{kind:'expired',rejectedPath}}));
    const hash=/^#\/?[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*$/.test(location.hash)?location.hash:'';
    try{sessionStorage.setItem('km.return-route',JSON.stringify({path:location.pathname,hash}));}catch(_){}
    location.replace('/login.html?next='+encodeURIComponent(location.pathname+hash));
  }
  async function failure(response,path,payload={}) {
    const error=new Error(errorMessage(payload.detail || (response.status===401?'工作階段已過期':response.status===403?'來源授權已變更':'目前無法取得資料，請稍後重新讀取')));
    error.status=response.status;error.code=typeof payload.detail==='string'?payload.detail:'';
    const global=/KM_(?:SUBJECT|CENTRAL|SYSTEM_ACCESS|CACHED_AUTHORITY|CACHED_SCOPE|INSTANCE_POLICY)/.test(error.code);
    if(response.status===401) {
      let confirmed=response;
      if(path!=='/api/auth/me')try{confirmed=await fetch('/api/auth/me',{credentials:'same-origin',cache:'no-store'});}catch(_){confirmed={status:503};}
      if(confirmed.status===401)login(path);
      else if(confirmed.status===403){purge();window.dispatchEvent(new CustomEvent('km-auth-blocked',{detail:{kind:'revoked'}}));}
      else if(confirmed.status!==200)window.dispatchEvent(new CustomEvent('km-auth-blocked',{detail:{kind:'unavailable'}}));
    } else if((response.status===403&&global)||(path==='/api/auth/me'&&response.status===403)) {
      purge();window.dispatchEvent(new CustomEvent('km-auth-blocked',{detail:{kind:'revoked'}}));
    }
    throw error;
  }
  async function json(path, options={}) {
    const response=await fetch(path,{credentials:'same-origin',cache:'no-store',...options,headers:{Accept:'application/json',...options.headers}});
    const payload=await response.json().catch(()=>({}));
    if(!response.ok)return failure(response,path,payload);
    return payload;
  }
  function currentZone() {
    return document.documentElement.dataset.zone || (location.pathname.startsWith('/wifi8/')?'wifi':location.pathname.startsWith('/zones/')?location.pathname.split('/')[2]:'hub');
  }
  function pageName() {
    const declared=document.documentElement.dataset.kmPage;
    if(declared)return declared;
    if(location.pathname==='/hub/'||location.pathname==='/hub/index.html')return location.hash==='#documents'?'全部文件與分類':'首頁總覽';
    const found=zones.find(z=>z[0]===currentZone());
    return found?.[1] || '知識管理';
  }
  function errorMessage(value) {
    const text=typeof value==='string'?value:typeof value?.detail==='string'?value.detail:'目前無法完成操作，請稍後重新讀取。';
    const code=text.match(/KM_[A-Z_]+/)?.[0];
    const messages={KM_ACCESS_UNCONFIRMED:'目前無法確認 KM 使用資格，請聯絡管理人員。',KM_ZONE_ACCESS_DENIED:'您沒有此專區或功能的使用權限。',KM_GLOBAL_ACCESS_DENIED:'您沒有全部文件與跨專區查詢的使用權限。',KM_CERTIFICATION_AUTHORITY_UNAVAILABLE:'認證案件與報告的權威部門資料尚未完成介接，目前無法確認可讀範圍。',KM_EQUIPMENT_AUTHORITY_UNAVAILABLE:'目前無法確認設備搜尋或即時使用狀態，請稍後重試。',KM_EQUIPMENT_STATUS_ONLY:'此帳號僅可查詢設備是否使用中及保管人。',KM_SOURCE_AUTHORIZATION_NOT_ADAPTED:'此舊版入口尚未支援來源授權，請使用正式專區功能。',KM_SOURCE_AUTHORITY_UNAVAILABLE:'目前無法確認文件來源權限，請稍後重新讀取；若持續發生，請將錯誤代碼提供維護人員。',KM_SUBJECT_AUTHORITY_UNAVAILABLE:'目前無法確認登入身分，請稍後重試。',KM_SUBJECT_REVOKED:'登入身分或授權已變更，請重新登入。',KM_SOURCE_POLICY_INVALID:'文件來源權限資料不相容，已停止讀取，請聯絡維護人員。',KM_SOURCE_ACCESS_DENIED:'目前無法讀取這份來源，可能已移除或不在您的授權範圍。'};
    return code&&messages[code]?messages[code]+'（'+code+'）':text;
  }
  const errorPanel=error=>`<div class="error-card" role="alert"><strong>暫時無法讀取</strong><p>${esc(errorMessage(error?.message||error))}</p></div>`;
  const emptyPanel=text=>`<div class="empty" role="status">${esc(text||'目前沒有符合條件的資料。')}</div>`;
  function navigation(current=currentZone()) {
    const node=document.querySelector('#primary-nav');if(!node)return;
    const policy=identity?.permissions;
    if(!policy){node.replaceChildren();return;}
    const available=zones.filter(z=>policy.zones.includes(z[0]));
    const signature=JSON.stringify(policy);
    if(node.dataset.kmNavigation!==signature) {
      node.innerHTML=`<section class="nav-group"><p class="nav-label">知識中樞</p><a class="nav-item" data-km-nav="home" href="/hub/"><span class="nav-icon" aria-hidden="true">◈</span><span>首頁總覽</span></a>${policy.all_documents?'<a class="nav-item" data-km-nav="documents" href="/hub/#documents"><span class="nav-icon" aria-hidden="true">▤</span><span>全部文件與分類</span></a>':''}</section>`+
        [...new Set(available.map(z=>z[4]))].map(group=>`<section class="nav-group"><p class="nav-label">${group}</p>${available.filter(z=>z[4]===group).map(([id,label,icon,url])=>`<a class="nav-item" data-km-nav="${id}" href="${url}#/ai"><span class="nav-icon" aria-hidden="true">${icon}</span><span>${label}</span></a>`).join('')}</section>`).join('');
      node.dataset.kmNavigation=signature;node.dataset.kmPermitted='true';
      try{node.scrollTop=Number(sessionStorage.getItem('km.navigation.scroll')||0);}catch(_){}
      if(!node.dataset.kmScroll)node.addEventListener('scroll',()=>{try{sessionStorage.setItem('km.navigation.scroll',String(node.scrollTop));}catch(_){}},{passive:true});node.dataset.kmScroll='true';
    }
    const selected=current==='hub'?(location.hash==='#documents'?'documents':'home'):['cpe','smallcell'].includes(current)?'mobile':current;
    node.querySelectorAll('[data-km-nav]').forEach(a=>{const active=a.dataset.kmNav===selected;a.classList.toggle('active',active);if(active)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  }
  function header() {
    document.documentElement.classList.toggle('km-documents-view',location.pathname.startsWith('/hub/')&&location.hash==='#documents');
    const title=document.querySelector('#page-title')||document.querySelector('.topbar .page-title h1');if(title){title.id='page-title';if(title.textContent!==pageName())title.textContent=pageName();if(!title.dataset.kmTitle){new MutationObserver(()=>{if(title.textContent!==pageName())title.textContent=pageName();}).observe(title,{childList:true,subtree:true,characterData:true});title.dataset.kmTitle='true';}}
    const brand=document.querySelector('.sidebar > .brand');
    if(brand&&!brand.dataset.kmBrand){brand.className='brand';brand.href='/hub/';brand.setAttribute('aria-label','CSIT 知識管理系統首頁');brand.innerHTML='<span class="brand-mark" aria-hidden="true">KM</span><span><strong>CSIT 知識管理系統</strong><small>Knowledge Management</small></span>';brand.dataset.kmBrand='true';}
    document.querySelectorAll('.topbar-actions a,.topbar .workspace-context').forEach(el=>el.remove());
    document.querySelectorAll('.topbar .page-title p').forEach(el=>el.hidden=true);
    const section=document.querySelector('#page-section');if(section)section.hidden=true;
    document.querySelectorAll('.snapshot-time strong').forEach(el=>el.textContent='更新');
  }
  function updated() {const time=document.querySelector('#page-updated');if(time){time.title=new Date().toLocaleString('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}).replaceAll('-','/');time.textContent=new Date().toLocaleTimeString('zh-TW',{timeZone:'Asia/Taipei',hour:'2-digit',minute:'2-digit',hour12:false});}}
  // Version the legacy HTML navigation as well as its assets. An old HTML
  // cache entry must not silently select a previous standalone layout.
  function featureLink(href) {
    if(href!=='/zones/csit/rca.html')return href;
    return href+'?km_layout=__KM_WORKSPACE_ASSET_VERSION__';
  }
  function tabs(items,route) {
    let node=document.querySelector('#workspace-tabs');if(!node){node=document.createElement('nav');node.id='workspace-tabs';node.className='workspace-tabs';node.setAttribute('aria-label','專區功能');document.querySelector('.topbar')?.after(node);}
    if(identity?.permissions?.equipment_mode==='status_only'&&currentZone()==='equipment'){node.replaceChildren();return;}
    const order={ai:0,documents:1,overview:2};
    node.innerHTML=[...items].sort((a,b)=>(order[a[0]]??3)-(order[b[0]]??3)).map(([id,,label])=>`<a class="workspace-tab${id===route?' active':''}" href="${document.documentElement.dataset.kmPage&&currentZone()!=='hub'?(zones.find(z=>z[0]===currentZone())?.[3]||''):''}#/${id}"${id===route?' aria-current="page"':''}>${esc(label)}</a>`).join('');
    header();
  }
  function layout() {
    // Older functional pages keep their existing controls and handlers inside
    // the same shell. No duplicate navigation or page-specific CSS copies.
    if(!document.querySelector('.app-shell')) {
      const original=[...document.body.children].filter(el=>!['SCRIPT','STYLE','DIALOG'].includes(el.tagName));
      if(original.length) {
        const shell=document.createElement('div');shell.className='app-shell';shell.id=document.getElementById('app')?'km-shared-app':'app';shell.dataset.kmLegacy='true';
        shell.innerHTML='<aside class="sidebar"><a class="brand" href="/hub/"></a><button id="nav-toggle" type="button" class="nav-toggle" aria-expanded="false" aria-controls="primary-nav">開啟功能選單</button><nav id="primary-nav" class="primary-nav"></nav></aside><section class="workspace"><header class="topbar"><div class="page-title"><h1 id="page-title"></h1></div><div class="topbar-actions"><span class="snapshot-time">更新 <time id="page-updated">—</time></span><button id="refresh-page" type="button" class="refresh-button">重新讀取</button></div></header><div class="workspace-body"><main data-km-legacy-content></main></div></section>';
        document.body.prepend(shell);original.forEach(el=>shell.querySelector('[data-km-legacy-content]').append(el));
        document.body.classList.add('km-shared-layout');
        shell.querySelector('#nav-toggle').onclick=()=>{const nav=shell.querySelector('#primary-nav');nav.classList.toggle('open');shell.querySelector('#nav-toggle').setAttribute('aria-expanded',String(nav.classList.contains('open')));};
        shell.querySelector('#refresh-page').onclick=()=>location.reload();
      }
    }
    navigation();header();
    const actions=document.querySelector('.topbar-actions');
    if(actions&&!document.querySelector('#refresh-page')){
      const time=document.createElement('span');time.className='snapshot-time';time.innerHTML='更新 <time id="page-updated">—</time>';
      const button=document.createElement('button');button.id='refresh-page';button.className='refresh-button';button.textContent='重新讀取';button.onclick=async()=>{button.disabled=true;try{if(typeof window.loadRuns==='function')await window.loadRuns();else location.reload();}finally{button.disabled=false;}};actions.append(time,button);
    }
    const nav=document.querySelector('#primary-nav');
    if(nav&&!nav.dataset.kmObserved){new MutationObserver(()=>{if(!nav.querySelector('[data-km-nav]')){delete nav.dataset.kmNavigation;navigation();}}).observe(nav,{childList:true});nav.dataset.kmObserved='true';}
    const sidebar=document.querySelector('.sidebar');
    if(sidebar&&!document.querySelector('#nav-toggle')){const button=document.createElement('button');button.id='nav-toggle';button.className='nav-toggle';button.textContent='開啟功能選單';button.onclick=()=>nav.classList.toggle('open');nav.before(button);}
    if(document.documentElement.dataset.kmPage&&currentZone()==='csit'){
      tabs([['ai','','產品驗證助理'],['documents','','文件瀏覽'],['overview','','總覽']], 'rca');
      const a=document.createElement('a');a.className='workspace-tab active';a.href=featureLink('/zones/csit/rca.html');a.textContent='測試報告差異分析';a.setAttribute('aria-current','page');document.querySelector('#workspace-tabs').append(a);
    }
    if(!document.body.dataset.kmErrors){
      const readable=()=>document.querySelectorAll('.error-card,.alert-row.bad,[role="alert"]').forEach(el=>{const code=el.textContent.match(/KM_[A-Z_]+/)?.[0];if(code&&el.dataset.kmError!==code){el.textContent=errorMessage(code);el.dataset.kmError=code;}});
      new MutationObserver(readable).observe(document.body,{childList:true,subtree:true});document.body.dataset.kmErrors='true';readable();
    }
    const time=document.querySelector('#page-updated');
    if(time&&!time.dataset.kmCompact){
      const compact=()=>{const raw=time.textContent,match=raw.match(/\b(\d{1,2}:\d{2})(?::\d{2})?/);if(match&&raw!==match[1]){time.title=raw;time.textContent=match[1];}};
      new MutationObserver(compact).observe(time,{childList:true,subtree:true,characterData:true});time.dataset.kmCompact='true';compact();
    }
  }
  async function initialize() {
    const controlOnly=['/control-admin.html','/source-credentials.html'].includes(location.pathname);
    identity=await json('/api/auth/me');
    if(!Array.isArray(identity.permissions?.zones))throw Error('KM_ACCESS_UNCONFIRMED');
    if(!identity.user_id||(!controlOnly&&!identity.instance_id))throw Error('資料區身分尚未確認');
    const status=document.querySelector('#zone-status');if(status)status.textContent='依登入權限存取';
    try{if(identity.instance_id)localStorage.setItem('km.last-instance:'+identity.user_id,identity.instance_id);}catch(_){}
    try {
      const saved=JSON.parse(sessionStorage.getItem('km.return-route')||'null');sessionStorage.removeItem('km.return-route');
      if(saved?.path===location.pathname&&/^#\/?[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*$/.test(saved.hash))location.hash=saved.hash;
    }catch(_){}
    navigation();header();return identity;
  }
  const ready=initialize();ready.catch(error=>{purge();const content=document.querySelector('#page-content,#hub-body,[data-km-legacy-content]');if(content)content.innerHTML=errorPanel(error);});
  async function catalog(path,{force=false,onUpdate,onError}={}) {
    const me=await ready;if(!me.instance_id)throw Error('此頁沒有資料區內容上下文');const key=prefix+me.user_id+':'+me.instance_id+':'+path;
    const fresh=()=>{
      if(!pending.has(key)) {
        const job=json(path).then(data=>{if(data.snapshot_id){try{sessionStorage.setItem(key,data.snapshot_id);}catch(_){}}return data;}).finally(()=>pending.delete(key));
        pending.set(key,job);
      }
      return pending.get(key);
    };
    let receipt;try{if(path.length<=2048)receipt=sessionStorage.getItem(key);}catch(_){}
    if(!force&&receipt) {
      try {
        const data=await json('/api/knowledge/catalog/snapshot/'+encodeURIComponent(receipt)+'?catalog_key='+encodeURIComponent(path));
        if(data.snapshot_age>120)fresh().then(v=>onUpdate?.(v)).catch(error=>{purge();onError?.(error);});
        return data;
      } catch(error) {
        try{sessionStorage.removeItem(key);}catch(_){}
        if(error.status===401||error.status===403) {purge();throw error;}
        if(![404,409,410,503].includes(error.status))throw error;
      }
    }
    return fresh();
  }
  function allowed(zone) {return !!identity?.permissions?.zones.includes(zone);}
  function requireFeature(zone=currentZone()) {
    const p=identity?.permissions;
    if(!p || (zone!=='hub'&&!allowed(['cpe','smallcell'].includes(zone)?'mobile':zone)) || (zone==='hub'&&location.hash==='#documents'&&!p.all_documents))throw Error('KM_ZONE_ACCESS_DENIED');
    return p;
  }
  async function equipment(content) {
    document.documentElement.classList.add('km-equipment-limited');
    const time=document.querySelector('#page-updated');if(time){time.textContent='—';time.title='尚未取得權威即時資料';}
    content.innerHTML='<section class="card"><h2>設備使用狀態查詢</h2><p>僅提供設備名稱、型號、目前是否有人使用及保管人。</p><form id="equipment-query"><label>設備名稱或型號 <input name="query" maxlength="100" autocomplete="off"></label> <button class="primary-button" type="submit">查詢</button></form><div id="equipment-result" role="status">請輸入至少 2 個字元搜尋設備名稱或型號。</div><div id="equipment-status" role="status"></div></section>';
    document.querySelector('#workspace-tabs')?.replaceChildren();
    const result=content.querySelector('#equipment-result'),status=content.querySelector('#equipment-status');
    let generation=0;
    const current=version=>generation===version&&result.isConnected;
    const live=async id=>{
      const version=++generation;status.innerHTML=skeleton();
      try {
        const data=await json('/api/equipment/status?query='+encodeURIComponent(id));
        if(!current(version))return;
        status.replaceChildren();
        for(const item of data.items){
          const card=document.createElement('div');card.className='card';
          for(const value of [item.name,item.model,item.in_use===true?'使用中':item.in_use===false?'未使用':'目前無法確認','保管人：'+(item.custodian||'目前無法確認'),'資料確認時間：'+(window.KMKnowledgeBrowser?.taipeiTime(item.checked_at)||'無法確認')]){
            const line=document.createElement('p');line.textContent=value;card.append(line);
          }
          status.append(card);
        }
      } catch(error){if(current(version)){if([401,403].includes(error.status))result.replaceChildren();status.innerHTML=errorPanel(error);}}
    };
    const load=async(query,page=1)=>{
      const version=++generation;status.replaceChildren();result.replaceChildren();query=query.trim();
      if(query.length<2||query.length>100){result.textContent='請輸入 2～100 個字元的設備名稱或型號。';return;}
      result.innerHTML=skeleton();
      try {
        const data=await json('/api/equipment/search?'+new URLSearchParams({q:query,page:String(page),pageSize:'20'}));
        if(!current(version))return;
        result.replaceChildren();
        if(!data.items.length){result.textContent='查無符合的設備。';}
        const list=document.createElement('ul');
        for(const item of data.items){
          const row=document.createElement('li'),name=document.createElement('p'),button=document.createElement('button');
          name.textContent=item.equipmentName+' · '+(item.model||'型號未提供');
          button.type='button';button.className='secondary-button';button.textContent='查看即時狀態';button.onclick=()=>live(item.equipmentId);
          row.append(name,button);list.append(row);
        }
        result.append(list);
        const pages=document.createElement('div');pages.setAttribute('aria-label','設備搜尋分頁');
        const previous=document.createElement('button'),next=document.createElement('button'),label=document.createElement('span');
        previous.type=next.type='button';previous.textContent='上一頁';next.textContent='下一頁';label.textContent='第 '+data.page+' 頁';
        previous.disabled=data.page<=1;next.disabled=!data.hasMore||data.page>=100;
        previous.onclick=()=>load(query,data.page-1);next.onclick=()=>load(query,data.page+1);
        pages.append(previous,label,next);result.append(pages);
      }catch(error){if(current(version))result.innerHTML=errorPanel(error);}
    };
    content.querySelector('form').onsubmit=e=>{e.preventDefault();load(new FormData(e.currentTarget).get('query'));};
  }
  const skeleton=()=>'<div class="workspace-skeleton" role="status" aria-label="正在整理資料"><span></span><span></span><span></span></div>';
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')document.querySelectorAll('dialog[open]').forEach(d=>d.close());});
  // A restored browser page must revalidate its server receipts, not expose
  // the previous account's DOM from the browser's back/forward cache.
  window.addEventListener('pagehide',()=>{const app=document.querySelector('#app');if(app)app.hidden=true;});
  window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
  window.KMWorkspace={zones,ready,catalog,navigation,allowed,requireFeature,equipment,tabs,featureLink,skeleton,purge,layout,header,errorMessage,errorPanel,emptyPanel,updated,failure};
  layout();
  window.addEventListener('hashchange',()=>{navigation();header();});
})();
