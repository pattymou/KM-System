// Focused engineer interactions with explicit API fixtures, never a real AI result.
const fs=require('fs'),path=require('path'),assert=require('assert');
const {chromium}=require('playwright');
const source=fs.readFileSync(path.join(__dirname,'../../frontend/zones/src/knowledge-browser.js'),'utf8');
const out=process.env.KM_BROWSER_EVIDENCE_DIR;assert(out);fs.mkdirSync(out,{recursive:true,mode:0o700});
const ref={document_id:'fixture-source',version:2,source_type:'TestReport'};
const reports=['A','B'].map((id,i)=>({test_run_id:id,product_id:'product-1',dut_model:'Model 1',firmware_version:'v1',test_date:`2026-01-0${i+1}`,report_type:'labeled_pdf',overall_result:i?'Fail':'Pass',source_reference:ref,conditions:[{name:'temperature',value:25}],criteria:[{criteria_value:80,criteria_unit:'Mbps'}],results:[]}));
const value={reports,identity_rule:'來源精確產品 ID；相似名稱不合併。',comparison:{runs:reports,comparability:{comparable:false,note:'只列數值差異，不排名',reasons:['測試條件不同']},diffs:[{id:'D1',label:'Speed',unit:'Mbps',per_run:[{value:100,delta:null,assessment:'baseline'},{value:80,delta:-20,assessment:'changed'}]}],counts:{coverage_gaps:0}},trends:[{product_id:'product-1',firmware_version:'v1',test_case:'Speed',metric:'throughput',unit:'Mbps',comparable:true,distribution:{samples:2,min:80,max:100,median:90},undated_samples:0,points:[{date:'2026-01-01',value:100,run_id:'A',source_reference:ref},{date:'2026-01-02',value:80,run_id:'B',source_reference:ref}],dated_points:[{date:'2026-01-01',value:100,run_id:'A'},{date:'2026-01-02',value:80,run_id:'B'}],trend:{delta:-20,assessment:'regression',note:'最早與最新原始樣本描述，不代表因果'}}],cases:[{document:{title:'原文案例',source_label:'CSIT 技術文件',detail_url:'/api/case/detail',chunks_url:'/api/case/chunks'},association:'主題相似候選（未確認設備關聯）',cause_status:'因果待驗證',observations:[{kind:'solution',evidence:{quote:'原文記載檢查連接線',location:{page:2}}}]}],equipment_aggregates:[{apparatus_id:'equipment-a',status:'ok',analyses:[{result:{overview:'既有設備彙整',technicalSpecifications:[],testCapabilities:[],limitations:['原文限制'],evidence:[]}}]}],graph_status:'ok',graph_evidence:[],validation_strategy:[{priority:'優先',recommendation:'重現失敗測項',basis:'Speed Fail',run_ids:['B'],applicability:'僅適用原條件，沿 CSIT 流程'}],note:'fixture engineering data'};
let browser;
(async()=>{
 browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,args:['--no-sandbox']});const page=await browser.newPage({viewport:{width:1100,height:850}});
 const errors=[],failed=[],consoleErrors=[];let revoked=false,posts=0,models=0;
 page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failed.push(r.url()));page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text())});
 await page.route('https://engineering.example.test/**',async route=>{
  const u=new URL(route.request().url());
  const send=data=>route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><button data-km-engineering>工程分析</button><main></main><script src="/component.js"></script>'});
  if(u.pathname==='/component.js')return route.fulfill({contentType:'application/javascript',body:source});
  if(u.pathname==='/api/rca/v1/runs')return send({runs:reports});
  if(u.pathname==='/api/rca/v1/engineering'){
   if(revoked)return route.fulfill({status:403,contentType:'application/json',body:'{"detail":"來源權限已撤銷"}'});
   if(route.request().method()==='POST'){posts++;assert.deepEqual(route.request().postDataJSON().run_ids,['A','B']);}else assert.equal(u.searchParams.get('product_id'),'product-1');
   return send(value);
  }
  if(u.pathname==='/api/rca/v1/analyze'){models++;return send({task_id:'server-task'});}
  if(u.pathname==='/api/rca/v1/analyze/server-task')return send({status:'done',rca:{status:'ok',analysis:{summary:'fixture 模型假設，非實際模型回答'}},pack:{evidence:{D1:{value:80}}},text_evidence:{T1:{text:'引用原文',document:{title:'案例原文',detail_url:'/api/case/detail',chunks_url:'/api/case/chunks'}}}});
  if(u.pathname.startsWith('/api/knowledge/sources/'))return send({document:{title:'測試報告原文',detail_url:'/api/case/detail',chunks_url:'/api/case/chunks'}});
  if(u.pathname==='/api/case/detail')return send({versions:[]});
  if(u.pathname==='/api/case/chunks')return send({chunks:[{content:'AUTHORIZED ORIGINAL QUOTE',location_label:'第 2 頁'}]});
  throw Error('unexpected request '+u.pathname);
 });
 await page.goto('https://engineering.example.test/');await page.getByRole('button',{name:'工程分析',exact:true}).click();
 const dialog=page.locator('#document-dialog');await page.getByLabel('選擇 1 至 6 份報告（多選）').selectOption(['A','B']);
 await page.getByLabel('問題／異常').fill('異常現象');await page.getByRole('button',{name:'分析所選報告',exact:true}).click();
 await page.getByText('已整理 2 份可讀報告，未使用生成模型。').waitFor();assert.equal(posts,1);assert.equal(models,0);
 let text=await dialog.innerText();assert(text.includes('只列數值差異，不排名'));assert(text.includes('未確認設備關聯'));assert(text.includes('原文記載檢查連接線'));assert(text.includes('重現失敗測項'));assert(text.includes('原文限制'));assert(text.includes('equipment-a'));
 await page.getByText('product-1 · v1 · Speed · Mbps',{exact:true}).click();await page.getByRole('img',{name:'throughput 測試趨勢'}).waitFor();
 await page.screenshot({path:path.join(out,'engineering-comparison.png'),fullPage:true});
 await page.getByRole('button',{name:'所選產品歷史'}).click();await page.getByText('已整理 2 份可讀報告，未使用生成模型。').waitFor();assert.equal(models,0);
 await page.getByRole('button',{name:'產生 RCA 假設（使用模型）'}).click();await page.getByText('RCA 完成；所有原因均為待驗證假設。').waitFor();assert.equal(models,1);await page.getByText('引用的原文與計算證據',{exact:true}).click();assert.equal(await page.getByRole('button',{name:'開啟引用原文'}).count(),1);
 await page.getByRole('button',{name:'產生 RCA 假設（使用模型）'}).click();await page.getByText('RCA 完成；所有原因均為待驗證假設。').waitFor();assert.equal(models,1);
 revoked=true;await page.getByRole('button',{name:'分析所選報告',exact:true}).click();await page.getByText('來源權限已撤銷',{exact:true}).waitFor();assert.equal(await page.locator('.engineering-output').innerText(),'');
 await page.screenshot({path:path.join(out,'revoked-engineering.png'),fullPage:true});
 await page.getByRole('button',{name:'關閉文件詳情'}).click();revoked=false;await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'工程分析',exact:true}).click();
 await page.getByLabel('選擇 1 至 6 份報告（多選）').selectOption(['A','B']);await page.getByRole('button',{name:'分析所選報告',exact:true}).click();await page.getByText('已整理 2 份可讀報告，未使用生成模型。').waitFor();
 await page.getByRole('button',{name:'開啟原文',exact:true}).first().click();await page.getByText('AUTHORIZED ORIGINAL QUOTE',{exact:true}).waitFor();
 assert.deepEqual(errors,[]);assert.deepEqual(failed,[]);assert(consoleErrors.every(x=>x.includes('403')));
 const result={status:'PASS',checks:10,scope:'explicit fixture UI interactions only; not real AI or cross-system E2E',real_model_calls:0,page_errors:errors,failed_requests:failed};fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify(result,null,2),{mode:0o600});console.log('PASS: 10 engineering UI interactions; no real model calls');await browser.close();
})().catch(async e=>{console.error(e.stack);if(browser)await browser.close();process.exitCode=1;});
