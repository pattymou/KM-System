// URL hints are presentation only; every destination API keeps its own authorization.
function showKeeperHandoff(){
 const params=new URLSearchParams(location.search),cap=capabilities[params.get('keeper_capability')],question=params.get('q');
 if(!cap||!question||!cap.zones.some(id=>location.pathname.startsWith('/zones/'+id+'/')))return;
 const box=document.createElement('aside');box.id='keeper-handoff';box.className='workspace-notice';box.setAttribute('role','note');
 const original=document.createElement('p');original.textContent='原始問題：'+question.slice(0,300);box.append(original);
 if(cap.status==='unavailable'){const note=document.createElement('p');note.textContent=cap.limitation;box.append(note);}
 const target=document.querySelector('.workspace-body')||document.querySelector('main');if(target)target.before(box);else document.body.prepend(box);
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',showKeeperHandoff,{once:true});else showKeeperHandoff();
