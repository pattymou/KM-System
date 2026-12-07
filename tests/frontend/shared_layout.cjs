// Real Chromium interactions with explicit synthetic APIs; no identity or model service used.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../../frontend'),output=process.env.KM_BROWSER_EVIDENCE_DIR,controlled=process.env.KM_CONTROLLED_STATIC_ROOT,overlay=process.env.KM_LAYOUT_OVERLAY_ROOT;
if(!output)throw Error('Private evidence output directory required');fs.mkdirSync(output,{recursive:true,mode:0o700});
const zones=[['wifi','WiFi 知識專區'],['mobile','行動通訊知識專區'],['broadband','固網寬頻知識專區'],['csit','產品驗證專區'],['cert','認證知識專區'],['integrations','Confluence / Jira / TestRail 查詢專區'],['equipment','設備儀器專區'],['lab','實驗室管理專區'],['admin','部門與公司文管專區']];
const sources=[{id:'csit_report',label:'CSIT 測試報告',status:'ok',count:2},{id:'csit_document',label:'CSIT 技術文件',status:'ok',count:1},{id:'external',label:'外部技術資訊',status:'ok',count:4}];
const doc={revision_id:'fixture-doc',title:'合成來源：WiFi 驗證基線',publisher:'合成來源',document_role:'測試報告',document_date:'2026-12-07',source_group:'csit_report',source_kind:'csit',source_label:'CSIT 測試報告',source_note:'明示 UI fixture',analysis_eligible:true,classification_values:{model:['MODEL-UI']}};
function catalog(u){return {zone:{id:u.searchParams.get('zone'),label:'文件與知識分類'},instance_id:instance,total:2,page:1,page_size:20,documents:[doc,{...doc,revision_id:'fixture-doc-2',title:'合成來源：對照文件'}],facets:[{key:'model',label:'設備與型號',values:[['MODEL-UI',1]]}],overview:{sources,zones:zones.map(([id,label])=>({id,label,ok:true,current:7,history:1,week:2,items:[{...doc,revision_id:'fixture-'+id}]}))}};}
let rcaOutage=false;let instance='da40',grants=['da40','test'],authenticated=true,unavailable=false,revoke=false,snapshotAge=0,delay=200;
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
   else if(u.pathname==='/api/rca/v1/status')data={analyze:false,compare:true};
   else if(u.pathname==='/api/rca/v1/demo-info')data={demo:false};
   else if(u.pathname==='/api/rca/v1/runs')data={report_types:['labeled_pdf'],runs:[{test_run_id:'layout-run',dut_model:'MODEL-LAYOUT',product_id:'product-layout',report_type:'labeled_pdf',firmware_version:'v1',quality_status:'clean',error_summary:[]}]};
   else if(u.pathname==='/api/rca/v1/engineering')data={reports:[],trends:[],cases:[],validation_strategy:[],equipment_aggregates:[],note:'明示合成介面測試'};
   else if(u.pathname==='/api/knowledge/analysis'){const selected=req.postDataJSON().documents;data={documents:selected.map((d,i)=>({document:{...doc,revision_id:d.revision_id,title:i?'合成來源：對照文件':doc.title},analysis:{observations:[],relations:[],sections:[],inferences:[],coverage:{}}})),comparison:selected.length>1?{notes:['合成介面對照'],shared_knowledge:[],measurement_comparisons:[]}:null,generation_used:false};}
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
  if(overlay&&fs.existsSync(path.resolve(overlay,rel)))file=path.resolve(overlay,rel);
  if(!fs.existsSync(file)&&controlled)file=path.resolve(controlled,rel);
  if(!fs.existsSync(file))throw Error('Missing fixture static '+u.pathname);
  const type={'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml'}[path.extname(file)];
  return route.fulfill({contentType:type||'application/octet-stream',body:fs.readFileSync(file)});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failures.push({url:r.url(),error:r.failure()?.errorText}));
 page.on('console',msg=>{if(msg.type()==='error'&&!/status of (401|403|503)/.test(msg.text()))errors.push(msg.text());});
 const capture=async name=>{
  await page.evaluate(()=>{if(!document.getElementById('fixture-mark')){const mark=document.createElement('div');mark.id='fixture-mark';mark.textContent='介面操作測試：合成 API，非真實登入驗收';mark.style.cssText='position:fixed;bottom:8px;right:8px;z-index:99999;background:#092b34;color:#bfffe5;padding:6px 10px;border:1px solid #659e98;border-radius:6px;font:12px system-ui;pointer-events:none';document.body.append(mark);}});
  await page.screenshot({path:path.join(output,name+'.png'),fullPage:true});
 };
 const checkShell=async (zone,title)=>{
  await page.locator('#primary-nav [data-km-nav="wifi"]').waitFor();
  assert.equal(await page.locator('.sidebar>.brand .brand-mark').innerText(),'KM');
  assert.equal(await page.locator('.sidebar>.brand strong').innerText(),'CSIT 知識管理系統');
  assert.equal(await page.locator('.sidebar>.brand small').innerText(),'Knowledge Management');
  assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),11);
  assert.equal(await page.locator('#page-title').innerText(),title);
  assert.equal(await page.locator('.workspace-context').count(),0);
  assert.equal(await page.locator('.topbar-actions a').count(),0);
  assert(await page.locator('.topbar').evaluate(el=>el.getBoundingClientRect().height<=100),'header not compact');
  if(zone!=='hub')assert.equal(await page.locator('#primary-nav a.active').getAttribute('data-km-nav'),zone);
 };
 await page.goto('https://km-ux.example.test/hub/');await page.locator('.hub-card[data-zone]').first().waitFor();await checkShell('hub','首頁總覽');await capture('01-home');
 for(const [id,title] of zones){
  const selector='#primary-nav [data-km-nav="'+id+'"]';await page.locator(selector).click();
  await page.locator('#agent-question').waitFor();await checkShell(id,title);
  assert(page.url().endsWith('#/ai'),'zone should enter existing assistant');
  const tabs=await page.locator('#workspace-tabs a').allTextContents();assert(tabs[0].includes('助理'));assert.equal(tabs[1],'文件瀏覽');assert.equal(tabs[2],'總覽');
  if(id==='wifi'||id==='csit'||id==='mobile')await capture('02-assistant-'+id);
 }
 await page.goto('https://km-ux.example.test/zones/csit/#/overview');await page.locator('.metric-grid').waitFor();await checkShell('csit','產品驗證專區');await capture('03-csit-overview');
 await page.getByRole('link',{name:'測試報告差異分析',exact:true}).click();await page.getByText('MODEL-LAYOUT',{exact:true}).waitFor();await checkShell('csit','測試報告差異分析');
 assert.deepStrictEqual(await page.locator('#workspace-tabs a').allTextContents(),['產品驗證助理','文件瀏覽','總覽','測試報告差異分析']);
 await page.locator('#runs tr.pick').click();assert((await page.locator('#selcount').innerText()).includes('1'));await page.locator('#refresh-page').click();await capture('04-report-comparison');
 rcaOutage=true;await page.locator('#refresh-page').click();await page.locator('#runs').getByText(/目前無法確認文件來源權限/).waitFor();assert((await page.locator('#runs').innerText()).includes('KM_SOURCE_AUTHORITY_UNAVAILABLE'));await capture('04-source-outage');rcaOutage=false;
 await page.goto('https://km-ux.example.test/wifi8/#/overview');await page.locator('.metric-grid').waitFor();assert(page.url().endsWith('#/overview'),'explicit overview bookmark was lost');
 await page.goto('https://km-ux.example.test/hub/#documents');await page.locator('.kb-browser').getByText(doc.title,{exact:true}).waitFor();await checkShell('hub','全部文件與分類');await capture('05-documents');
 await page.getByRole('button',{name:'文件理解',exact:true}).first().click();await page.getByRole('heading',{name:'文件理解與技術證據',exact:true}).waitFor();await page.getByText('目前片段沒有可確認的技術事實',{exact:true}).waitFor();await capture('05-understanding');await page.getByRole('button',{name:'關閉文件詳情',exact:true}).click();
 for(const box of await page.locator('.kb-results input[data-select]').all())await box.check();await page.getByRole('button',{name:'比較已選文件（最多 6 份）',exact:true}).click();await page.getByRole('heading',{name:'共同點與差異',exact:true}).waitFor();await capture('05-cross-document');await page.getByRole('button',{name:'關閉文件詳情',exact:true}).click();
 await page.getByRole('button',{name:'工程分析（設備／Benchmark／RCA）',exact:true}).click();await page.getByLabel('選擇 1 至 6 份報告（多選）').waitFor();await page.getByLabel('選擇 1 至 6 份報告（多選）').selectOption('layout-run');await page.getByRole('button',{name:'分析所選報告',exact:true}).click();await page.getByText('已整理 0 份可讀報告，未使用生成模型。').waitFor();await capture('06-engineering');await page.getByRole('button',{name:'關閉文件詳情',exact:true}).click();
 // The shared formatter keeps the maintenance code and never renders an outage as empty data.
 unavailable=true;await page.locator('#refresh-page').click();await page.getByRole('alert').waitFor();assert.equal(await page.locator('.kb-results tbody tr').count(),0);unavailable=false;
 await page.goto('https://km-ux.example.test/wifi8/#/ai');await page.locator('#agent-question').waitFor();await page.setViewportSize({width:1100,height:480});
 await page.locator('#primary-nav').evaluate(el=>el.scrollTop=100);const scroll=await page.locator('#primary-nav').evaluate(el=>el.scrollTop);await page.locator('#workspace-tabs a[href="#/documents"]').click();await page.locator('.kb-browser').waitFor();assert.equal(await page.locator('#primary-nav').evaluate(el=>el.scrollTop),scroll,'hash navigation reset sidebar scroll');
 await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'mobile overflow');await page.locator('#nav-toggle').click();assert(await page.locator('#primary-nav').isVisible());await capture('07-mobile-navigation');
 assert.deepStrictEqual(errors,[]);const unexpected=failures.filter(f=>f.error!=='net::ERR_ABORTED');assert.deepStrictEqual(unexpected,[]);assert(!calls.some(c=>c.path.endsWith('/agent')||c.path.endsWith('/analyze')),'Unexpected model request');
 const result={status:'PASS',scope:'actual page scripts with explicit synthetic API fixtures; not real authenticated acceptance',nine_zone_assistant_defaults:true,explicit_deep_links:true,fixed_brand:true,compact_headers:true,shared_rca:true,sidebar_scroll_preserved:true,engineering_dialog:true,understanding_and_comparison:true,source_outage_visible:true,real_model_calls:0,page_errors:errors,failed_requests:unexpected,navigation_cancellations:failures.filter(f=>f.error==='net::ERR_ABORTED')};fs.writeFileSync(path.join(output,'browser-result.json'),JSON.stringify(result,null,2),{mode:0o600});console.log(JSON.stringify(result));await browser.close();
})().catch(async error=>{console.error(error);console.error('Observed page errors:',errors);if(browser)await browser.close();process.exit(1);});
