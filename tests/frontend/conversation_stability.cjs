// Browser interactions over actual generated assets; API identities/data are synthetic.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../../frontend'),controlled=process.env.KM_CONTROLLED_STATIC_ROOT,out=process.env.KM_BROWSER_EVIDENCE_DIR;
if(!out||!controlled)throw Error('private evidence/static roots required');fs.mkdirSync(out,{recursive:true,mode:0o700});
let browser,page;
(async()=>{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});const context=await browser.newContext();page=await context.newPage();
 let account='A',auth=200,feedStatus=200,drop=false,complete=false,version=false,receiptsExpired=false;const tasks=new Map(),requests=[],errors=[],failed=[],consoleErrors=[];
 const zones=['wifi','mobile','broadband','csit','cert','integrations','equipment','lab','admin'];
 page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failed.push({path:new URL(r.url()).pathname,error:r.failure()?.errorText}));page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text());});
 await context.addInitScript(()=>{window.__background=[];const native=setInterval;window.setInterval=(fn,ms,...args)=>{if(ms>=300000){window.__background.push(fn);return 0;}return native(fn,ms,...args);};});
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());if(u.hostname==='fonts.googleapis.com'||u.hostname==='fonts.gstatic.com')return route.fulfill({body:''});assert.equal(u.hostname,'km-qa.example.test');
  let data={};const status=(code,detail)=>route.fulfill({status:code,json:{detail}});
  if(u.pathname==='/_control/api/auth/me')return route.fulfill({json:{entry_instance:'da40',instances:[{instance_id:'da40'}]}});
  if(u.pathname==='/_control/api/auth/select-instance'){auth=200;return route.fulfill({json:{redirect_url:'https://km-qa.example.test/da40/api/auth/callback?return_to='+encodeURIComponent(u.searchParams.get('return_to'))}});}
  if(u.pathname==='/da40/api/auth/callback')return route.fulfill({contentType:'text/html',body:'<script>location.replace('+JSON.stringify(u.searchParams.get('return_to'))+')</script>'});
  if(u.pathname.startsWith('/api/')){
   requests.push({path:u.pathname,method:req.method()});
   if(u.pathname==='/api/auth/me')return auth===200?route.fulfill({json:{user_id:'synthetic-'+account,instance_id:'da40',conversation_scope:'synthetic-scope-'+account,role:'user',permissions:{zones,user_class:'csit_internal',all_documents:true,equipment_mode:'full'}}}):status(auth,auth===403?'KM_CENTRAL_AUTHORIZATION_DENIED':'KM_SESSION_EXPIRED');
   if(auth!==200)return status(auth,auth===403?'KM_CENTRAL_AUTHORIZATION_DENIED':'KM_SESSION_EXPIRED');
   if(u.pathname==='/api/llm/profiles')data={profiles:[{id:'auto',label:'自動',available:true}],default:'auto'};
   else if(u.pathname.endsWith('/files/config')||u.pathname==='/api/export/config')data={enabled:false};
   else if(u.pathname.endsWith('/config'))data={};
   else if(u.pathname.endsWith('/feed')){if(feedStatus!==200)return status(feedStatus,'KM_SOURCE_ACCESS_DENIED');data={digest:null,updates:{events:[],recent:[]}};}
   else if(req.method()==='GET'&&u.pathname.includes('/conversations/')&&u.pathname.includes('/requests/')){const task=tasks.get(u.pathname.split('/').pop());if(receiptsExpired||!task||task.account!==account)return status(404,'request not found');data={task_id:task.id,status:'submitted',reused:true};}
   else if(req.method()==='DELETE'&&u.pathname.includes('/conversations/'))data={closed:true};
   else if(req.method()==='POST'&&u.pathname.endsWith('/agent')){
    const body=req.postDataJSON();if(!tasks.has(body.request_id))tasks.set(body.request_id,{id:crypto.randomUUID(),body,account});
    const task=tasks.get(body.request_id);if(drop){drop=false;return route.abort('connectionreset');}
    data={task_id:task.id,status:'submitted',stream:true};
   }else if(/\/agent\/[0-9a-f-]{36}$/.test(u.pathname)){
    const task=[...tasks.values()].find(t=>u.pathname.endsWith(t.id));if(!task||task.account!==account)return status(404,'task not found');
    data=complete?{task_id:task.id,status:'completed',question:task.body.question,conversation_id:task.body.conversation_id,answer_main:'PRIVATE_ANSWER_'+task.account+' ANSWER_FOR_'+task.body.question+'：合成 TCP 60 秒、10 條串流。 [S1]',citations:[],grounding:{status:'source_referenced',summary:{claims:1,claims_cited:1},flagged:[]}}:{task_id:task.id,status:'pending',phase:'分析'};
   }else throw Error('Unexpected API '+req.method()+' '+u.pathname);
   return route.fulfill({json:data});
  }
  let f=path.resolve(root,'.'+(u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname));if(!fs.existsSync(f))f=path.resolve(controlled,'.'+u.pathname);
  assert(fs.existsSync(f),'Missing '+u.pathname);let raw=fs.readFileSync(f);
  if(version&&!req.isNavigationRequest()&&u.pathname.endsWith('/'))raw=Buffer.from(raw.toString().replace(/zone\.[a-f0-9]{12}\.js/,'zone.000000000000.js'));
  return route.fulfill({body:raw,contentType:{'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml'}[path.extname(f)]||'application/octet-stream'});
 });
 const go=async zone=>{await page.goto('https://km-qa.example.test/zones/'+zone+'/#/ai');await page.locator('#agent-question').waitFor();};
 const ask=async text=>{await page.locator('#agent-question').fill(text);await page.locator('#agent-submit').click();};
 const storage=()=>page.evaluate(()=>JSON.stringify(sessionStorage));
 await go('equipment');drop=true;await ask('合成慢查詢一');await page.getByText('Failed to fetch',{exact:false}).waitFor();assert.equal(tasks.size,1);assert((await storage()).includes('合成慢查詢一'));
 await page.reload();await page.locator('#agent-question').waitFor();await page.locator('#agent-wait').waitFor();assert.equal(tasks.size,1);
 await page.evaluate(()=>window.__input=document.querySelector('#agent-question'));
 version=true;await page.evaluate(async()=>{for(const fn of window.__background)await fn();});await page.locator('#update-banner').waitFor();assert(await page.evaluate(()=>window.__input===document.querySelector('#agent-question')));assert(page.url().includes('/equipment/'));
 feedStatus=401;await page.evaluate(async()=>{for(const fn of window.__background)await fn();});assert(page.url().includes('/equipment/'));assert((await page.locator('#conversation').innerText()).includes('合成慢查詢一'));feedStatus=200;
 auth=401;const renewed=page.waitForResponse(r=>r.url().includes('/auth/select-instance'));await page.evaluate(async()=>{for(const fn of window.__background)await fn();}).catch(()=>{});await renewed;await page.waitForURL(/\/zones\/equipment\/#\/ai/);await page.locator('#agent-question').waitFor();assert.equal(tasks.size,1);
 complete=true;await page.getByText('PRIVATE_ANSWER_A',{exact:false}).waitFor();assert(!(await storage()).includes('PRIVATE_ANSWER'));await page.screenshot({path:path.join(out,'01-recovered.png'),fullPage:true});
 await go('mobile');assert(!(await page.locator('#conversation').innerText()).includes('PRIVATE_ANSWER_A'));await go('equipment');await page.getByText('PRIVATE_ANSWER_A',{exact:false}).waitFor();assert.equal(tasks.size,1);
 for(let i=0;i<9;i++){await ask('合成追加問題'+i);await page.getByText('ANSWER_FOR_合成追加問題'+i,{exact:false}).last().waitFor();}
 await page.evaluate(()=>window.dispatchEvent(new HashChangeEvent('hashchange')));await page.locator('#agent-question').waitFor();assert(!(await page.locator('#conversation .message.assistant').allTextContents()).join(' ').includes('ANSWER_FOR_合成慢查詢一'));
 await page.locator('#agent-new').click();complete=false;await ask('合成稍後完成舊任務');await page.locator('#agent-wait').waitFor();await page.locator('#agent-new').click();complete=true;await page.waitForTimeout(1200);assert(!(await page.locator('#conversation').innerText()).includes('PRIVATE_ANSWER'));assert((await page.locator('#conversation').innerText()).includes('已開始新對話'));
 await ask('合成撤權前問題');await page.getByText('PRIVATE_ANSWER_A',{exact:false}).waitFor();auth=403;feedStatus=401;await page.evaluate(async()=>{for(const fn of window.__background)await fn();});assert(!(await page.locator('#conversation').innerText()).includes('PRIVATE_ANSWER'));assert(!(await storage()).includes('合成撤權前問題'));
 auth=200;feedStatus=200;account='B';await page.reload();await page.locator('#agent-question').waitFor();assert(!(await page.locator('#conversation').innerText()).includes('PRIVATE_ANSWER_A'));assert(!(await storage()).includes('合成慢查詢一'));
 drop=true;await ask('合成已到期請求');await page.getByText('Failed to fetch',{exact:false}).waitFor();const beforeExpired=tasks.size;receiptsExpired=true;await page.reload();await page.getByText('任務參照不存在或已到期',{exact:false}).waitFor();assert.equal(tasks.size,beforeExpired);
 await page.screenshot({path:path.join(out,'02-account-isolation.png'),fullPage:true});
 fs.writeFileSync(path.join(out,'network-review.json'),JSON.stringify({failed,errors,consoleErrors},null,2));
 assert.deepStrictEqual(errors,[]);const faults=failed.filter(r=>!r.error.includes('ERR_ABORTED'));assert.equal(faults.length,2);assert(faults[0].error.includes('CONNECTION_RESET'));
 fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify({status:'PASS_SYNTHETIC_UI',checks:['pre-submit persistence and lost-response idempotent recovery','reload pending task without new LLM','background version/feed preserve active DOM','source-only 401 does not log out','expired session returns same zone/tab and task','zone conversations isolated','new conversation rejects late result','revocation clears content and storage','account switch cannot restore another account','no answer or evidence in sessionStorage'],page_errors:errors,expected_failed_requests:failed,console_errors:consoleErrors,unique_tasks:tasks.size,requests},null,2),{mode:0o600});await browser.close();console.log('PASS: conversation lifecycle and auth isolation');
})().catch(async e=>{console.error(e.stack);if(page){await page.screenshot({path:path.join(out,'failure.png'),fullPage:true});fs.writeFileSync(path.join(out,'failure.json'),JSON.stringify({url:page.url(),body:await page.locator('body').innerText()},null,2));}await browser?.close();process.exitCode=1;});
