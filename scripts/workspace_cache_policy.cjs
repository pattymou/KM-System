// Apply to the reviewed existing ingress config; never change auth or upstreams.
'use strict';
function patchCachePolicy(config) {
 if(config.includes('# KM WORKSPACE HTML CACHE'))throw Error('Workspace cache policy already applied');
 const map='  # KM WORKSPACE HTML CACHE: HTML entry points must not retain old asset references.\n  map $uri $km_workspace_cache {\n    default "";\n    ~(/|\\.html)$ "private, no-store";\n  }\n\n';
 if((config.match(/  server \{/g)||[]).length!==1)throw Error('Expected one reviewed server');
 if((config.match(/    location \/ \{/g)||[]).length!==1)throw Error('Expected one existing authenticated static fallback');
 config=config.replace('  server {',map+'  server {');
 config=config.replace('    location / {','    location / {\n      add_header Cache-Control $km_workspace_cache always;');
 const marker='    default /chat-v2.html;';
 if(!config.includes(marker))throw Error('Expected existing safe login return map');
 config=config.replace(marker,marker+'\n    ~^/zones/csit/rca\\.html(?:\\?.*)?$ /zones/csit/rca.html;');
 return config;
}
module.exports={patchCachePolicy};
