// Browser contract checks against candidate assets; synthetic API fixtures only.
// No web service, database, account mutation or generation model is started.
const {chromium} = require('playwright');
const fs = require('fs'); const path = require('path'); const assert = require('assert');
const root = path.resolve(__dirname,'../../frontend');
const output = process.env.KM_BROWSER_EVIDENCE_DIR;
if (!output) throw new Error('KM_BROWSER_EVIDENCE_DIR is required outside the repository');
fs.mkdirSync(output,{recursive:true,mode:0o700});
const definitions = [['domain','技術領域'],['topic','技術主題'],['model','設備與型號'],['test_item','測試項目'],['document_type','文件類型'],['knowledge_source','知識來源'],['technology','相關技術']];
const labels = {csit_report:'CSIT 測試報告',csit_document:'CSIT 技術文件',external:'外部技術資訊'};
const docs = [
 {revision_id:'own-report',title:'動態來源 MODEL-A Widget 報告',publisher:'CSIT',document_role:'測試報告',source_group:'csit_report',source_kind:'csit',source_label:labels.csit_report,detail_url:'/api/zones/csit/documents/own-report',chunks_url:'/api/zones/csit/documents/own-report/chunks',download_url:'/api/zones/csit/documents/own-report/download',classification_values:{domain:['WiFi 知識專區'],topic:['射頻'],model:['MODEL-A'],test_item:['Throughput'],document_type:['測試報告'],knowledge_source:[labels.csit_report],technology:['802.11']},source_note:'來源權限由 CSIT 即時判定'},
 {revision_id:'own-tech',title:'動態來源技術文件',publisher:'CSIT',document_role:'手冊',source_group:'csit_document',source_kind:'csit',source_label:labels.csit_document,classification_values:{domain:['WiFi 知識專區'],topic:['射頻'],model:['MODEL-B'],document_type:['手冊'],knowledge_source:[labels.csit_document]}},
 {revision_id:'news',title:'每日技術資訊',publisher:'Public source',document_role:'外部動態',source_group:'external',source_kind:'daily_digest',source_label:labels.external,origin_url:'https://news.example.test/article',summary:'已擷取的來源摘要',classification_values:{domain:['WiFi 知識專區'],topic:['MLO'],document_type:['外部動態'],knowledge_source:[labels.external]},source_note:'外部資料；未經人工審核'},
].map(d=>({...d,document_date:'2026-12-04',analysis_eligible:true,version_label:'v1'}));
let instance = 'da40'; let unavailable = false; const calls=[]; const errors=[]; const failures=[];
const sources = () => Object.entries(labels).map(([id,label])=>({id,label,status:'ok',count:docs.filter(d=>d.source_group===id).length}));
function catalogue(u) {
 const group=u.searchParams.get('source_group'); let selected=docs.filter(d=>!group || d.source_group===group);
 const facets=definitions.map(([key,label])=>({key,label,values:[...new Set(selected.flatMap(d=>d.classification_values[key] || []))].map(v=>[v,selected.filter(d=>(d.classification_values[key]||[]).includes(v)).length]),missing:0}));
 for (const [key] of definitions) { const value=u.searchParams.get(key); if(value) selected=selected.filter(d=>(d.classification_values[key]||[]).includes(value)); }
 const query=u.searchParams.get('query'); if(query) selected=selected.filter(d=>JSON.stringify(d).toLowerCase().includes(query.toLowerCase()));
 return {zone:{id:u.searchParams.get('zone'),label:u.searchParams.get('zone')==='csit'?'產品驗證專區':'全部文件與知識分類'},total:selected.length,page:1,page_size:20,documents:selected,facets,source_status:{csit:{status:'ok'},external:{status:'ok'}},instance_id:instance,
  overview:{sources:sources(),zones:[['wifi','WiFi 知識專區'],['mobile','行動通訊知識專區'],['broadband','固網寬頻知識專區'],['csit','產品驗證專區'],['cert','認證知識專區'],['integrations','Confluence / Jira / TestRail 查詢專區'],['equipment','設備儀器專區'],['lab','實驗室管理專區'],['admin','部門與公司文管專區']].map(([id,label])=>({id,label,ok:true,current:id==='csit'?2:id==='wifi'?1:0,history:0,week:0,items:id==='csit'?docs.slice(0,2):id==='wifi'?docs.slice(2):[]}))}};
}
let runningBrowser;
(async()=>{
 const browser = runningBrowser = await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ? {executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE} : {}),args:['--no-sandbox']});
 const context=await browser.newContext({viewport:{width:1440,height:1000}});
 await context.route('**/*',async route=>{
  const request=route.request(),u=new URL(request.url());
  if (['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname)) return route.fulfill({status:200,body:'',contentType:'text/css'});
  if (u.hostname==='news.example.test') return route.fulfill({status:200,contentType:'text/html',body:'<meta charset="utf-8"><h1>來源原文</h1>'});
  if (u.hostname!=='km-ui.example.test') return route.abort();
  if (u.pathname.startsWith('/api/')) {
   calls.push({path:u.pathname,body:request.postDataJSON()}); let data={};
   if (unavailable && u.pathname.startsWith('/api/knowledge/')) return route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({detail:'來源暫時無法使用'})});
   if (u.pathname==='/api/knowledge/catalog') data=catalogue(u);
   else if (u.pathname==='/api/knowledge/search') {
    const body=request.postDataJSON(); data={results:[{...docs[0],content:body.mode==='graph' ? JSON.stringify({entity:'Widget',connections:[{relation:'TESTS',neighbor:'Throughput'}]}) : '目前可讀來源段落',location_label:'原文第1段',matched_by:body.mode==='graph'?['graph']:['fulltext']}],note:'外部動態僅檢索來源標題與摘錄'};
   } else if (u.pathname==='/api/export/config') data={enabled:false};
   else if (u.pathname==='/api/auth/me') data={instance_id:instance,sub:'fixture-user'};
   else if (u.pathname.includes('/chunks')) data={chunks:[{location_label:'原文第1段',content:'SOURCE TRACE TEXT'}],total:1};
   else if (u.pathname.includes('/documents/')) data={document:docs[0],versions:[docs[0]]};
   else if (u.pathname.endsWith('/feed')) data={digest:null,updates:{events:[],recent:[]}};
   else throw new Error('Unexpected API '+u.pathname);
   return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
  }
  let file=path.resolve(root,'.'+(u.pathname.endsWith('/') ? u.pathname+'index.html':u.pathname));
  if(!file.startsWith(root+path.sep))throw new Error('Unsafe static path');
  if(!fs.existsSync(file))return route.fulfill({status:204,body:''});
  const ext=path.extname(file),types={'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml'};
  return route.fulfill({status:200,contentType:types[ext]||'application/octet-stream',body:fs.readFileSync(file)});
 });
 const page=await context.newPage();
 page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
 page.on('requestfailed',r=>failures.push({url:r.url(),error:r.failure()?.errorText}));
 await page.goto('https://km-ui.example.test/hub/');
 await page.getByRole('heading',{name:'三類知識來源'}).waitFor();
 assert.equal(await page.locator('.hub-card[data-zone]').count(),9);
 assert(!await page.getByText('除 WiFi 專區外，其餘專區為示範資料').count());
 await page.screenshot({path:path.join(output,'hub-wide.png'),fullPage:true});
 await page.getByRole('link',{name:'全部文件與分類',exact:true}).click();
 await page.getByRole('status').filter({hasText:'DA40 資料區'}).waitFor();
 assert.equal(await page.getByRole('combobox',{name:'知識來源',exact:true}).count(),1);
 await page.getByRole('combobox',{name:'知識來源',exact:true}).selectOption('csit_report');
 await page.getByRole('combobox',{name:'設備與型號',exact:true}).selectOption('MODEL-A');
 await page.getByRole('textbox',{name:'關鍵字',exact:true}).fill('Widget');
 await page.getByRole('combobox',{name:'段落搜尋方式'}).selectOption('keyword');
 await page.getByRole('button',{name:'搜尋來源段落'}).click();
 await page.getByText('目前可讀來源段落',{exact:true}).waitFor();
 assert(calls.some(c=>c.path==='/api/knowledge/search'&&c.body.mode==='keyword'&&c.body.filters.model==='MODEL-A'));
 await page.getByRole('button',{name:'文件詳情與來源'}).click();
 await page.getByText('SOURCE TRACE TEXT',{exact:true}).waitFor();
 assert((await page.getByRole('link',{name:'取得原始文件'}).getAttribute('href')).endsWith('/download'));
 await page.getByRole('button',{name:'關閉文件詳情'}).click();
 await page.getByRole('combobox',{name:'段落搜尋方式'}).selectOption('graph');
 await page.getByRole('button',{name:'搜尋來源段落'}).click();
 await page.getByText('Widget → TESTS → Throughput',{exact:false}).waitFor();
 await page.evaluate(()=>window.scrollTo(0,0));
 await page.screenshot({path:path.join(output,'classification-search.png'),fullPage:true});
 await page.getByRole('button',{name:'清除篩選'}).click();
 await page.getByRole('combobox',{name:'知識來源',exact:true}).selectOption('external');
 await page.getByRole('link',{name:'開啟原始來源',exact:true}).waitFor();
 const popupPromise=page.waitForEvent('popup');await page.getByRole('link',{name:'開啟原始來源',exact:true}).click();
 const popup=await popupPromise;await popup.getByRole('heading',{name:'來源原文'}).waitFor();await popup.close();
 instance='test'; await page.goto('https://km-ui.example.test/zones/csit/#/documents');
 await page.getByRole('status').filter({hasText:'TEST 資料區'}).waitFor();
 assert.equal(await page.locator('#page-title').textContent(),'產品驗證專區');
 await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(output,'documents-mobile.png'),fullPage:true});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),'mobile page overflow');
 assert.equal(calls.filter(c=>c.path.includes('/agent')||c.path.includes('/keeper')).length,0);
 assert.deepEqual(errors,[]);assert.deepEqual(failures,[]);
 unavailable = true;
 await page.getByRole('button',{name:'套用篩選'}).click();
 await page.getByText('資料來源暫時無法使用，請重新讀取或稍後再試。',{exact:true}).waitFor();
 assert.equal(await page.getByText('動態來源 MODEL-A Widget 報告',{exact:true}).count(),0);
 assert.equal(await page.locator('.kb-dimensions select').count(),0);
 assert(errors.every(message=>message.includes('503')), 'unexpected error outside negative 503 case');
 const expectedErrors = errors.splice(0);
 const result={status:'PASS',kind:'browser contract checks with synthetic API fixtures',checks:['hub uses nine real-API zone shapes','seven server-driven classification dimensions','source/model filtering','keyword and graph controls','document/source trace','external original link','DA40 and TEST instance labels','390px no root overflow','no generation calls','503 clears stale documents and classification statistics'],console_errors:errors,failed_requests:failures,expected_negative_console:expectedErrors};
 fs.writeFileSync(path.join(output,'browser-result.json'),JSON.stringify(result,null,2),{mode:0o600});
 console.log(JSON.stringify(result));await browser.close();
})().catch(async error=>{console.error(error.stack);if(runningBrowser)await runningBrowser.close();process.exitCode=1;});
