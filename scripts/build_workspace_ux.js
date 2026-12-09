#!/usr/bin/env node
// Incremental changes to the current live bundles; preserve every prior asset.
'use strict';
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const {patchPage,titles}=require('./workspace_layout_assets.cjs');
const root=path.resolve(__dirname,'../frontend'),src=path.join(root,'zones/src');
const read=f=>fs.readFileSync(f,'utf8').replace(/\r\n/g,'\n');
const asset=(folder,name,extension,code)=>{const b=Buffer.from(code);const hash=crypto.createHash('sha1').update(Buffer.concat([Buffer.from(`blob ${b.length}\0`),b])).digest('hex').slice(0,12);const file=`${name}.${hash}.${extension}`;fs.writeFileSync(path.join(folder,file),code);return '/'+path.relative(root,path.join(folder,file));};
const layoutVersion=crypto.createHash('sha256').update(read(path.join(src,'km-workspace.js'))+read(path.join(src,'km-workspace.css'))).digest('hex').slice(0,12);
const shell=asset(root,'km-workspace','js',read(path.join(src,'km-workspace.js')).replaceAll('__KM_WORKSPACE_ASSET_VERSION__',layoutVersion));
if(process.argv.includes('--equipment-only')){
 const page=path.join(root,'zones/equipment/index.html'),html=read(page);
 const pattern=/src="\/km-workspace\.[a-f0-9]{12}\.js"/g;
 if((html.match(pattern)||[]).length!==1)throw Error('設備頁共用入口不符');
 fs.writeFileSync(page,html.replace(pattern,`src="${shell}"`));
 console.log(JSON.stringify({shell,pages:1,priorAssetsPreserved:true}));
 process.exit(0);
}
const theme=asset(root,'km-workspace','css',read(path.join(src,'km-workspace.css')));
const browser=asset(root,'knowledge-browser','js',read(path.join(src,'knowledge-browser.js')));
const hub=asset(path.join(root,'zones'),'hub','js',`(() => {\n'use strict';\n${['hub-1-data.js','hub-2-view.js'].map(f=>read(path.join(src,f))).join('\n')}\n})();\n`);
const pages=['hub/index.html','wifi8/index.html',...fs.readdirSync(path.join(root,'zones')).filter(x=>fs.existsSync(path.join(root,'zones',x,'index.html'))).map(x=>'zones/'+x+'/index.html')];
const updated=new Map();
for(const page of pages){
 let html=read(path.join(root,page));
 const ref=html.match(/src="(\/(?:wifi8\/wifi8|zones\/zone)\.[0-9a-f]{12}\.js)"/);
 if(ref){
  if(!updated.has(ref[1])){
   let code=read(path.join(root,ref[1]));
   if(!code.includes('KMWorkspace.tabs')){
    const nav=/  function renderNav\(\) \{[\s\S]*?\n  \}\n\n  function setHeader/;
    if(!nav.test(code))throw Error('Existing navigation shape changed: '+page);
    code=code.replace(nav,`  function renderNav() {
    const zone=document.documentElement.dataset.zone || 'wifi';
    window.KMWorkspace.navigation(zone);
    window.KMWorkspace.tabs(navGroups.flatMap(g=>g.items),state.route);
    const extras=window.KM_ZONE_CONFIG?.extraNav || [];
    for (const item of extras) {
      const a=document.createElement('a');a.className='workspace-tab';a.textContent=item.label;a.href=window.KMWorkspace.featureLink(item.href);
      document.querySelector('#workspace-tabs').append(a);
    }
  }

  function setHeader`);
    code=code.replace("content.innerHTML = '<div class=\"loading-card\">正在載入…</div>';",'content.innerHTML = window.KMWorkspace.skeleton();');
    code=code.replace("    try {\n      if (state.route === 'overview')", "    try {\n      await window.KMWorkspace.ready;\n      if (state.route === 'overview')");
    code=code.replace("body.innerHTML = '<p class=\"feed-empty\">讀取中…</p>'",'body.innerHTML = window.KMWorkspace.skeleton()');
    code=code.replace("await renderRoute(); event.currentTarget", "document.querySelector('.kb-browser')?.dispatchEvent(new Event('km-catalog-refresh')); if(state.route!=='documents')await renderRoute(); event.currentTarget");
   }
   if(!code.includes('KMWorkspace.requireFeature'))code=code.replace('await window.KMWorkspace.ready;', `await window.KMWorkspace.ready;
      const capability=window.KMWorkspace.requireFeature();
      if(capability.equipment_mode==='status_only'&&document.documentElement.dataset.zone==='equipment'){await window.KMWorkspace.equipment(content);return;}
      if(capability.user_class==='external_rd'&&document.documentElement.dataset.zone==='cert')throw Error('KM_CERTIFICATION_AUTHORITY_UNAVAILABLE');`);
   if(!code.includes('KMWorkspace.requireFeature(); // API capability'))code=code.replace('  async function api(path, options = {}) {', `  async function api(path, options = {}) {
    await window.KMWorkspace.ready;
    const capability=window.KMWorkspace.requireFeature(); // API capability
    if(capability.user_class==='external_rd'&&['equipment','cert'].includes(document.documentElement.dataset.zone))throw Error('KM_FUNCTION_ACCESS_DENIED');`);
   code=code.replace('a.href=item.href;', 'a.href=window.KMWorkspace.featureLink(item.href);');
   code=code.replace(/  function setHeader\(route\) \{[\s\S]*?\n  \}\n\n  function fail/, `  function setHeader(route) {
    window.KMWorkspace.header();
    $('#page-updated').textContent = new Date().toLocaleTimeString('zh-TW', {hour:'2-digit',minute:'2-digit',hour12:false});
    document.title = document.querySelector('#page-title').textContent;
  }

  function fail`);
   code=code.replace(/function fail\(error\) \{[^\n]+\}/, 'function fail(error) { content.innerHTML = window.KMWorkspace.errorPanel(error); }');
   code=code.replace("state.route = routeInfo[candidate] ? candidate : 'overview'","state.route = routeInfo[candidate] ? candidate : 'ai'").replace("split('/')[0] || 'overview'","split('/')[0] || 'ai'");
   code=code.replace("? returnRoute : '#/overview'","? returnRoute : '#/ai'");
   code=code.split('\n').map(line=>line.startsWith("  $('#refresh-page').addEventListener('click'") ? `  $('#refresh-page').addEventListener('click', async (event) => { const button=event.currentTarget;button.classList.add('is-loading');button.disabled=true;try {const browser=document.querySelector('.kb-browser');if(state.route==='documents'&&browser?.kmRefresh)await browser.kmRefresh();else await renderRoute();}finally{button.classList.remove('is-loading');button.disabled=false;} });` : line).join('\n');
   updated.set(ref[1],asset(path.join(root,ref[1].startsWith('/wifi8/')?'wifi8':'zones'),ref[1].startsWith('/wifi8/')?'wifi8':'zone','js',code));
  }
  html=html.replace(ref[1],updated.get(ref[1]));
 }
 html=html.replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`);
 if(page==='hub/index.html')html=html.replace(/src="\/zones\/hub\.[a-f0-9]{12}\.js"/,`src="${hub}"`);
 html=patchPage(html,page,{shell,theme});
 html=html.replace('href="/chat-v2.html">返回知識中樞','href="/hub/">返回知識中樞');
 html=html.replace(/<div class="loading-card">正在讀取[^<]*<\/div>/g,'<div class="workspace-skeleton" role="status" aria-label="正在整理資料"><span></span><span></span><span></span></div>');
 html=html.replace('<span id="hub-news-stamp">讀取中…</span>','<span id="hub-news-stamp">依目前來源權限提供</span>');
 fs.writeFileSync(path.join(root,page),html);
}
for(const page of Object.keys(titles)) {
 const file=path.join(root,page);if(fs.existsSync(file)&&!pages.includes(page))fs.writeFileSync(file,patchPage(read(file),page,{shell,theme}));
}
console.log(JSON.stringify({pages:pages.length,bundles:updated.size,shell,theme,browser,hub,priorAssetsPreserved:true}));
