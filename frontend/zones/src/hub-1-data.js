// The existing hub reads current-instance, source-authorized metadata only.
const DAY = 86400000;
const GROUPS = [
  {label:'技術類',ids:['wifi','mobile','broadband']},
  {label:'測試與認證類',ids:['csit','cert','integrations']},
  {label:'資源與管理類',ids:['equipment','lab','admin']},
];
const META = {
  wifi:{icon:'⌁',url:'/wifi8/'},mobile:{icon:'◌'},broadband:{icon:'≋'},csit:{icon:'◈'},
  cert:{icon:'✦'},integrations:{icon:'⌕'},equipment:{icon:'▣'},lab:{icon:'⚗'},admin:{icon:'▤'},
};
for (const [id,label,icon,url] of window.KMWorkspace.zones) META[id]={...META[id],label,icon,url};
let sourceOverview = [];
const zoneUrl = (id, route = 'overview') => `${META[id].url || '/zones/'+id+'/'}#/${route}`;
async function readApi(path) {
  const response = await fetch(path,{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}});
  if (response.status===401) { location.assign('/login.html?next=%2Fhub%2F'); throw new Error('登入已過期'); }
  if (!response.ok) throw new Error(`目前無法讀取知識來源 (${response.status})`);
  return response.json();
}
async function loadAll(force, onUpdate, onError) {
  const data=await window.KMWorkspace.catalog('/api/knowledge/catalog?zone=all&page_size=1',{force,onUpdate:value=>onUpdate(catalogData(value)),onError});
  return catalogData(data);
}
function catalogData(data) {
  sourceOverview = data.overview.sources || [];
  const out={};
  (data.overview.zones || []).forEach(z => {
    META[z.id] = {...META[z.id],label:z.label,live:true,tagline:'依目前登入身分顯示可讀來源',url:META[z.id]?.url || `/zones/${z.id}/`};
    const docs=z.items || [];
    const events=docs.filter(d=>d.source_kind!=='daily_digest').map(d => ({zone:z.id,type:'new_document',time:Date.parse(d.document_date)||0,title:d.title,publisher:d.publisher,role:d.document_role,version:d.version_label}));
    out[z.id]={id:z.id,ok:z.ok,current:z.current,history:z.history,events,
      items:docs.filter(d=>d.source_kind==='daily_digest').map(d=>({zone:z.id,source:d.publisher,time:Date.parse(d.document_date)||0,title:d.title,summary:d.summary,url:d.origin_url})),
      recent:docs.map(d=>({...d,zone:z.id,date:d.document_date})),highlights:[],attention:[],
      week:z.week || 0,latest:events[0]||null};
  });
  return out;
}
