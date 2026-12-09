#!/usr/bin/env node
// Build only the home entry; keep every published asset and all zone HTML intact.
'use strict';
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const root=path.resolve(__dirname,'../frontend'),src=path.join(root,'zones/src');
const read=f=>fs.readFileSync(path.join(src,f),'utf8');
function asset(name,ext,code){const b=Buffer.from(code),hash=crypto.createHash('sha1').update(Buffer.concat([Buffer.from(`blob ${b.length}\0`),b])).digest('hex').slice(0,12),ref=`/${name}.${hash}.${ext}`;fs.writeFileSync(path.join(root,ref),code);return ref;}
const hub=asset('zones/hub','js',`(() => {\n'use strict';\n${read('hub-1-data.js')}\n${read('hub-2-view.js')}\n})();\n`),theme=asset('home-entry','css',read('home-entry.css')),browser=asset('knowledge-browser','js',read('knowledge-browser.js'));
const file=path.join(root,'hub/index.html');let html=fs.readFileSync(file,'utf8').replace(/src="\/zones\/hub\.[a-f0-9]{12}\.js"/,`src="${hub}"`).replace(/src="\/knowledge-browser\.[a-f0-9]{12}\.js"/,`src="${browser}"`).replace(/\s*<link rel="stylesheet" href="\/home-entry\.[a-f0-9]{12}\.css">/g,'');html=html.replace('</head>',`  <link rel="stylesheet" href="${theme}">\n</head>`);fs.writeFileSync(file,html);console.log(JSON.stringify({hub,theme,browser,only_home_html:true}));

// Carry capability limits across navigation without submitting questions to a model.
const capabilities=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../src/keeper/zones.json'),'utf8')).capabilities;
const handoff=asset('keeper-handoff','js',`(() => {
'use strict';
const capabilities=${JSON.stringify(capabilities)};
${read('keeper-handoff.js')}
})();
`);
const targets=['zones/equipment','zones/csit','zones/cert','zones/integrations'];
for(const target of targets){const file=path.join(root,target,'index.html');let text=fs.readFileSync(file,'utf8');text=text.replace(/\s*<script defer src="\/keeper-handoff\.[a-f0-9]{12}\.js"><\/script>/g,'');text=text.replace('</head>',`  <script defer src="${handoff}"></script>\n</head>`);fs.writeFileSync(file,text);}
console.log(JSON.stringify({handoff,targets}));
