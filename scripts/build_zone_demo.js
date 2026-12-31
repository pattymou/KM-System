#!/usr/bin/env node
// Builds the demo pages of the other knowledge zones from the WiFi zone page (frontend/wifi8/), which is only read, never changed.
//
//   node scripts/build_zone_demo.js
//
// Output (frontend/zones/): zone.<hash>.js (the WiFi page script with the zone's names and texts), zone.<hash>.css (a copy of the WiFi style sheet),
// zones-mock.<hash>.js (the browser-side stand-in for /api/wifi8/*), zones-data.<hash>.js (sample data of every zone) and <zone>/index.html.
// Every replacement must match the WiFi page exactly the expected number of times; if the WiFi page changes, this stops instead of producing a page
// that quietly differs from it.
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const root = path.resolve(__dirname, '..', 'frontend');
const wifi = path.join(root, 'wifi8');
const src = path.join(root, 'zones', 'src');
const out = path.join(root, 'zones');

const blobHash = (buffer) => crypto.createHash('sha1').update(Buffer.concat([Buffer.from(`blob ${buffer.length}\0`), buffer])).digest('hex').slice(0, 12);
const read = (file) => fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n');

function replaceAll(text, rules, label) {
  let result = text;
  for (const [from, to, expected = 1] of rules) {
    const parts = result.split(from);
    if (parts.length - 1 !== expected) throw new Error(`${label}: expected ${expected} match(es) of ${JSON.stringify(from.slice(0, 70))}, found ${parts.length - 1}`);
    result = parts.join(to);
  }
  return result;
}

// Only replace the shared answer renderer; keep every live lifecycle asset.
if(process.argv.includes('--zone-navigation')) {
  const code=read(path.join(src,'knowledge-browser.js')),file='knowledge-browser.'+blobHash(Buffer.from(code))+'.js';
  fs.writeFileSync(path.join(root,file),code);
  const pages=[path.join(wifi,'index.html'),path.join(root,'hub/index.html'),...fs.readdirSync(out).filter(f=>fs.existsSync(path.join(out,f,'index.html'))).map(f=>path.join(out,f,'index.html'))];
  for(const page of pages){const html=read(page),pattern=/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/;
    if(!pattern.test(html))throw Error('Shared answer renderer missing: '+page);
    fs.writeFileSync(page,html.replace(pattern,'src="/'+file+'"'));
  }
  console.log(JSON.stringify({mode:'zone-navigation',assets:['/'+file],pages:pages.length,priorAssetsPreserved:true}));process.exit(0);
}

// Refresh shared answer renderer AND ensure zone/wifi8 update checks detect ALL versioned script changes.
if(process.argv.includes('--asset-update-check')) {
  const save=(dir,name,code)=>{const file=`${name}.${blobHash(Buffer.from(code))}.js`;fs.writeFileSync(path.join(dir,file),code);return '/'+path.relative(root,path.join(dir,file));};
  const browser=save(root,'knowledge-browser',read(path.join(src,'knowledge-browser.js')));
  const pages=[path.join(wifi,'index.html'),...fs.readdirSync(out).filter(f=>fs.existsSync(path.join(out,f,'index.html'))).map(f=>path.join(out,f,'index.html'))];
  const assets=new Set([browser]);
  const oldLoaded = "  const LOADED_SCRIPT = (document.currentScript?.src.match(/(?:wifi8|zone)\\.[0-9a-f]{12}\\.js/) || [''])[0];";
  const newLoaded = "  const ASSET_SCRIPT_RE = /(?:knowledge-browser|km-conversation|km-workspace|zones-live|wifi8|zone)\\.[0-9a-f]{12}\\.js/g;\n  const LOADED_SCRIPTS = [...new Set([...document.scripts].map((s) => (s.src || '').match(ASSET_SCRIPT_RE) || []).flat())].sort().join(',');\n  const LOADED_SCRIPT = (document.currentScript?.src.match(/(?:wifi8|zone)\\.[0-9a-f]{12}\\.js/) || [''])[0];";
  const oldCheck = "    if (!LOADED_SCRIPT || $('#update-banner')) return;\n    try {\n      const response = await fetch(location.pathname, { cache: 'no-store', credentials: 'same-origin', redirect: 'manual' });\n      const current = response.ok ? ((await response.text()).match(/(?:wifi8|zone)\\.[0-9a-f]{12}\\.js/) || [''])[0] : '';\n      if (!current || current === LOADED_SCRIPT) return;";
  const newCheck = "    if ((!LOADED_SCRIPT && !LOADED_SCRIPTS) || $('#update-banner')) return;\n    try {\n      const response = await fetch(location.pathname, { cache: 'no-store', credentials: 'same-origin', redirect: 'manual' });\n      const html = response.ok ? await response.text() : '';\n      const current = (html.match(/(?:wifi8|zone)\\.[0-9a-f]{12}\\.js/) || [''])[0];\n      const currentAll = [...new Set(html.match(ASSET_SCRIPT_RE) || [])].sort().join(',');\n      if ((!current || current === LOADED_SCRIPT) && (!currentAll || currentAll === LOADED_SCRIPTS)) return;";
  for(const page of pages){
    let html=read(page),found=html.match(/src="(\/(?:wifi8\/wifi8|zones\/zone)\.[a-f0-9]{12}\.js)"/);if(!found)continue;
    let code=read(path.join(root,found[1]));
    if(!code.includes('ASSET_SCRIPT_RE')) {
      code=replaceAll(code,[[oldLoaded,newLoaded],[oldCheck,newCheck]],'asset-update-check '+page);
    }
    const dir=found[1].startsWith('/wifi8/')?wifi:out,ref=save(dir,dir===wifi?'wifi8':'zone',code);assets.add(ref);
    html=html.replace(found[1],ref).replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`);
    fs.writeFileSync(page,html);
  }
  const hub=path.join(root,'hub/index.html');fs.writeFileSync(hub,read(hub).replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`));
  console.log(JSON.stringify({mode:'asset-update-check',assets:[...assets],pages:pages.length+1,priorAssetsPreserved:true}));process.exit(0);
}

