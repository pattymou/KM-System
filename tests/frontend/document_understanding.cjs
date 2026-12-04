// New component interactions only, using explicit API fixtures; not runtime E2E.
const {chromium}=require('playwright');
const fs=require('fs'),path=require('path'),assert=require('assert');
const out=process.env.KM_BROWSER_EVIDENCE_DIR;if(!out)throw Error('private evidence directory required');
fs.mkdirSync(out,{recursive:true,mode:0o700});
const docs=['a','b'].map(id=>({revision_id:id,title:'文件 '+id,source_kind:'csit',source_label:'CSIT 技術文件',analysis_eligible:true,download_url:'/api/source/'+id}));
const source=fs.readFileSync(path.resolve(__dirname,'../../frontend/zones/src/knowledge-browser.js'),'utf8');
let deny=false,calls=[],browser;
(async()=>{
 browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,args:['--no-sandbox']});
 const page=await browser.newPage({viewport:{width:1200,height:900}}),errors=[],failed=[];
 page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failed.push(r.url()));
 await page.route('https://component.example.test/**',async route=>{
  const u=new URL(route.request().url());let data;
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><main id="root"></main><script src="/component.js"></script><script>KMKnowledgeBrowser.mount(document.getElementById("root"))</script>'});
  if(u.pathname==='/component.js')return route.fulfill({contentType:'application/javascript',body:source});
  if(u.pathname==='/api/knowledge/catalog')data={documents:docs,total:2,page:1,page_size:20,facets:[],instance_id:'da40',overview:{sources:[]}};
  else if(u.pathname==='/api/knowledge/analysis'){
   const body=route.request().postDataJSON();calls.push(body);
   if(deny)return route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({detail:'來源權限已撤銷'})});
   data={documents:body.documents.map(d=>({document:{...docs.find(x=>x.revision_id===d.revision_id)},analysis:{coverage:{page_locations_available:true,input_scope:'authorized_indexed_text'},sections:[{title:'RF',evidence:{location:{page:3},line:1}}],observations:[{kind:'measurement',label:'Throughput',value:'100',unit:'Mbps',evidence:{quote:'Throughput: 100 Mbps <script>bad()</script>',location:{page:3},line:2}}],relations:[],inferences:[{text:'模型摘要文字'}]}})),comparison:body.documents.length>1?{notes:['條件不足，不推斷優劣'],shared_knowledge:[{term:'MODEL-A',documents:['a','b']}],measurement_comparisons:[]}:null};
  }else throw Error('unexpected request '+u.pathname);
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('https://component.example.test/');
 await page.getByRole('button',{name:'文件理解',exact:true}).first().click();
 await page.getByRole('heading',{name:'原文技術證據'}).waitFor();
 assert((await page.locator('#document-dialog-body').innerText()).includes('第 3 頁'));
 assert.equal(await page.locator('#document-dialog-body script').count(),0);
 assert.equal(await page.getByRole('link',{name:'取得原始文件'}).count(),1);
 await page.getByText('模型摘要／推論（非原文引述）').click();
 await page.getByText('模型摘要文字',{exact:true}).waitFor();
 await page.screenshot({path:path.join(out,'document-evidence.png'),fullPage:true});
 await page.getByRole('button',{name:'關閉文件詳情'}).click();
 await page.locator('[data-select]').nth(0).check();await page.locator('[data-select]').nth(1).check();
 await page.getByRole('button',{name:'比較已選文件（最多 6 份）'}).click();
 await page.getByRole('heading',{name:'共同點與差異'}).waitFor();
 assert.deepEqual(calls[1].documents.map(d=>d.revision_id),['a','b']);
 await page.setViewportSize({width:390,height:844});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
 await page.screenshot({path:path.join(out,'comparison-mobile.png'),fullPage:true});
 await page.getByRole('button',{name:'關閉文件詳情'}).click();deny=true;
 await page.getByRole('button',{name:'文件理解',exact:true}).first().click();
 await page.getByText('來源權限已撤銷',{exact:true}).waitFor();
 assert(!(await page.locator('#document-dialog-body').innerText()).includes('Throughput'));
 assert.deepEqual(errors,[]);assert.deepEqual(failed,[]);
 fs.writeFileSync(path.join(out,'browser-result.json'),JSON.stringify({status:'PASS',scope:'new component interactions with API fixtures',checks:['original quotes and page','safe text rendering','model inference separated','source link','multi-selection compare','390px layout','revocation clears old evidence'],generation_calls:0,errors,failed},null,2),{mode:0o600});
 console.log('PASS: 7 new component interaction checks; fixtures, no generation');await browser.close();
})().catch(async e=>{console.error(e.stack);if(browser)await browser.close();process.exitCode=1;});
