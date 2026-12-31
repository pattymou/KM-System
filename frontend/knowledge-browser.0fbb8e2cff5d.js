/* Existing-zone document browsing, driven by the server's readable metadata. */
(() => {
  'use strict';
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const safeApi = (v) => typeof v === 'string' && v.startsWith('/api/') && !v.includes('\\') && !v.startsWith('//');
  const originLink = (v) => { try { const u = new URL(v); return u.protocol === 'https:' && !u.username && !u.password ? u.href : ''; } catch (_) { return ''; } };
  async function api(url, options = {}) {
    const r = await fetch(url, {credentials:'same-origin',cache:'no-store',...options,headers:{Accept:'application/json',...(options.headers || {})}});
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(window.KMWorkspace?.errorMessage(data.detail) || (typeof data.detail === 'string' ? data.detail : `目前無法讀取資料 (${r.status})`));
    return data;
  }
  function style() {
    if (document.getElementById('knowledge-browser-style')) return;
    const el = document.createElement('style'); el.id = 'knowledge-browser-style';
    el.textContent = `.kb-browser{font-size:16px;line-height:1.7}.kb-browser label{display:grid;gap:4px;color:var(--ink-soft,#cfe5e9)}.kb-browser input,.kb-browser select{min-height:42px;font:inherit;max-width:100%;width:100%;box-sizing:border-box}.kb-browser .kb-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;border:0;padding:0;margin:14px 0}.kb-browser .kb-query{display:grid;grid-template-columns:minmax(100px,1fr) auto;gap:12px;align-items:end}.kb-browser .kb-actions{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}.kb-browser .kb-sources{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}.kb-browser .kb-sources span{padding:8px 12px;border:1px solid var(--line,#345);border-radius:8px}.kb-browser .kb-note{color:var(--muted,#aabfc7);font-size:14px}.kb-browser .kb-hit{padding:18px 0;border-top:1px solid var(--line,#345)}.kb-browser .kb-hit p{white-space:pre-wrap;overflow-wrap:anywhere}.kb-browser .kb-hit h3{font-size:18px;margin:0 0 6px}.kb-browser table{width:100%}.kb-browser td{overflow-wrap:anywhere}.kb-browser button,.kb-browser a{font-size:16px}.kb-browser .kb-scroll{overflow:auto}.kb-browser [role=status]{min-height:24px}.kb-page-bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:10px 0;padding:8px 10px;border:1px solid var(--line,#345);border-radius:8px;font-size:14px}.kb-page-bar button{font-size:13px;padding:4px 10px;min-height:30px;border:1px solid var(--line,#345);border-radius:6px;background:transparent;color:inherit;cursor:pointer}.kb-page-bar button[aria-current="page"]{border-color:var(--accent,#62c9d0);color:var(--accent,#62c9d0);font-weight:600}.kb-page-bar form{display:inline-flex;align-items:center;gap:6px}.kb-page-bar input[type=number]{width:76px;min-height:30px;padding:2px 6px;font-size:13px}.chunk.kb-page-hit{border-left:3px solid var(--accent,#62c9d0);padding-left:10px}.kb-page-preview{margin:12px 0;padding:10px;border:1px solid var(--line,#345);border-radius:10px;background:rgba(255,255,255,.02)}.kb-page-preview-head{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;font-size:14px}.kb-page-preview img{display:block;max-width:100%;max-height:520px;margin:0 auto;border-radius:6px;cursor:zoom-in;background:#fff}.kb-page-preview img[hidden],.kb-img-error[hidden]{display:none}.kb-ai-visual-box{margin:8px 0;padding:8px 10px;border:1px dashed var(--accent,#62c9d0);border-radius:8px;background:rgba(98,201,208,.06);font-size:14px}.kb-ai-visual-box strong{display:block;margin-bottom:4px;font-size:13px;color:var(--accent,#62c9d0)}.kb-cross-page-badge{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:4px;font-size:12px;border:1px solid #f0c77d;color:#f0c77d}.kb-img-error{font-size:13px;color:#f0c77d;padding:8px;margin:4px 0;border:1px dashed #f0c77d;border-radius:6px}.kb-img-error button{margin-left:8px;font-size:12px;padding:2px 8px;min-height:26px;border:1px solid currentColor;border-radius:5px;background:transparent;color:inherit;cursor:pointer}.km-lightbox{max-width:min(94vw,1200px);max-height:92vh;padding:14px;border:1px solid var(--line,#345);border-radius:12px;background:var(--surface,#10222a);color:var(--ink,#ecf6f8)}.km-lightbox::backdrop{background:rgba(0,0,0,.78)}.km-lightbox-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:10px}.km-lightbox img{display:block;max-width:100%;max-height:76vh;margin:0 auto;border-radius:6px;background:#fff}.km-lightbox-cap{margin:8px 0 0;font-size:13px;color:var(--muted,#aabfc7)}@media(max-width:600px){.kb-browser .kb-query{grid-template-columns:1fr}.kb-browser .kb-filters{grid-template-columns:1fr 1fr}.kb-browser .kb-sources{display:grid}.kb-browser .kb-filters label{min-width:0}}`;
    document.head.appendChild(el);
  }
  function ensureDialog() {
    if (!document.getElementById('document-dialog')) {
      const dialog = document.createElement('dialog'); dialog.id = 'document-dialog'; dialog.className = 'document-dialog';
      dialog.innerHTML = '<div class="dialog-head"><h2 id="document-dialog-title">文件詳情</h2><button type="button" aria-label="關閉文件詳情">×</button></div><div id="document-dialog-body"></div>';
      dialog.querySelector('button').addEventListener('click', () => dialog.close()); document.body.appendChild(dialog);
    }
  }
  let lightboxObjUrl = '';
  let lightboxSeq = 0;
  function clearLightboxObjUrl() {
    if (lightboxObjUrl) { try { URL.revokeObjectURL(lightboxObjUrl); } catch (_) {} lightboxObjUrl = ''; }
  }
  async function openImageLightbox(url, title = '原始圖片預覽', caption = '') {
    if (!safeApi(url)) return;
    style();
    const seq = ++lightboxSeq;
    let dlg = document.getElementById('km-image-lightbox');
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.id = 'km-image-lightbox';
      dlg.className = 'km-lightbox';
      dlg.innerHTML = '<div class="km-lightbox-head"><strong id="km-lightbox-title"></strong><button type="button" aria-label="關閉放大圖片">×</button></div><div id="km-lightbox-body"></div><p id="km-lightbox-cap" class="km-lightbox-cap"></p>';
      dlg.querySelector('button').addEventListener('click', () => dlg.close());
      dlg.addEventListener('close', clearLightboxObjUrl);
      dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
      document.body.appendChild(dlg);
    }
    dlg.querySelector('#km-lightbox-title').textContent = title || '原始圖片預覽';
    dlg.querySelector('#km-lightbox-cap').textContent = caption || '';
    const lbBody = dlg.querySelector('#km-lightbox-body');
    clearLightboxObjUrl();
    lbBody.innerHTML = '<p role="status">正在重新確認來源權限並載入原始圖片…</p>';
    if (!dlg.open) dlg.showModal();
    try {
      const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store' });
      if (seq !== lightboxSeq || !dlg.open) return;
      if (!r.ok) {
        const msg = r.status === 403 ? '來源權限已失效或無權檢視此原始圖片（403）。' : `無法載入原始圖片（HTTP ${r.status}）。`;
        lbBody.innerHTML = `<p class="kb-img-error" role="status">${esc(msg)}</p>`;
        return;
      }
      const blob = await r.blob();
      if (seq !== lightboxSeq || !dlg.open) return;
      lightboxObjUrl = URL.createObjectURL(blob);
      lbBody.innerHTML = '';
      const img = document.createElement('img');
      img.src = lightboxObjUrl;
      img.dataset.kbSourceUrl = url;
      img.alt = caption || title || '原始圖片預覽';
      img.onerror = () => {
        lbBody.innerHTML = '<p class="kb-img-error" role="status">無法顯示原始圖片（影像資料無效）。</p>';
      };
      lbBody.appendChild(img);
    } catch (_) {
      if (seq === lightboxSeq && dlg.open) {
        lbBody.innerHTML = '<p class="kb-img-error" role="status">無法載入原始圖片（權限可能已變更、來源已失效或網路異常）。</p>';
      }
    }
  }
  const sanitizeDisplayText = (s) => String(s || '')
    .split('\n')
    .filter(ln => !/^\s*(?:[-*+]\s*)?(?:頁面快照引用|圖片\s*\d+|內嵌圖片)\s*[:：]\s*(?:asset:\/\/\S+)?\s*$/i.test(ln))
    .map(ln => ln.replace(/asset:\/\/[^\s)\]'"]+/gi, '').trimEnd())
    .filter(ln => !/^\s*-?\s*內嵌圖片\s*[:：]?\s*$/.test(ln))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
  const citationPage = (c) => {
    const anchorPage = Number(c?.multimodal_anchors?.[0]?.page || 0);
    if (Number.isInteger(anchorPage) && anchorPage >= 1 && anchorPage <= 9999) return anchorPage;
    const m = String(c?.location_label || '').match(/第\s*(\d{1,4})\s*頁|\bpage\s*(\d{1,4})\b/i);
    const parsed = m ? Number(m[1] || m[2]) : 0;
    return Number.isInteger(parsed) && parsed >= 1 && parsed <= 9999 ? parsed : null;
  };
  let dialogSequence = 0;
  async function openSourceByRef(ref, page = null, relatedPages = []) {
    ensureDialog(); style();
    const sequence = ++dialogSequence;
    const dialog = document.getElementById('document-dialog');
    const body = document.getElementById('document-dialog-body');
    document.getElementById('document-dialog-title').textContent = '引用來源';
    body.textContent = page ? `正在重新確認來源權限並定位至第 ${page} 頁…` : '正在重新確認來源權限…';
    if (!dialog.open) dialog.showModal();
    try {
      const qs = page ? '?page=' + encodeURIComponent(String(page)) : '';
      const data = await api('/api/knowledge/sources/' + [ref.source_type, ref.document_id, ref.version].map(encodeURIComponent).join('/') + qs);
      if (sequence === dialogSequence && dialog.open) await details(data.document, { sourceRef: ref, relatedPages });
    } catch (error) {
      if (sequence === dialogSequence) body.textContent = error.message;
    }
  }
  async function details(doc, opts = {}) {
    ensureDialog(); style();
    const sequence=++dialogSequence;
    const dialog = document.getElementById('document-dialog');
    const body = document.getElementById('document-dialog-body');
    if (!dialog || !body || !safeApi(doc.detail_url)) return;
    const sourceRef = opts.sourceRef || null;
    const relatedPages = [...new Set((opts.relatedPages || []).map(Number).filter(n => Number.isInteger(n) && n >= 1 && n <= 9999))].sort((a, b) => a - b);
    const viewerPage = Number.isInteger(Number(doc.viewer_page)) && Number(doc.viewer_page) >= 1 ? Number(doc.viewer_page) : null;
    if (viewerPage && !relatedPages.includes(viewerPage)) relatedPages.push(viewerPage);
    relatedPages.sort((a, b) => a - b);
    document.getElementById('document-dialog-title').textContent = doc.original_file_name || doc.title;
    body.innerHTML = '<p role="status">正在讀取來源…</p>'; if (!dialog.open) dialog.showModal();
    try {
      const [detail, chunks] = await Promise.all([api(doc.detail_url), safeApi(doc.chunks_url) ? api(doc.chunks_url) : Promise.resolve({})]);
      if (sequence !== dialogSequence || !dialog.open) return;
      const fields = Object.entries(doc.classification_values || {}).map(([key, vals]) => `<span class="topic">${esc((vals || []).join('、'))}</span>`).join('');
      const original = originLink(doc.origin_url);
      const isPdf = /\.pdf$/i.test(doc.original_file_name || doc.title || '');
      const pdfPageUrl = (isPdf && safeApi(doc.download_url) && viewerPage) ? `${doc.download_url}?inline=1#page=${viewerPage}` : '';
      const pageMatched = chunks.page_matched !== false;
      const showPageBar = Boolean(sourceRef || viewerPage || relatedPages.length || safeApi(doc.full_chunks_url));
      const pageBar = showPageBar ? `<div class="kb-page-bar" role="region" aria-label="原文頁碼定位">
        <strong data-kb-page-status>${viewerPage ? (pageMatched ? `已定位至第 ${viewerPage} 頁` : `查無第 ${viewerPage} 頁`) : '檢視全文（所有頁面）'}</strong>
        ${relatedPages.map(pg => `<button type="button" data-kb-jump-page="${pg}" ${viewerPage === pg ? 'aria-current="page"' : ''}>第 ${pg} 頁</button>`).join('')}
        ${(viewerPage || relatedPages.length) ? `<button type="button" data-kb-jump-full ${!viewerPage ? 'aria-current="page"' : ''}>檢視全文</button>` : ''}
        ${sourceRef ? `<form data-kb-jump-form aria-label="跳至指定頁碼"><input type="number" name="page" min="1" max="9999" value="${viewerPage || ''}" placeholder="頁碼" aria-label="輸入頁碼"><button type="submit">跳頁</button></form>` : ''}
      </div>` : '';
      const missingNotice = (viewerPage && !pageMatched)
        ? `<p class="qa-warning" role="status" data-kb-page-missing>找不到第 ${viewerPage} 頁的對應內容（頁碼可能超出文件範圍或原解析未記錄此頁碼）。${sourceRef || safeApi(doc.full_chunks_url) ? ' <button type="button" data-kb-jump-full>改為檢視全文</button>' : ''}</p>`
        : '';
      const previewUrl = (viewerPage && pageMatched) ? (safeApi(chunks.page_preview?.image_url) ? chunks.page_preview.image_url : (isPdf && safeApi(doc.page_image_url) ? doc.page_image_url : '')) : '';
      const previewFullUrl = safeApi(chunks.page_preview?.full_url) ? chunks.page_preview.full_url : (previewUrl ? previewUrl.replace(/width=\d+/, 'width=1600') : '');
      const pagePreviewHtml = previewUrl ? `<section class="kb-page-preview" aria-label="原始頁面圖片預覽" data-kb-page-preview="${viewerPage}"><div class="kb-page-preview-head"><strong>原始頁面預覽（第 ${viewerPage} 頁）</strong><button type="button" class="secondary-button" data-kb-zoom="${esc(previewFullUrl)}" data-kb-zoom-title="${esc((doc.original_file_name || doc.title) + ' — 第 ' + viewerPage + ' 頁')}" data-kb-zoom-caption="原始文件第 ${viewerPage} 頁預覽（即時 ACL 核對）">放大檢視</button></div><p class="qa-visual-status" role="status" data-kb-img-status>正在載入第 ${viewerPage} 頁原始圖片…</p><img loading="eager" decoding="async" data-kb-img-fallback data-kb-img-src="${esc(previewUrl)}" src="${esc(previewUrl)}" alt="${esc((doc.original_file_name || doc.title) + ' 第 ' + viewerPage + ' 頁原始頁面預覽')}" data-kb-zoom="${esc(previewFullUrl)}" data-kb-zoom-title="${esc((doc.original_file_name || doc.title) + ' — 第 ' + viewerPage + ' 頁')}" data-kb-zoom-caption="原始文件第 ${viewerPage} 頁預覽"><p class="kb-img-error" role="status" hidden data-kb-preview-error>無法載入第 ${viewerPage} 頁原始圖片預覽（可能無對應頁面圖片、格式不支援或權限已變更）。<button type="button" data-kb-img-retry>重新載入</button></p></section>` : '';
      const renderViewerChunk = (c) => {
        const rawText = sanitizeDisplayText(typeof c.raw_text === 'string' ? c.raw_text : (c.content || c.text || ''));
        const aiList = Array.isArray(c.ai_visual_descriptions) ? c.ai_visual_descriptions.map(sanitizeDisplayText).filter(Boolean) : [];
        const crossBadge = c.cross_page && c.page_span_label ? `<span class="kb-cross-page-badge">${esc(c.page_span_label)}</span>` : '';
        const rawHtml = rawText ? `<div class="kb-raw-text"><small class="kb-note">原文／文字與 OCR 段落</small><p style="white-space:pre-wrap">${esc(rawText)}</p></div>` : '';
        const aiHtml = aiList.length ? aiList.map(d => `<div class="kb-ai-visual-box" data-kb-ai-visual><strong>AI 視覺描述（非原文實測值，請對照上方原圖核對）</strong><p style="white-space:pre-wrap">${esc(d)}</p></div>`).join('') : '';
        if (!rawHtml && !aiHtml) return '';
        return `<article class="chunk${viewerPage && pageMatched ? ' kb-page-hit' : ''}"><small>${esc(c.location_label || '')}${crossBadge}</small>${rawHtml}${aiHtml}</article>`;
      };
      const chunkHtml = (chunks.chunks || []).map(renderViewerChunk).filter(Boolean).join('') || (missingNotice ? '' : (pagePreviewHtml ? '<p class="kb-note">本頁主要為圖片／架構內容，請檢視上方原始頁面預覽。</p>' : '此來源沒有可顯示段落'));
      body.innerHTML = `<p>${esc(doc.source_label)} · ${esc(doc.publisher)} · ${esc(doc.revision_id)}</p><p class="kb-note">${esc(doc.source_note)}</p><div class="topic-list">${fields}</div><div class="kb-actions">${pdfPageUrl ? `<a class="secondary-button" data-kb-pdf-page href="${esc(pdfPageUrl)}" target="_blank" rel="noopener noreferrer">開啟 PDF 第 ${viewerPage} 頁</a>` : ''}${safeApi(doc.download_url) ? `<a class="secondary-button" href="${esc(doc.download_url)}">取得原始文件</a>` : ''}${original ? `<a href="${esc(original)}" target="_blank" rel="noopener noreferrer">開啟原始來源</a>` : ''}</div>${pageBar}${missingNotice}${pagePreviewHtml}<h3>版本關係</h3><div class="topic-list">${(detail.versions || []).map(v => `<span class="topic">${esc(v.version_label || v.revision_id)}${v.analysis_eligible ? ' · 目前版本' : ''}</span>`).join('') || '無其他可讀版本'}</div><h3>來源段落${viewerPage && pageMatched ? `（第 ${viewerPage} 頁）` : ''}</h3>${chunkHtml}`;
      const previewImg = body.querySelector('.kb-page-preview img');
      if (previewImg) {
        const previewBox = previewImg.closest('.kb-page-preview');
        const previewStatus = previewBox?.querySelector('[data-kb-img-status]');
        const errEl = previewBox?.querySelector('[data-kb-preview-error]');
        previewImg.addEventListener('load', () => {
          if (previewStatus) previewStatus.hidden = true;
          if (errEl) errEl.hidden = true;
        });
        previewImg.addEventListener('error', () => {
          previewImg.hidden = true;
          if (previewStatus) previewStatus.hidden = true;
          if (errEl) errEl.hidden = false;
        });
      }
      body.querySelectorAll('[data-kb-jump-page]').forEach(btn => btn.addEventListener('click', () => {
        const pg = Number(btn.dataset.kbJumpPage);
        if (sourceRef) openSourceByRef(sourceRef, pg, relatedPages);
        else if (safeApi(doc.chunks_url)) details({ ...doc, viewer_page: pg, chunks_url: doc.chunks_url.split('?', 1)[0] + `?count=12&page=${pg}` }, { relatedPages });
      }));
      body.querySelectorAll('[data-kb-jump-full]').forEach(btn => btn.addEventListener('click', () => {
        if (sourceRef) openSourceByRef(sourceRef, null, relatedPages);
        else if (safeApi(doc.full_chunks_url || doc.chunks_url)) details({ ...doc, viewer_page: null, chunks_url: doc.full_chunks_url || (doc.chunks_url.split('?', 1)[0] + '?count=60') }, { relatedPages });
      }));
      const jumpForm = body.querySelector('[data-kb-jump-form]');
      if (jumpForm && sourceRef) {
        jumpForm.addEventListener('submit', ev => {
          ev.preventDefault();
          const pg = Number(jumpForm.elements.page.value);
          if (Number.isInteger(pg) && pg >= 1 && pg <= 9999) openSourceByRef(sourceRef, pg, relatedPages);
        });
      }
      if (viewerPage && pageMatched) {
        const firstHit = body.querySelector('.kb-page-hit');
        if (firstHit && typeof firstHit.scrollIntoView === 'function') firstHit.scrollIntoView({ block: 'nearest' });
      }
    } catch (error) { if(sequence===dialogSequence)body.textContent = error.message; }
  }
  function proofText(ev) {
    const l = ev?.location || {};
    return [l.page ? `第 ${l.page} 頁` : l.part || (l.sheet ? `${l.sheet} ${l.range || ''}` : `索引片段 ${Number(l.chunk_index ?? 0)+1}`), ev?.section].filter(Boolean).join(' · ');
  }
  async function understanding(docs, zone = 'all') {
    const sequence=++dialogSequence;
    const dialog = document.getElementById('document-dialog'), body = document.getElementById('document-dialog-body');
    document.getElementById('document-dialog-title').textContent = docs.length > 1 ? '跨文件證據比較' : '文件理解與技術證據';
    body.textContent = '正在以目前來源權限讀取證據…'; if (!dialog.open) dialog.showModal();
    try {
      const data = await api('/api/knowledge/analysis', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({zone,documents:docs.map(d => ({revision_id:d.revision_id,source_kind:d.source_kind}))})});
      if (sequence !== dialogSequence || !dialog.open) return;
      const kind = {model:'設備型號',equipment:'設備',version:'版本',test_item:'測項',condition:'條件',measurement:'數值／規格',test_result:'測試結果',issue:'異常／問題',solution:'處理方法',limitation:'限制',topic:'主題',technology:'技術',standard:'標準',technical_term:'技術詞'};
      body.innerHTML = '<p class="kb-note">先通過來源 ACL，再分析原文；此操作不呼叫生成模型。缺少資料不推定。</p>' + data.documents.map(({document:d,analysis:a}) => `<section><h3>${esc(d.title)}</h3><p>${esc(d.source_label)} · ${esc(d.revision_id)}</p><div class="kb-actions">${safeApi(d.download_url) ? `<a href="${esc(d.download_url)}">取得原始文件</a>` : ''}${originLink(d.origin_url) ? `<a href="${esc(originLink(d.origin_url))}" target="_blank" rel="noopener noreferrer">開啟原始來源</a>` : ''}</div><p>${a.coverage.input_scope === 'headline_excerpt' ? '僅分析來源標題與摘錄，未讀取外部文章全文。' : '依已授權的索引原文分析。'}${a.coverage.truncated ? ' 本次為部分片段，尚不能視為全文分析。' : ''}${a.coverage.page_locations_available ? '' : ' 原解析資料未提供可驗證頁碼。'}</p><h4>章節</h4><ul>${a.sections.map(x => `<li>${esc(x.title)} · ${esc(proofText(x.evidence))}</li>`).join('') || '<li>未辨識出明確章節</li>'}</ul><h4>原文技術證據</h4>${a.observations.map(f => `<article class="chunk"><strong>${esc(kind[f.kind] || f.kind)}：${esc(f.label)} · ${esc(f.operator || '')}${esc(f.value)} ${esc(f.unit || '')}</strong><small> ${esc(proofText(f.evidence))}</small><blockquote style="white-space:pre-wrap">${esc(f.evidence.quote)}</blockquote></article>`).join('') || '<p>目前片段沒有可確認的技術事實</p>'}<h4>原文關係</h4><ul>${a.relations.map(x => `<li>${esc(x.source)} → ${esc(x.predicate)} → ${esc(x.target)}<blockquote>${esc(x.evidence.quote)}</blockquote></li>`).join('') || '<li>沒有具備明確原文佐證的關係</li>'}</ul>${a.inferences.length ? `<details><summary>模型摘要／推論（非原文引述）</summary>${a.inferences.map(x => `<p>${esc(x.text)}</p>`).join('')}</details>` : ''}</section>`).join('');
      if (data.comparison) {
        const c=data.comparison;
        body.innerHTML += `<section><h3>共同點與差異</h3><p>${esc(c.notes.join(' '))}</p><h4>共同技術與實體</h4><ul>${c.shared_knowledge.map(x => `<li>${esc(x.term)} · ${x.documents.length} 份來源</li>`).join('') || '<li>未找到可確認的共同詞項</li>'}</ul><h4>同名數值／規格</h4>${c.measurement_comparisons.map(g => `<article><strong>${esc(g.metric)} · ${esc(g.unit || '單位未提供')} · ${g.agreement ? '引述值一致' : '引述值不同'}</strong><p>${g.comparison_status === 'matching_explicit_conditions' ? '明列條件相同；不據此推斷優劣或因果。' : '條件或單位不足，僅並列引述，不能直接比較。'}</p>${g.claims.map(v => `<blockquote>${esc(v.document_key)} · ${esc(v.evidence.quote)}</blockquote>`).join('')}</article>`).join('') || '<p>沒有相同單位與條件下的跨文件數值組合</p>'}</section>`;
      }
    } catch (error) { if(sequence===dialogSequence)body.textContent = error.message; }
  }
  function graphText(content) {
    try { const data = JSON.parse(content); return [data.entity,...(data.connections || []).map(c => `${data.entity} → ${c.relation} → ${c.neighbor}`),data.summary].filter(Boolean).join('\n'); }
    catch (_) { return content; }
  }
  const sourceButton = (r, page = null, pages = []) => r?.document_id && Number(r.version)>0 ? `<button type="button" data-km-source="${esc(JSON.stringify(r))}"${page?` data-km-page="${page}"`:''}${pages?.length?` data-km-pages="${esc(JSON.stringify(pages))}"`:''}>${page?`開啟原文（第 ${page} 頁）`:'開啟原文'}</button>` : '來源版本未知';
  const engineeringTable=(rows,columns)=>`<div class="kb-scroll"><table><thead><tr>${columns.map(c=>`<th>${esc(c[1])}</th>`).join('')}</tr></thead><tbody>${(rows || []).map(row=>`<tr>${columns.map(c=>`<td>${esc(row[c[0]] ?? '未提供')}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${columns.length}">原文未提供</td></tr>`}</tbody></table></div>`;
  function rcaResult(result) {
    const a=result.rca?.analysis;
    if(!a)return `<h3>RCA 未產生有效假設</h3><p>${esc((result.rca?.violations || []).join('；') || '生成服務不可用')}</p>`;
    const refs=ids=>esc((ids || []).join('、') || '沒有明確證據');
    return `<h3>RCA 分析（待驗證假設）</h3><p>${esc(a.summary)}</p><h4>原始觀察</h4>${(a.observations || []).map(o=>`<p>${esc(o.text)} [${refs(o.evidence)}]</p>`).join('')}<h4>可能原因與下一步驗證</h4>${(a.hypotheses || []).map(h=>`<article><strong>${esc(h.cause)} · 待驗證 · 信心 ${esc({low:'低',medium:'中',high:'高'}[h.confidence])}</strong><p>${esc(h.mechanism)}</p><p>支持證據：${refs(h.supports)} · 反對證據：${refs(h.against)}</p><p>缺少：${refs(h.missing_evidence)}</p><ol>${(h.verify_steps || []).map(x=>`<li>${esc(x)}</li>`).join('')}</ol></article>`).join('') || '<p>沒有足夠資料提出候選原因</p>'}<h4>資料缺口與尚未解釋事項</h4><ul>${[...(a.data_gaps || []),...(a.unexplained || []).map(u=>u.text+' ['+refs(u.evidence)+']'),...(result.rca?.warnings || [])].map(x=>`<li>${esc(x)}</li>`).join('') || '<li>模型未列明；不代表資料完整</li>'}</ul><h4>來源報告</h4>${(result.pack?.runs || []).map(r=>`<p>${esc(r.product_id)} · ${esc(r.test_run_id)} · v${esc(r.document_version)} ${sourceButton({document_id:r.source_record_id?.split(':v')[0] || r.csit_id,version:Number(r.source_record_id?.split(':v')[1] || r.document_version),source_type:'TestReport'})}</p>`).join('')}<details><summary>引用的原文與計算證據</summary>${Object.entries({...result.pack?.evidence,...result.text_evidence}).map(([id,e])=>`<article><strong>[${esc(id)}] ${esc(e.label || e.text || e.factor || e.kind)}</strong>${e.document ? `<button type="button" data-engineering-doc="${esc(JSON.stringify(e.document))}">開啟引用原文</button>` : e.source_reference ? sourceButton(e.source_reference) : ''}${e.per_run ? engineeringTable(e.per_run,[['run','報告序位'],['value','數值'],['delta','程式差值'],['source','原文位置']]) : ''}</article>`).join('')}</details>`;
  }
  function engineeringResult(data) {
    const reports=data.reports || [],comparison=data.comparison;
    const assessments={improvement:'改善',regression:'退化',changed:'變動（方向未定）',unchanged:'相同',baseline:'基線'};
    const trends=(data.trends || []).slice(0,12).map(g=>{
      const pts=g.dated_points || [],ys=pts.map(p=>Number(p.value));
      let plot='';
      if(g.comparable && pts.length>1 && pts[0].date!==pts[pts.length-1].date){
        const low=Math.min(...ys),span=Math.max(...ys)-low || 1,dates=pts.map(p=>Date.parse(p.date)),dt=Math.max(...dates)-Math.min(...dates);
        if(dt>0 && dates.every(Number.isFinite)) {
          const coords=pts.map((p,i)=>`${30+(dates[i]-Math.min(...dates))/dt*520},${130-(Number(p.value)-low)/span*105}`).join(' ');
          plot=`<svg viewBox="0 0 580 165" role="img" aria-label="${esc(g.metric)} 測試趨勢" style="width:100%;max-width:600px"><path d="M30 15V135H560" fill="none" stroke="currentColor"/><polyline points="${coords}" fill="none" stroke="#239eae" stroke-width="3"/><text x="30" y="158" fill="currentColor" font-size="12">${esc(pts[0].date)}</text><text x="400" y="158" fill="currentColor" font-size="12">${esc(pts[pts.length-1].date)}</text></svg>`;
        }
      }
      return `<details><summary>${esc(g.product_id)} · ${esc(g.firmware_version || g.hardware_version || '版本未知')} · ${esc(g.test_case)} · ${esc(g.unit || '單位未知')}</summary><p>樣本 ${Number(g.distribution.samples)} · 最小 ${esc(g.distribution.min)} · 中位 ${esc(g.distribution.median)} · 最大 ${esc(g.distribution.max)} ${esc(g.unit)}</p><p>${g.comparable ? '同一已記錄條件分組' : '條件或規格不足，僅列原始值，不判定趨勢'} · 未提供日期 ${Number(g.undated_samples)} 筆</p>${g.trend ? `<p>${esc(assessments[g.trend.assessment])}：差值 ${esc(g.trend.delta)} ${esc(g.unit)} · ${esc(g.trend.note)}</p>` : ''}${plot}<div class="kb-scroll"><table><thead><tr><th>日期／報告</th><th>原始數值</th><th>來源</th></tr></thead><tbody>${g.points.map(p=>`<tr><td>${esc(p.date || '日期未知')}<br>${esc(p.run_id)}</td><td>${esc(p.value)} ${esc(g.unit)}${p.outlier ? ' · 候選異常（IQR）' : ''}</td><td>${esc(p.sheet || '頁碼未知')} ${esc(p.cell)} ${sourceButton(p.source_reference)}</td></tr>`).join('')}</tbody></table></div></details>`;
    }).join('');
    return `<p>${esc(data.identity_rule || data.note)}</p>${data.truncated_reports ? '<p>只列最新 20 份可讀報告。</p>' : ''}<h3>設備與報告歷史</h3><div class="kb-scroll"><table><thead><tr><th>產品 ID／型號</th><th>軟硬體版本／日期</th><th>測試結果與來源</th></tr></thead><tbody>${reports.map(r=>`<tr><td>${esc(r.product_id)}<br>${esc(r.dut_model)}</td><td>${esc(r.firmware_version || '未知')} / ${esc(r.hardware_version || '未知')}<br>${esc(r.test_date || '日期未知')}</td><td>${esc(r.report_type)} · ${esc(r.overall_result)} ${sourceButton(r.source_reference)}<details><summary>條件、規格與結果</summary><h4>測試條件</h4>${engineeringTable(r.conditions,[['name','條件'],['value','數值'],['text_value','設定'],['unit','單位'],['band','頻段'],['bandwidth_mhz','頻寬 MHz']])}<h4>適用規格</h4>${engineeringTable(r.criteria,[['criteria_value','限制值'],['criteria_unit','單位'],['band','頻段'],['attenuation_range','衰減範圍']])}<h4>測項結果</h4>${engineeringTable(r.results,[['test_case_id','測項 ID'],['item_label','測試項目'],['result','結果'],['source_sheet','來源工作表'],['source_cell_range','原文位置']])}</details></td></tr>`).join('') || '<tr><td colspan="3">目前沒有符合條件的可讀報告</td></tr>'}</tbody></table></div>${comparison ? `<h3>多設備／版本比較</h3><p>${esc(comparison.comparability.note)} ${esc(comparison.comparability.reasons.join('；'))}</p><div class="kb-scroll"><table><thead><tr><th>測項</th>${comparison.runs.map(r=>`<th>${esc(r.product_id)} · ${esc(r.firmware_version || r.hardware_version)}<br>${esc(r.test_run_id)}</th>`).join('')}</tr></thead><tbody>${comparison.diffs.map(d=>`<tr><td>[${esc(d.id)}] ${esc(d.label)}</td>${d.per_run.map(p=>`<td>${esc(p.value)} ${esc(d.unit)}<br>${esc(assessments[p.assessment])}${p.delta!==null ? ` · Δ ${esc(p.delta)}` : ''}</td>`).join('')}</tr>`).join('') || '<tr><td>沒有可對齊的顯著差異；請查看涵蓋與資料缺口</td></tr>'}</tbody></table></div><p>涵蓋缺口 ${Number(comparison.counts.coverage_gaps)} · ${esc(comparison.confounded_note)}</p>` : ''}<h3>來源設備綜合分析</h3>${(data.equipment_aggregates || []).map(a=>`<article><h4>設備 ID：${esc(a.apparatus_id)}</h4>${a.status==='unavailable' ? '<p>既有設備彙整暫時無法讀取</p>' : a.analyses.map(x=>`<p>既有設備分析摘要（需原文查證）：${esc(x.result?.overview)}</p><h4>技術規格</h4>${engineeringTable(x.result?.technicalSpecifications,[['name','規格'],['value','原文值'],['unit','單位']])}<h4>能力與限制</h4>${engineeringTable(x.result?.testCapabilities,[['name','能力'],['description','來源說明']])}${engineeringTable((x.result?.limitations || []).map(description=>({description})),[['description','限制']])}<h4>來源證據</h4>${engineeringTable(x.result?.evidence,[['fileId','來源文件 ID'],['description','原文說明'],['location','位置']])}`).join('') || '<p>此設備沒有目前可授權的已完成彙整。</p>'}</article>`).join('') || '<p>所選報告未明列實體設備 ID，不以型號名稱推測或建立主檔。</p>'}${data.equipment_aggregates_truncated ? '<p>僅呈現前三個設備 ID，請縮小範圍。</p>' : ''}<h3>數值分布與歷史趨勢</h3>${trends || '<p>沒有可讀的數值資料</p>'}${(data.trends || []).length>12 || data.truncated_groups ? '<p>僅顯示前 12 個條件分組；請縮小報告範圍。</p>' : ''}<h3>歷史問題與原文處理方法</h3>${(data.cases || []).map(c=>`<article><h4>${esc(c.document.title)}</h4><p>${esc(c.document.source_label)} · ${esc(c.association)} · ${esc(c.cause_status)}</p><button type="button" data-engineering-doc="${esc(JSON.stringify(c.document))}">檢視文件</button>${c.observations.map(o=>`<blockquote><strong>${esc({issue:'異常／問題',solution:'原文處理方法',condition:'條件',test_result:'結果',limitation:'限制',measurement:'數值'}[o.kind] || o.kind)}</strong> ${esc(o.evidence.quote)}<small> ${esc(proofText(o.evidence))}</small></blockquote>`).join('') || '<p>未辨識出明確問題或處理方法，請查看原文。</p>'}</article>`).join('') || '<p>沒有已授權且符合條件的歷史案例，不推定其他設備經驗可套用。</p>'}<h3>圖譜關聯</h3><p>${esc(data.graph_status==='unavailable' ? '圖譜服務暫時無法使用' : '關聯不代表因果，不作已確認根因。')}</p>${(data.graph_evidence || []).map(g=>`<pre style="white-space:pre-wrap">${esc(g.content)}</pre>`).join('')}<h3>工程驗證策略建議</h3>${(data.validation_strategy || []).map(x=>`<article><strong>${esc(x.priority)} · ${esc(x.recommendation)}</strong><p>依據：${esc(x.basis)} · ${esc(x.run_ids.join('、'))}</p><p>${esc(x.applicability)}</p>${x.source_document ? `<button type="button" data-engineering-doc="${esc(JSON.stringify(x.source_document))}">驗證建議參考原文</button>` : ""}</article>`).join('') || '<p>資料不足，尚無具依據的建議。</p>'}<p>${esc(data.note)}</p>`;
  }
  async function engineering() {
    ensureDialog();style();const sequence=++dialogSequence;
    const dialog=document.getElementById('document-dialog'),body=document.getElementById('document-dialog-body');
    document.getElementById('document-dialog-title').textContent='工程分析：設備、Benchmark 與 RCA';
    body.textContent='正在讀取目前可授權的報告…';if(!dialog.open)dialog.showModal();
    try {
      const data=await api('/api/rca/v1/runs');if(sequence!==dialogSequence || !dialog.open)return;
      body.innerHTML=`<section class="kb-browser"><p>沿用來源產品 ID；不以相似名稱合併實體設備。此檢視不呼叫生成模型。</p><form class="engineering-form"><label>選擇 1 至 6 份報告（多選）<select name="runs" multiple size="7">${data.runs.map(r=>`<option value="${esc(r.test_run_id)}">${esc(r.product_id)} · ${esc(r.dut_model)} · ${esc(r.firmware_version || r.hardware_version || '版本未知')} · ${esc(r.test_date || '日期未知')} · ${esc(r.test_run_id)}</option>`).join('')}</select></label><label>問題／異常（選填，用於原文經驗檢索）<input name="question" maxlength="500"></label><div class="kb-actions"><button type="submit">分析所選報告</button><button type="button" data-engineering-history>所選產品歷史</button><button type="button" data-engineering-rca>產生 RCA 假設（使用模型）</button></div></form><p role="status" class="engineering-status"></p><section class="engineering-output"></section></section>`;
      const form=body.querySelector('form'),status=body.querySelector('.engineering-status'),output=body.querySelector('.engineering-output');let request=0,lastRcaKey='',lastRcaTask='';
      async function run(mode) {
        const ids=[...form.runs.selectedOptions].map(o=>o.value);if(!ids.length || ids.length>6){status.textContent='請選擇 1 至 6 份報告';return;}
        const n=++request;status.textContent='正在重新確認來源權限並整理證據…';output.textContent='';
        const buttons=[...form.querySelectorAll('button')];buttons.forEach(b=>b.disabled=true);
        try {
          let value;
          if(mode==='history') {
            const selected=data.runs.filter(r=>ids.includes(r.test_run_id)),products=[...new Set(selected.map(r=>r.product_id))];
            if(products.length!==1 || !products[0])throw Error('歷史查詢請只選同一個來源產品 ID；不同設備請使用所選報告比較。');
            value=await api('/api/rca/v1/engineering?product_id='+encodeURIComponent(products[0]));
          } else if(mode==='rca') {
            if(ids.length<2)throw Error('RCA 差異分析需要 2 至 6 份同類型報告');
            const key=JSON.stringify([ids,form.question.value]);
            const started=key===lastRcaKey && lastRcaTask ? {task_id:lastRcaTask} : await api('/api/rca/v1/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_ids:ids,question:form.question.value})});
            lastRcaKey=key;lastRcaTask=started.task_id;
            for(let i=0;i<50;i++) {
              if(sequence!==dialogSequence || !dialog.open || n!==request)return;
              const result=await api('/api/rca/v1/analyze/'+encodeURIComponent(started.task_id));
              if(result.status==='failed')throw Error(result.detail || '分析失敗或來源已失效');
              if(result.status==='done') {
                status.textContent=result.rca?.status==='ok' ? 'RCA 完成；所有原因均為待驗證假設。' : 'RCA 未產生有效假設；保留程式比較證據。';
                output.innerHTML=rcaResult(result);return;
              }
              await new Promise(resolve=>setTimeout(resolve,2000));
            }
            throw Error('分析尚未完成，請稍後再查看；未自動重送模型工作。');
          } else value=await api('/api/rca/v1/engineering',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_ids:ids,question:form.question.value})});
          if(sequence!==dialogSequence || !dialog.open || n!==request)return;
          output.innerHTML=engineeringResult(value);status.textContent=`已整理 ${value.reports?.length || 0} 份可讀報告，未使用生成模型。`;
        } catch(error) { if(sequence===dialogSequence && n===request){status.textContent=error.message;output.textContent='';} }
        finally {if(sequence===dialogSequence && n===request)buttons.forEach(b=>b.disabled=false);}
      }
      form.addEventListener('submit',e=>{e.preventDefault();run('selection');});
      form.querySelector('[data-engineering-history]').onclick=()=>run('history');
      form.querySelector('[data-engineering-rca]').onclick=()=>run('rca');
    } catch(error) {if(sequence===dialogSequence)body.textContent=error.message;}
  }
  async function mount(root, {zone = 'all', force = false} = {}) {
    style(); root.innerHTML = `<section class="kb-browser" aria-label="文件瀏覽"><form class="kb-form panel kb-search-panel"><div class="kb-query"><label>關鍵字<input name="query" maxlength="200" autocomplete="off" placeholder="搜尋文件、技術主題、型號或測試項目"></label><button class="primary-button" type="submit">搜尋</button></div><div class="kb-filter-row"><label>知識來源<select name="source_group" aria-label="知識來源"><option value="">全部可讀來源</option></select></label><div class="kb-basic-dimensions"></div><button class="secondary-button kb-advanced-toggle" type="button" aria-expanded="false" aria-controls="kb-advanced">進階篩選</button><button class="secondary-button kb-clear" type="button">清除篩選</button></div><div id="kb-advanced" class="kb-advanced" hidden><div class="kb-dimensions kb-filters"></div><div class="kb-search-options"><label>段落搜尋方式<select name="mode" aria-label="段落搜尋方式"><option value="keyword">關鍵字</option><option value="semantic">語意</option><option value="hybrid" selected>混合搜尋</option><option value="graph">圖譜關聯（GraphRAG）</option></select></label><label class="kb-check"><input name="include_history" type="checkbox">包含可讀歷史版本</label><button class="secondary-button kb-search" type="button">搜尋來源段落</button></div></div></form><div class="panel kb-list-panel"><div class="kb-list-toolbar"><div><h2>文件列表</h2><span class="kb-total">尚未讀取</span></div><div class="kb-list-actions"><span class="kb-selected" aria-live="polite">已選 0 / 6 份</span><button class="secondary-button kb-compare" type="button" disabled>比較已選文件</button><button class="secondary-button" type="button" data-km-engineering>工程分析（設備／Benchmark／RCA）</button></div></div><p class="kb-status" role="status" aria-live="polite"></p><div class="kb-results"></div><details class="kb-source-summary"><summary>可讀來源概況</summary><div class="kb-sources" aria-label="知識來源統計"></div></details></div></section>`;
    ensureDialog();
    const box = root.querySelector('.kb-browser'), form = box.querySelector('form'), output = box.querySelector('.kb-results'), status = box.querySelector('.kb-status');
    let seq = 0, documents = []; const selected = new Map();
    const incoming = new URLSearchParams(location.search); if (['csit_report','csit_document','external'].includes(incoming.get('source_group'))) { form.source_group.add(new Option('指定來源',incoming.get('source_group'))); form.source_group.value = incoming.get('source_group'); }
    try { const handed = sessionStorage.getItem('km.docQuery'); if (handed) { form.query.value = handed.slice(0,200); sessionStorage.removeItem('km.docQuery'); } } catch (_) { /* private mode */ }
    const read = () => Object.fromEntries(new FormData(form));
    const alive = (n) => box.isConnected && n === seq;
    function selectionState() {
      box.querySelector('.kb-selected').textContent=`已選 ${selected.size} / 6 份`;
      box.querySelector('.kb-compare').disabled=selected.size<2 || selected.size>6;
    }
    function clearUnavailable() {
      documents = []; selected.clear(); selectionState(); dialogSequence++;
      box.querySelector('.kb-total').textContent='數量尚未確認';
      box.querySelector('.kb-sources').textContent = '來源狀態尚未可確認';
      box.querySelectorAll('.kb-dimensions,.kb-basic-dimensions').forEach(el=>el.innerHTML='');
      form.source_group.innerHTML='<option value="">全部可讀來源</option>';
      const dialog = document.getElementById('document-dialog');
      if (dialog?.open) dialog.close();
      const body = document.getElementById('document-dialog-body'); if (body) body.textContent = '';
      const title = document.getElementById('document-dialog-title'); if (title) title.textContent = '文件詳情';
    }
    function sourceSummary(data) {
      const sources = data.overview?.sources || [];
      box.querySelector('.kb-sources').innerHTML = sources.map(s => `<span>${esc(s.label)}：${['ok','partial'].includes(s.status) ? `${s.count} 筆可讀資料${s.status === 'partial' ? '（部分來源）' : ''}` : '目前無法讀取或未選取'}</span>`).join('');
      const value = form.source_group.value;
      form.source_group.innerHTML = '<option value="">全部可讀來源</option>' + sources.map(s => `<option value="${esc(s.id)}">${esc(s.label)}</option>`).join(''); form.source_group.value = value;
    }
    function classification(data, saved) {
      const facets=(data.facets || []).filter(f=>f.key!=='knowledge_source');
      const field=f=>`<label>${esc(f.label)}<select name="${esc(f.key)}" aria-label="${esc(f.label)}"><option value="">全部${esc(f.label)}</option>${f.values.map(([v,n]) => `<option value="${esc(v)}">${esc(v)} (${n})</option>`).join('')}${saved[f.key] && !f.values.some(([v]) => v === saved[f.key]) ? `<option value="${esc(saved[f.key])}">${esc(saved[f.key])}（目前無符合資料）</option>` : ''}</select></label>`;
      const basic=['document_type','model'];
      box.querySelector('.kb-basic-dimensions').innerHTML=basic.flatMap(key=>facets.filter(f=>f.key===key)).map(field).join('');
      box.querySelector('.kb-dimensions').innerHTML=facets.filter(f=>!basic.includes(f.key)).map(field).join('');
      facets.forEach(f=>{if(form.elements[f.key])form.elements[f.key].value=saved[f.key] || '';});
    }
    const day=value=>{
      if(!value)return '未提供';
      const m=String(value).match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s]|$)/);
      return m ? `${m[1]}-${m[2].padStart(2,'0')}-${m[3].padStart(2,'0')}` : '日期未確認';
    };
    function action(doc, i) {
      const original=originLink(doc.origin_url),links=[];
      if(safeApi(doc.detail_url))links.push(`<button type="button" data-detail="${i}">文件詳情與來源</button>`);
      if(safeApi(doc.download_url))links.push(`<a href="${esc(doc.download_url)}">取得原始文件</a>`);
      if(original)links.push(`<a href="${esc(original)}" target="_blank" rel="noopener noreferrer">開啟原始來源</a>`);
      return `<div class="kb-row-actions"><button class="table-button" type="button" data-understand="${i}" ${doc.analysis_eligible === false ? 'disabled title="歷史版本僅供來源查看"' : ''}>文件理解</button>${links.length ? `<details class="kb-more"><summary>更多操作</summary><div class="kb-more-menu">${links.join('')}</div></details>` : ''}</div>`;
    }
    function table(page,total,size,{search=false}={}) {
      output.innerHTML=`<div class="kb-scroll" tabindex="0" role="region" aria-label="文件列表，可橫向捲動檢視完整欄位"><table class="kb-document-table"><thead><tr><th scope="col" class="kb-pick">選取</th><th scope="col">文件名稱</th><th scope="col">知識來源</th><th scope="col">文件類型</th><th scope="col">日期</th><th scope="col">操作</th></tr></thead><tbody>${documents.map((d,i)=>`<tr><td class="kb-pick"><input type="checkbox" data-select="${i}" aria-label="選取 ${esc(d.title)}" ${d.analysis_eligible===false ? 'disabled title="歷史版本不可用於分析"' : ''}></td><td class="kb-document-name"><strong title="${esc(d.title)}">${esc(d.title)}</strong>${search ? `<p class="kb-note">${esc(d.location_label || '')}</p><div class="kb-excerpt">${esc((d.matched_by || []).includes('graph') ? graphText(d.content) : d.content)}</div>` : ''}</td><td>${esc(d.source_label)}${d.publisher ? `<small>${esc(d.publisher)}</small>` : ''}</td><td>${esc(d.document_role || d.classification_values?.document_type?.join('、') || '未分類')}</td><td class="kb-date"><time title="${esc(d.document_date || '')}">${esc(day(d.document_date))}</time></td><td>${action(d,i)}</td></tr>`).join('') || '<tr><td colspan="6"><div class="empty" role="status">目前沒有符合條件的可讀資料</div></td></tr>'}</tbody></table></div><nav class="kb-pagination" aria-label="文件分頁"><button type="button" class="secondary-button" data-page="${page-1}" ${page<=1||search ? 'disabled' : ''}>上一頁</button><span>第 ${page} / ${Math.max(1,Math.ceil(total/size))} 頁</span><button type="button" class="secondary-button" data-page="${page+1}" ${page*size>=total||search ? 'disabled' : ''}>下一頁</button></nav>`;
      selectionState();
    }
    async function load(page = 1, force = false) {
      const n = ++seq, saved = read(); status.textContent = '正在更新可讀文件…';
      if(!output.children.length)output.innerHTML=window.KMWorkspace?.skeleton() || '<p role="status">正在整理文件…</p>';
      selected.clear();selectionState();
      const params = new URLSearchParams({...saved,zone,page:String(page),page_size:'20'}); params.delete('mode');
      const draw=data=>{ if (!alive(n)) return;
        sourceSummary(data); classification(data,saved); selected.clear(); documents = data.documents || [];
        window.KMWorkspace?.header();
        box.querySelector('.kb-total').textContent=`${data.total} 份符合條件`;
        status.textContent = `${data.instance_id.toUpperCase()} 資料區 · ${data.total} 筆符合條件的可讀資料`;
        table(data.page || page,data.total,data.page_size);
      };
      const failed=error=>{if(alive(n)){clearUnavailable();status.textContent=error.message;output.innerHTML=window.KMWorkspace?.errorPanel(error) || '';}};
      try {
        const path='/api/knowledge/catalog?'+params;
        const data=window.KMWorkspace ? await window.KMWorkspace.catalog(path,{force,onUpdate:draw,onError:failed}) : await api(path);
        draw(data);
      } catch (error) {failed(error);}
    }
    async function search() {
      const saved = read(); if (!saved.query.trim()) { status.textContent = '請先輸入關鍵字'; form.query.focus(); return; }
      const n = ++seq; status.textContent = '正在檢索已授權來源…';
      const filters = {}; [...form.querySelectorAll('.kb-dimensions select,.kb-basic-dimensions select')].forEach(el => { if (el.value) filters[el.name] = el.value; });
      try {
        const data = await api('/api/knowledge/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:saved.query,zone,source_group:saved.source_group,mode:saved.mode,filters,include_history:!!saved.include_history})});
        if (!alive(n)) return; selected.clear(); documents = data.results || [];
        box.querySelector('.kb-total').textContent=`${documents.length} 筆來源段落`;
        status.textContent = `${documents.length} 筆檢索結果。${data.note || ''}`;
        table(1,documents.length,Math.max(1,documents.length),{search:true});
      } catch (error) {if(alive(n)){clearUnavailable();status.textContent=error.message;output.innerHTML=window.KMWorkspace?.errorPanel(error) || '';}}
    }
    form.addEventListener('submit', e => { e.preventDefault(); load(); });
    form.addEventListener('change', e => { if (e.target.name !== 'mode') load(); });
    box.querySelector('.kb-advanced-toggle').addEventListener('click',e=>{const panel=box.querySelector('.kb-advanced');panel.hidden=!panel.hidden;e.currentTarget.setAttribute('aria-expanded',String(!panel.hidden));});
    box.querySelector('.kb-search').addEventListener('click',search);
    box.querySelector('.kb-clear').addEventListener('click',() => { form.reset();box.querySelectorAll('.kb-basic-dimensions select,.kb-dimensions select').forEach(el=>el.value='');load(); });
    box.querySelector('.kb-compare').addEventListener('click',() => { if(selected.size>=2 && selected.size<=6)understanding([...selected.values()],zone); });
    output.addEventListener('change',e => {
      if (!e.target.matches('[data-select]')) return;
      const d=documents[Number(e.target.dataset.select)];if(!d || d.analysis_eligible===false)return;
      const key=d.source_kind+':'+d.revision_id;
      if(e.target.checked && !selected.has(key) && selected.size>=6){e.target.checked=false;status.textContent='每次最多比較 6 份文件';return;}
      if(e.target.checked)selected.set(key,d);else selected.delete(key);
      // Search may return several passages of the same document.
      output.querySelectorAll('[data-select]').forEach(el=>{const row=documents[Number(el.dataset.select)];el.checked=selected.has(row.source_kind+':'+row.revision_id);});selectionState();
    });
    output.addEventListener('click', e => { const page = e.target.closest('[data-page]'), detail = e.target.closest('[data-detail]'), analysis=e.target.closest('[data-understand]'); if (page && !page.disabled) load(Number(page.dataset.page)); if (detail) details(documents[Number(detail.dataset.detail)]); if(analysis && !analysis.disabled)understanding([documents[Number(analysis.dataset.understand)]],zone); });
    box.kmRefresh=()=>load(1,true);
    await load(1,force);
  }
  function groundingPanel(value) {
    if(!value)return '<p class="grounding-note">依據檢核未提供。</p>';
    const s=value.summary || {},flags=value.flagged || [],claims=Number(s.claims || 0),supported=Number(s.claims_cited || 0)+Number(s.claims_tool_data || 0);
    const state=value.error?'insufficient':value.status || (claims && supported<claims?'insufficient':claims?'source_referenced':'not_applicable');
    const labels={system_time:'系統時間，無須文件引用',live_api:'權威即時 API 結果',model_general_knowledge:'模型一般知識，未經KM文件驗證',not_applicable:'狀態提示，不適用事實依據檢核',source_referenced:'已附來源引用；仍需核對原文',insufficient:'證據不足，未通過依據檢核'};
    const text=labels[state] || '依據狀態尚未確認';
    const count=state==='model_general_knowledge'?`一般知識 ${Number(s.claims_general_knowledge || claims)} 句；KM文件驗證 0 句`:claims?`有來源或工具依據 ${supported}/${claims} 句`:'';
    return `<section class="grounding" aria-label="依據檢核"><strong>依據檢核</strong><p class="grounding-note">${esc(text)}</p><p>${esc(count)}</p>${flags.length?`<details><summary>需核對項目（${flags.length}）</summary><ul>${flags.map(f=>`<li>${esc(f.text || f.value || f.kind)}</li>`).join('')}</ul></details>`:''}</section>`;
  }
  function answerEvidence(value, expanded=false) {
    if (!value.query_plan) return '';
    const p=value.query_plan,e=value.evidence_summary || {},b=value.budget || {},time=value.time_context || {};
    const tools={qdrant:'文件檢索',neo4j:'來源圖譜',timescale:'測試數值',metadata:'版本與處理狀態',equipment_search:'權威設備搜尋',equipment_status:'權威即時狀態',system_time:'系統時間',general_knowledge:'一般技術知識（未經文件驗證）'};
    const kinds={public_technical:'公開技術知識',enterprise_knowledge:'企業知識',graph:'來源關聯分析',numeric:'工程數據分析',live_business:'即時業務',multi_source:'多來源分析',system_time:'系統時間'};
    const labels={queue:'排隊',request_auth:'請求身分驗證',authority_acl:'中央身分與ACL重驗',source_acl:'來源ACL',intent_planning:'意圖規劃',qdrant:'Qdrant檢索',neo4j:'Neo4j',timescale:'TimescaleDB',equipment_search:'CSIT設備搜尋',equipment_status:'CSIT即時狀態',llm_complete:'LLM完整回應',grounding:'依據檢核'};
    const timings=Object.entries(value.timings || {}).map(([key,row])=>`${esc(labels[key]||key)} ${Number(row.ms||0)} ms（${Number(row.calls||0)} 次）`).join(' · ');
    const mode=e.answer_kind==='general_knowledge'?'模型一般知識，未經KM文件驗證':kinds[p.strategy] || '受限查詢';
    const docPages = new Map();
    for (const c of value.citations || []) {
      const r = c.source_reference;
      const pg = citationPage(c);
      if (r && pg) {
        const k = JSON.stringify([r.source_type, r.document_id, r.version]);
        if (!docPages.has(k)) docPages.set(k, new Set());
        docPages.get(k).add(pg);
      }
    }
    return `<${expanded?'section':'details'} class="grounding" aria-label="查詢策略與證據"><${expanded?'h4':'summary'}>查詢策略與證據：${esc(mode)}</${expanded?'h4':'summary'}><button type="button" data-km-engineering>工程分析</button><p>可用工具：${(p.tools || []).map(x=>esc(tools[x] || x)).join('、') || '此能力尚未接入'}</p><p>實際執行：${(value.tool_results || []).map(x=>esc(tools[x.tool] || x.tool)+'（'+esc(x.status)+'）').join('、') || '無資料工具執行'}</p><p>文件事實 ${Number(e.document_facts || 0)} · 資料庫計算 ${Number(e.database_calculations || 0)} · 圖譜關聯 ${Number(e.graph_associations || 0)} · 版本狀態 ${Number(e.metadata_records || 0)}</p>${timings?`<p>階段量測（包覆計時不相加）：${timings}</p><p>LLM首Token：${value.llm_first_token_ms==null?'目前非串流介面，無法量測':Number(value.llm_first_token_ms)+' ms'}</p>`:''}<p>模型呼叫 ${Number(b.model_attempts || 0)} / ${Number(b.max_model_attempts || 2)} · 生成狀態 ${esc(value.generation_status || 'unknown')}</p><p>${esc(time.timezone || '')} · 查詢開始 ${esc(taipeiTime(time.query_started_at))} · 完成 ${esc(taipeiTime(time.query_finished_at))}${time.date_start?' · 已解析日期 '+esc(time.date_start):''}${time.period?' · 時段 '+esc(time.period)+(time.period_resolved?'':'（尚未定義業務範圍）'):''}</p><p>檢索狀態：${(value.retrieval || []).map(x=>esc(x.status)).join('、') || '不適用文件檢索'}</p><p>引用與數值檢核屬輔助資訊，不代表已核實所有語意或規範要求。</p>${(value.citation_warnings || []).map(x=>`<p>${esc(x)}</p>`).join('')}<ul>${(value.citations || []).flatMap(c => { const pg = citationPage(c); return [c.source_reference,...(c.source_dependencies || [])].filter(Boolean).map((r, ri) => { const k = JSON.stringify([r.source_type, r.document_id, r.version]); const pages = [...(docPages.get(k) || [])].sort((a,b)=>a-b); const pAttr = ri === 0 && pg ? pg : null; return `<li>[${esc(c.ref)}] ${esc(r.document_id)} · v${Number(r.version)} · ${esc(r.source_type)} · ${esc(c.location_label || '頁碼未知')} ${sourceButton(r, pAttr, pages)}</li>`; }); }).join('')}</ul></${expanded?'section':'details'}>`;
  }
  async function restoreConversation(turns, getTask) {
    const recent=turns.slice(-6);
    return Promise.all(recent.map(async t=>{
      if (t.role!=='assistant') return t;
      if (!t.task_id) return {...t,content:'舊回答缺少可驗證來源，請重新查詢。'};
      try {
        const result=await getTask(t.task_id);
        if (result.status!=='completed') throw new Error('unavailable');
        return {...t,content:result.answer_main || result.answer || '',evidence:result};
      } catch (_) { return {...t,content:'來源權限、版本或快取已失效，請重新查詢。',task_id:null}; }
    }));
  }
  document.addEventListener('click',async event => {
    const button=event.target.closest('[data-km-source]');if(!button)return;
    event.preventDefault();
    try {
      const ref=JSON.parse(button.dataset.kmSource);
      const pg=Number(button.dataset.kmPage || 0) || null;
      const pages=button.dataset.kmPages ? JSON.parse(button.dataset.kmPages) : [];
      await openSourceByRef(ref, pg, Array.isArray(pages) ? pages : []);
    } catch(error) {
      ensureDialog();
      document.getElementById('document-dialog-body').textContent=error.message;
    }
  });
  document.addEventListener('load',e=>{
    const img=e.target;
    if(img && img.tagName==='IMG' && img.hasAttribute('data-kb-img-fallback')){
      const box=img.closest('.qa-visual-card,.kb-page-preview');
      const status=box?.querySelector('[data-kb-img-status]');
      const err=box?.querySelector('.kb-img-error');
      if(status)status.hidden=true;
      if(err)err.hidden=true;
      img.hidden=false;
    }
  },true);
  document.addEventListener('error',e=>{
    const img=e.target;
    if(img && img.tagName==='IMG' && img.hasAttribute('data-kb-img-fallback')){
      img.hidden=true;
      const box=img.closest('.qa-visual-card,.kb-page-preview');
      const status=box?.querySelector('[data-kb-img-status]');
      const err=box?.querySelector('.kb-img-error') || img.nextElementSibling;
      if(status)status.hidden=true;
      if(err)err.hidden=false;
    }
  },true);
  document.addEventListener('click',e=>{
    const retryBtn=e.target.closest('[data-kb-img-retry]');
    if(retryBtn){
      e.preventDefault();
      const box=retryBtn.closest('.qa-visual-card,.kb-page-preview');
      const img=box?.querySelector('img[data-kb-img-fallback]');
      const src=img?.dataset.kbImgSrc || '';
      if(img && safeApi(src)){
        const status=box.querySelector('[data-kb-img-status]');
        const err=box.querySelector('.kb-img-error');
        if(err)err.hidden=true;
        if(status)status.hidden=false;
        img.hidden=false;
        img.removeAttribute('src');
        setTimeout(()=>{ img.src=src; },0);
      }
      return;
    }
    const zoomTarget=e.target.closest('[data-kb-zoom]');
    if(zoomTarget){e.preventDefault();openImageLightbox(zoomTarget.dataset.kbZoom,zoomTarget.dataset.kbZoomTitle,zoomTarget.dataset.kbZoomCaption);return;}
    if(e.target.closest('[data-km-engineering]'))engineering();
    const button=e.target.closest('[data-engineering-doc]');
    if(button){try{details(JSON.parse(button.dataset.engineeringDoc));}catch(_){/* invalid local record */}}
  });
  const taipeiTime = value => {
    if(typeof value!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/.test(value))return '無法確認';
    const date=new Date(value);if(!Number.isFinite(date.getTime()))return '無法確認';
    const parts=Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(date).map(p=>[p.type,p.value]));
    return `${parts.year}/${parts.month}/${parts.day} ${parts.hour}:${parts.minute}`;
  };
  function answerStyle() {
    if(document.getElementById('km-answer-style'))return;
    const el=document.createElement('style');el.id='km-answer-style';
    el.textContent=`.qa-support{margin:0}.qa-source-note{font-size:12px;color:var(--muted,#aabfc7);margin:6px 0}.qa-visuals{margin:10px 0}.qa-visuals>strong{display:block;font-size:13px;color:var(--muted,#aabfc7);font-weight:500;margin-bottom:6px}.qa-visual-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px}.qa-visual-card{margin:0;padding:8px;border:1px solid var(--line,#345);border-radius:10px;background:rgba(255,255,255,.02);display:flex;flex-direction:column;gap:6px}.qa-visual-card img{display:block;width:100%;max-height:260px;object-fit:contain;border-radius:6px;background:#fff;cursor:zoom-in}.qa-visual-card img[hidden],.qa-visual-status[hidden],.kb-img-error[hidden]{display:none}.qa-visual-status{font-size:12px;color:var(--muted,#aabfc7);margin:2px 0}.qa-visual-card .kb-img-error{font-size:12px;color:#f0c77d;padding:8px;margin:0;border:1px dashed #f0c77d;border-radius:6px}.qa-visual-card .kb-img-error button{margin-left:8px;font-size:12px;padding:2px 8px;min-height:24px;border:1px solid currentColor;border-radius:5px;background:transparent;color:inherit;cursor:pointer}.qa-visual-card figcaption{font-size:12px;color:var(--ink-soft,#cfe5e9);line-height:1.4}.qa-visual-card .qa-visual-file{display:block;color:var(--muted,#aabfc7);font-size:11px;overflow-wrap:anywhere}.qa-visual-actions{display:flex;flex-wrap:wrap;gap:6px;margin-top:auto}.qa-visual-actions button{font-size:12px;padding:3px 8px;min-height:28px;border:1px solid var(--line,#345);border-radius:6px;background:transparent;color:inherit;cursor:pointer}.qa-references,.qa-extension{margin:6px 0;font-size:13px}.qa-references strong,.qa-extension strong{font-size:13px;color:var(--muted,#aabfc7);font-weight:500}.qa-tags,.qa-extension .followups{display:flex;flex-wrap:wrap;gap:6px;margin-top:5px}.qa-tags button,.qa-extension button{font-size:13px;padding:4px 9px;min-height:30px;border:1px solid var(--line,#345);border-radius:7px;background:transparent;color:inherit;max-width:100%;overflow-wrap:anywhere}.qa-citation{display:inline;padding:0 2px!important;border:0!important;background:transparent!important;color:var(--accent,#62c9d0)!important;font-size:.78em!important;vertical-align:baseline;cursor:pointer}.qa-details{margin:8px 0;color:var(--muted,#aabfc7);font-size:12px}.qa-details>summary{cursor:pointer;display:list-item}.qa-details .grounding{font-size:13px;margin:8px 0;padding:8px}.qa-warning{font-size:13px;color:#f0c77d;margin:6px 0}.qa-model{display:block;font-size:11px;color:var(--muted,#aabfc7);margin:4px 0}.feedback.qa-feedback{display:flex;align-items:center;gap:6px;margin:6px 0;padding:0;border:0;flex-wrap:wrap}.qa-feedback .fb-up,.qa-feedback .fb-down{display:inline-flex;align-items:center;justify-content:center;width:30px;height:28px;min-height:0;padding:4px;background:transparent;border:0;color:var(--muted,#aabfc7)}.qa-feedback svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.6}.qa-feedback .fb-form{flex-basis:100%}.qa-feedback .fb-state{font-size:12px}.qa-source-locations{white-space:pre-wrap;font-size:14px}`;
    document.head.append(el);
  }
  const citationName=c=>c.original_file_name || c.source || c.title || '來源文件';
  function answerCitationRefs(value) {
    const answer=value.answer_main || value.answer || value.result || value.message || '';
    const refs=[],pattern=/\[(S\d+)(?:・我的檔案)?\]/g;let match;
    while((match=pattern.exec(answer)))if(!refs.includes(match[1]))refs.push(match[1]);
    return refs;
  }
  function citationGroups(value) {
    const groups=new Map();
    for(const c of value.citations || value.sources || []){
      const r=c.source_reference,key=r?JSON.stringify([r.source_type,r.document_id,r.version]):c.revision_id || citationName(c);
      if(!groups.has(key))groups.set(key,[]);groups.get(key).push(c);
    }
    return [...groups.values()];
  }
  function zoneAnchor(id, question) {
    const workspace=window.KMWorkspace;
    const zone=workspace?.zones?.find(z=>z[0]===id&&workspace.allowed(id));
    if(!zone||typeof zone[3]!=='string'||!zone[3].startsWith('/')||zone[3].startsWith('//'))return null;
    const a=document.createElement('a');a.className='qa-zone-link';a.textContent=zone[1];
    a.href=zone[3]+'?q='+encodeURIComponent(String(question || '').slice(0,300))+'#/ai';
    return a;
  }
  function zoneNavigation(value, template) {
    if(value.evidence_summary?.answer_kind!=='zone_guidance'&&value.stop_reason!=='zone_guidance')return;
    const question=value.navigation?.question ?? value.question ?? '';
    if(Array.isArray(value.navigation?.zone_ids)){
      const p=document.createElement('p');p.className='qa-zone-navigation';
      for(const id of [...new Set(value.navigation.zone_ids)].slice(0,3)){
        const a=zoneAnchor(id,question);if(a){if(p.childNodes.length)p.append('、');p.append(a);}
      }
      if(p.childNodes.length)template.content.append(p);
      return;
    }
    // Old stored guidance used Markdown. Only canonical, currently allowed
    // local zones become links; never enable general model-supplied URLs.
    const walker=document.createTreeWalker(template.content,NodeFilter.SHOW_TEXT),nodes=[];
    while(walker.nextNode())nodes.push(walker.currentNode);
    for(const node of nodes){
      const text=node.textContent,pattern=/\[([^\]\n]+)\]\(([^)\s]+)\)/g,fragment=document.createDocumentFragment();let m,last=0;
      while((m=pattern.exec(text))){
        fragment.append(text.slice(last,m.index));let a=null;
        try{const u=new URL(m[2],location.origin);
          if(u.origin===location.origin&&!u.username&&!u.password){
            const zone=window.KMWorkspace?.zones?.find(z=>z[3]===u.pathname);
            if(zone)a=zoneAnchor(zone[0],question);
          }
        }catch(_){/* unknown destinations remain plain names */}
        fragment.append(a || document.createTextNode(m[1]));last=pattern.lastIndex;
      }
      if(last){fragment.append(text.slice(last));node.replaceWith(fragment);}
    }
  }
  function answerBody(value, render) {
    answerStyle();
    const answer=value.answer_main || value.answer || value.result || value.message || '未回傳回答';
    const template=document.createElement('template');template.innerHTML=render(answer);
    const refs=new Map((value.citations || value.sources || []).map(c=>[c.ref,c]));
    const docPagesByRef=new Map();
    for(const c of value.citations || value.sources || []){
      const r=c.source_reference,pg=citationPage(c);
      if(r&&pg){const k=JSON.stringify([r.source_type,r.document_id,r.version]);if(!docPagesByRef.has(k))docPagesByRef.set(k,new Set());docPagesByRef.get(k).add(pg);}
    }
    const walker=document.createTreeWalker(template.content,NodeFilter.SHOW_TEXT),nodes=[];
    while(walker.nextNode())if(!walker.currentNode.parentElement?.closest('code,pre,a,button'))nodes.push(walker.currentNode);
    for(const node of nodes){
      const text=node.textContent,pattern=/\[(S\d+)(?:・我的檔案)?\]/g;let match,last=0;const fragment=document.createDocumentFragment();
      while((match=pattern.exec(text))){fragment.append(text.slice(last,match.index));const c=refs.get(match[1]);
        if(c){const r=c.source_reference,k=r?JSON.stringify([r.source_type,r.document_id,r.version]):'',allP=k?[...(docPagesByRef.get(k)||[])].sort((a,b)=>a-b):[];const button=document.createElement('button');button.type='button';button.className='qa-citation';button.textContent='['+match[1]+']';button.dataset.kmCitations=JSON.stringify([c]);if(allP.length)button.dataset.kmRelatedPages=JSON.stringify(allP);button.title='查看 '+citationName(c);fragment.append(button);}else fragment.append('〔引用無法驗證：'+match[1]+'〕');last=pattern.lastIndex;
      }
      if(last){fragment.append(text.slice(last));node.replaceWith(fragment);}
    }
    zoneNavigation(value,template);
    return `<div class="message assistant markdown" data-km-task="${esc(value.task_id || '')}">${template.innerHTML}</div>`;
  }
  function answerVisuals(value) {
    const items=(Array.isArray(value.visual_evidence) ? value.visual_evidence : []).filter(v=>v && safeApi(v.thumb_url) && safeApi(v.image_url));
    if(!items.length)return '';
    const docPages=new Map();
    for(const v of items){
      const r=v.source_reference,pg=Number(v.page || 0);
      if(r&&pg){const k=JSON.stringify([r.source_type,r.document_id,r.version]);if(!docPages.has(k))docPages.set(k,new Set());docPages.get(k).add(pg);}
    }
    const cards=items.map(v=>{
      const r=v.source_reference,pg=Number(v.page || 0) || null;
      const k=r?JSON.stringify([r.source_type,r.document_id,r.version]):'';
      const allP=k?[...(docPages.get(k)||[])].sort((a,b)=>a-b):(pg?[pg]:[]);
      const refBadge=v.ref?`[${esc(v.ref)}] `:'';
      const label=v.figure_label || (pg?`第 ${pg} 頁`:'原始圖片');
      const openBtn=r?sourceButton(r,pg,allP):'';
      const pageHint=pg?`第 ${pg} 頁`:'此頁';
      return `<figure class="qa-visual-card" data-qa-visual-page="${pg || ''}"><p class="qa-visual-status" role="status" data-kb-img-status>正在載入${pageHint}原始圖片…</p><img loading="eager" decoding="async" data-kb-img-fallback data-kb-img-src="${esc(v.thumb_url)}" src="${esc(v.thumb_url)}" alt="${esc(v.caption || label)}" data-kb-zoom="${esc(v.image_url)}" data-kb-zoom-title="${esc(refBadge + label)}" data-kb-zoom-caption="${esc(v.caption || v.source || '')}"><p class="kb-img-error" role="status" hidden>無法載入${pageHint}原始圖片（權限可能已變更、連線異常或來源暫時無法取得）。<button type="button" data-kb-img-retry>重新載入</button></p><figcaption><strong>${refBadge}${esc(label)}</strong><span class="qa-visual-file">${esc(v.source || '')}</span></figcaption><div class="qa-visual-actions"><button type="button" data-kb-zoom="${esc(v.image_url)}" data-kb-zoom-title="${esc(refBadge + label)}" data-kb-zoom-caption="${esc(v.caption || v.source || '')}">放大檢視</button>${openBtn}</div></figure>`;
    }).join('');
    return `<section class="qa-visuals" aria-label="原始圖片證據"><strong>原始圖片證據（${items.length}）</strong><div class="qa-visual-grid">${cards}</div></section>`;
  }
  function answerPanels(value) {
    answerStyle();
    const visuals=answerVisuals(value);
    const asks=[...new Set((value.extension?.followups || []).filter(q=>typeof q==='string'&&q.trim()).map(q=>q.trim()))].slice(0,3);
    const extension=asks.length?`<section class="qa-extension" aria-label="延伸知識"><strong>延伸知識</strong><div class="followups">${asks.map(q=>`<button type="button" class="followup" data-question="${esc(q)}">${esc(q.length>36?q.slice(0,36)+'…':q)}</button>`).join('')}</div></section>`:'';
    const groups=citationGroups(value),listed=new Set((value.citations || value.sources || []).map(c=>c.ref).filter(Boolean)),missing=answerCitationRefs(value).filter(ref=>!listed.has(ref));
    const references=groups.length?`<section class="qa-references" aria-label="參考文件"><strong>參考文件（${groups.length}）</strong><div class="qa-tags">${groups.map(group=>{const name=citationName(group[0]),refs=group.map(c=>c.ref).filter(Boolean).join('、'),type=/\.pdf$/i.test(name)?'PDF':/\.docx?$/i.test(name)?'Word':/\.(xlsx?|csv)$/i.test(name)?'Excel':'文件',icon=type==='Excel'?'▦':type==='Word'?'▤':'▧';return `<button type="button" data-km-citations="${esc(JSON.stringify(group))}" title="${esc(type+' · '+name)}"><span aria-label="${esc(type)}">${icon}</span> ${refs?`[${esc(refs)}] `:''}${esc(name)}</button>`;}).join('')}</div></section>`:'';
    const g=value.grounding,s=g?.summary || {},flags=(g?.flagged || []).filter(f=>f.kind!=='model_general_knowledge');
    const sourceNote=(value.evidence_summary?.answer_kind==='general_knowledge'||g?.status==='model_general_knowledge')?'<p class="qa-source-note">知識來源：AI 一般知識</p>':'';
    const warning=(missing.length?`<p class="qa-warning" role="status">引用編號與參考文件清單不一致：${esc(missing.join('、'))}，該引用未連結至可查看來源。</p>`:g?.error||g?.status==='insufficient'||Number(s.claims)>Number(s.claims_cited||0)+Number(s.claims_tool_data||0)&&g?.status!=='model_general_knowledge'||flags.length||(value.citation_warnings || []).length)?'<p class="qa-warning" role="status">部分內容的證據或引用仍需核對，請查看詳細資訊。</p>':!g?'<p class="qa-warning" role="status">依據檢核未提供，請核對原文。</p>':'';
    const trace=(value.trace || []).map(e=>`<li>${esc(e.label || e.tool || e.type)}${e.status?' · '+esc(e.status):''}</li>`).join('');
    const model=value.llm?.label?`<small class="qa-model">回答模型：${esc(value.llm.label)}</small>`:'';
    return '<div class="qa-support">'+visuals+sourceNote+extension+references+warning+`<details class="qa-details" aria-label="詳細資訊"><summary>詳細資訊</summary>${answerEvidence(value,true)}${groundingPanel(g)}${trace?`<details><summary>工具 Trace</summary><ul>${trace}</ul></details>`:''}</details>`+model+'</div>';
  }
  function feedbackBar(value) {
    if(!value.task_id || value.status!=='completed')return '';
    answerStyle();
    const thumb='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 10H3v11h4M7 10l5-8c2 0 3 1 2 5l-1 3h6c2 0 3 1 2 3l-2 7c0 1-1 1-2 1H7V10Z"/></svg>';
    return `<div class="feedback qa-feedback" data-task="${esc(value.task_id)}"><button type="button" class="fb-up" aria-label="有幫助" title="有幫助">${thumb}</button><button type="button" class="fb-down" aria-label="沒幫助" title="沒幫助">${thumb.replace('<svg ','<svg style="transform:rotate(180deg)" ')}</button><span class="fb-state" role="status"></span></div>`;
  }
  document.addEventListener('click',async event=>{
    const button=event.target.closest('[data-km-citations]');if(!button)return;
    event.preventDefault();ensureDialog();++dialogSequence;
    const citations=JSON.parse(button.dataset.kmCitations),first=citations[0];
    const extraPages=button.dataset.kmRelatedPages?JSON.parse(button.dataset.kmRelatedPages):[];
    const allPages=[...new Set([...citations.map(citationPage),...(Array.isArray(extraPages)?extraPages:[])].filter(Boolean))].sort((a,b)=>a-b);
    const dialog=document.getElementById('document-dialog'),body=document.getElementById('document-dialog-body');
    document.getElementById('document-dialog-title').textContent=citationName(first);
    body.innerHTML=citations.map(c=>{const pg=citationPage(c);return `<article class="qa-source-locations"><strong>[${esc(c.ref)}] ${esc(c.location_label || '頁碼／段落未提供')}</strong><p>版本：${esc(c.source_reference?.version || c.revision_id || '無法確認')}</p>${sourceButton(c.source_reference, pg, allPages)}${(c.source_dependencies || []).map(dep=>sourceButton(dep)).join('')}</article>`;}).join('');
    if(!dialog.open)dialog.showModal();
  });

  window.KMKnowledgeBrowser = {openDocument:details,mount,answerEvidence,groundingPanel,restoreConversation,answerBody,answerPanels,feedbackBar,taipeiTime};
})();
