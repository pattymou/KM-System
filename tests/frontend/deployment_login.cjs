// 合成 API 驗證實際登入頁；不登入真實身分服務。
const {chromium}=require('playwright');
const fs=require('fs'),path=require('path'),assert=require('assert');
const output=process.env.KM_BROWSER_EVIDENCE_DIR;
const root=process.env.KM_LOGIN_STATIC_ROOT||path.resolve(__dirname,'../../frontend');
if(!output)throw Error('必須指定受控證據目錄');
fs.mkdirSync(output,{recursive:true,mode:0o700});
(async()=>{
  const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
  const results=[];
  try {
    for(const scenario of ['missing-policy','ambiguous-policy','fixed-deployment','old-session','revoked-session']) {
      const context=await browser.newContext({viewport:{width:1200,height:850}});
      const calls=[],errors=[],failed=[],consoleErrors=[];let retry=false;
      await context.addInitScript(()=>localStorage.setItem('km.last-instance:synthetic','test'));
      await context.route('**/*',async route=>{
        const url=new URL(route.request().url());
        if(url.hostname!=='km.example.test')throw Error('非預期外連');
        if(url.pathname==='/_control/api/auth/me') {
          const approved=scenario==='fixed-deployment'||retry;
          return route.fulfill({status:scenario==='old-session'?401:scenario==='revoked-session'?403:200,
            json:{user_id:'synthetic',entry_instance:approved?'da40':null,
              instances:approved?[{instance_id:'da40',role:'user'}]:scenario==='ambiguous-policy'?
                [{instance_id:'da40',role:'user'},{instance_id:'test',role:'user'}]:[]}});
        }
        if(url.pathname==='/oidc/availability')return route.fulfill({json:{enabled:true}});
        if(url.pathname==='/oidc/login')return route.fulfill({contentType:'text/html',body:'<h1>Shared Identity</h1>'});
        if(url.pathname==='/_control/api/auth/select-instance') {
          calls.push(route.request().postDataJSON());assert.deepStrictEqual(calls.at(-1),{instance_id:'da40'});
          assert.equal(url.searchParams.get('return_to'),'/zones/csit/rca.html');
          return route.fulfill({json:{redirect_url:'https://km.example.test/api/auth/callback?code=synthetic-only'}});
        }
        if(url.pathname==='/api/auth/callback')return route.fulfill({contentType:'text/html',body:'<h1>Knowledge</h1>'});
        assert.equal(url.pathname,'/login.html');
        return route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(root,'login.html'))});
      });
      const page=await context.newPage();
      page.on('pageerror',e=>errors.push(e.name));
      page.on('requestfailed',r=>failed.push({path:new URL(r.url()).pathname,error:r.failure()?.errorText}));
      page.on('console',m=>{if(m.type()==='error')consoleErrors.push(m.text());});
      await page.goto('https://km.example.test/login.html?next=%2Fzones%2Fcsit%2Frca.html');
      if(['missing-policy','ambiguous-policy'].includes(scenario)) {
        await page.getByRole('status').filter({hasText:'部署准入政策'}).waitFor();
        assert.equal(calls.length,0);
        await page.screenshot({path:path.join(output,scenario+'.png'),fullPage:true});
        if(scenario==='missing-policy') {
          retry=true;await page.getByRole('button',{name:'重新連線'}).click();
          await page.getByRole('heading',{name:'Knowledge',exact:true}).waitFor();
        }
      } else if(scenario==='fixed-deployment')await page.getByRole('heading',{name:'Knowledge',exact:true}).waitFor();
      else await page.getByRole('heading',{name:'Shared Identity',exact:true}).waitFor();
      assert.equal(await page.locator('select,input[type=password]').count(),0);
      assert.deepStrictEqual(errors,[]);
      const expectedNavigationCancellations=failed.filter(x=>['old-session','revoked-session'].includes(scenario)&&x.path==='/_control/api/auth/me'&&x.error==='net::ERR_ABORTED');
      assert.deepStrictEqual(failed.filter(x=>!expectedNavigationCancellations.includes(x)),[]);
      const expectedConsole=consoleErrors.filter(x=>['old-session','revoked-session'].includes(scenario)&&/status of (401|403)/.test(x));
      assert.deepStrictEqual(consoleErrors.filter(x=>!expectedConsole.includes(x)),[]);
      results.push({scenario,status:'PASS',calls,errors,failed,expectedNavigationCancellations,consoleErrors});
      await context.close();
    }
    fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({status:'PASS_SYNTHETIC_UI',real_session:false,results},null,2),{mode:0o600});
    console.log('5 個合成登入頁流程 PASS；含重新連線按鈕、固定部署與舊選區值拒用');
  } finally {await browser.close();}
})().catch(e=>{console.error(e.name+': '+e.message);process.exitCode=1;});
