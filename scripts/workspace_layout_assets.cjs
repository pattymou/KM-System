// Reusable shell injection for both versioned pages and controlled legacy HTML.
// Existing page bodies, private adapters and functional scripts stay intact.
'use strict';
const titles={'zones/csit/rca.html':'測試報告差異分析','hub/islands.html':'知識島','chat-v2.html':'知識助理','chat.html':'知識檢索','legacy/index.html':'舊資料專區瀏覽','source-credentials.html':'外部系統帳號','wifi8-import.html':'WiFi 知識匯入','control-admin.html':'帳號與授權管理'};
function patchPage(html,name,{shell,theme}){
 if(['login.html','control-login.html','oidc-binding.html','index.html'].includes(name))return html;
 html=html.replace(/\s*<link rel="stylesheet" href="\/km-workspace\.[a-f0-9]{12}\.css">/g,'').replace(/\s*<script src="\/km-workspace\.[a-f0-9]{12}\.js" defer><\/script>/g,'');
 html=html.replace('</head>',`  <link rel="stylesheet" href="${theme}">\n</head>`);
 // A defer script runs before DOMContentLoaded and retains existing inline
 // handlers; dynamic legacy pages are adapted by the same shell module.
 html=html.replace('</head>',`  <script src="${shell}" defer></script>\n</head>`);
 if(name==='zones/csit/rca.html'){html=html.replaceAll('esc(e.message)',"esc(window.KMWorkspace?.errorMessage(e.message)||e.message)");if(!html.includes('KMWorkspace?.updated()'))html=html.replace('runs=d.runs;', 'runs=d.runs;window.KMWorkspace?.updated();');}
 // Emit the fixed system identity in the HTML too, before deferred code runs.
 html=html.replace(/<a\b[^>]*class="[^"]*\bbrand\b[^"]*"[^>]*>[\s\S]*?<\/a>/, '<a class="brand" href="/hub/" aria-label="CSIT 知識管理系統首頁"><span class="brand-mark" aria-hidden="true">KM</span><span><strong>CSIT 知識管理系統</strong><small>Knowledge Management</small></span></a>');
 if(name==='hub/index.html')html=html.replace(/(<h1 id="page-title">)[^<]*(<\/h1>)/,'$1首頁總覽$2');
 if(titles[name]){
  html=html.replace(/<html([^>]*)>/,(_,attrs)=>'<html'+attrs.replace(/\sdata-km-page="[^"]*"/g,'')+' data-km-page="'+titles[name]+'">');
 }
 return html;
}
module.exports={patchPage,titles};
