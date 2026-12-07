// Focused release compatibility: retain existing controls and server task lineage.
const assert=require('assert'),fs=require('fs'),path=require('path'),vm=require('vm');
const root=path.resolve(__dirname,'../../frontend'),seen=new Set();
for(const page of ['wifi8/index.html','zones/csit/index.html','zones/cpe/index.html']){
 const html=fs.readFileSync(path.join(root,page),'utf8');
 const ref=html.match(/src="(\/(?:zones\/zone|wifi8\/wifi8)\.[a-f0-9]{12}\.js)"/)[1];
 if(page==='zones/csit/index.html'){
  assert(html.includes('/km-llm-select.'),'existing model selector removed');
  assert(html.includes('/zones/csit/rca-nav.'),'existing RCA navigation removed');
 }
 if(seen.has(ref))continue;seen.add(ref);
 const code=fs.readFileSync(path.join(root,ref),'utf8');
 assert(code.includes('KMKnowledgeBrowser.mount'),'new classification browser missing');
 const begin=code.indexOf('  function agentOutput('),end=code.indexOf('  async function pollAgent(',begin);
 let funcs=code.slice(begin,end);
 const helper=code.split('\n').find(line=>line.includes('function assistantMessage('));if(helper)funcs=helper+'\n'+funcs;
 const history=code.indexOf('  function restoredTurns(');funcs+=code.slice(history,code.indexOf('  // Progress',history));
 const context={window:{},escapeHtml:x=>String(x||'').replace(/"/g,'&quot;'),renderMarkdown:x=>x,extensionPanel:()=>'',groundingPanel:()=>'',citationItem:()=>'',chartHtml:()=>''};
 vm.createContext(context);vm.runInContext(funcs,context);
 assert(context.agentOutput({task_id:'server-task',answer:'answer'}).includes('data-km-task="server-task"'));
 assert(context.restoredTurns([{role:'assistant',content:'answer',task_id:'history-task'}]).includes('data-km-task="history-task"'));
 assert(context.restoredTurns([{role:'assistant',content:'old answer'}]).includes('data-km-task=""'));
}
console.log('PASS: three deployed renderer variants retain task lineage; RCA and model controls preserved');
