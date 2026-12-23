// Actual zone-page interactions with clearly labeled synthetic API responses.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert'),crypto=require('crypto');
const root=path.resolve(__dirname,'../../frontend'),controlled=process.env.KM_CONTROLLED_STATIC_ROOT,out=process.env.KM_BROWSER_EVIDENCE_DIR,deployed=process.env.KM_USE_DEPLOYED_STATIC==='1';
if(!out||!controlled)throw Error('Private evidence and controlled static root required');fs.mkdirSync(out,{recursive:true,mode:0o700});
const zoneIds=['wifi','mobile','broadband','csit','cert','integrations','equipment','lab','admin'];
const t={timezone:'Asia/Taipei',now:'2026-12-09T11:00:00+08:00',date_start:'2026-12-10',query_started_at:'2026-12-09T03:00:00Z',query_finished_at:'2026-12-09T03:00:01Z'};
const ref=(id)=>({document_id:'00000000-0000-4000-8000-00000000000'+id,version:1,source_type:'EquipmentAttachment'});
const cites=[{ref:'S1',source:'DEV simulation internal title',original_file_name:'操作指南.pdf',revision_id:'doc1:v1',source_reference:ref(2),location_label:'第 2 頁 · 第 1 段'},{ref:'S2',source:'DEV simulation internal title',original_file_name:'操作指南.pdf',revision_id:'doc1:v1',source_reference:ref(2),location_label:'第 3 頁 · 第 2 段'},{ref:'S3',source:'parameters-code',original_file_name:'測試參數.xlsx',revision_id:'doc2:v1',source_reference:ref(3),location_label:'設定 A1:B2'}];
const fixture=(q,kind='sources')=>({task_id:'fixture-task',status:'completed',answer_main:kind==='live'?'| 設備名稱 | 使用狀態 | 借用至 | 保管人 |\n| --- | --- | --- | --- |\n| 合成設備 A | 使用中 | 2026/12/10 12:00 | 合成保管人 |\n| 合成設備 B | 使用中（逾期未還） | 2020/01/01 08:00 | 合成保管人 |\n| 合成設備 C | 未使用 | — | 合成保管人 |\n| 合成設備 D | 使用中 | 無法確認 | 合成保管人 |\n\n查核時間：2026/12/09 16:00（Asia/Taipei） · 資料來源：CSIT 即時狀態。':kind==='empty'?'模型一般知識，未經KM文件驗證。這是合成公開技術回答。':kind==='bad'?'合成距離13 m。[S1]':'Chariot操作先確認介面連線。[S1] 選擇 TCP，設定60秒與10條串流。[S3] 執行前再確認連線。[S2]',citations:['live','empty'].includes(kind)?[]:cites,extension:{related:'DUPLICATE_TOPIC_SENTINEL',general:'DUPLICATE_GENERAL_SENTINEL',followups:kind==='empty'||kind==='live'?[]:['如何確認連線？','如何設定參數？','有哪些注意事項？','不應出現的第四問？']},query_plan:{strategy:kind==='live'?'live_business':'enterprise_knowledge',tools:kind==='live'?['equipment_search','equipment_status']:['qdrant']},trace:[{tool:'search_documents'}],tool_results:[],evidence_summary:{answer_kind:kind==='empty'?'general_knowledge':'ai_synthesis'},budget:{model_attempts:1,max_model_attempts:2},llm:{label:'合成測試模型'},generation_status:'completed',time_context:t,grounding:{status:kind==='bad'?'insufficient':kind==='empty'?'model_general_knowledge':'source_referenced',summary:{claims:3,claims_cited:kind==='empty'?0:3,claims_general_knowledge:kind==='empty'?3:0},flagged:kind==='bad'?[{kind:'value_not_found',value:'13 m'}]:[]}});
let browser,page,value,mode='sources',sourceDenied=false;const calls=[],errors=[],failed=[],consoleErrors=[],assets=[];
(async()=>{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});const context=await browser.newContext({timezoneId:'America/Los_Angeles',viewport:{width:1440,height:1000}});
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return route.fulfill({body:''});assert.equal(u.hostname,'km-core.example.test');
  if(u.pathname.startsWith('/api/')){
   calls.push({path:u.pathname,method:req.method()});let data={};
   if(u.pathname==='/api/auth/me')data={user_id:'synthetic',instance_id:'da40',role:'user',permissions:{zones:zoneIds,all_documents:true,equipment_mode:'full',maintenance:false,user_class:'csit_internal'}};
   else if(u.pathname==='/api/llm/profiles')data={profiles:[{id:'auto',label:'自動（預設）',available:true}],default:'auto'};
   else if(u.pathname.endsWith('/files/config')||u.pathname==='/api/export/config')data={enabled:false};
   else if(u.pathname.endsWith('/feedback'))data={ok:true};
   else if(u.pathname.endsWith('/agent-feedback/options'))data={reasons:[{key:'wrong',label:'內容有誤'}]};
   else if(u.pathname.startsWith('/api/knowledge/sources/')&&sourceDenied)return route.fulfill({status:403,json:{detail:'KM_SOURCE_ACCESS_DENIED'}});
   else if(u.pathname.startsWith('/api/knowledge/sources/'))data={document:{title:'操作指南.pdf',source_label:'合成設備附件',publisher:'合成來源',revision_id:'doc1:v1',detail_url:'/api/knowledge/fixture/detail',chunks_url:'/api/knowledge/fixture/chunks',download_url:'/api/knowledge/fixture/download'}};
   else if(u.pathname==='/api/knowledge/fixture/detail')data={versions:[{version_label:'v1',analysis_eligible:true}]};
   else if(u.pathname==='/api/knowledge/fixture/chunks')data={chunks:[{location_label:'第 2 頁 · 第 1 段',content:'合成操作原文：確認介面連線。'}]};
   else if(req.method()==='DELETE'&&u.pathname.includes('/conversations/'))data={closed:true};
   else if(u.pathname.endsWith('/config'))data={};
   else if(u.pathname.endsWith('/feed'))data={digest:null,updates:{events:[],recent:[]}};
   else if(u.pathname.endsWith('/agent')&&req.method()==='POST'){value=fixture(req.postDataJSON().question,mode);data={task_id:'fixture-task',status:'submitted',stream:false,feedback:false};}
   else if(u.pathname.endsWith('/agent/fixture-task'))data=value;
   else throw Error('Unexpected API '+u.pathname);
   return route.fulfill({json:data});
  }
  const relative='.'+(u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname),base=deployed?controlled:root;let f=path.resolve(base,relative);assert(f.startsWith(base+path.sep));if(!fs.existsSync(f)&&!deployed)f=path.resolve(controlled,relative);assert(fs.existsSync(f),'Missing '+u.pathname);
  const raw=fs.readFileSync(f);assets.push({path:u.pathname,sha256:crypto.createHash('sha256').update(raw).digest('hex')});return route.fulfill({body:raw,contentType:{'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml'}[path.extname(f)]||'application/octet-stream'});
 });
 page=await context.newPage();page.setDefaultTimeout(10000);page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failed.push({path:new URL(r.url()).pathname,error:r.failure()?.errorText}));page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text());});
 const shot=async name=>{await page.evaluate(()=>{if(!document.getElementById('fixture-mark')){const e=document.createElement('div');e.id='fixture-mark';e.textContent='合成 API 操作，非真實登入驗收';e.style.cssText='position:fixed;bottom:8px;right:8px;background:#123a43;color:white;padding:8px;z-index:99999';document.body.append(e);}});await page.screenshot({path:path.join(out,name+'.png'),fullPage:true});};
 const ask=async(q,kind)=>{mode=kind;await page.locator('#agent-new').click();await page.locator('#agent-question').fill(q);await page.locator('#agent-submit').click();await page.locator('[aria-label="詳細資訊"]').waitFor();assert(!(await page.locator('#conversation').innerText()).includes('所有句子都有依據'));};
 for(const z of [...zoneIds,'cpe','smallcell']){
  await page.goto('https://km-core.example.test'+(z==='wifi'?'/wifi8/':'/zones/'+z+'/')+'#/ai');await page.locator('#agent-question').waitFor();await ask('Chariot操作流程及測試參數','sources');
  assert.equal(await page.locator('.qa-references button').count(),2);assert.equal(await page.locator('.qa-extension button').count(),3);assert.equal(await page.locator('.qa-citation').count(),3);
  const details=page.locator('details[aria-label="詳細資訊"]').last();assert.equal(await details.getAttribute('open'),null);
  assert(!await page.getByText('DUPLICATE_TOPIC_SENTINEL',{exact:false}).count());assert(!await page.getByText('DUPLICATE_GENERAL_SENTINEL',{exact:false}).count());assert(!await page.locator('.citation-list').count());
  assert.equal(await page.locator('.qa-feedback button[aria-label="有幫助"]').count(),1);
  if(z==='wifi'){
   await shot('01-compact-answer');await page.locator('.qa-tags button').first().click();await page.getByText('[S2] 第 3 頁 · 第 2 段',{exact:true}).waitFor();await shot('02-cited-locations');
   await page.locator('#document-dialog [data-km-source]').first().click();await page.getByText('合成操作原文：確認介面連線。',{exact:true}).waitFor();assert.equal(await page.getByRole('link',{name:'取得原始文件'}).getAttribute('href'),'/api/knowledge/fixture/download');await shot('03-revalidated-source');await page.getByRole('button',{name:'關閉文件詳情'}).click();
   await page.locator('.qa-citation').first().click();await page.getByText('[S1] 第 2 頁 · 第 1 段',{exact:true}).waitFor();await page.getByRole('button',{name:'關閉文件詳情'}).click();
   sourceDenied=true;await page.locator('.qa-tags button').first().click();await page.locator('#document-dialog [data-km-source]').first().click();await page.getByText('目前無法讀取這份來源，可能已移除或不在您的授權範圍。',{exact:false}).waitFor();assert.equal(await page.getByRole('link',{name:'取得原始文件'}).count(),0);await page.getByRole('button',{name:'關閉文件詳情'}).click();sourceDenied=false;
   const extensionPost=page.waitForRequest(r=>r.method()==='POST'&&r.url().endsWith('/agent'));await page.locator('.qa-extension button').first().click();assert.equal((await extensionPost).postDataJSON().question,'如何確認連線？');await page.waitForFunction(()=>!document.querySelector('#agent-submit').disabled);assert.equal(await page.locator('#agent-question').inputValue(),'');
   await page.getByRole('button',{name:'有幫助',exact:true}).click();await page.getByText('已記錄，謝謝回饋',{exact:true}).waitFor();
   await page.getByRole('button',{name:'沒幫助',exact:true}).click();await page.getByLabel('內容有誤').check();await page.getByRole('textbox',{name:'補充說明'}).fill('合成測試回饋');await page.getByRole('button',{name:'送出回饋'}).click();await page.getByText('已記錄，謝謝你的說明',{exact:true}).waitFor();
   await details.locator('summary').first().click();assert((await details.innerText()).includes('模型呼叫 1 / 2'));assert((await details.innerText()).includes('2026/12/09 11:00'));assert(!(await details.innerText()).includes('T03:00'));await shot('04-details');
   await page.reload();await page.locator('.qa-references').waitFor();assert.equal(await page.locator('.qa-tags button').count(),2);assert.equal(await page.locator('details[aria-label="詳細資訊"]').getAttribute('open'),null);
  }
 }
 await page.goto('https://km-core.example.test/zones/equipment/#/ai');await page.locator('#agent-question').waitFor();
 await ask('合成多設備目前使用狀態','live');assert.equal(await page.locator('#conversation table tbody tr').count(),4);assert.equal(await page.locator('.qa-references').count(),0);await shot('05-multi-equipment');
 await ask('合成距離引用異常','bad');await page.locator('.qa-warning').waitFor();assert((await page.locator('.qa-warning').innerText()).includes('仍需核對'));await shot('06-evidence-warning');
 await ask('一般技術問題','empty');assert.equal(await page.locator('.qa-references').count(),0);assert.equal(await page.locator('.qa-extension').count(),0);assert.equal(await page.locator('.qa-warning').count(),0);await shot('07-no-references');
 await page.setViewportSize({width:390,height:844});await ask('Chariot操作流程','sources');assert(await page.locator('.qa-tags').evaluate(e=>e.scrollWidth<=e.clientWidth));await shot('08-mobile');
 assert.deepStrictEqual(errors,[]);assert.deepStrictEqual(failed,[]);assert.equal(consoleErrors.length,1);assert(consoleErrors[0].includes('403'));
 fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify({status:'PASS_SYNTHETIC_UI',zones:zoneIds,legacy_aliases:['cpe','smallcell'],checks:['nine zones and two aliases use compact answer renderer','two original filenames deduplicated across three citations','three followups without duplicate topic or general lists','inline and file-tag dialogs expose pages and versions','original source read/download keeps existing ACL routes; denial clears links','up and down feedback','diagnostics collapsed by default; attempt counts and Taipei timestamps','restored answers use the same panels','multi-equipment table with overdue, unused and unknown end time','real evidence warnings remain visible','no references or followups when unused','mobile wrapping and America/Los_Angeles browser timezone'],calls,assets,page_errors:errors,failed_requests:failed,console_errors:consoleErrors,real_model_calls:0},null,2),{mode:0o600});console.log('PASS: nine zones, compact answers, source clicks, feedback and restore');await browser.close();
})().catch(async e=>{console.error(e.stack);console.error(JSON.stringify({url:page?.url(),errors,failed,consoleErrors}));if(page)await page.screenshot({path:path.join(out,'failure.png'),fullPage:true});if(browser)await browser.close();process.exitCode=1;});
