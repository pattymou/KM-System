/* Shared, receipt-only two-hour conversation recovery. Answers stay in memory. */
(() => {
  'use strict';
  const PREFIX='km.chat.v2:',TTL=7200000;
  const storage={get:k=>{try{return JSON.parse(sessionStorage.getItem(k)||'null');}catch(_){return null;}},set:(k,v)=>{try{const safe=k.startsWith(PREFIX)?{...v,turns:(v.turns||[]).map(({value,error,...t})=>t)}:v;sessionStorage.setItem(k,JSON.stringify(safe));}catch(_){}},remove:k=>{try{sessionStorage.removeItem(k);}catch(_){}}};
  function purge(){try{for(const k of Object.keys(sessionStorage))if(k.startsWith(PREFIX)||/conversation|returnRoute/.test(k))sessionStorage.removeItem(k);}catch(_){}}
  const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('km.chat.auth'):null;
  const revoke=()=>{purge();window.dispatchEvent(new CustomEvent('km-auth-blocked',{detail:{kind:'revoked',remote:true}}));};
  if(channel)channel.onmessage=revoke;
  const realFetch=window.fetch.bind(window);
  window.fetch=(input,options)=>{const u=new URL(typeof input==='string'?input:input.url,location.origin);if(u.origin===location.origin&&u.pathname.endsWith('/auth/logout')){purge();channel?.postMessage('logout');window.dispatchEvent(new CustomEvent('km-auth-blocked',{detail:{kind:'revoked'}}));}return realFetch(input,options);};
  window.KMConversation={create(adapter){
    const {state,api,output,escapeHtml}=adapter;
    let slot,record,epoch=0,running=false,preparing=false,blocked=false;
    const missingReference='任務尚未建立或參照已到期，無法自動恢復；問題已放回輸入欄，請確認後按「送出問題」。';
    const uuid=()=>crypto.randomUUID();
    const fresh=()=>({id:uuid(),updated:Date.now(),turns:[],files:[],draft:''});
    const persist=()=>{if(blocked)return;record.turns=record.turns.slice(-30);record.updated=Date.now();storage.set(slot,record);};
    const valid=token=>token===epoch;
    const paint=(text)=>{const el=document.querySelector('#agent-wait .live-status');if(el)el.textContent=text;};
    async function initialize(){
      const me=await window.KMWorkspace.ready;
      const owner=[location.origin,me.conversation_scope||me.user_id+':'+me.instance_id].join(':');
      const previous=storage.get('km.chat.owner');if(previous&&previous!==owner){purge();channel?.postMessage('account-switch');}
      storage.set('km.chat.owner',owner);
      slot=PREFIX+owner+':'+(document.documentElement.dataset.zone||'wifi');
      record=storage.get(slot);if(!record||Date.now()-record.updated>TTL||!Array.isArray(record.turns))record=fresh();
      for(const turn of record.turns)if(turn.status==='not_submitted')turn.error='問題尚未受理，請確認輸入欄後按「送出問題」。';
      // Old unscoped plaintext answers are never migrated into an authenticated conversation.
      try{for(const k of Object.keys(sessionStorage))if(k.includes('conversation.v1'))sessionStorage.removeItem(k);}catch(_){}
      persist();return record;
    }
    const ready=initialize();ready.catch(()=>{});
    function requestBody(turn){return {question:turn.question,conversation_id:record.id,request_id:turn.request_id,file_ids:turn.files||[],history:record.turns.filter(t=>t!==turn&&t.task_id&&t.status==='completed').slice(-8).map(t=>({role:'assistant',task_id:t.task_id,content:''}))};}
    function turns(){return record.turns.flatMap(t=>[{role:'user',content:t.question},...(t.value?[{role:'assistant',task_id:t.task_id,content:t.value.answer_main||t.value.answer||t.value.error||'',evidence:t.value}]:t.error?[{role:'assistant',content:t.error}]:[])]);}
    async function restore(){
      await ready;const token=epoch;
      for(const turn of record.turns)delete turn.value;
      const recent=record.turns.slice(-8);let cursor=0;
      for(const turn of recent)if(turn.recovery==='missing_reference')turn.error=missingReference;
      const worker=async()=>{while(cursor<recent.length){
        const turn=recent[cursor++];if(!turn.task_id||turn.status!=='completed')continue;
        try{const value=await api('/api/wifi8/agent/'+encodeURIComponent(turn.task_id));if(!valid(token))return;if(value.status==='completed')turn.value=value;else turn.error=value.error||'任務尚未完成。';}
        catch(error){if(!valid(token))return;turn.value=null;turn.error=error.status===404?'任務已到期，請重新查詢。':error.message;}
      }};
      await Promise.all([worker(),worker(),worker()]);if(!valid(token))return [];
      state.conversation=turns();return state.conversation;
    }
    function pending(){return record?.turns.find(t=>['sending','pending'].includes(t.status));}
    function waitBox(){const conversation=document.querySelector('#conversation');if(conversation&&!document.querySelector('#agent-wait'))conversation.insertAdjacentHTML('beforeend','<div id="agent-wait" class="message assistant"><div class="live-status" role="status">正在辨識問題…</div><div class="live-text markdown" style="white-space:pre-wrap"></div><p class="qa-source-note live-source" hidden style="font-size:12px;color:var(--muted,#aabfc7);margin:6px 0 0">知識來源：AI 一般知識</p></div>');}
    const phaseText=label=>/修訂/.test(label||'')?'正在修訂與驗證引用':/檢查|驗證/.test(label||'')?'正在驗證依據':/生成一般技術/.test(label||'')?'正在生成一般技術回答':/分析|生成/.test(label||'')?'正在 AI 分析':/搜尋|查詢|引用|規劃/.test(label||'')?'正在查詢資料':'正在辨識問題';
    function offerRetry(turn){
      turn.recovery='missing_reference';turn.status='failed';
      if(!record.draft)record.draft=turn.question;
      const input=document.querySelector('#agent-question');if(input&&!input.value)input.value=record.draft;
    }
    async function run(turn,recover=false){
      if(running)return;running=true;state.agentTask=turn.request_id;
      const token=epoch;const button=document.querySelector('#agent-submit');if(button)button.disabled=true;waitBox();
      let phase='正在辨識問題';const accepted=turn.accepted||Date.now(),metrics={poll_requests:0,front_wait_ms:0,render_ms:0};
      const paintPhase=()=>{if(valid(token))paint(phase+' · 已等待 '+Math.floor((Date.now()-accepted)/1000)+' 秒');};
      const timer=setInterval(paintPhase,1000);
      try{
        if(recover&&!turn.task_id){try{const reference=await api('/api/wifi8/conversations/'+record.id+'/requests/'+turn.request_id);if(!valid(token))return;turn.task_id=reference.task_id;turn.status='pending';persist();}catch(error){if(error.status===404)throw Object.assign(new Error(missingReference),{terminal:true,recovery:'missing_reference'});throw error;}}
        if(!turn.task_id){const submitted=await api('/api/wifi8/agent',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(requestBody(turn))});if(!valid(token))return;turn.task_id=submitted.task_id;turn.status='pending';persist();}
        let failures=0,streamCursor=0,streamRaw='',streamFailures=0,streamingActive=false;
        const paintLive=()=>{const el=document.querySelector('#agent-wait .live-text');if(el)el.textContent=streamRaw;const src=document.querySelector('#agent-wait .live-source');if(src)src.hidden=!streamRaw.trim();};
        for(let attempt=0;attempt<260;attempt++){
          if(!valid(token))return;
          if(streamingActive){
            let ev;
            try{metrics.poll_requests++;ev=await api('/api/wifi8/agent/'+encodeURIComponent(turn.task_id)+'/events?after='+streamCursor);streamFailures=0;}
            catch(error){if(!valid(token))return;if(error.status&&error.status<500)throw error;if(++streamFailures>=3){streamingActive=false;}await new Promise(r=>setTimeout(r,400));continue;}
            if(!valid(token))return;
            streamCursor=typeof ev.next==='number'?ev.next:streamCursor;
            for(const item of (ev.events||[])){
              if(item.type==='tool'&&item.label){phase=phaseText(item.label);paintPhase();}
              else if(item.type==='delta'&&typeof item.text==='string'){streamRaw+=item.text;phase='正在輸出一般技術回答';paintPhase();paintLive();}
              else if(item.type==='reset'){streamRaw='';paintLive();}
            }
            if(ev.done){streamingActive=false;continue;}
            if(Date.now()-accepted>100000)throw new Error('等待已逾90秒查詢預算；任務參照已保留，可重新整理確認結果。');
            await new Promise(r=>setTimeout(r,350));
            continue;
          }
          let result;
          try{metrics.poll_requests++;result=await api('/api/wifi8/agent/'+encodeURIComponent(turn.task_id));failures=0;}
          catch(error){if(!valid(token))return;if(error.status&&error.status<500)throw error;if(++failures>=3)throw error;phase='連線暫時中斷，正在重新確認任務';paintPhase();await new Promise(r=>setTimeout(r,1000));continue;}
          if(!valid(token))return;
          if(!['pending','submitted'].includes(result.status)){
            turn.status=result.status;turn.value=result;turn.error=(result.status==='failed'||result.status==='cancelled')?result.error:null;
            if(result.status==='failed'||result.status==='cancelled')throw Object.assign(new Error(result.error||(result.status==='cancelled'?'查詢已取消':'查詢失敗')),{terminal:true});
            const renderStarted=performance.now(),el=document.querySelector('#agent-wait');if(el)el.outerHTML=output(result)+(adapter.feedback?.(result)||'');metrics.render_ms=Math.round((performance.now()-renderStarted)*100)/100;metrics.front_wait_ms=Date.now()-accepted;window.dispatchEvent(new CustomEvent('km-query-timing',{detail:metrics}));
            state.conversation=turns();persist();return;
          }
          phase=phaseText(result.phase||'');paintPhase();
          if(result.stream_mode==='pure_general_knowledge'&&streamFailures<3){streamingActive=true;continue;}
          if(Date.now()-accepted>100000)throw new Error('等待已逾90秒查詢預算；任務參照已保留，可重新整理確認結果。');
          await new Promise(r=>setTimeout(r,attempt===0?350:1500));
        }
        throw new Error('任務仍未完成；已保留任務參照，請重新整理確認。');
      }catch(error){if(!valid(token))return;if(error.recovery==='missing_reference'||[404,410].includes(error.status)){offerRetry(turn);error.message=missingReference;}else if(!turn.task_id&&error.status>=400&&error.status<500&&error.status!==408){turn.status='not_submitted';if(!record.draft)record.draft=turn.question;const input=document.querySelector('#agent-question');if(input&&!input.value)input.value=record.draft;}turn.error=error.message;if(error.terminal||[403,404,410].includes(error.status))turn.status='failed';persist();const el=document.querySelector('#agent-wait');if(el)el.outerHTML='<div class="message error" role="alert">'+escapeHtml(error.message)+'</div>';}
      finally{clearInterval(timer);if(valid(token)){running=false;state.agentTask=null;const el=document.querySelector('#agent-submit');if(el)el.disabled=!!pending();}}
    }
    function persistRecord(){if(!record)return;const safe={...record,turns:record.turns.slice(-30).map(({value,error,...turn})=>turn)};storage.set(slot,safe);}
    // Serialize only task references, questions and drafts; never cached answer/evidence bodies.
    const save=()=>{if(blocked)return;record.turns=record.turns.slice(-30);record.updated=Date.now();persistRecord();};
    window.addEventListener('km-auth-blocked',event=>{
      // Only an authoritative rejection of the submission proves no task was
      // accepted. A background expiry or lost response stays read-only recovery.
      if(record&&event.detail?.kind==='expired'&&/\/agent$/.test(event.detail.rejectedPath||'')){
        const turn=record.turns.find(t=>t.status==='sending'&&!t.task_id);
        if(turn){turn.status='not_submitted';record.draft=turn.question;persist();}
      }
      blocked=true;epoch++;running=false;preparing=false;state.agentTask=null;state.conversation=[];if(record)for(const t of record.turns)delete t.value;if(event.detail?.kind==='revoked'){record=fresh();state.files=[];purge();if(!event.detail.remote)channel?.postMessage('revoke');}document.querySelectorAll('#agent-question,#agent-submit').forEach(el=>{el.disabled=true;});const el=document.querySelector('#conversation');if(el)el.textContent=event.detail?.kind==='expired'?'登入已到期，正在重新確認同一身分。':'目前無法確認使用資格，已停止顯示對話。';});
    return {ready,restore,save,files:ids=>{if(ids){record.files=ids;save();}return record?.files||[];},draft:value=>{if(value!==undefined){record.draft=value;save();}return record?.draft||'';},
      history:()=>record.turns.filter(t=>t.task_id&&t.status==='completed').slice(-8).map(t=>({role:'assistant',task_id:t.task_id,content:''})),
      async submit(question,files){
        await ready;if(blocked||preparing||running||pending())return;
        const token=epoch;preparing=true;record.draft=question;save();
        try{
          // Validate the current session before persisting a recoverable request.
          // An unaccepted POST must not become a phantom task after login.
          await api('/api/auth/me');if(!valid(token)||blocked)return;
          const turn={request_id:uuid(),question,status:'sending',files,accepted:Date.now()};
          record.turns.push(turn);record.draft='';save();state.conversation=turns();await run(turn);
        }catch(error){if(valid(token)&&!blocked){const input=document.querySelector('#agent-question');if(input&&!input.value)input.value=record.draft;const el=document.querySelector('#conversation');if(el)el.insertAdjacentHTML('beforeend','<div class="message error" role="alert">'+escapeHtml(error.message)+'</div>');}}
        finally{if(valid(token))preparing=false;}
      },
      async resume(){await ready;const turn=pending();if(turn){if(turns().length&&!document.querySelector('#conversation .message.user'))state.conversation=turns();await run(turn,true);}},
      async reset(){await ready;if(blocked)return;const old=record.id;epoch++;running=false;preparing=false;state.agentTask=null;record=fresh();state.conversation=[];save();api('/api/wifi8/conversations/'+old,{method:'DELETE'}).catch(()=>{});},
      active:()=>blocked||preparing||running||!!pending()};
  }};
})();
