"""驗證頁面真正載入的接線資產，避免 DEV UI 靜默回傳示範資料。"""
import json
from pathlib import Path
import subprocess
import unittest


class ZoneLiveAdapterTests(unittest.TestCase):
    def run_case(self, case):
        script = r"""
const fs=require('fs'),vm=require('vm');
const html=fs.readFileSync('frontend/zones/csit/index.html','utf8');
const asset=html.match(/src="(\/zones\/zones-mock\.[a-f0-9]+\.js)"/)[1];
const scenario=JSON.parse(process.argv[1]),calls=[];
const sandbox={URL,Request,Response,Map,Set,Date,Math,JSON,Number,String,Array,RegExp,Promise,
 location:{origin:'https://km.test'},document:{documentElement:{dataset:{zone:'csit'}},querySelector:()=>({textContent:''})},
 setTimeout:(fn)=>setTimeout(fn,0),self:{},window:{KM_ZONES:{csit:{families:[]}}}};
sandbox.window.fetch=async(input,init={})=>{
 const request=input instanceof Request?new Request(input,init):new Request(new URL(String(input),sandbox.location.origin),init);
 calls.push({url:request.url,method:request.method,body:await request.clone().text(),header:request.headers.get('x-probe')});
 if(new URL(request.url).pathname==='/api/auth/me'){
  if(scenario.identity==='offline')throw Error('offline');
  if(scenario.identity==='invalid')return new Response('not-json');
  return new Response(JSON.stringify({instance_id:scenario.identity||'dev'}),{status:scenario.authStatus||200});
 }
 return new Response(JSON.stringify({actual:true,detail:scenario.status===403?'source denied':null}),{status:scenario.status||200});
};
vm.runInNewContext(fs.readFileSync('frontend'+asset,'utf8'),sandbox);
(async()=>{
 const url='https://km.test/api/wifi8/'+(scenario.path||'search?query=hello');
 const options={method:'POST',headers:{'x-probe':'preserved','content-type':'application/json'},body:'{"query":"source"}'};
 const input=scenario.request?new Request(url,options):url;
 const response=await sandbox.window.fetch(input,scenario.request?{}:options);
 console.log(JSON.stringify({status:response.status,data:await response.json(),calls}));
})().catch(()=>process.exit(1));
"""
        result = subprocess.run(['node', '-e', script, json.dumps(case)], cwd=Path(__file__).resolve().parents[2],
                                capture_output=True, text=True, check=True, timeout=10)
        return json.loads(result.stdout)

    def test_dev_posts_to_real_zone_and_preserves_query_and_body(self):
        value = self.run_case({})
        self.assertEqual(value['status'], 200)
        self.assertTrue(value['data']['actual'])
        request = value['calls'][-1]
        self.assertEqual(request['url'], 'https://km.test/api/zones/csit/search?query=hello')
        self.assertEqual((request['method'], request['body'], request['header']),
                         ('POST', '{"query":"source"}', 'preserved'))

    def test_request_objects_preserve_body_and_source_denial(self):
        value = self.run_case({'request': True, 'status': 403})
        self.assertEqual(value['status'], 403)
        self.assertEqual(value['data']['detail'], 'source denied')
        self.assertEqual(value['calls'][-1]['body'], '{"query":"source"}')

    def test_unverified_or_unavailable_identity_never_returns_demo(self):
        for case, status in [({'authStatus': 401}, 401), ({'authStatus': 403}, 403),
                             ({'identity': 'offline'}, 503), ({'identity': 'invalid'}, 503),
                             ({'identity': 'unknown'}, 503)]:
            with self.subTest(case=case):
                value = self.run_case(case)
                self.assertEqual(value['status'], status)
                self.assertEqual(len(value['calls']), 1)
                self.assertNotIn('documents', value['data'])

    def test_existing_instances_use_the_same_real_source_contract(self):
        for instance in ['test', 'da40', 'rd2']:
            with self.subTest(instance=instance):
                value = self.run_case({'identity': instance, 'path': 'documents'})
                self.assertEqual(value['status'], 200)
                self.assertTrue(value['data'].get('actual'))
                self.assertEqual(len(value['calls']), 2)
                self.assertEqual(value['calls'][-1]['url'], 'https://km.test/api/zones/csit/documents')