// Suggested knowledge actions use the same guarded submission as manual input.
if(process.argv.includes('--extension-actions')) {
  const pages=[path.join(wifi,'index.html'),...fs.readdirSync(out).filter(f=>fs.existsSync(path.join(out,f,'index.html'))).map(f=>path.join(out,f,'index.html'))];
  const before="if (followup) { const input = $('#agent-question'); input.value = followup.dataset.question || ''; input.focus(); return; }";
  const after="if (followup) { if(conversation.active()||state.uploading)return; const input = $('#agent-question'); input.value = followup.dataset.question || ''; followup.disabled=true; askAgent().finally(()=>{followup.disabled=false;}); return; }";
  const assets=new Set();
  for(const page of pages){
    const html=read(page),found=html.match(/src="(\/(?:wifi8\/wifi8|zones\/zone)\.[a-f0-9]{12}\.js)"/);if(!found)continue;
    let code=read(path.join(root,found[1]));if(!code.includes('KMConversation.create'))throw Error('Guarded conversation entry required: '+page);
    if(!code.includes(after))code=replaceAll(code,[[before,after]],'extension action '+page);
    code=code.replace('A suggested follow-up fills the question box; the user decides whether to send it.','A suggested follow-up is an explicit user request; reuse the guarded submit path.');
    const relative=found[1].startsWith('/wifi8/')?'wifi8':'zones',name=relative==='wifi8'?'wifi8':'zone';
    const asset='/'+relative+'/'+name+'.'+blobHash(Buffer.from(code))+'.js';
    fs.writeFileSync(path.join(root,asset),code);fs.writeFileSync(page,html.replace(found[1],asset));assets.add(asset);
  }
  console.log(JSON.stringify({mode:'extension-actions',assets:[...assets],priorAssetsPreserved:true}));process.exit(0);
}

// Incremental shared answer presentation; keep the deployed lifecycle and routing.
if(process.argv.includes('--compact-answers')) {
  const save=(dir,name,code)=>{const file=`${name}.${blobHash(Buffer.from(code))}.js`;fs.writeFileSync(path.join(dir,file),code);return '/'+path.relative(root,path.join(dir,file));};
  const browser=save(root,'knowledge-browser',read(path.join(src,'knowledge-browser.js')));
  const workspace=save(root,'km-workspace',read(path.join(src,'km-workspace.js')));
  const assets=new Set([browser,workspace]);
  const pages=[path.join(wifi,'index.html'),...fs.readdirSync(out).filter(f=>fs.existsSync(path.join(out,f,'index.html'))).map(f=>path.join(out,f,'index.html'))];
  for(const page of pages){
    let html=read(page);const found=html.match(/src="(\/(?:wifi8\/wifi8|zones\/zone)\.[a-f0-9]{12}\.js)"/);if(!found)continue;
    let code=read(path.join(root,found[1]));
    for(const [name,body] of [['agentOutput','return window.KMKnowledgeBrowser.answerBody(value,renderMarkdown)+window.KMKnowledgeBrowser.answerPanels(value);'],['feedbackBar','return window.KMKnowledgeBrowser.feedbackBar(value);']]){
      const pattern=new RegExp('  function '+name+'\\(value\\) \\{[\\s\\S]*?\\n  \\}');
      if(!pattern.test(code))throw Error('Shared answer entry changed: '+name+' '+page);
      code=code.replace(pattern,'  function '+name+'(value) {\n    '+body+'\n  }');
    }
    code=code.replace("const formatTime = (value) => value ? new Date(value).toLocaleString('zh-TW', { hour12: false }) : '—';", "const formatTime = (value) => value ? window.KMKnowledgeBrowser.taipeiTime(value) : '—';");
    code=code.replaceAll("toLocaleTimeString('zh-TW', {hour:","toLocaleTimeString('zh-TW', {timeZone:'Asia/Taipei',hour:");
    code=code.replaceAll("toLocaleDateString('zh-TW', { month:","toLocaleDateString('zh-TW', { timeZone:'Asia/Taipei',month:");
    code=code.replace("const when = (v) => new Date(v).toLocaleString('zh-TW', { hour12: false });", "const when = (v) => window.KMKnowledgeBrowser.taipeiTime(v);");
    code=code.replace(/  function restoredTurns\(turns\) \{[\s\S]*?\n  \}/,`  function restoredTurns(turns) {
    return turns.map(t=>t.role==='user'?'<div class="message user">'+escapeHtml(t.content)+'</div>':t.evidence?agentOutput(t.evidence)+feedbackBar(t.evidence):'<div class="message assistant">'+escapeHtml(t.content)+'</div>').join('');
  }`);
    const dir=found[1].startsWith('/wifi8/')?wifi:out,ref=save(dir,dir===wifi?'wifi8':'zone',code);assets.add(ref);
    html=html.replace(found[1],ref).replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`).replace(/src="\/km-workspace\.[a-f0-9]{12}\.js"/,`src="${workspace}"`);fs.writeFileSync(page,html);
  }
  const hub=path.join(root,'hub/index.html');fs.writeFileSync(hub,read(hub).replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`).replace(/src="\/km-workspace\.[a-f0-9]{12}\.js"/,`src="${workspace}"`));
  console.log(JSON.stringify({mode:'compact-answers',assets:[...assets],priorAssetsPreserved:true}));process.exit(0);
}

