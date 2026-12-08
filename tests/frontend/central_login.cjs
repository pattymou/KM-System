// Explicit synthetic API flows over the saved login page; no real credentials.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert');
const output=process.env.KM_BROWSER_EVIDENCE_DIR,root=process.env.KM_LOGIN_STATIC_ROOT||path.resolve(__dirname,'../../frontend');
if(!output)throw Error('Private evidence directory required');fs.mkdirSync(output,{recursive:true,mode:0o700});
(async()=>{const browser=await chromium.launch({headless:true,args:['--no-sandbox']});const results=[];
try{for(const scenario of ['missing-scope','approved-scope','old-session','revoked-session']){
 const context=await browser.newContext({viewport:{width:1200,height:850}}),calls=[],errors=[],failed=[];
 await context.addInitScript(()=>localStorage.setItem('km.last-instance:central-synthetic','test'));
 await context.route('**/*',async route=>{const u=new URL(route.request().url());if(u.hostname!=='km-login.example.test')return route.abort();
  if(u.pathname==='/_control/api/auth/me'){calls.push(u.pathname);return route.fulfill({status:scenario==='old-session'?401:scenario==='revoked-session'?403:200,json:{user_id:'central-synthetic',is_admin:false,authorization_status:scenario==='missing-scope'?'KM_INSTANCE_SCOPE_UNCONFIRMED':'confirmed',instances:scenario==='approved-scope'?[{instance_id:'da40',role:'user'}]:[]}});}
  if(u.pathname==='/oidc/availability')return route.fulfill({json:{enabled:true}});
  if(u.pathname==='/oidc/login')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><h1>Shared Identity 統一登入（合成測試）</h1>'});
  if(u.pathname==='/_control/api/auth/select-instance'){calls.push({path:u.pathname,body:route.request().postDataJSON()});assert.equal(route.request().postDataJSON().instance_id,'da40');return route.fulfill({json:{redirect_url:'https://km-login.example.test/api/auth/callback?code=synthetic-only'}});}
  if(u.pathname==='/api/auth/callback')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><h1>進入核准資料區（合成測試）</h1>'});
  assert.equal(u.pathname,'/login.html');return route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(root,'login.html'))});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.name));page.on('requestfailed',r=>failed.push({path:new URL(r.url()).pathname,error:r.failure()?.errorText}));
 await page.goto('https://km-login.example.test/login.html?next=%2Fzones%2Fcsit%2Frca.html');
 if(scenario==='missing-scope'){
  await page.getByRole('status').filter({hasText:'中央 KM 登入已確認'}).waitFor();
  assert((await page.getByRole('status').textContent()).includes('不需另外建立或綁定 KM 帳號'));
  assert.equal(calls.filter(x=>typeof x==='object').length,0);
 }else if(scenario==='approved-scope'){await page.getByRole('heading',{name:'進入核准資料區（合成測試）'}).waitFor();}
 else await page.getByRole('heading',{name:'Shared Identity 統一登入（合成測試）'}).waitFor();
 assert.equal(await page.locator('input[type=password]').count(),0);assert.deepStrictEqual(errors,[]);const expected_navigation_cancellations=failed.filter(x=>['old-session','revoked-session'].includes(scenario)&&x.path==='/_control/api/auth/me'&&x.error==='net::ERR_ABORTED');assert.deepStrictEqual(failed.filter(x=>!expected_navigation_cancellations.includes(x)),[],scenario+' unexpected failed requests');
 await page.screenshot({path:path.join(output,scenario+'.png'),fullPage:true});results.push({scenario,status:'PASS',calls,errors,failed,expected_navigation_cancellations});await context.close();
 }
 const summary={status:'PASS_SYNTHETIC_LOGIN_UI',real_session:false,real_credentials_entered:false,static_root:root,results};fs.writeFileSync(path.join(output,'result.json'),JSON.stringify(summary,null,2),{mode:0o600});console.log(JSON.stringify({status:summary.status,real_session:false,scenarios:results.length}));
}finally{await browser.close();}})().catch(e=>{console.error(e.name+': '+e.message);process.exitCode=1;});
