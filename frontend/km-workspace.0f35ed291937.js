/* Shared KM navigation and receipt-only, source-revalidated session views. */
(() => {
  'use strict';
  const zones = [
    ['wifi','WiFi 知識專區','⌁','/wifi8/','技術類'],
    ['mobile','4G / 5G 知識專區','◌','/zones/mobile/','技術類'],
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
  function login() { purge(); location.replace('/login.html?next='+encodeURIComponent(location.pathname)); }
  async function json(path, options={}) {
    const response=await fetch(path,{credentials:'same-origin',cache:'no-store',...options,headers:{Accept:'application/json',...options.headers}});
    if(!response.ok) { const error=new Error(response.status===401?'工作階段已過期':response.status===403?'來源授權已變更':'目前無法取得資料，請稍後重新讀取');error.status=response.status;if(response.status===401)login();throw error; }
    return response.json();
  }
  function navigation(current='hub') {
    const node=document.querySelector('#primary-nav');if(!node)return;
    const home=current==='hub'&&!location.hash;
    node.innerHTML=`<section class="nav-group"><p class="nav-label">知識中樞</p><a class="nav-item${home?' active':''}" href="/hub/"${home?' aria-current="page"':''}><span class="nav-icon" aria-hidden="true">◈</span><span>首頁總覽</span></a><a class="nav-item${current==='hub'&&location.hash==='#documents'?' active':''}" href="/hub/#documents"><span class="nav-icon" aria-hidden="true">▤</span><span>全部文件與分類</span></a></section>`+
      [...new Set(zones.map(z=>z[4]))].map(group=>`<section class="nav-group"><p class="nav-label">${group}</p>${zones.filter(z=>z[4]===group).map(([id,label,icon,url])=>`<a class="nav-item${id===current?' active':''}" href="${url}"${id===current?' aria-current="page"':''}><span class="nav-icon" aria-hidden="true">${icon}</span><span>${label}</span></a>`).join('')}</section>`).join('');
  }
  function tabs(items,route) {
    let node=document.querySelector('#workspace-tabs');if(!node){node=document.createElement('nav');node.id='workspace-tabs';node.className='workspace-tabs';node.setAttribute('aria-label','專區功能');document.querySelector('.topbar')?.after(node);}
    node.innerHTML=items.map(([id,,label])=>`<a class="workspace-tab${id===route?' active':''}" href="#/${id}"${id===route?' aria-current="page"':''}>${esc(label)}</a>`).join('');
  }
  async function switchInstance(value,select) {
    const original=identity.instance_id;select.disabled=true;
    try {
      const account=await json('/_control/api/auth/me');
      if(!account.instances.some(item=>item.instance_id===value))throw Error('此資料區授權已失效');
      const data=await json('/_control/api/auth/select-instance?return_to='+encodeURIComponent('/hub/'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({instance_id:value})});
      const target=new URL(data.redirect_url,location.origin);
      if(target.origin!==location.origin||!target.pathname.endsWith('/api/auth/callback'))throw Error('資料區切換目標無法確認');
      try{localStorage.setItem('km.last-instance:'+account.user_id,value);}catch(_){}
      purge();location.assign(target.href);
    } catch(error) {select.value=original;select.disabled=false;document.querySelector('#workspace-status').textContent=error.message;}
  }
  async function initialize() {
    const [entry,control]=await Promise.allSettled([json('/api/auth/me'),json('/_control/api/auth/me')]);
    if(entry.status!=='fulfilled')throw entry.reason;
    identity=entry.value;
    if(!identity.user_id||!identity.instance_id)throw Error('資料區身分尚未確認');
    const box=document.createElement('div');box.className='workspace-context';
    box.innerHTML='<label>資料區 <select aria-label="資料區"></select></label><span id="workspace-status" role="status"></span>';
    document.querySelector('.topbar-actions')?.prepend(box);
    const select=box.querySelector('select'),account=control.status==='fulfilled'?control.value:null;
    const grants=account?.user_id===identity.user_id?account.instances:[];
    const choices=grants?.length?grants:[{instance_id:identity.instance_id}];
    choices.forEach(item=>select.add(new Option(item.instance_id.toUpperCase(),item.instance_id)));
    select.value=identity.instance_id;select.disabled=!grants?.length;
    if(!grants?.length)box.querySelector('[role=status]').textContent='切換暫不可用';
    else {try{localStorage.setItem('km.last-instance:'+account.user_id,identity.instance_id);}catch(_){}select.addEventListener('change',()=>switchInstance(select.value,select));}
    try {
      const saved=JSON.parse(sessionStorage.getItem('km.return-route')||'null');
      sessionStorage.removeItem('km.return-route');
      if(saved?.path===location.pathname&&/^#(?:documents|\/(?:overview|documents|ai))$/.test(saved.hash))location.hash=saved.hash;
    }catch(_){/* invalid or unavailable session storage */}
    return identity;
  }
  const ready=initialize();ready.catch(()=>{purge();});
  async function catalog(path,{force=false,onUpdate,onError}={}) {
    const me=await ready;const key=prefix+me.user_id+':'+me.instance_id+':'+path;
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
  const skeleton=()=>'<div class="workspace-skeleton" role="status" aria-label="正在整理資料"><span></span><span></span><span></span></div>';
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')document.querySelectorAll('dialog[open]').forEach(d=>d.close());});
  // A restored browser page must revalidate its server receipts, not expose
  // the previous account's DOM from the browser's back/forward cache.
  window.addEventListener('pagehide',()=>{const app=document.querySelector('#app');if(app)app.hidden=true;});
  window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
  window.KMWorkspace={zones,ready,catalog,navigation,tabs,skeleton,purge};
  navigation(document.documentElement.dataset.zone||(location.pathname.startsWith('/wifi8/')?'wifi':'hub'));
})();
