// Actual generated UI with synthetic identities and API results; never real-user acceptance.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../../frontend'),controlled=process.env.KM_CONTROLLED_STATIC_ROOT,out=process.env.KM_BROWSER_EVIDENCE_DIR;
const deployed=process.env.KM_USE_DEPLOYED_STATIC==='1',baseline=process.env.KM_EXTENSION_BASELINE==='1';
if(!controlled||!out)throw Error('Controlled static and private evidence roots required');
fs.mkdirSync(out,{recursive:true,mode:0o700});
const zones=['wifi','mobile','broadband','csit','cert','integrations','equipment','lab','admin','cpe','smallcell'];
const action='請整理測試限制與注意事項。',posts=[],tasks=new Map(),errors=[],failed=[],consoleErrors=[],assets=new Set();
let browser,page,auth=200,hold=false;
(async()=>{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});const context=await browser.newContext();
 await context.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url());
  if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return route.fulfill({body:''});
  assert.equal(u.hostname,'km-extension.example.test');
  if(u.pathname.startsWith('/api/')){
   let data={};
   if(u.pathname==='/api/auth/me')return route.fulfill({status:auth,json:auth===200?{user_id:'synthetic-extension',instance_id:'da40',role:'user',permissions:{zones:zones.filter(z=>!['cpe','smallcell'].includes(z)),all_documents:true,user_class:'csit_internal'}}:{detail:'KM_CENTRAL_AUTHORIZATION_DENIED'}});
   if(u.pathname==='/api/llm/profiles')data={profiles:[{id:'auto',label:'合成自動模式',available:true}],default:'auto'};
   else if(u.pathname.endsWith('/files/config')||u.pathname==='/api/export/config')data={enabled:false};
   else if(u.pathname.endsWith('/feed'))data={digest:null,updates:{events:[],recent:[]}};
   else if(u.pathname.endsWith('/config'))data={};
   else if(req.method()==='DELETE')data={closed:true};
   else if(u.pathname.endsWith('/agent')&&req.method()==='POST'){
    const body=req.postDataJSON(),id='fixture-'+(posts.length+1);posts.push(body);tasks.set(id,body);data={task_id:id,status:'submitted',stream:false};
   }else if(u.pathname.includes('/agent/')){
    const id=u.pathname.split('/').pop(),body=tasks.get(id);assert(body,'Unknown fixture task');
    data=hold&&body.question===action?{task_id:id,status:'pending',phase:'合成等待'}:{task_id:id,status:'completed',question:body.question,answer_main:body.question===action?'已直接提供合成限制與注意事項。':'合成操作說明，非真人驗收。',citations:[],extension:{followups:body.question===action?[]:[action]},grounding:{status:'not_applicable',summary:{claims:0,claims_cited:0},flagged:[]},budget:{model_attempts:1,max_model_attempts:2}};
   }else if(u.pathname.endsWith('/agent-feedback/options'))data={reasons:[]};
   else throw Error('Unexpected API '+req.method()+' '+u.pathname);
   return route.fulfill({json:data});
  }
  const relative='.'+(u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname),base=deployed||baseline?controlled:root;
  let file=path.resolve(base,relative);assert(file.startsWith(base+path.sep));if(!fs.existsSync(file)&&!deployed&&!baseline)file=path.resolve(controlled,relative);
  assert(fs.existsSync(file),'Missing '+u.pathname);assets.add(u.pathname);
  return route.fulfill({body:fs.readFileSync(file),contentType:{'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml'}[path.extname(file)]||'application/octet-stream'});
 });
 page=await context.newPage();page.setDefaultTimeout(6000);page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failed.push(r.failure()?.errorText));page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text());});
 for(const zone of zones){
  await page.goto('https://km-extension.example.test'+(zone==='wifi'?'/wifi8/':'/zones/'+zone+'/')+'#/ai');await page.locator('#agent-question').waitFor();
  await page.locator('#agent-new').click();await page.locator('#agent-question').fill('合成操作說明');await page.locator('#agent-submit').click();await page.locator('.qa-extension .followup').waitFor();
  if(zone==='wifi'){await page.reload();await page.locator('.qa-extension .followup').waitFor();}
  const count=posts.length,first=posts[count-1];hold=true;
  await page.locator('.qa-extension .followup').last().evaluate(el=>{el.click();el.click();});
  const until=Date.now()+(baseline?1200:5000);while(posts.length===count&&Date.now()<until)await new Promise(r=>setTimeout(r,25));
  assert.equal(posts.length,count+1,'Click must submit directly, exactly once: '+zone);
  const second=posts[count];assert.equal(second.question,action);assert.equal(second.conversation_id,first.conversation_id);assert.notEqual(second.request_id,first.request_id);
  assert.equal(second.history.length,1);assert.deepEqual(second.file_ids,first.file_ids);
  await page.locator('.qa-extension .followup').last().evaluate(el=>el.click());assert.equal(posts.length,count+1);
  hold=false;await page.getByText('已直接提供合成限制與注意事項。',{exact:true}).waitFor();
  assert.equal(await page.locator('#agent-question').inputValue(),'');assert.equal(await page.locator('.qa-extension').count(),1); // prior answer retains its own suggestions
  assert.equal(await page.locator('#conversation .message.user').count(),2);
  if(zone==='wifi')await page.screenshot({path:path.join(out,'direct-extension-result.png'),fullPage:true});
 }
 await page.locator('#agent-new').click();await page.locator('#agent-question').fill('合成撤權前說明');await page.locator('#agent-submit').click();await page.locator('.qa-extension .followup').waitFor();
 const count=posts.length;auth=403;await page.locator('.qa-extension .followup').click();await page.waitForFunction(()=>document.querySelector('#agent-question')?.disabled===true);assert.equal(posts.length,count,'Direct click must retain pre-submit authority check');
 await page.screenshot({path:path.join(out,'source-denied.png'),fullPage:true});
 assert.deepEqual(errors,[]);assert.deepEqual(failed,[]);assert(consoleErrors.every(x=>x.includes('403')));
 fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify({status:'PASS_SYNTHETIC_UI',zones,checks:['direct result without confirmation','same conversation and receipt history','single POST for repeated click and pending task','reload old suggestion','empty result does not add suggestions','pre-submit denial prevents POST'],posts:posts.length,assets:[...assets],page_errors:errors,failed_requests:failed,console_errors:consoleErrors,real_model_calls:0},null,2),{mode:0o600});
 await browser.close();console.log('PASS: extension click actions across nine zones and two aliases; synthetic API only');
})().catch(async e=>{console.error(e.stack);if(page){await page.screenshot({path:path.join(out,'failure.png'),fullPage:true}).catch(()=>{});fs.writeFileSync(path.join(out,'failure.json'),JSON.stringify({url:page.url(),posts:posts.length,errors,failed,consoleErrors},null,2));}await browser?.close();process.exitCode=1;});
