// One candidate image + candidate assets, with browser calls entering the real
// zone API, task/history store, retrieval, agent, routing and citation gates.
const {chromium}=require('playwright'),{spawn}=require('child_process'),readline=require('readline');
const fs=require('fs'),path=require('path'),assert=require('assert');
const out=process.env.KM_BROWSER_EVIDENCE_DIR,controlled=process.env.KM_CONTROLLED_STATIC_ROOT;
const commandFile=process.env.KM_E2E_WORKER_COMMAND,staticRoot=process.env.KM_E2E_STATIC_ROOT||path.resolve(__dirname,'../../frontend');
if(!out||!controlled||!commandFile)throw Error('Private evidence, controlled assets and reviewed worker command required');
fs.mkdirSync(out,{recursive:true,mode:0o700});
const command=JSON.parse(fs.readFileSync(commandFile)),worker=spawn(command[0],command.slice(1),{stdio:['pipe','pipe','pipe']});
worker.stderr.pipe(fs.createWriteStream(path.join(out,'backend-stderr.private.log'),{mode:0o600}));
const pending=new Map();let sequence=0;
readline.createInterface({input:worker.stdout}).on('line',line=>{
 if(!line.startsWith('RPC_RESULT='))return;
 const row=JSON.parse(line.slice(11)),item=pending.get(row.id);if(!item)return;pending.delete(row.id);row.error?item.reject(Error(row.error)):item.resolve(row.result);
});
worker.on('exit',code=>{for(const item of pending.values())item.reject(Error('Backend exited '+code));pending.clear();});
const rpc=value=>new Promise((resolve,reject)=>{const id=++sequence;pending.set(id,{resolve,reject});worker.stdin.write(JSON.stringify({...value,id})+'\n');});
const requests=[],results=[],pageErrors=[],failed=[],consoleErrors=[];let browser,page,info;
(async()=>{
 info=await rpc({command:'init'});browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 const context=await browser.newContext();
 await context.addInitScript(()=>document.addEventListener('DOMContentLoaded',()=>{
  const label=document.createElement('div');label.textContent='受控端到端測試，非真人登入驗收';label.style.cssText='position:fixed;bottom:4px;right:4px;background:#123;color:white;padding:6px;z-index:99999';document.body.append(label);
 }));
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());
  if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return route.fulfill({body:''});
  assert.equal(u.hostname,'km-followup.example.test');
  if(u.pathname.startsWith('/api/')){
   let response;
   if(/\/agent(?:\/|$)/.test(u.pathname)||u.pathname.includes('/conversations/')||u.pathname==='/api/auth/me'||u.pathname.startsWith('/api/knowledge/sources/')||u.pathname.startsWith('/api/e2e/')){
    const body=req.method()==='POST'?req.postDataJSON():undefined;
    response=await rpc({method:req.method(),path:u.pathname+u.search,body});
    requests.push({method:req.method(),path:u.pathname,body,status:response.status});
    if(req.method()==='GET'&&response.body?.status==='completed')results.push(response.body);
   }else if(u.pathname==='/api/llm/profiles')response={status:200,body:{profiles:[{id:'auto',label:'測試預設',available:true}],default:'auto'}};
   else if(u.pathname.endsWith('/files/config')||u.pathname==='/api/export/config')response={status:200,body:{enabled:false}};
   else if(u.pathname.endsWith('/feed'))response={status:200,body:{digest:null,updates:{events:[],recent:[]}}};
   else if(u.pathname.endsWith('/config')||u.pathname.endsWith('/agent-feedback/options'))response={status:200,body:{}};
   else throw Error('Unexpected auxiliary API '+u.pathname);
   return route.fulfill({status:response.status,json:response.body});
  }
  const relative='.'+(u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname);
  let file=path.resolve(staticRoot,relative);assert(file.startsWith(staticRoot+path.sep));if(!fs.existsSync(file))file=path.resolve(controlled,relative);
  assert(file.startsWith(controlled+path.sep)||file.startsWith(staticRoot+path.sep));assert(fs.existsSync(file),'Missing '+u.pathname);
  return route.fulfill({body:fs.readFileSync(file),contentType:{'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml'}[path.extname(file)]||'application/octet-stream'});
 });
 page=await context.newPage();page.setDefaultTimeout(Number(process.env.KM_E2E_RESULT_TIMEOUT||15000));page.on('pageerror',e=>pageErrors.push(e.message));page.on('requestfailed',r=>failed.push({url:r.url(),method:r.method(),error:r.failure()?.errorText}));page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text());});
 const waitResult=async before=>{const deadline=Date.now()+Number(process.env.KM_E2E_RESULT_TIMEOUT||25000);while(results.length<=before&&Date.now()<deadline)await new Promise(r=>setTimeout(r,25));assert(results.length>before,'Actual backend did not return a new result');await page.waitForFunction(()=>!document.querySelector('#agent-submit').disabled);return results.at(-1);};
 const ask=async question=>{const before=results.length;await page.locator('#agent-question').fill(question);await page.locator('#agent-submit').click();return waitResult(before);};
 const valid=value=>{assert.notEqual(value.stop_reason,'zone_guidance');assert(value.citations.length>0);assert.equal(value.grounding.status,'source_referenced');assert.deepEqual(value.citation_warnings,[]);assert.equal((value.grounding.flagged||[]).length,0);};
 await page.goto('https://km-followup.example.test/zones/equipment/#/ai');await page.locator('#agent-question').waitFor();
 for(const doc of info.documents){
  await page.locator('#agent-new').click();
  const first=await ask(doc.question||'請依《'+doc.title+'》設備文件說明用途與注意事項，並提供引用來源。');valid(first);
  const before=results.length,postBefore=requests.filter(r=>r.method==='POST'&&r.path.endsWith('/agent')).at(-1);
  await page.locator('.qa-extension .followup').first().click();const second=await waitResult(before);valid(second);
  const post=requests.filter(r=>r.method==='POST'&&r.path.endsWith('/agent')).at(-1);
  assert.equal(post.body.conversation_id,postBefore.body.conversation_id);assert.notEqual(post.body.request_id,postBefore.body.request_id);
  assert(second.context_summary.turns>0);assert.equal(second.query_plan.zone_scope,'current_document');
  const refs=value=>[...new Set(value.citations.map(c=>JSON.stringify(c.source_reference)))].sort();
  assert.deepEqual(refs(second),refs(first));
  assert(page.url().includes('/zones/equipment/'));
  const manual=await ask('請整理該文件的模擬測量結果並說明其限制');valid(manual);assert.equal(manual.query_plan.zone_scope,'current_document');
  await page.locator('.qa-citation').last().click();await page.locator('#document-dialog [data-km-source]').first().click();
  await page.locator('#document-dialog article.chunk').waitFor();assert((await page.locator('#document-dialog').innerText()).includes(doc.title));
  await page.getByRole('button',{name:'關閉文件詳情'}).click();
  await page.screenshot({path:path.join(out,doc.name+'-complete-chain.png'),fullPage:true});
 }
 const switched=await ask('換個主題，請說明 PON 與 DOCSIS 的工作原理');assert.equal(switched.stop_reason,'zone_guidance');assert.equal(switched.context_summary.turns,0);
 const guidance=page.locator('.message.assistant.markdown').last();assert(!(await guidance.innerText()).includes('%'));assert(!(await guidance.innerText()).includes(']('));
 const link=guidance.locator('.qa-zone-link');assert.equal(await link.count(),1);assert((await link.innerText()).includes('固網'));
 const href=await link.getAttribute('href');assert(href.startsWith('/zones/broadband/?q='));assert(!decodeURIComponent(href).includes(info.documents[0].name));
 await page.screenshot({path:path.join(out,'new-topic-navigation.png'),fullPage:true});await link.click();await page.waitForURL('**/zones/broadband/**');await page.locator('#agent-question').waitFor();await page.waitForLoadState('networkidle');
 await page.goto('https://km-followup.example.test/zones/equipment/#/ai');await page.locator('#agent-question').waitFor();await page.locator('#agent-new').click();
 const denied=await ask('請提供其他部門的測試報告與數值');assert.equal(denied.stop_reason,'denied');assert.deepEqual(denied.citations,[]);assert(!denied.navigation);
 if(info.foreign_reference){
  const ref=info.foreign_reference,foreign=await rpc({path:'/api/knowledge/sources/'+[ref.source_type,ref.document_id,ref.version].join('/')});assert.equal(foreign.status,403);
  const hidden=await ask('請逐字引用《PRIVATE-X99 設備操作文件》');assert.deepEqual(hidden.citations,[]);assert(!hidden.answer_main.includes('FOREIGN_SOURCE_SENTINEL'));
 }
 assert(!(await page.locator('body').innerText()).includes('FOREIGN_SOURCE_SENTINEL'));
 assert.deepEqual(pageErrors,[]);assert.deepEqual(failed,[]);assert(consoleErrors.every(x=>x.includes('403')));
 // Rendering compatibility must not widen navigation to arbitrary URLs or zones.
 const navigationSafety=await page.evaluate(()=>{
  const legacy={stop_reason:'zone_guidance',question:'新問題',answer_main:'[固網專區](/zones/broadband/?q=%E8%88%8A) [外部](https://outside.invalid/%E8%88%8A)'};
  const root=document.createElement('div');root.innerHTML=window.KMKnowledgeBrowser.answerBody(legacy,t=>t);
  const links=[...root.querySelectorAll('a')];
  const bad=document.createElement('div');bad.innerHTML=window.KMKnowledgeBrowser.answerBody({stop_reason:'zone_guidance',answer_main:'導引',navigation:{zone_ids:['https://outside.invalid','missing']}},t=>t);
  return {text:root.textContent,links:links.map(a=>({label:a.textContent,href:a.getAttribute('href')})),badLinks:bad.querySelectorAll('a').length};
 });
 assert(!navigationSafety.text.includes('%'));assert(!navigationSafety.text.includes(']('));assert(!navigationSafety.text.includes('outside.invalid'));
 assert.equal(navigationSafety.links.length,1);assert(navigationSafety.links[0].href.startsWith('/zones/broadband/?q='));assert.equal(navigationSafety.badLinks,0);
 const metrics=await rpc({command:'metrics'});assert(metrics.searches.length>0);assert(!JSON.stringify(metrics).includes('FOREIGN_SOURCE_SENTINEL'));
 fs.writeFileSync(path.join(out,'e2e-result.private.json'),JSON.stringify({status:info.mode.startsWith('INTERNAL_')?'PASS_INTERNAL_AUTHORIZED_CONTEXT_API_RAG_BROWSER_E2E_NOT_OWNER':'PASS_CONTROLLED_API_RAG_BROWSER_E2E_NOT_OWNER',mode:info.mode,documents:info.documents,requests,results,metrics,navigationSafety,page_errors:pageErrors,failed_requests:failed,console_errors:consoleErrors},null,2),{mode:0o600});
 await browser.close();worker.stdin.end();console.log('PASS: browser → actual API/retrieval/answer → generated extension click → same context/zone/answer/citation; new topic and ACL refusal');
})().catch(async error=>{
 console.error(error.stack);if(page)await page.screenshot({path:path.join(out,'failure.png'),fullPage:true}).catch(()=>{});
 fs.writeFileSync(path.join(out,'failure.private.json'),JSON.stringify({error:String(error),requests,results,pageErrors,failed,consoleErrors},null,2),{mode:0o600});
 await browser?.close();worker.stdin.end();worker.kill();process.exitCode=1;
});
