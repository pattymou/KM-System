// Actual zone-page interactions with clearly labeled synthetic API responses.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert'),crypto=require('crypto');
const root=path.resolve(__dirname,'../../frontend'),controlled=process.env.KM_CONTROLLED_STATIC_ROOT,out=process.env.KM_BROWSER_EVIDENCE_DIR,deployed=process.env.KM_USE_DEPLOYED_STATIC==='1';
if(!out||!controlled)throw Error('Private evidence and controlled static root required');fs.mkdirSync(out,{recursive:true,mode:0o700});
const zoneIds=['wifi','mobile','broadband','csit','cert','integrations','equipment','lab','admin'];
const t={timezone:'Asia/Taipei',now:'2026-12-09T11:00:00+08:00',date_start:'2026-12-10',query_started_at:'2026-12-09T03:00:00Z',query_finished_at:'2026-12-09T03:00:01Z'};
const fixture=(q,kind='general')=>({task_id:'fixture-task',status:'completed',answer_main:kind==='live'?'KM 尚未接入設備／環境的預約時段查詢 API。已解析日期：2026-12-10。':kind==='time'?'依系統時間，明天是2026-12-10。':kind==='legacy'?'合成無引用斷言。':'模型一般知識，未經KM文件驗證。\n\n這是合成公開技術回答，不代表內部知識。',citations:[],extension:{followups:[]},query_plan:{strategy:kind==='live'?'live_business':kind==='time'?'system_time':'public_technical',tools:kind==='live'?[]:kind==='time'?['system_time']:['qdrant','general_knowledge']},tool_results:kind==='general'?[{tool:'qdrant',status:'completed'},{tool:'general_knowledge',status:'completed'}]:[],evidence_summary:{answer_kind:kind==='general'?'general_knowledge':'status'},budget:{model_attempts:kind==='general'?2:0,max_model_attempts:2},generation_status:kind==='general'?'completed':'not_requested',time_context:t,retrieval:kind==='general'?[{status:'below_relevance'}]:[],grounding:kind==='legacy'?{summary:{claims:1,claims_cited:0},flagged:[]}:{status:kind==='live'?'not_applicable':kind==='time'?'system_time':'model_general_knowledge',summary:{claims:kind==='live'?0:1,claims_cited:0,claims_tool_data:kind==='time'?1:0,claims_general_knowledge:kind==='general'?1:0},flagged:[]}});
let browser,page,value,mode='general';const calls=[],errors=[],failed=[],consoleErrors=[],assets=[];
(async()=>{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});const context=await browser.newContext({viewport:{width:1440,height:1000}});
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return route.fulfill({body:''});assert.equal(u.hostname,'km-core.example.test');
  if(u.pathname.startsWith('/api/')){
   calls.push({path:u.pathname,method:req.method()});let data={};
   if(u.pathname==='/api/auth/me')data={user_id:'synthetic',instance_id:'da40',role:'user',permissions:{zones:zoneIds,all_documents:true,equipment_mode:'full',maintenance:false,user_class:'csit_internal'}};
   else if(u.pathname==='/api/llm/profiles')data={profiles:[{id:'auto',label:'自動（預設）',available:true}],default:'auto'};
   else if(u.pathname.endsWith('/files/config')||u.pathname.endsWith('/feedback/config')||u.pathname==='/api/export/config')data={enabled:false};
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
 const ask=async(q,kind)=>{mode=kind;await page.locator('#agent-new').click();await page.locator('#agent-question').fill(q);await page.locator('#agent-submit').click();await page.locator('[aria-label="依據檢核"]').waitFor();assert(!(await page.locator('#conversation').innerText()).includes('所有句子都有依據'));};
 for(const z of [...zoneIds,'cpe','smallcell']){await page.goto('https://km-core.example.test'+(z==='wifi'?'/wifi8/':'/zones/'+z+'/')+'#/ai');await page.locator('#agent-question').waitFor();await ask('WiFi 7 MLO有哪些運作模式','general');await page.getByText('模型一般知識，未經KM文件驗證',{exact:true}).last().waitFor();const d=page.locator('details[aria-label="查詢策略與證據"]').last();assert.equal(await d.getAttribute('open'),null);if(z==='wifi'){await d.locator('summary').click();assert((await d.innerText()).includes('模型呼叫 2 / 2'));await shot('01-general-knowledge');}}
 await ask('LOS環境明天下午是否被預約','live');await page.getByText('狀態提示，不適用事實依據檢核',{exact:true}).waitFor();await shot('02-unavailable-live');
 await ask('明天是幾月幾號','time');await page.getByText('系統時間，無須文件引用',{exact:true}).waitFor();await shot('03-system-time');
 await ask('舊版0/1檢核結果','legacy');await page.getByText('證據不足，未通過依據檢核',{exact:true}).waitFor();assert((await page.locator('#conversation').innerText()).includes('0/1'));await shot('04-legacy-zero-of-one');
 assert.deepStrictEqual(errors,[]);assert.deepStrictEqual(failed,[]);assert.deepStrictEqual(consoleErrors,[]);
 fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify({status:'PASS_SYNTHETIC_UI',zones:zoneIds,legacy_aliases:['cpe','smallcell'],checks:['nine actual zone pages submit and render','general knowledge never grounded as KM documents','diagnostics collapsed by default','actual attempt count rendered','unavailable booking and known date','system time needs no document citation','legacy 0/1 empty flags never passes'],calls,assets,page_errors:errors,failed_requests:failed,console_errors:consoleErrors,real_model_calls:0},null,2),{mode:0o600});console.log('PASS: nine zones and four shared evidence flows');await browser.close();
})().catch(async e=>{console.error(e.stack);console.error(JSON.stringify({url:page?.url(),errors,failed,consoleErrors}));if(page)await page.screenshot({path:path.join(out,'failure.png'),fullPage:true});if(browser)await browser.close();process.exitCode=1;});