// Patch only shared agent lifecycle functions in the currently referenced live assets.
if(process.argv.includes('--stability')) {
  const save=(dir,name,code)=>{const file=`${name}.${blobHash(Buffer.from(code))}.js`;fs.writeFileSync(path.join(dir,file),code);return '/'+path.relative(root,path.join(dir,file));};
  const workspace=save(root,'km-workspace',read(path.join(src,'km-workspace.js')));
  const conversation=save(root,'km-conversation',read(path.join(src,'conversation.js')));
  const pages=[path.join(wifi,'index.html'),...fs.readdirSync(out).filter(f=>fs.existsSync(path.join(out,f,'index.html'))).map(f=>path.join(out,f,'index.html'))];
  const assets=new Set([workspace,conversation]);
  const replace=(code,pattern,value,label)=>{if(!pattern.test(code))throw Error('Shared entry changed: '+label);return code.replace(pattern,value);};
  for(const page of pages){
    let html=read(page),found=html.match(/src="(\/(?:wifi8\/wifi8|zones\/zone)\.[a-f0-9]{12}\.js)"/);if(!found)continue;
    let code=read(path.join(root,found[1]));
    if(!code.includes('KMConversation.create')) {
    code=replace(code,/    if \(response.status === 401\) \{[\s\S]*?\n    \}/,'','login');
    code=code.replace("if (!response.ok) throw new Error(errorText(payload?.detail) || `請求失敗 (${response.status})`);","if (!response.ok) return window.KMWorkspace.failure(response,path,payload || {});");
    code=replace(code,/  function historyForRequest\(\) \{[^\n]+\n[^\n]+\n  \}/,"  function historyForRequest() { return conversation.history(); }",'history');
    code=replace(code,/  async function pollAgent\(taskId\) \{[\s\S]*?\n  \}/,'','old polling');
    code=replace(code,/  const CONVERSATION_KEY = [\s\S]*?\n  function restoredTurns/,
`  const MAX_TURNS = 60;
  const conversation = window.KMConversation.create({state,api,output:agentOutput,escapeHtml,feedback:feedbackBar});
  function saveConversation() { conversation.save(); }
  function loadConversation() { return []; }
  function restoredTurns`,'storage');
    code=replace(code,/  async function streamAgent\(taskId, live\) \{[\s\S]*?\n  \}/,'','old stream polling');
    code=replace(code,/  async function askAgent\(\) \{[\s\S]*?\n  \}/,
`  async function askAgent() {
    const input=$('#agent-question'),question=input.value.trim();if(!question||conversation.active())return;
    if(state.uploading){attachStatus('檔案還在讀取中，請稍候再送出。','error');return;}
    $('#conversation').insertAdjacentHTML('beforeend','<div class="message user">'+escapeHtml(question)+'</div>');input.value='';
    await conversation.submit(question,state.files.map(f=>f.file_id));
  }`,'submit');
    code=replace(code,/    if \(!state.conversation.length\) state.conversation = loadConversation\(\);[\s\S]*?    if \(token !== state.renderToken\) return;/,
`    await conversation.ready;
    state.files=state.files.filter(f=>conversation.files().includes(f.file_id));
    state.conversation=await conversation.restore();
    if (token !== state.renderToken) return;`,'restore');
    code=code.replace("    $('#agent-submit').addEventListener('click', askAgent);",`    $('#agent-submit').addEventListener('click', askAgent);
    $('#agent-question').value=conversation.draft();
    $('#agent-question').addEventListener('input',event=>conversation.draft(event.target.value));
    if(conversation.active())setTimeout(()=>conversation.resume(),0);`);
    code=replace(code,/    \$\('#agent-new'\)\.addEventListener\('click', \(\) => \{[\s\S]*?\n    \}\);/,
`    $('#agent-new').addEventListener('click', async () => {
      const files=[...state.files];await conversation.reset();
      state.files=[];files.forEach(f=>removeFile(f.file_id));
      $('#agent-question').value='';$('#agent-submit').disabled=false;
      $('#conversation').innerHTML='<div class="message assistant">已開始新對話。</div>';
    });`,'reset');
    code=code.replace('    renderAttachments();','    conversation.files(state.files.map(f=>f.file_id));\n    renderAttachments();');
    code=code.replace("else await renderRoute();","else if(state.route==='ai'&&conversation.active())return;else await renderRoute();");
    code=code.replace(/const LOADED_SCRIPT = [^\n]+;/,"const LOADED_SCRIPT = (document.currentScript?.src.match(/(?:wifi8|zone)\\.[0-9a-f]{12}\\.js/) || [''])[0];");
    code=code.replace("fetch('/wifi8/', { cache:","fetch(location.pathname, { cache:");
    code=code.replace(/\.match\(\/wifi8\\\.\[0-9a-f\]/g,'.match(/(?:wifi8|zone)\\.[0-9a-f]');
    }
    code=code.replace("state.files = (await api('/api/wifi8/files')).files || [];","state.files = ((await api('/api/wifi8/files')).files || []).filter(f=>conversation.files().includes(f.file_id)||state.files.some(x=>x.file_id===f.file_id));");
    code=code.replace("state.files.push(await api('/api/wifi8/files', { method: 'POST', headers: FILE_HEADERS, body: form }));","state.files.push(await api('/api/wifi8/files', { method: 'POST', headers: FILE_HEADERS, body: form }));conversation.files(state.files.map(f=>f.file_id));");
    code=code.replace("state.files = state.files.filter((f) => f.file_id !== fileId); renderAttachments();","state.files = state.files.filter((f) => f.file_id !== fileId);conversation.files(state.files.map(f=>f.file_id)); renderAttachments();");
    code=code.replace(/(conversation\.files\(state\.files\.map\(f=>f\.file_id\)\);)(?:\1)+/g,'$1');
    const dir=found[1].startsWith('/wifi8/')?wifi:out,ref=save(dir,dir===wifi?'wifi8':'zone',code);assets.add(ref);
    html=html.replace(found[1],ref).replace(/src="\/km-workspace\.[a-f0-9]{12}\.js"/,`src="${workspace}"`);
    html=html.replace(/  <script src="\/km-conversation\.[a-f0-9]{12}\.js" defer><\/script>\n/g,'');
    html=html.replace(`  <script src="${ref}"`,`  <script src="${conversation}" defer></script>\n  <script src="${ref}"`);
    fs.writeFileSync(page,html);
  }
  const hub=path.join(root,'hub/index.html');fs.writeFileSync(hub,read(hub).replace(/src="\/km-workspace\.[a-f0-9]{12}\.js"/,`src="${workspace}"`));
  console.log(JSON.stringify({mode:'stability',assets:[...assets],pages:pages.length,priorAssetsPreserved:true}));process.exit(0);
}

// Incremental AI evidence update; preserve all other live code and historical hashed assets.
if(process.argv.includes('--ai-core')) {
  const save=(dir,name,code)=>{const file=`${name}.${blobHash(Buffer.from(code))}.js`;fs.writeFileSync(path.join(dir,file),code);return '/'+path.relative(root,path.join(dir,file));};
  const browser=save(root,'knowledge-browser',read(path.join(src,'knowledge-browser.js')));
  const pages=[path.join(wifi,'index.html'),...fs.readdirSync(out).filter(f=>fs.existsSync(path.join(out,f,'index.html'))).map(f=>path.join(out,f,'index.html'))];
  const liveEntry=save(out,'live-zone-entry',read(path.join(src,'live-zone-entry.js')));
  const assets=new Set([browser,liveEntry]);
  for(const page of pages){
    let html=read(page);const found=html.match(/src="(\/(?:wifi8\/wifi8|zones\/zone)\.[a-f0-9]{12}\.js)"/);if(!found)continue;
    let code=read(path.join(root,found[1]));const pattern=/  function groundingPanel\(grounding\) \{[\s\S]*?\n  \}\n/;
    if(!pattern.test(code))throw Error('Grounding entry changed: '+page);
    code=code.replace(pattern,'  function groundingPanel(grounding) {\n    return window.KMKnowledgeBrowser?.groundingPanel(grounding) || "<p>依據檢核未完成。</p>";\n  }\n');
    code=code.replace(/我會使用[^<`\n]+文件與版本關係回答，並保留引用。/g,'我會先判斷查詢類型；文件與業務資料依授權查詢，一般技術知識會另外標示。').replaceAll('回答以目前匯入資料為準','依據類型與能力限制會隨回答標示');
    const dir=found[1].startsWith('/wifi8/')?wifi:out;const ref=save(dir,dir===wifi?'wifi8':'zone',code);assets.add(ref);
    if(['admin','cpe','smallcell'].includes(path.basename(path.dirname(page))))html=html.replace(/  <script src="\/zones\/zones-data\.[a-f0-9]{12}\.js" defer><\/script>\n/, '').replace(/  <script src="\/zones\/zones-mock\.[a-f0-9]{12}\.js" defer><\/script>/, `  <script src="${liveEntry}" defer></script>`).replace(/src="\/zones\/live-zone-entry\.[a-f0-9]{12}\.js"/,`src="${liveEntry}"`);
    html=html.replace(found[1],ref).replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`);fs.writeFileSync(page,html);
  }
  const hub=path.join(root,'hub/index.html');fs.writeFileSync(hub,read(hub).replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`));
  console.log(JSON.stringify({mode:'ai-core',assets:[...assets],pages:pages.length,priorAssetsPreserved:true}));process.exit(0);
}

// Incremental build of the existing live pages; keep every previous hashed asset.
// The legacy demo generator below is deliberately not used for this mode.
if (process.argv.includes('--knowledge-browser')) {
  const asset = (dir, name, code) => {
    const file = `${name}.${blobHash(Buffer.from(code))}.js`;
    fs.writeFileSync(path.join(dir,file),code); return file;
  };
  const browserFile = asset(root,'knowledge-browser',read(path.join(src,'knowledge-browser.js')));
  const pages = [path.join(wifi,'index.html'), ...fs.readdirSync(out).filter(f=>fs.existsSync(path.join(out,f,'index.html'))).map(f=>path.join(out,f,'index.html'))];
  const replaceScript = (html, ref, newRef) => html.replace(ref,newRef);
  for (const page of pages) {
    let html = read(page);
    const found = html.match(/src="(\/(?:wifi8\/wifi8|zones\/zone)\.[0-9a-f]{12}\.js)"/);
    if (!found) continue;
    const old = read(path.join(root,found[1]));
    const pattern = /  async function renderDocuments\(token\) \{[\s\S]*?\n  \}\n\n  \/\/ Figures/;
    if (!pattern.test(old)) throw new Error('Live document page entry changed: '+page);
    let code = old.replace(pattern,`  async function renderDocuments(token) {
    await window.KMKnowledgeBrowser.mount(content,{zone:document.documentElement.dataset.zone || 'wifi'});
  }

  // Figures`);
    // Preserve the deployed table-aware renderer; carry source task IDs to
    // the trusted export API for both fresh answers and restored history.
    if (code.includes('function assistantMessage(html)')) {
      code = code.replace('function assistantMessage(html)', "function assistantMessage(html, taskId = '')");
      code = code.replace('return `<div class="message assistant markdown"${html.includes', 'return `<div class="message assistant markdown" data-km-task="${escapeHtml(taskId)}"${html.includes');
      code = code.replace('assistantMessage(renderMarkdown(shown))', "assistantMessage(renderMarkdown(shown), value.task_id || '')");
      code = code.replace('assistantMessage(renderMarkdown(m.content))', "assistantMessage(renderMarkdown(m.content), m.task_id || '')");
    }
    code = code.replace('assistantMessage(renderMarkdown(t.content))', "assistantMessage(renderMarkdown(t.content), t.task_id || '')");
    code = code.replace("<div class=\"message assistant markdown\">${renderMarkdown(shown)}", "<div class=\"message assistant markdown\" data-km-task=\"${escapeHtml(value.task_id || '')}\">${renderMarkdown(shown)}");
    code = code.replace("<div class=\"message assistant markdown\">${renderMarkdown(t.content)}", "<div class=\"message assistant markdown\" data-km-task=\"${escapeHtml(t.task_id || '')}\">${renderMarkdown(t.content)}");
    code = code.replace("{role:'assistant',content:result.answer_main", "{role:'assistant',task_id:result.task_id,content:result.answer_main");
    code = code.replace("{role:'assistant',task_id:result.task_id,content:", "{role:'assistant',task_id:result.task_id,continuation:String(result.stop_reason || '').startsWith('clarification'),content:");
    if (!code.includes('KMKnowledgeBrowser?.answerEvidence')) {
      code = code.replace('${extensionPanel(value)}${groundingPanel(value.grounding)}', '${extensionPanel(value)}${window.KMKnowledgeBrowser?.answerEvidence(value) || ""}${groundingPanel(value.grounding)}');
    }
    if (!code.includes('KMKnowledgeBrowser.restoreConversation')) {
      code = code.replace('if (!state.conversation.length) state.conversation = loadConversation();', `if (!state.conversation.length) state.conversation = loadConversation();
    if (window.KMKnowledgeBrowser) state.conversation = await window.KMKnowledgeBrowser.restoreConversation(state.conversation, id => api('/api/wifi8/agent/' + encodeURIComponent(id)));
    if (token !== state.renderToken) return;`);
    }
    const dir = found[1].startsWith('/wifi8/') ? wifi : out;
    const name = dir === wifi ? 'wifi8' : 'zone';
    const file = asset(dir,name,code);
    const ref = '/' + path.relative(root,path.join(dir,file));
    html = replaceScript(html,found[1],ref);
    html = html.replace(/  <script src="\/knowledge-browser\.[0-9a-f]{12}\.js" defer><\/script>\n/g,'');
    html = html.replace(`  <script src="${ref}"`,`  <script src="/${browserFile}" defer></script>
  <script src="${ref}"`);
    html = html.replace('示範資料 · 內容依目前匯入版本提供','內容依目前來源授權提供').replace('內容依目前匯入版本提供','內容依目前來源授權提供');
    fs.writeFileSync(page,html);
  }
  const hubCode = `(() => {
'use strict';
${['hub-1-data.js','hub-2-view.js'].map(f=>read(path.join(src,f))).join('\n')}
})();
`;
  const hubFile = asset(out,'hub',hubCode);
  const hubPage = path.join(root,'hub','index.html');
  let hub = read(hubPage).replace(/  <script src="\/zones\/zones-data\.[0-9a-f]{12}\.js" defer><\/script>\n/,'');
  hub = hub.replace(/  <script src="\/knowledge-browser\.[0-9a-f]{12}\.js" defer><\/script>\n/g,'');
  hub = hub.replace(/  <script src="\/zones\/hub\.[0-9a-f]{12}\.js" defer><\/script>/,`  <script src="/${browserFile}" defer></script>
  <script src="/zones/${hubFile}" defer></script>`);
  hub = hub.replace('除 WiFi 專區外，其餘專區為示範資料','來源、數量及分類依目前登入權限提供');
  hub = hub.replace('大家最近在問<small>','常見查詢範例<small>');
  fs.writeFileSync(hubPage,hub);
  console.log(JSON.stringify({browserFile,hubFile,pages:pages.length,priorAssetsPreserved:true}));
  process.exit(0);
}

const wifiFiles = fs.readdirSync(wifi);
const jsName = wifiFiles.find((f) => /^wifi8\.[0-9a-f]{12}\.js$/.test(f));
const cssName = wifiFiles.find((f) => /^wifi8\.[0-9a-f]{12}\.css$/.test(f));
if (!jsName || !cssName) throw new Error('WiFi page assets not found');

const zoneJsRules = [
  ["  const navGroups = [", "  const ZONE = window.KM_ZONE_CONFIG;\n  const navGroups = ["],
  ["['ai', '♙', 'WiFi 知識助理', true]", "['ai', '♙', ZONE.assistant, true]"],
  ["ai: ['WiFi 知識助理', '使用現有 WiFi Agent 進行可追溯問答'],", "ai: [ZONE.assistant, `使用${ZONE.label}文件與 ${ZONE.short} Agent 進行可追溯問答`],"],
  ["research: ['研究主題', '建立與管理 WiFi 研究主題'],", "research: ['研究主題', `建立與管理 ${ZONE.short} 研究主題`],"],
  ["'wfa-downloads': ['WFA 下載', '管理 Wi-Fi Alliance 文件來源'],", "'wfa-downloads': ['文件下載', '管理文件來源'],"],
  ["$('#page-title').textContent = 'WiFi 知識專區';", "$('#page-title').textContent = ZONE.label;"],
  ["document.title = `${title} · WiFi 知識專區`;", "document.title = `${title} · ${ZONE.label}`;"],
  ['placeholder="ELR、NPCA、WFA ID…"', 'placeholder="${ZONE.placeholder}"'],
  ["hit.wfa_document_id ? `WFA ${hit.wfa_document_id}` : ''", "hit.wfa_document_id ? `${ZONE.idLabel} ${hit.wfa_document_id}` : ''"],
  ["item.wfa_document_id ? `WFA ${item.wfa_document_id}` : ''", "item.wfa_document_id ? `${ZONE.idLabel} ${item.wfa_document_id}` : ''"],
  ["['WFA ID',doc.wfa_document_id]", "[ZONE.idLabel,doc.wfa_document_id]"],
  ['placeholder="輸入中文短詞、縮寫或 WFA ID"', 'placeholder="輸入中文短詞、縮寫或${ZONE.idLabel}"'],
  ["${s.sources.wfa} 份 WFA・", "${s.sources.wfa} 份${ZONE.sourceLabel}・"],
  ["正在調用 WiFi Agent…", "正在調用 ${ZONE.short} Agent…"],
  ["panel('WiFi 知識助理', ", "panel(ZONE.assistant, "],
  ["我會使用 WiFi 專區的文件與版本關係回答，並保留引用。", "我會使用${ZONE.label}的文件與版本關係回答，並保留引用。"],
  ['placeholder="例如：ELR 的規格重點是什麼？"', 'placeholder="${ZONE.example}"'],
  ["'wifi8.conversation.v1'", "`km.zone.${ZONE.id}.conversation.v1`"],
  ['<span class="feed-kicker">Wifi 最新動態資訊</span><h2>Wifi 最新動態資訊</h2>', '<span class="feed-kicker">${ZONE.feedKicker}</span><h2>${ZONE.feedTitle}</h2>'],
  ["IEEE 802.11bn (UHR) 進度", "${ZONE.timelineLabel}"],
  // The WiFi page now says "daily" (its digest runs every morning); the other zones keep their demo wording, so these go back to what they were.
  ["'<p class=\"feed-empty\">目前沒有符合 Wi-Fi 的新動態。</p>'", "`<p class=\"feed-empty\">本週沒有符合 ${ZONE.short} 的新動態。</p>`"],
  ["尚未產生。每天早上 8:00 排程執行後會顯示在這裡。", "週報尚未產生。每週排程執行後會顯示在這裡。"],
  ['<div class="feed-section">最新重點</div>', '<div class="feed-section">本週重點</div>'],
  ['data-feed-tab="digest">每日動態<', 'data-feed-tab="digest">每週週報<'],
  ["const dg = feedState.data && feedState.data.digest; const when = (v) => new Date(v).toLocaleString('zh-TW', { hour12: false });\n    $('#feed-stamp').textContent = dg && dg.generated_at ? `內容更新 ${when(dg.generated_at)}${dg.checked_at && dg.checked_at !== dg.generated_at ? `　最後檢查 ${when(dg.checked_at)}（無更新的新聞）` : ''}` : '';",
    "const made = feedState.data && feedState.data.digest && feedState.data.digest.generated_at;\n    $('#feed-stamp').textContent = made ? `週報更新 ${new Date(made).toLocaleString('zh-TW', { hour12: false })}` : '';"],
  ["WiFi 專區已更新", "本專區已更新"],
];

const zoneJs = replaceAll(read(path.join(wifi, jsName)), zoneJsRules, 'zone.js');
const zoneJsFile = `zone.${blobHash(Buffer.from(zoneJs))}.js`;

const cssBuffer = fs.readFileSync(path.join(wifi, cssName));
const zoneCssFile = `zone.${blobHash(cssBuffer)}.css`;

const mockParts = fs.readdirSync(src).filter((f) => /^mock-\d+-.*\.js$/.test(f)).sort().map((f) => read(path.join(src, f)));
const mockJs = `(() => {\n'use strict';\n${mockParts.join('\n')}})();\n`;
const mockFile = `zones-mock.${blobHash(Buffer.from(mockJs))}.js`;

const dataParts = fs.readdirSync(src).filter((f) => /^data-.*\.js$/.test(f)).sort().map((f) => read(path.join(src, f)));
const dataJs = `window.KM_ZONES = window.KM_ZONES || {};\n${dataParts.join('\n')}`;
const dataFile = `zones-data.${blobHash(Buffer.from(dataJs))}.js`;

// Zone ids and texts come from the data files (the same objects the page reads at run time).
const sandbox = { window: {} };
new Function('window', dataJs)(sandbox.window);
const zones = sandbox.window.KM_ZONES;

// The answer-export script is shared by every page with an assistant; it lives at the web root next to the other shared assets.
const exportJs = read(path.join(src, 'km-export.js'));
const exportFile = `km-export.${blobHash(Buffer.from(exportJs))}.js`;

// The WiFi page itself carries one line for the export script; the zones get their own line from the rules below, so it is removed from the
// template here. A WiFi page that points at an older copy of the script stops the build instead of quietly missing the new one.
const EXPORT_TAG = /^[ \t]*<script src="\/km-export\.([0-9a-f]{12})\.js" defer><\/script>\n/m;
const wifiIndex = read(path.join(wifi, 'index.html'));
const wifiExportTag = wifiIndex.match(EXPORT_TAG);
if (wifiExportTag && wifiExportTag[1] !== exportFile.split('.')[1]) throw new Error(`WiFi index.html loads km-export.${wifiExportTag[1]}.js, expected ${exportFile}`);
const indexTemplate = wifiIndex.replace(EXPORT_TAG, '');
const indexRules = (z) => [
  ['<html lang="zh-Hant">', `<html lang="zh-Hant" data-zone="${z.id}">`],
  ['<title>WiFi 知識專區</title>', `<title>${z.label}</title>`],
  ['/wifi8/wifi8.957774158ba4.css', `/zones/${zoneCssFile}`],
  ['aria-label="WiFi 知識專區導覽"', `aria-label="${z.label}導覽"`],
  ['aria-label="WiFi 知識專區首頁"', `aria-label="${z.label}首頁"`],
  ['<small>WiFi knowledge zone</small>', `<small>${z.brand}</small>`],
  ['<h1 id="page-title">WiFi 知識專區</h1>', `<h1 id="page-title">${z.label}</h1>`],
  ['正在讀取 WiFi 知識專區…', `正在讀取${z.label}…`],
  ['aria-label="Wifi 最新動態資訊"', `aria-label="${z.feedTitle}"`],
  ['<span>WiFi Knowledge Zone · KM DEV</span><span>內容依目前匯入版本提供</span>', `<span>${z.brandTitle} · KM DEV</span><span>示範資料 · 內容依目前匯入版本提供</span>`],
  ['WiFi 知識專區需要 JavaScript 才能顯示。', `${z.label}需要 JavaScript 才能顯示。`],
  ['<a class="back-link" href="/chat-v2.html">返回知識中樞</a>', '<a class="back-link" href="/hub/">返回知識中樞</a>'],
  [`<script src="/wifi8/${jsName}" defer></script>`, `<script src="/zones/${dataFile}" defer></script>\n  <script src="/zones/${mockFile}" defer></script>\n  <script src="/zones/${zoneJsFile}" defer></script>\n  <script src="/${exportFile}" defer></script>`],
];
if (!read(path.join(wifi, 'index.html')).includes('/wifi8/wifi8.957774158ba4.css')) throw new Error('WiFi index.html no longer uses the expected style sheet');

// Clean earlier output, then write.
// The home page (/hub/): its own script and style sheet, the zones' sample data and the WiFi style sheet.
const hubJs = `(() => {\n'use strict';\n${fs.readdirSync(src).filter((f) => /^hub-\d+-.*\.js$/.test(f)).sort().map((f) => read(path.join(src, f))).join('\n')}})();\n`;
const hubJsFile = `hub.${blobHash(Buffer.from(hubJs))}.js`;
const hubCss = read(path.join(src, 'hub.css'));
const hubCssFile = `hub.${blobHash(Buffer.from(hubCss))}.css`;
const hubHtml = replaceAll(read(path.join(src, 'hub-template.html')), [['{{BASECSS}}', zoneCssFile], ['{{HUBCSS}}', hubCssFile], ['{{DATA}}', dataFile], ['{{HUBJS}}', hubJsFile]], 'hub index');

for (const f of fs.readdirSync(out)) if (/^(zone|zones-mock|zones-data|hub)\.[0-9a-f]{12}\.(js|css)$/.test(f)) fs.unlinkSync(path.join(out, f));
for (const f of fs.readdirSync(root)) if (/^km-export\.[0-9a-f]{12}\.js$/.test(f)) fs.unlinkSync(path.join(root, f));
fs.writeFileSync(path.join(root, exportFile), exportJs);
fs.writeFileSync(path.join(out, hubJsFile), hubJs);
fs.writeFileSync(path.join(out, hubCssFile), hubCss);
fs.mkdirSync(path.join(root, 'hub'), { recursive: true });
fs.writeFileSync(path.join(root, 'hub', 'index.html'), hubHtml);
fs.writeFileSync(path.join(out, zoneJsFile), zoneJs);
fs.writeFileSync(path.join(out, zoneCssFile), cssBuffer);
fs.writeFileSync(path.join(out, mockFile), mockJs);
fs.writeFileSync(path.join(out, dataFile), dataJs);
for (const z of Object.values(zones)) {
  fs.mkdirSync(path.join(out, z.id), { recursive: true });
  fs.writeFileSync(path.join(out, z.id, 'index.html'), replaceAll(indexTemplate, indexRules(z), `index ${z.id}`));
}
// CPE and Smallcell were folded into the 4G/5G zone: their old addresses (and bookmarks) lead there.
const MERGED_INTO_MOBILE = ['cpe', 'smallcell'];
for (const id of MERGED_INTO_MOBILE) {
  fs.mkdirSync(path.join(out, id), { recursive: true });
  fs.writeFileSync(path.join(out, id, 'index.html'), `<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>已併入 4G/5G 知識專區</title>
<meta http-equiv="refresh" content="0; url=/zones/mobile/#/overview"></head>
<body><p>CPE 與 Smallcell 已併入 <a href="/zones/mobile/#/overview">4G/5G 知識專區</a>。</p>
<script>location.replace('/zones/mobile/' + location.search + (location.hash || '#/overview'));</script></body></html>
`);
}
console.log(JSON.stringify({ zones: Object.keys(zones), zoneJsFile, zoneCssFile, mockFile, dataFile, exportFile }, null, 1));
