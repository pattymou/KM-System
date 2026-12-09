// Legacy page aliases use the existing zone API; never synthesize documents or answers in the browser.
(() => {
 'use strict';
 const id=document.documentElement.dataset.zone;
 const apiZone={admin:'admin',cpe:'mobile',smallcell:'mobile'}[id];
 if(!apiZone)throw Error('Unsupported live zone entry');
 const label=document.querySelector('#page-title')?.textContent || '知識專區';
 window.KM_ZONE_CONFIG={id,label,short:label,assistant:label+'助理',idLabel:'文件代碼',sourceLabel:'來源授權文件',placeholder:'輸入文件名稱或關鍵字…',example:'請說明想查的資料',feedKicker:'Knowledge Updates',feedTitle:'知識動態'};
 const original=window.fetch.bind(window);
 window.fetch=(input,init)=>{
  const url=new URL(typeof input==='string'?input:input.url,location.href);
  if(url.origin!==location.origin||!url.pathname.startsWith('/api/wifi8/'))return original(input,init);
  const target='/api/zones/'+apiZone+'/'+url.pathname.slice('/api/wifi8/'.length)+url.search;
  return original(typeof input==='string'?target:new Request(target,input),init);
 };
})();
