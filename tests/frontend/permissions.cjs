// Real Chromium interactions with explicit synthetic APIs; no identity or model service used.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../../frontend'),output=process.env.KM_BROWSER_EVIDENCE_DIR,controlled=process.env.KM_CONTROLLED_STATIC_ROOT,overlay=process.env.KM_LAYOUT_OVERLAY_ROOT;
if(!output)throw Error('Private evidence output directory required');fs.mkdirSync(output,{recursive:true,mode:0o700});
const zones=[['wifi','WiFi 知識專區'],['mobile','行動通訊知識專區'],['broadband','固網寬頻知識專區'],['csit','產品驗證專區'],['cert','認證知識專區'],['integrations','Confluence / Jira / TestRail 查詢專區'],['equipment','設備儀器專區'],['lab','實驗室管理專區'],['admin','部門與公司文管專區']];
const sources=[{id:'csit_report',label:'CSIT 測試報告',status:'ok',count:2},{id:'csit_document',label:'CSIT 技術文件',status:'ok',count:1},{id:'external',label:'外部技術資訊',status:'ok',count:4}];
const doc={detail_url:'/api/zones/csit/documents/fixture-doc',chunks_url:'/api/zones/csit/documents/fixture-doc/chunks',download_url:'/api/zones/csit/documents/fixture-doc/download',origin_url:'https://source.example.test/document',revision_id:'fixture-doc',title:'合成來源：WiFi 驗證基線',publisher:'合成來源',document_role:'測試報告',document_date:'2026-12-07',source_group:'csit_report',source_kind:'csit',source_label:'CSIT 測試報告',source_note:'明示 UI fixture',analysis_eligible:true,classification_values:{model:['MODEL-UI']}};
const dimensions=[['domain','技術領域'],['topic','技術主題'],['model','設備與型號'],['test_item','測試項目'],['document_type','文件類型'],['technology','相關技術']];
const rows=Array.from({length:8},(_,i)=>({...doc,revision_id:'fixture-'+i,title:i===7?'合成歷史版本':i?'合成對照文件 '+i:doc.title,document_date:i%2?'2026-12-07T22:00:00Z':'2026/12/6',analysis_eligible:i!==7,classification_values:Object.fromEntries(dimensions.map(([key])=>[key,[key==='model'?'MODEL-UI':key==='document_type'?'測試報告':'合成分類']]))}));
function catalog(u){
 let documents=rows.filter(d=>u.searchParams.get('include_history')==='on'||d.analysis_eligible);
 const query=u.searchParams.get('query');if(query)documents=documents.filter(d=>d.title.includes(query));
 for(const [key] of dimensions){const v=u.searchParams.get(key);if(v)documents=documents.filter(d=>d.classification_values[key].includes(v));}
 const total=documents.length,page=Number(u.searchParams.get('page')||1),page_size=3;
 return {zone:{id:u.searchParams.get('zone'),label:'文件與知識分類'},instance_id:instance,total,page,page_size,documents:documents.slice((page-1)*page_size,page*page_size),facets:dimensions.map(([key,label])=>({key,label,values:[[rows[0].classification_values[key][0],7]]})),overview:{sources,zones:zones.map(([id,label])=>({id,label,ok:true,current:7,history:1,week:2,items:[{...doc,revision_id:'fixture-'+id}]}))}};
}
let equipmentState='unavailable';let external=false;let guideMode='normal';let feedState='normal',feedDelay=1200;const attached=[];let rcaOutage=false;let instance='da40',grants=['da40','test'],authenticated=true,unavailable=false,revoke=false,snapshotAge=0,delay=200;
const assets=[],calls=[],errors=[],failures=[],snapshots=new Map();let browser;
(async()=>{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});const context=await browser.newContext({viewport:{width:1440,height:1000}});
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());
  if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return route.fulfill({status:200,body:''});
  if(u.hostname!=='km-ux.example.test')return route.abort();
  const api=u.pathname.startsWith('/api/')||u.pathname.startsWith('/_control/')||u.pathname.startsWith('/oidc/');
  if(api){
   calls.push({path:u.pathname,query:u.search,body:req.postData()?(req.headers()['content-type']?.includes('application/json')?req.postDataJSON():'multipart'):null});let data={};
   if(u.pathname==='/api/equipment/search')return equipmentState==='unavailable'?route.fulfill({status:503,json:{detail:'KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'}}):route.fulfill({json:{items:[{equipmentId:'EQ-1',equipmentName:'合成設備',model:'MODEL-UI',checkedAtUtc:'2026-12-09T01:00:00Z'}],page:1,pageSize:20,hasMore:false}});
   if(u.pathname==='/api/equipment/status')return equipmentState==='unavailable'?route.fulfill({status:503,json:{detail:'KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'}}):route.fulfill({json:{items:[{equipment_id:'EQ-1',name:'合成設備',model:'MODEL-UI',in_use:equipmentState==='busy',custodian:'合成保管人',checked_at:'2026-12-08T01:00:00Z'}]}});
   if(u.pathname==='/api/knowledge/updates'){
    await new Promise(r=>setTimeout(r,feedDelay));
    if(feedState==='unavailable')return route.fulfill({status:503,json:{detail:'KM_SOURCE_AUTHORITY_UNAVAILABLE'}});
    const group=u.searchParams.get('source_group')||'csit_report';
    return route.fulfill({json:{instance_id:instance,source_status:{csit:{status:feedState==='partial'?'denied':'ok',label:'CSIT 來源暫時無法讀取'}},items:['empty','partial'].includes(feedState)?[]:Array.from({length:10},(_,i)=>({...doc,revision_id:'feed-'+i,title:'合成知識動態 '+i,source_group:group,source_label:group==='external'?'外部技術資訊':group==='csit_document'?'技術文件':'測試報告',zone:'csit',zone_label:'產品驗證專區',updated_at:'2026-12-'+String(20-i).padStart(2,'0'),origin_url:group==='external'?'https://source.example.test/article':null}))}});
   }
   if(u.pathname==='/api/keeper/route'){
    if(guideMode==='error')return route.fulfill({status:403,json:{detail:'KM_SOURCE_AUTHORITY_UNAVAILABLE'}});
    const q=req.postDataJSON().question;
    const card=id=>({id,name:zones.find(z=>z[0]===id)[1],url:'https://untrusted.example.invalid/',reason:'明示合成導引候選'});
    const ambiguous=q.includes('研討會');const unknown=q==='不明確的問題';const ids=ambiguous?['wifi','mobile']:[q.includes('報告')?'csit':q.includes('借用')?'equipment':q.includes('Handover')?'mobile':'wifi'];
    return route.fulfill({json:{mode:'llm',intent:'route',answer:ambiguous?'請選擇適合的知識專區。':'原有導引結果',clarify:unknown?'請選擇專區':null,zones:unknown?[]:ids.map(card),all_zones:unknown?['wifi','mobile'].map(card):[],authorized_zones:guideMode==='denied'?[]:unknown?['wifi','mobile']:ids}});
   }
   if(u.pathname.startsWith('/api/knowledge/sources/'))return route.fulfill({json:{document:doc}});
   if(rcaOutage&&u.pathname==='/api/rca/v1/runs')return route.fulfill({status:503,json:{detail:'KM_SOURCE_AUTHORITY_UNAVAILABLE'}});
   if(u.pathname==='/_control/api/auth/me')return route.fulfill({status:authenticated?200:401,json:{user_id:'fixture-owner',is_admin:true,instances:grants.map(id=>({instance_id:id}))}});
   if(u.pathname==='/oidc/availability')data={enabled:true};
   else if(u.pathname==='/oidc/login')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><h1>Shared Identity 登入（合成跳轉）</h1>'});
   else if(u.pathname==='/_control/api/auth/select-instance'){
    const chosen=req.postDataJSON().instance_id;if(!grants.includes(chosen))return route.fulfill({status:403,json:{}});
    data={redirect_url:'https://km-ux.example.test/api/auth/callback?area='+chosen+'&return_to='+encodeURIComponent(u.searchParams.get('return_to')||'/hub/')};
   }else if(u.pathname==='/api/auth/callback'){
    instance=u.searchParams.get('area');return route.fulfill({contentType:'text/html',body:'<script>location.replace('+JSON.stringify(u.searchParams.get('return_to')||'/hub/')+');</script>'});
   }else if(u.pathname==='/api/auth/me')data={user_id:'fixture-owner',instance_id:instance,role:'user',permissions:{policy_version:'km-permissions-1',user_class:external?'external_rd':'csit_internal',zones:zones.map(z=>z[0]).filter(z=>!external||!['lab','admin','integrations'].includes(z)),all_documents:!external,equipment_mode:external?'status_only':'full',maintenance:false}};
   else if(u.pathname.startsWith('/api/knowledge/catalog/snapshot/')){
    if(revoke)return route.fulfill({status:403,json:{detail:'來源授權已撤銷'}});
    const saved=snapshots.get(u.pathname.split('/').at(-1));if(!saved||saved.instance_id!==instance)return route.fulfill({status:404,json:{}});
    return route.fulfill({json:{...saved,snapshot_age:snapshotAge}});
   }else if(u.pathname==='/api/knowledge/catalog'){
    if(unavailable)return route.fulfill({status:503,json:{detail:'fixture source unavailable'}});
    await new Promise(r=>setTimeout(r,delay));data=catalog(u);data.snapshot_id='catalog-'+String(snapshots.size+1).padStart(32,'0');snapshots.set(data.snapshot_id,data);
   }else if(u.pathname.endsWith('/overview'))data={counts:{documents:7,current_documents:6,superseded_documents:1},by_category:{total:7,rows:[]},by_publisher:[],by_document_role:[],current:{},processing:{},sources:{}};
   else if(u.pathname==='/api/knowledge/search')data={results:[{...rows[0],content:'合成可追溯段落',location_label:'第 1 頁',matched_by:['fulltext']}],note:'明示合成資料'};
   else if(u.pathname.endsWith('/chunks'))data={chunks:[{content:'合成來源正文',location_label:'第 1 頁'}]};
   else if(u.pathname.includes('/documents/'))data={versions:[]};
   else if(u.pathname==='/api/rca/v1/status')data={analyze:false,compare:true};
   else if(u.pathname==='/api/rca/v1/demo-info')data={demo:false};
   else if(u.pathname==='/api/rca/v1/runs')data={report_types:['labeled_pdf'],runs:[{test_run_id:'layout-run',dut_model:'MODEL-LAYOUT',product_id:'product-layout',report_type:'labeled_pdf',firmware_version:'v1',quality_status:'clean',error_summary:[]}]};
   else if(u.pathname==='/api/rca/v1/engineering')data={reports:[],trends:[],cases:[],validation_strategy:[],equipment_aggregates:[],note:'明示合成介面測試'};
   else if(u.pathname==='/api/knowledge/analysis'){const selected=req.postDataJSON().documents;data={documents:selected.map((d,i)=>({document:{...doc,revision_id:d.revision_id,title:i?'合成來源：對照文件':doc.title},analysis:{observations:[],relations:[],sections:[],inferences:[],coverage:{}}})),comparison:selected.length>1?{notes:['合成介面對照'],shared_knowledge:[],measurement_comparisons:[]}:null,generation_used:false};}
   else if(u.pathname.endsWith('/feed'))data={digest:null,updates:{events:[],recent:[]}};
   else if(u.pathname==='/api/llm/profiles')data={profiles:[{id:'auto',label:'自動（預設）',available:true},{id:'fixture',label:'合成模型選項',available:true}],default:'auto'};
   else if(u.pathname.endsWith('/files/config'))data={enabled:false};
   else if(u.pathname==='/api/wifi8/config')data={};
   else if(u.pathname==='/api/export/config')data={enabled:false};
   else if(u.pathname.includes('/agent/files/config'))data={enabled:false};
   else if(u.pathname==='/api/wifi8/feedback/config')data={enabled:false};
   else if(u.pathname.endsWith('/files'))data={files:[],enabled:false};
   else throw Error('Unexpected API '+u.pathname);
   return route.fulfill({json:data});
  }
  const rel='.'+(u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname);let file=path.resolve(process.env.KM_USE_DEPLOYED_STATIC==='1'?controlled:root,rel);
  if(!file.startsWith((process.env.KM_USE_DEPLOYED_STATIC==='1'?controlled:root)+path.sep))throw Error('Invalid fixture path');
  if(overlay&&fs.existsSync(path.resolve(overlay,rel)))file=path.resolve(overlay,rel);
  if(!fs.existsSync(file)&&controlled)file=path.resolve(controlled,rel);
  if(!fs.existsSync(file))throw Error('Missing fixture static '+u.pathname);
  assets.push({url:u.pathname+u.search,sha256:require('crypto').createHash('sha256').update(fs.readFileSync(file)).digest('hex')});
  const type={'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml'}[path.extname(file)];
  return route.fulfill({contentType:type||'application/octet-stream',body:fs.readFileSync(file)});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failures.push({url:r.url(),error:r.failure()?.errorText}));
 page.on('console',msg=>{if(msg.type()==='error'&&!/status of (401|403|503)/.test(msg.text()))errors.push(msg.text());});
 const capture=async name=>{
  await page.evaluate(()=>{if(!document.getElementById('fixture-mark')){const mark=document.createElement('div');mark.id='fixture-mark';mark.textContent='介面操作測試：合成 API，非真實登入驗收';mark.style.cssText='position:fixed;bottom:8px;right:8px;z-index:99999;background:#092b34;color:#bfffe5;padding:6px 10px;border:1px solid #659e98;border-radius:6px;font:12px system-ui;pointer-events:none';document.body.append(mark);}});
  await page.screenshot({path:path.join(output,name+'.png'),fullPage:true});
 };

 await page.goto('https://km-ux.example.test/hub/');
 await page.locator('#primary-nav [data-km-nav]').nth(10).waitFor();
 assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),11);await page.locator('.home-update-list li').nth(9).waitFor();await capture('01-internal-navigation');
 for(const [zone] of zones){await page.locator('#primary-nav [data-km-nav='+zone+']').click();await page.locator('#agent-question').waitFor();assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),11);}
 const externalStart=calls.length;external=true;feedDelay=0;await page.goto('https://km-ux.example.test/hub/');
 await page.locator('#primary-nav [data-km-nav=equipment]').waitFor();assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),7);
 for(const zone of ['documents','lab','admin','integrations'])assert.equal(await page.locator('#primary-nav [data-km-nav='+zone+']').count(),0);
 assert.equal(await page.locator('#hub-news-all').isVisible(),false);await page.locator('.home-update-list li').nth(9).waitFor();await capture('02-external-seven-entries');
 await page.locator('#hub-ask-input').fill('WiFi 8');await page.getByRole('button',{name:'開始導引',exact:true}).click();await page.locator('#agent-question').waitFor();assert.equal(await page.locator('#agent-question').inputValue(),'WiFi 8');assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),7);
 for(const zone of ['mobile','broadband','csit']){await page.locator('#primary-nav [data-km-nav='+zone+']').click();await page.locator('#agent-question').waitFor();await page.getByRole('link',{name:'文件瀏覽',exact:true}).click();await page.locator('.kb-document-table').waitFor();}
 await page.getByRole('link',{name:'產品驗證助理',exact:true}).click();await page.locator('#agent-question').waitFor();
 await page.getByRole('link',{name:'測試報告差異分析',exact:true}).click();await page.getByText('MODEL-LAYOUT',{exact:true}).waitFor();
 await page.locator('#primary-nav [data-km-nav=equipment]').waitFor();assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),7);await capture('06-external-report-comparison');
 await page.locator('#primary-nav [data-km-nav=cert]').click();await page.getByText(/KM_CERTIFICATION_AUTHORITY_UNAVAILABLE/).waitFor();await capture('03-certification-authority-gap');
 await page.locator('#primary-nav [data-km-nav=equipment]').click();await page.getByRole('heading',{name:'設備使用狀態查詢'}).waitFor();await page.getByText(/請輸入至少 2 個字元/).waitFor();
 assert.equal(await page.locator('#agent-question,.workspace-tab,.kb-document-table').count(),0);
 await page.locator('#equipment-query input').fill('MODEL-UI');await page.getByRole('button',{name:'查詢',exact:true}).click();await page.getByText(/KM_EQUIPMENT_AUTHORITY_UNAVAILABLE/).waitFor();await capture('04-external-equipment-unknown');
 assert(calls.some(c=>c.path==='/api/equipment/search'&&c.query.includes('MODEL-UI')));
 equipmentState='busy';await page.locator('#equipment-query input').fill('MODEL-UI');await page.getByRole('button',{name:'查詢',exact:true}).click();await page.getByRole('button',{name:'查看即時狀態'}).click();await page.locator('#equipment-status').getByText('使用中',{exact:true}).waitFor();await page.getByText('保管人：合成保管人',{exact:true}).waitFor();await capture('07-equipment-live-busy');
 equipmentState='free';await page.getByRole('button',{name:'查看即時狀態'}).click();await page.locator('#equipment-status').getByText('未使用',{exact:true}).waitFor();
 assert(!calls.filter(c=>c.path.startsWith('/api/equipment/')).some(c=>c.query.includes('subject')));
 await page.goto('https://km-ux.example.test/zones/lab/#/ai');await page.getByText(/KM_ZONE_ACCESS_DENIED/).waitFor();assert.equal(await page.locator('#agent-question').count(),0);await capture('05-hidden-zone-denied');
 await page.goto('https://km-ux.example.test/hub/#documents');await page.getByText(/KM_ZONE_ACCESS_DENIED/).waitFor();assert.equal(await page.locator('.kb-document-table').count(),0);
 assert(!calls.slice(externalStart).some(c=>c.path.startsWith('/api/zones/lab/')),JSON.stringify(calls.slice(externalStart).filter(c=>c.path.startsWith('/api/zones/lab/'))));
 assert.deepStrictEqual(errors,[]);assert.deepStrictEqual(failures,[]);
 const result={status:'PASS_SYNTHETIC_UI',static_source:process.env.KM_USE_DEPLOYED_STATIC==='1'?'DEPLOYED_MOUNT_ONLY':'CANDIDATE_WITH_CONTROLLED_DEPENDENCIES',real_session:false,real_llm_calls:0,checks:['internal eleven entries and all nine assistants','external seven entries','keeper permitted question handoff','allowed technology and verification document tabs','cert authority explicit unavailable','equipment limited query and unknown status','hidden zone and global documents denied before data requests'],assets,console_errors:errors,failed_requests:failures};
 fs.writeFileSync(path.join(output,'browser-result.json'),JSON.stringify(result,null,2),{mode:0o600});console.log(JSON.stringify({...result,assets:assets.length}));await browser.close();
})().catch(async error=>{console.error(error.stack);if(browser)await browser.close();process.exitCode=1;});
