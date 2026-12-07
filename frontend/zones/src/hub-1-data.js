// Home data reads reuse the owner/instance-bound, source-revalidated receipts.
const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const home = {group:'',feedSequence:0,feedPromise:null,modelStarted:false,models:[],files:[],filesConfig:null,busy:false,lastTask:null,history:[]};
const examples=['WiFi 8 有哪些新技術？','最近有哪些測試報告？','如何分析吞吐量異常？','設備儀器的使用規範？'];
const groups=[['','全部'],['external','外部技術資訊'],['csit_report','測試報告'],['csit_document','技術文件']];
async function api(url, options={}) {
 const response=await fetch(url,{credentials:'same-origin',cache:'no-store',...options,headers:{Accept:'application/json',...options.headers}});
 const data=await response.json().catch(()=>({}));
 if(!response.ok){if(response.status===401)location.replace('/login.html?next=%2Fhub%2F');throw Error(window.KMWorkspace.errorMessage(typeof data.detail==='object'?data.detail.message:data.detail)||`目前無法完成操作 (${response.status})`);}
 return data;
}
const documentList=()=>'/hub/'+(home.group?'?source_group='+encodeURIComponent(home.group):'')+'#documents';
function originalLink(value){try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:'';}catch(_){return '';}}
