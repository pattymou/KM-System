// Only synthetic API responses on an isolated origin; no real sessions or LLM.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=process.env.KM_TEST_STATIC_ROOT||path.resolve(__dirname,'../../frontend');
const out=process.env.KM_BROWSER_EVIDENCE_DIR;
if(!out)throw Error('Private evidence directory required');
fs.mkdirSync(out,{recursive:true,mode:0o700});
const zones=['wifi','mobile','broadband','csit','cert','integrations','equipment','lab','admin'];
let browser,page;const results=[],errors=[],failed=[],consoleErrors=[];
(async()=>{
 browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 for(const zone of ['csit','wifi','mobile']){
  const context=await browser.newContext({timezoneId:zone==='wifi'?'America/Los_Angeles':'Asia/Taipei'});
  page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failed.push({path:new URL(r.url()).pathname,error:r.failure()?.errorText}));page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text());});
  let auth=200,rejectPost=false,invalidPost=false,drop=false,acceptDropped=false;const tasks=new Map(),calls=[];
  await context.route('**/*',async route=>{
   const req=route.request(),u=new URL(req.url());
   if(['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return route.fulfill({body:''});
   assert.equal(u.hostname,'km-recovery.example.test');
   if(u.pathname==='/login.html')return route.fulfill({contentType:'text/html',body:'<h1>合成登入到期，未使用真實帳號</h1>'});
   if(u.pathname.startsWith('/api/')){
    calls.push({path:u.pathname,method:req.method()});let data={};
    const denied=()=>route.fulfill({status:401,json:{detail:'KM_SESSION_EXPIRED'}});
    if(u.pathname==='/api/auth/me')return auth===200?route.fulfill({json:{user_id:'synthetic',instance_id:'da40',conversation_scope:'synthetic-stable',permissions:{zones,user_class:'csit_internal',all_documents:true,equipment_mode:'full'}}}):denied();
    if(auth!==200)return denied();
    if(u.pathname.endsWith('/files/config')||u.pathname==='/api/export/config')data={enabled:false};
    else if(u.pathname.endsWith('/files'))data={files:[]};
    else if(u.pathname.endsWith('/feed'))data={digest:null,updates:{events:[],recent:[]}};
    else if(req.method()==='DELETE')data={closed:true};
    else if(req.method()==='POST'&&u.pathname.endsWith('/agent')){
     if(rejectPost){rejectPost=false;auth=401;return denied();}
     if(invalidPost){invalidPost=false;return route.fulfill({status:422,json:{detail:'合成輸入驗證拒絕'}});}
     const body=req.postDataJSON();
     if(!drop||acceptDropped)tasks.set(body.request_id,{id:crypto.randomUUID(),body});
     if(drop){drop=false;return route.abort('connectionreset');}
     data={task_id:tasks.get(body.request_id).id,status:'submitted'};
    }else if(u.pathname.includes('/requests/')){
     const task=tasks.get(u.pathname.split('/').pop());
     if(!task)return route.fulfill({status:404,json:{detail:'request not found'}});
     data={task_id:task.id,status:'submitted'};
    }else if(/\/agent\/[a-f0-9-]+$/.test(u.pathname)){
     const t=[...tasks.values()].find(t=>u.pathname.endsWith(t.id));assert(t);
     data={task_id:t.id,status:'completed',answer_main:'合成跨文件回答',citations:[],grounding:{status:'not_applicable'}};
    }
    return route.fulfill({json:data});
   }
   let file=path.resolve(root,'.'+(u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname));
   if(!fs.existsSync(file)&&process.env.KM_CONTROLLED_STATIC_ROOT)file=path.resolve(process.env.KM_CONTROLLED_STATIC_ROOT,'.'+u.pathname);
   assert(fs.existsSync(file),'Missing static asset '+u.pathname);
   if(process.env.KM_TEST_LIFECYCLE_ROOT&&/^\/(?:km-conversation|km-workspace)\.[a-f0-9]+\.js$/.test(u.pathname))file=path.join(process.env.KM_TEST_LIFECYCLE_ROOT,u.pathname.includes('km-conversation')?'conversation.js':'km-workspace.js');
   return route.fulfill({body:fs.readFileSync(file),contentType:{'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml'}[path.extname(file)]||'application/octet-stream'});
  });
  const url='https://km-recovery.example.test'+(zone==='wifi'?'/wifi8/':'/zones/'+zone+'/')+'#/ai';
  const go=async()=>{await page.goto(url);await page.locator('#agent-question').waitFor();};
  const ask=async q=>{await page.locator('#agent-question').fill(q);await page.locator('#agent-submit').click();};
  const posts=()=>calls.filter(c=>c.method==='POST'&&c.path.endsWith('/agent')).length;
  const lookups=()=>calls.filter(c=>c.path.includes('/requests/')).length;
  await go();auth=401;await ask('合成登入前跨文件問題');await page.waitForURL('**/login.html**');
  assert.equal(posts(),0);auth=200;await go();assert.equal(await page.locator('#agent-question').inputValue(),'合成登入前跨文件問題');assert.equal(lookups(),0);
  await page.locator('#agent-new').click();rejectPost=true;await ask('合成送出瞬間到期問題');await page.waitForURL('**/login.html**');
  auth=200;await go();assert.equal(await page.locator('#agent-question').inputValue(),'合成送出瞬間到期問題');assert.equal(lookups(),0);assert.equal(tasks.size,0);
  await page.locator('#agent-new').click();invalidPost=true;await ask('合成未受理422問題');await page.getByRole('alert').waitFor();assert(await page.locator('#agent-submit').isEnabled());
  await page.reload();await page.locator('#agent-question').waitFor();assert.equal(await page.locator('#agent-question').inputValue(),'合成未受理422問題');assert.equal(lookups(),0);
  await page.locator('#agent-new').click();drop=true;await ask('合成未受理的跨文件問題');await page.getByRole('alert').waitFor();const before=posts();
  await page.reload();await page.getByText('任務尚未建立或參照已到期',{exact:false}).waitFor();
  assert.equal(posts(),before);assert.equal(await page.locator('#agent-question').inputValue(),'合成未受理的跨文件問題');assert(await page.locator('#agent-submit').isEnabled());
  await page.reload();await page.locator('#agent-question').waitFor();assert.equal(posts(),before);assert.equal(await page.locator('#agent-question').inputValue(),'合成未受理的跨文件問題');
  await page.locator('#agent-submit').click();await page.getByText('合成跨文件回答',{exact:false}).last().waitFor();assert.equal(posts(),before+1);
  await page.locator('#agent-new').click();drop=true;acceptDropped=true;await ask('合成已受理但遺失回應');await page.getByRole('alert').waitFor();const acceptedPosts=posts();
  await page.reload();await page.getByText('合成跨文件回答',{exact:false}).last().waitFor();assert.equal(posts(),acceptedPosts);
  const stored=await page.evaluate(()=>JSON.stringify(sessionStorage));assert(!stored.includes('合成跨文件回答'));
  await page.screenshot({path:path.join(out,zone+'-recovered.png'),fullPage:true});
  results.push({zone,status:'PASS_SYNTHETIC_UI',posts:posts(),lookups:lookups(),checks:['preflight expiry keeps draft without phantom task','POST rejection keeps draft without recovery GET','missing reference never auto resubmits; manual retry works','retry draft survives reload','accepted lost response recovers once without POST','answer never persisted']});
  await context.close();
 }
 assert.deepStrictEqual(errors,[]);assert(failed.every(r=>r.error.includes('CONNECTION_RESET')||r.error.includes('ERR_ABORTED')));
 assert(consoleErrors.every(m=>/401|404|422|ERR_CONNECTION_RESET/.test(m)));
 fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({results,errors,failed,consoleErrors,real_sessions:0,real_model_calls:0},null,2));
 await browser.close();console.log('PASS: targeted task-reference recovery in three zones and two browser timezones');
})().catch(async e=>{console.error(e.stack);if(page&&!page.isClosed())await page.screenshot({path:path.join(out,'failure.png'),fullPage:true});await browser?.close();process.exitCode=1;});
