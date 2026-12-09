// 使用實際設備頁與明示合成 API，驗證搜尋、分頁、選取和故障呈現。
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert'),crypto=require('crypto');
const root=path.resolve(__dirname,'../../frontend'),controlled=process.env.KM_CONTROLLED_STATIC_ROOT;
const output=process.env.KM_BROWSER_EVIDENCE_DIR,deployed=process.env.KM_USE_DEPLOYED_STATIC==='1';
if(!output||!controlled)throw Error('必須指定受控靜態來源與證據目錄');
fs.mkdirSync(output,{recursive:true,mode:0o700});
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 const calls=[],errors=[],failed=[],consoleErrors=[],assets=[];
 let searchCode=200,statusCode=200,busy=true,releaseSearch,releaseStatus,page;
 try {
  const context=await browser.newContext({viewport:{width:1280,height:950}});
  await context.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(['fonts.googleapis.com','fonts.gstatic.com'].includes(url.hostname))return route.fulfill({body:''});
   assert.equal(url.hostname,'km-equipment.example.test');
   if(url.pathname.startsWith('/api/')) {
    calls.push({path:url.pathname,query:url.search});
    if(url.pathname==='/api/auth/me')return route.fulfill({json:{user_id:'synthetic',instance_id:'da40',role:'user',permissions:{zones:['wifi','mobile','broadband','csit','cert','equipment'],all_documents:false,equipment_mode:'status_only',maintenance:false,user_class:'external_rd'}}});
    if(url.pathname==='/api/equipment/search') {
     assert(!url.searchParams.has('subject'));
     const q=url.searchParams.get('q'),page=Number(url.searchParams.get('page'));
     assert.equal(url.searchParams.get('pageSize'),'20');
     if(q==='SLOW')await new Promise(resolve=>{releaseSearch=resolve;});
     const item={equipmentId:'EQ-'+page,equipmentName:q==='FAST'?'最新搜尋結果':'合成設備 '+page,model:'MODEL-'+page,checkedAtUtc:new Date().toISOString()};
     return searchCode===200?route.fulfill({json:{items:q==='MISSING'?[]:[item],page,pageSize:20,hasMore:q!=='MISSING'&&page===1}}):route.fulfill({status:searchCode,json:{detail:searchCode===403?'KM_SUBJECT_REVOKED':'KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'}});
    }
    if(url.pathname==='/api/equipment/status') {
     assert.deepStrictEqual([...url.searchParams.keys()],['query']);
     if(releaseStatus===null)await new Promise(resolve=>{releaseStatus=resolve;});
     return statusCode===200?route.fulfill({json:{items:[{equipment_id:url.searchParams.get('query'),name:'合成設備',model:'MODEL-1',in_use:busy,custodian:'合成保管人',checked_at:new Date().toISOString()}]}}):route.fulfill({status:statusCode,json:{detail:statusCode===403?'KM_SUBJECT_REVOKED':'KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'}});
    }
    if(url.pathname==='/api/llm/profiles')return route.fulfill({status:403,json:{detail:'KM_EQUIPMENT_STATUS_ONLY'}});
    if(url.pathname==='/api/export/config')return route.fulfill({json:{enabled:false}});
    throw Error('非預期 API '+url.pathname);
   }
   const relative=url.pathname.endsWith('/')?url.pathname+'index.html':url.pathname;
   const base=deployed?controlled:root;let file=path.resolve(base,'.'+relative);
   assert(file.startsWith(base+path.sep));
   if(!fs.existsSync(file)&&!deployed)file=path.resolve(controlled,'.'+relative);
   assert(fs.existsSync(file),'缺少靜態資源 '+relative);
   const raw=fs.readFileSync(file);assets.push({path:relative,sha256:crypto.createHash('sha256').update(raw).digest('hex')});
   return route.fulfill({body:raw,contentType:{'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml'}[path.extname(file)]||'application/octet-stream'});
  });
  page=await context.newPage();page.setDefaultTimeout(8000);
  page.on('pageerror',error=>errors.push(error.message));page.on('requestfailed',r=>failed.push({path:new URL(r.url()).pathname,error:r.failure()?.errorText}));
  page.on('console',message=>{if(message.type()==='error')consoleErrors.push(message.text());});
  const capture=async name=>{
   await page.evaluate(()=>{if(!document.querySelector('#synthetic-mark')){const mark=document.createElement('div');mark.id='synthetic-mark';mark.textContent='合成 API 操作測試，非真實登入驗收';mark.style.cssText='position:fixed;bottom:8px;right:8px;background:#0b2b34;color:white;padding:8px;z-index:99999';document.body.append(mark);}});
   await page.screenshot({path:path.join(output,name+'.png'),fullPage:true});
  };
  await page.goto('https://km-equipment.example.test/zones/equipment/');
  await page.getByRole('heading',{name:'設備使用狀態查詢'}).waitFor();
  assert.equal(await page.locator('#primary-nav [data-km-nav]').count(),7);
  assert.equal(await page.locator('#agent-question,.workspace-tab,.kb-document-table').count(),0);
  const input=page.getByRole('textbox',{name:'設備名稱或型號'}),submit=page.getByRole('button',{name:'查詢',exact:true});
  await input.fill('x');await submit.click();await page.getByText('請輸入 2～100 個字元的設備名稱或型號。').waitFor();
  assert(!calls.some(x=>x.path==='/api/equipment/search'));
  await input.fill('合成設備');await submit.click();await page.getByText('合成設備 1 · MODEL-1',{exact:true}).waitFor();await capture('01-name-search');
  await page.getByRole('button',{name:'查看即時狀態'}).click();await page.getByText('使用中',{exact:true}).waitFor();await page.getByText('保管人：合成保管人',{exact:true}).waitFor();await capture('02-live-busy');
  await page.getByRole('button',{name:'下一頁'}).click();await page.getByText('合成設備 2 · MODEL-2',{exact:true}).waitFor();assert.equal(await page.getByText('使用中',{exact:true}).count(),0);
  assert(await page.getByRole('button',{name:'下一頁'}).isDisabled());await capture('03-page-two');
  await page.getByRole('button',{name:'上一頁'}).click();await page.getByText('合成設備 1 · MODEL-1',{exact:true}).waitFor();
  busy=false;await input.fill('MODEL');await submit.click();await page.getByRole('button',{name:'查看即時狀態'}).click();await page.getByText('未使用',{exact:true}).waitFor();
  statusCode=503;await page.getByRole('button',{name:'查看即時狀態'}).click();await page.locator('#equipment-status [role=alert]').waitFor();assert.equal(await page.getByText('未使用',{exact:true}).count(),0);await capture('04-live-unavailable');
  await input.fill('MISSING');await submit.click();await page.locator('#equipment-result').filter({hasText:'查無符合的設備。'}).waitFor();await capture('05-confirmed-empty');
  searchCode=503;await input.fill('MODEL');await submit.click();await page.locator('#equipment-result [role=alert]').waitFor();assert.equal(await page.locator('#equipment-result').filter({hasText:'查無符合的設備。'}).count(),0);await capture('06-search-unavailable');
  searchCode=200;const slowRequest=page.waitForRequest(r=>new URL(r.url()).searchParams.get('q')==='SLOW');await input.fill('SLOW');await submit.click();await slowRequest;
  // The first request stays pending while a newer result is rendered.
  await input.fill('FAST');await submit.click();await page.getByText('最新搜尋結果 · MODEL-1',{exact:true}).waitFor();
  assert.equal(typeof releaseSearch,'function');const slowResponse=page.waitForResponse(r=>new URL(r.url()).searchParams.get('q')==='SLOW');releaseSearch();await slowResponse;
  await page.getByText('最新搜尋結果 · MODEL-1',{exact:true}).waitFor();
  statusCode=200;releaseStatus=null;await page.getByRole('button',{name:'查看即時狀態'}).click();
  await input.fill('MODEL');await submit.click();await page.getByText('合成設備 1 · MODEL-1',{exact:true}).waitFor();
  assert.equal(typeof releaseStatus,'function');const statusResponse=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/equipment/status');releaseStatus();await statusResponse;assert.equal(await page.getByText('未使用',{exact:true}).count(),0);
  releaseStatus=undefined;statusCode=403;await page.getByRole('button',{name:'查看即時狀態'}).click();await page.locator('#equipment-status [role=alert]').waitFor();assert.equal(await page.getByRole('button',{name:'查看即時狀態'}).count(),0);await capture('07-revoked-denied');
  const expected=consoleErrors.filter(x=>/status of (403|503)/.test(x));assert.deepStrictEqual(consoleErrors.filter(x=>!expected.includes(x)),[]);assert.deepStrictEqual(errors,[]);assert.deepStrictEqual(failed,[]);
  assert(!calls.some(x=>new URLSearchParams(x.query).has('subject')));
  fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({status:'PASS_SYNTHETIC_EQUIPMENT_UI',real_session:false,deployed_static:deployed,calls,assets,page_errors:errors,failed_requests:failed,console_errors:consoleErrors,expected_console_errors:expected},null,2),{mode:0o600});
  console.log('設備頁名稱／型號搜尋、分頁、選取、故障、撤權與非同步舊結果拒用 PASS');
 } catch(error){if(page)await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});throw error;} finally {if(typeof releaseSearch==='function')releaseSearch();if(typeof releaseStatus==='function')releaseStatus();await browser.close();}
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
