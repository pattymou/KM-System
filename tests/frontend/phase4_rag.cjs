// New RAG evidence and restoration interactions; API fixtures, not a real AI answer.
const {chromium}=require('playwright');const fs=require('fs'),path=require('path'),assert=require('assert');
const out=process.env.KM_BROWSER_EVIDENCE_DIR;if(!out)throw Error('private output directory required');fs.mkdirSync(out,{recursive:true,mode:0o700});
const source=fs.readFileSync(path.resolve(__dirname,'../../frontend/zones/src/knowledge-browser.js'),'utf8');
const value={citation_warnings:['無法驗證引用 S999'],query_plan:{strategy:'bounded_multi_source',tools:['qdrant','neo4j','timescale','metadata']},evidence_summary:{document_facts:2,database_calculations:1,graph_associations:1,metadata_records:1,compiled_chunks_reused:2,previous_result_reused:true,answer_kind:'ai_synthesis'},budget:{model_attempts:2,max_model_attempts:2},citations:[{ref:'S1',source_reference:{document_id:'source-a',version:2,source_type:'VendorFile'},location_label:'頁碼未知'}]};
let browser;
(async()=>{
 browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,args:['--no-sandbox']});const page=await browser.newPage({viewport:{width:1100,height:900}}),errors=[],failed=[],consoleErrors=[];
 page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text())});
 page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failed.push(r.url()));
 await page.route('https://component.example.test/**',async route=>{
  const u=new URL(route.request().url());
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><button id="show">顯示分析依據</button><button id="restore">還原對話</button><main></main><script src="/component.js"></script><script>show.onclick=()=>document.querySelector("main").innerHTML=KMKnowledgeBrowser.answerEvidence(window.result);restore.onclick=async()=>{const turns=await KMKnowledgeBrowser.restoreConversation([{role:"assistant",task_id:"ok",content:"TAMPERED_CLIENT"},{role:"assistant",task_id:"revoked",content:"REVOKED_OLD_CONTENT"},{role:"assistant",content:"UNVERIFIED_OLD_CONTENT"}],async id=>{const r=await fetch("/task/"+id);if(!r.ok)throw Error("revoked");return r.json()});document.querySelector("main").textContent=turns.map(t=>t.content).join("\\n")}</script>'});
  if(u.pathname==='/component.js')return route.fulfill({contentType:'application/javascript',body:source});
  if(u.pathname==='/task/ok')return route.fulfill({contentType:'application/json',body:JSON.stringify({status:'completed',answer_main:'已由伺服器重新驗證的回答'})});
  if(u.pathname==='/task/revoked')return route.fulfill({status:403,contentType:'application/json',body:'{}'});
  if(u.pathname.startsWith('/api/knowledge/sources/')) return route.fulfill({contentType:'application/json',body:JSON.stringify({document:{title:'可追溯來源',source_label:'CSIT 技術文件',revision_id:'source-a:v2',detail_url:'/api/source/detail',chunks_url:'/api/source/chunks',download_url:'/api/source/download'}})});
  if(u.pathname==='/api/source/detail')return route.fulfill({contentType:'application/json',body:'{"versions":[]}'});
  if(u.pathname==='/api/source/chunks')return route.fulfill({contentType:'application/json',body:'{"chunks":[{"location_label":"頁碼未知","content":"ORIGINAL AUTHORIZED SOURCE"}]}'});
  throw Error('unexpected '+u.pathname);
 });
 await page.goto('https://component.example.test/');await page.evaluate(v=>window.result=v,value);
 await page.getByRole('button',{name:'顯示分析依據'}).click();
 await page.locator('details[aria-label="查詢策略與證據"]').waitFor();assert.equal(await page.locator('details[aria-label="查詢策略與證據"]').getAttribute('open'),null);await page.locator('details[aria-label="查詢策略與證據"] > summary').click();
 const text=await page.locator('main').innerText();assert(text.includes('資料庫計算 1'));assert(text.includes('來源圖譜'));assert(text.includes('v2'));assert(text.includes('頁碼未知'));assert(text.includes('模型呼叫 2 / 2'));
 await page.screenshot({path:path.join(out,'query-evidence.png'),fullPage:true});
 await page.getByRole('button',{name:'開啟原文'}).click();await page.getByText('ORIGINAL AUTHORIZED SOURCE',{exact:true}).waitFor();assert.equal(await page.getByRole('link',{name:'取得原始文件'}).count(),1);await page.getByRole('button',{name:'關閉文件詳情'}).click();
 await page.getByRole('button',{name:'還原對話'}).click();await page.getByText('已由伺服器重新驗證的回答',{exact:false}).waitFor();
 const restored=await page.locator('main').innerText();assert(!/TAMPERED|REVOKED_OLD|UNVERIFIED_OLD/.test(restored));assert(restored.includes('來源權限、版本或快取已失效'));assert(restored.includes('舊回答缺少可驗證來源'));
 await page.screenshot({path:path.join(out,'restored-source-check.png'),fullPage:true});assert.deepEqual(errors,[]);assert.deepEqual(failed,[]);assert(consoleErrors.every(x=>x.includes('403')));assert(text.includes('無法驗證引用 S999'));
 const result={status:'PASS',scope:'new component interactions with explicit API fixtures',checks:['Chinese query strategy','typed evidence counts','source version and unknown page','model attempt limit','server restored answer','revoked answer suppressed','missing lineage suppressed','versioned citation opens original source'],page_errors:errors,failed_requests:failed,expected_negative_console:consoleErrors,real_model_calls:0};
 fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify(result,null,2),{mode:0o600});console.log('PASS: 8 RAG UI contract checks, no real model');await browser.close();
})().catch(async e=>{console.error(e.stack);if(browser)await browser.close();process.exitCode=1;});
