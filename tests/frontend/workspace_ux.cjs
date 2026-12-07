// Real Chromium interactions with explicit synthetic APIs; no identity or model service used.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../../frontend'),output=process.env.KM_BROWSER_EVIDENCE_DIR,controlled=process.env.KM_CONTROLLED_STATIC_ROOT;
if(!output)throw Error('Private evidence output directory required');fs.mkdirSync(output,{recursive:true,mode:0o700});
const zones=[['wifi','WiFi 知識專區'],['mobile','4G / 5G 知識專區'],['broadband','固網寬頻知識專區'],['csit','產品驗證專區'],['cert','認證知識專區'],['integrations','Confluence / Jira / TestRail 查詢專區'],['equipment','設備儀器專區'],['lab','實驗室管理專區'],['admin','部門與公司文管專區']];
const sources=[{id:'csit_report',label:'CSIT 測試報告',status:'ok',count:2},{id:'csit_document',label:'CSIT 技術文件',status:'ok',count:1},{id:'external',label:'外部技術資訊',status:'ok',count:4}];
const doc={revision_id:'fixture-doc',title:'合成來源：WiFi 驗證基線',publisher:'合成來源',document_role:'測試報告',document_date:'2026-12-07',source_group:'csit_report',source_kind:'csit',source_label:'CSIT 測試報告',source_note:'明示 UI fixture',analysis_eligible:true,classification_values:{model:['MODEL-UI']}};
function catalog(u){return {zone:{id:u.searchParams.get('zone'),label:'文件與知識分類'},instance_id:instance,total:1,page:1,page_size:20,documents:[doc],facets:[{key:'model',label:'設備與型號',values:[['MODEL-UI',1]]}],overview:{sources,zones:zones.map(([id,label])=>({id,label,ok:true,current:7,history:1,week:2,items:[{...doc,revision_id:'fixture-'+id}]}))}};}
let instance='da40',grants=['da40','test'],authenticated=true,unavailable=false,revoke=false,snapshotAge=0,delay=200;
const calls=[],errors=[],failures=[],snapshots=new Map();let browser;
(async()=>{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});const context=await browser.newContext({viewport:{width:1440,height:1000}});
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());
  if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return route.fulfill({status:200,body:''});
  if(u.hostname!=='km-ux.example.test')return route.abort();
  const api=u.pathname.startsWith('/api/')||u.pathname.startsWith('/_control/')||u.pathname.startsWith('/oidc/');
  if(api){
   calls.push({path:u.pathname,query:u.search,body:req.postData()?req.postDataJSON():null});let data={};
   if(u.pathname==='/_control/api/auth/me')return route.fulfill({status:authenticated?200:401,json:{user_id:'fixture-owner',is_admin:true,instances:grants.map(id=>({instance_id:id}))}});
   if(u.pathname==='/oidc/availability')data={enabled:true};
   else if(u.pathname==='/oidc/login')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><h1>Shared Identity 登入（合成跳轉）</h1>'});
   else if(u.pathname==='/_control/api/auth/select-instance'){
    const chosen=req.postDataJSON().instance_id;if(!grants.includes(chosen))return route.fulfill({status:403,json:{}});
    data={redirect_url:'https://km-ux.example.test/api/auth/callback?area='+chosen+'&return_to='+encodeURIComponent(u.searchParams.get('return_to')||'/hub/')};
   }else if(u.pathname==='/api/auth/callback'){
    instance=u.searchParams.get('area');return route.fulfill({contentType:'text/html',body:'<script>location.replace('+JSON.stringify(u.searchParams.get('return_to')||'/hub/')+');</script>'});
   }else if(u.pathname==='/api/auth/me')data={user_id:'fixture-owner',instance_id:instance,role:'user'};
   else if(u.pathname.startsWith('/api/knowledge/catalog/snapshot/')){
    if(revoke)return route.fulfill({status:403,json:{detail:'來源授權已撤銷'}});
    const saved=snapshots.get(u.pathname.split('/').at(-1));if(!saved||saved.instance_id!==instance)return route.fulfill({status:404,json:{}});
    return route.fulfill({json:{...saved,snapshot_age:snapshotAge}});
   }else if(u.pathname==='/api/knowledge/catalog'){
    if(unavailable)return route.fulfill({status:503,json:{detail:'fixture source unavailable'}});
    await new Promise(r=>setTimeout(r,delay));data=catalog(u);data.snapshot_id='catalog-'+String(snapshots.size+1).padStart(32,'0');snapshots.set(data.snapshot_id,data);
   }else if(u.pathname.endsWith('/overview'))data={counts:{documents:7,current_documents:6,superseded_documents:1},by_category:{total:7,rows:[]},by_publisher:[],by_document_role:[],current:{},processing:{},sources:{}};
   else if(u.pathname.endsWith('/feed'))data={digest:null,updates:{events:[],recent:[]}};
   else if(u.pathname==='/api/llm/profiles')data={profiles:[],default_id:'auto'};
   else if(u.pathname.endsWith('/files/config'))data={enabled:false};
   else if(u.pathname==='/api/wifi8/config')data={};
   else if(u.pathname==='/api/export/config')data={enabled:false};
   else if(u.pathname.includes('/agent/files/config'))data={enabled:false};
   else if(u.pathname==='/api/wifi8/feedback/config')data={enabled:false};
   else if(u.pathname.endsWith('/files'))data={files:[],enabled:false};
   else throw Error('Unexpected API '+u.pathname);
   return route.fulfill({json:data});
  }
  const rel='.'+(u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname);let file=path.resolve(root,rel);
  if(!file.startsWith(root+path.sep))throw Error('Invalid fixture path');
  if(!fs.existsSync(file)&&controlled)file=path.resolve(controlled,rel);
  if(!fs.existsSync(file))throw Error('Missing fixture static '+u.pathname);
  const type={'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml'}[path.extname(file)];
  return route.fulfill({contentType:type||'application/octet-stream',body:fs.readFileSync(file)});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failures.push({url:r.url(),error:r.failure()?.errorText}));
 page.on('console',msg=>{if(msg.type()==='error'&&!/status of (401|403|503)/.test(msg.text()))errors.push(msg.text());});
 // Static names are usable before the intentionally delayed source API completes.
 delay=800;await page.goto('https://km-ux.example.test/hub/',{waitUntil:'domcontentloaded'});
 await page.locator('#primary-nav a[href="/wifi8/"]').waitFor();assert(!(await page.locator('#primary-nav').innerText()).includes('讀取中'));
 await page.screenshot({path:path.join(output,'hub-skeleton.png')});
 await page.locator('.hub-card[data-zone="wifi"]').waitFor();delay=20;
 await page.screenshot({path:path.join(output,'hub-wide.png'),fullPage:true});
 const initial=calls.filter(c=>c.path==='/api/knowledge/catalog').length;
 await page.locator('#primary-nav a[href="/wifi8/"]').click();
 await page.locator('#workspace-tabs a[href="#/documents"]').waitFor();
 assert(await page.locator('#primary-nav a[href="/hub/"]').count());assert(await page.locator('#primary-nav a[href="/zones/mobile/"]').count());
 assert.deepStrictEqual(await page.locator('#workspace-tabs a').allTextContents(),['總覽','文件瀏覽','WiFi 知識助理']);
 await page.locator('#workspace-tabs a[href="#/documents"]').click();await page.locator('.kb-browser').getByText(doc.title,{exact:true}).waitFor();
 await page.screenshot({path:path.join(output,'wifi-documents.png'),fullPage:true});
 await page.locator('#workspace-tabs a[href="#/ai"]').click();await page.locator('#agent-question').waitFor();
 await page.locator('#workspace-tabs a[href="#/documents"]').click();await page.locator('.kb-browser').getByText(doc.title,{exact:true}).waitFor();
 assert(calls.some(c=>c.path.includes('/catalog/snapshot/')),'document return did not revalidate receipt');
 await page.locator('#primary-nav a[href="/hub/"]').click();await page.locator('.hub-card[data-zone="wifi"]').waitFor();
 const afterReturn=calls.filter(c=>c.path==='/api/knowledge/catalog').length;
 assert.equal(afterReturn,initial+1,'return should reuse authorized snapshot instead of reloading catalog');
 const beforeRefresh=afterReturn;await page.locator('#refresh-page').click();
 await page.waitForFunction(()=>!document.querySelector('#refresh-page').disabled);
 assert.equal(calls.filter(c=>c.path==='/api/knowledge/catalog').length,beforeRefresh+1);
 await page.locator('#primary-nav a[href="/hub/#documents"]').click();await page.locator('.kb-browser').getByText(doc.title,{exact:true}).waitFor();
 await page.getByRole('combobox',{name:'設備與型號',exact:true}).selectOption('MODEL-UI');await page.locator('.kb-browser').getByText(doc.title,{exact:true}).waitFor();
 await page.screenshot({path:path.join(output,'hub-documents.png'),fullPage:true});
 await page.getByRole('combobox',{name:'資料區',exact:true}).selectOption('test');await page.waitForURL('**/hub/');
 await page.locator('.hub-card[data-zone="wifi"]').waitFor();assert.equal(instance,'test');assert.equal(await page.getByRole('combobox',{name:'資料區',exact:true}).inputValue(),'test');
 // Automatic entry uses last authorized area, excludes the removed admin entry.
 await page.goto('https://km-ux.example.test/login.html');await page.waitForURL('**/hub/');assert.equal(instance,'test');
 grants=['da40'];await page.goto('https://km-ux.example.test/login.html');await page.waitForURL('**/hub/');assert.equal(instance,'da40');
 grants=[];await page.goto('https://km-ux.example.test/login.html');await page.getByText('目前沒有已授權資料區，請聯絡管理員。').waitFor();
 assert.equal(await page.getByText('登入 KM',{exact:true}).count(),0);assert.equal(await page.locator('a[href*="control-admin"]').count(),0);
 await page.screenshot({path:path.join(output,'no-grants.png')});
 grants=['da40','test'];authenticated=false;await page.goto('https://km-ux.example.test/login.html');await page.getByRole('heading',{name:'Shared Identity 登入（合成跳轉）'}).waitFor().catch(async error=>{console.log('entry-debug',await page.locator('body').innerText(),calls.slice(-8),errors);throw error;});authenticated=true;
 // Revocation cannot leave previously visible counts or documents on return.
 await page.goto('https://km-ux.example.test/hub/');await page.locator('.hub-card[data-zone="wifi"]').waitFor();revoke=true;
 await page.reload();await page.getByRole('alert').waitFor();assert.equal(await page.locator('.hub-card[data-zone]').count(),0);revoke=false;
 await page.goto('https://km-ux.example.test/hub/');await page.locator('.hub-card[data-zone="wifi"]').waitFor();
 snapshotAge=121;delay=600;const beforeStale=calls.filter(c=>c.path==='/api/knowledge/catalog').length;
 await page.reload();await page.locator('.hub-card[data-zone="wifi"]').waitFor();
 assert(calls.filter(c=>c.path==='/api/knowledge/catalog').length>beforeStale,'expired view did not refresh in background');
 await page.screenshot({path:path.join(output,'hub-background-refresh.png')});
 await page.waitForTimeout(700);snapshotAge=0;delay=20;
 await page.goto('https://km-ux.example.test/zones/csit/');await page.locator('#workspace-tabs').waitFor();
 assert(await page.getByRole('link',{name:'測試報告差異分析',exact:true}).count(),'RCA entry was lost');
 await page.locator('#workspace-tabs a[href="#/documents"]').click();await page.locator('.kb-browser').getByText(doc.title,{exact:true}).waitFor();
 await page.screenshot({path:path.join(output,'csit-documents.png'),fullPage:true});
 await page.setViewportSize({width:390,height:844});await page.goto('https://km-ux.example.test/wifi8/#/documents');await page.locator('.kb-browser').getByText(doc.title,{exact:true}).waitFor();
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'mobile root overflow');
 await page.screenshot({path:path.join(output,'wifi-mobile.png'),fullPage:true});
 assert.deepStrictEqual(errors,[]);const cancelled=failures.filter(f=>f.error==='net::ERR_ABORTED'),unexpected=failures.filter(f=>f.error!=='net::ERR_ABORTED');assert.deepStrictEqual(unexpected,[]);assert(!calls.some(c=>c.path.includes('/agent')&&!c.path.includes('/files')),'Unexpected model task');
 const result={status:'PASS',scope:'synthetic browser contracts only',checks:['automatic-entry','last-authorized-area','first-granted-fallback','no-admin-entry','no-grants-fail-closed','automatic-oidc-handoff','static-nav-before-data','validated-session-return','manual-refresh','stale-background-refresh','wifi-top-tabs','main-nav-retained','source-revocation-clears','csit-rca-retained','document-filter','area-switch','mobile-layout'],real_model_calls:0,page_errors:errors,failed_requests:unexpected,navigation_cancellations:cancelled};
 fs.writeFileSync(path.join(output,'browser-result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));await browser.close();
})().catch(async error=>{console.error(error);if(browser)await browser.close();process.exit(1);});
