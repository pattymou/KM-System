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
let feedState='normal',feedDelay=1200;const attached=[];let rcaOutage=false;let instance='da40',grants=['da40','test'],authenticated=true,unavailable=false,revoke=false,snapshotAge=0,delay=200;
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
   if(u.pathname==='/api/knowledge/updates'){
    await new Promise(r=>setTimeout(r,feedDelay));
    if(feedState==='unavailable')return route.fulfill({status:503,json:{detail:'KM_SOURCE_AUTHORITY_UNAVAILABLE'}});
    const group=u.searchParams.get('source_group')||'csit_report';
    return route.fulfill({json:{instance_id:instance,source_status:{csit:{status:feedState==='partial'?'denied':'ok',label:'CSIT 來源暫時無法讀取'}},items:['empty','partial'].includes(feedState)?[]:Array.from({length:10},(_,i)=>({...doc,revision_id:'feed-'+i,title:'合成知識動態 '+i,source_group:group,source_label:group==='external'?'外部技術資訊':group==='csit_document'?'技術文件':'測試報告',zone:'csit',zone_label:'產品驗證專區',updated_at:'2026-12-'+String(20-i).padStart(2,'0'),origin_url:group==='external'?'https://source.example.test/article':null}))}});
   }
   if(u.pathname==='/api/zones/hub/files/config')return route.fulfill({json:{enabled:true,max_files:5,max_bytes:1048576,extensions:['.txt'],ttl_seconds:3600}});
   if(u.pathname==='/api/zones/hub/files'){
    if(req.method()==='POST'){attached.push({file_id:'1111111111111111',name:'fixture.txt'});return route.fulfill({json:attached.at(-1)});}
    return route.fulfill({json:{files:attached}});
   }
   if(u.pathname.startsWith('/api/zones/hub/files/')){attached.length=0;return route.fulfill({json:{deleted:true}});}
   if(u.pathname==='/api/zones/hub/agent')return route.fulfill({json:{task_id:'11111111-1111-1111-1111-111111111111',status:'submitted'}});
   if(u.pathname.startsWith('/api/zones/hub/agent/'))return route.fulfill({json:{status:'completed',answer_main:'明示合成回答，非真實模型產生。 [S1]',query_plan:{strategy:'bounded_multi_source',tools:['qdrant']},citations:[{ref:'S1',source:'合成來源',revision_id:'fixture-doc',location_label:'第 1 頁',source_reference:{document_id:'fixture',version:1,source_type:'TestReport'}}],followups:['如何查證原文？']}});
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
   }else if(u.pathname==='/api/auth/me')data={user_id:'fixture-owner',instance_id:instance,role:'user'};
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
 await page.getByRole('heading',{name:'今天想了解什麼？',exact:true}).waitFor();
 assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),11);
 assert.equal(await page.locator('.brand strong').innerText(),'CSIT 知識管理系統');
 assert.equal(await page.locator('#page-title').innerText(),'首頁總覽');
 assert.equal(await page.locator('.hub-card').count(),0);
 assert.equal(await page.locator('#hub-news-list li').count(),0,'slow news must not block the question');
 await page.locator('#hub-ask-input').fill('輸入框可立即操作');
 assert(await page.locator('#hub-send').isEnabled());await capture('01-nonblocking-input');
 await page.locator('.home-update-list li').nth(9).waitFor();
 const initial=calls.map(c=>({path:c.path,query:c.query}));assert.equal(initial.length,3);assert(!initial.some(c=>c.path.includes('catalog')||c.path.endsWith('/overview')||c.path.endsWith('/feed')));
 assert.deepStrictEqual(await page.getByRole('tab').allTextContents(),['全部','外部技術資訊','測試報告','技術文件']);
 assert.deepStrictEqual(await page.locator('.home-update-list time').allTextContents(),Array.from({length:10},(_,i)=>'2026-12-'+String(20-i).padStart(2,'0')));
 await page.locator('#hub-ask-input').fill('');await capture('02-home');feedDelay=0;
 for(const label of ['外部技術資訊','測試報告','技術文件']){await page.getByRole('tab',{name:label,exact:true}).click();await page.locator('.home-update-list li').nth(9).waitFor();assert.equal(await page.getByRole('tab',{name:label,exact:true}).getAttribute('aria-selected'),'true');}
 assert((await page.locator('#hub-news-all').getAttribute('href')).includes('csit_document'));
 await page.getByRole('button',{name:'WiFi 8 有哪些新技術？',exact:true}).click();assert.equal(await page.locator('#hub-ask-input').inputValue(),'WiFi 8 有哪些新技術？');assert(!calls.some(c=>c.path==='/api/zones/hub/agent'));
 await page.getByLabel('回答使用的模型',{exact:true}).selectOption('fixture');
 await page.locator('#hub-file-input').setInputFiles({name:'fixture.txt',mimeType:'text/plain',buffer:Buffer.from('explicit synthetic attachment')});await page.locator('#hub-files').getByText('fixture.txt',{exact:false}).waitFor();
 await page.getByRole('button',{name:'送出問題',exact:true}).click();await page.getByText('明示合成回答，非真實模型產生。 [S1]',{exact:true}).waitFor();
 const submit=calls.find(c=>c.path==='/api/zones/hub/agent');assert.equal(submit.body.question,'WiFi 8 有哪些新技術？');assert.equal(submit.body.llm,'fixture');assert.deepStrictEqual(submit.body.file_ids,['1111111111111111']);
 await capture('03-answer-citations');await page.locator('[data-km-source]').first().click();await page.getByText('合成來源正文',{exact:true}).waitFor();await capture('04-source-trace');await page.getByRole('button',{name:'關閉文件詳情',exact:true}).click();
 await page.getByRole('button',{name:'如何查證原文？',exact:true}).click();assert.equal(await page.locator('#hub-ask-input').inputValue(),'如何查證原文？');
 await page.getByRole('button',{name:'移除 fixture.txt',exact:true}).click();await page.waitForTimeout(80);assert.equal(await page.locator('#hub-files>span').count(),0);
 await page.getByRole('link',{name:'查看全部',exact:true}).click();await page.locator('.kb-document-table').waitFor();assert.equal(await page.locator('.home-hero').isVisible(),false);assert.equal(await page.locator('.hub-news').isVisible(),false);
 await page.locator('#primary-nav [data-km-nav=home]').click();await page.locator('.home-update-list li').nth(9).waitFor();
 feedState='empty';await page.locator('#refresh-page').click();await page.getByText('目前沒有最新知識動態。',{exact:true}).waitFor();await capture('05-empty');
 feedState='partial';await page.locator('#refresh-page').click();await page.getByText('來源狀態尚未確認，目前無法提供知識動態。',{exact:true}).waitFor();assert((await page.locator('#hub-news-status').innerText()).includes('CSIT'));await capture('06-source-partial');
 feedState='unavailable';await page.locator('#refresh-page').click();await page.getByRole('alert').waitFor();assert((await page.locator('#hub-news-list').innerText()).includes('KM_SOURCE_AUTHORITY_UNAVAILABLE'));assert(await page.locator('#hub-send').isEnabled());await capture('07-source-error');
 feedState='normal';await page.locator('#refresh-page').click();await page.locator('.home-update-list li').nth(9).waitFor();await page.setViewportSize({width:390,height:844});await capture('08-mobile');assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 assert.equal(calls.filter(c=>c.path==='/api/keeper/route').length,0);assert.deepStrictEqual(errors,[]);assert.deepStrictEqual(failures,[]);
 const summary={status:'PASS_SYNTHETIC_UI',static_source:process.env.KM_USE_DEPLOYED_STATIC==='1'?'DEPLOYED_MOUNT_ONLY':'CANDIDATE_WITH_CONTROLLED_DEPENDENCIES',initial_api_calls:initial,initial_api_count:initial.length,statistics_calls:0,checks:['input usable before slow updates','no home source or zone cards','source tabs latest ten and matching all link','examples fill without submission','existing hub agent payload model attachment citation trace','documents route retained','empty partial outage distinguished','390px no overflow'],assets,console_errors:errors,failed_requests:failures,real_model_calls:0};fs.writeFileSync(path.join(output,'browser-result.json'),JSON.stringify(summary,null,2),{mode:0o600});console.log(JSON.stringify({...summary,assets:assets.length}));await browser.close();
})().catch(async error=>{console.error(error.stack);if(browser)await browser.close();process.exitCode=1;});
