"""唯讀政策及合成 network namespace 命令測試；不發出真實網路／Docker 操作。"""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('dev_network_policy', ROOT/'deploy/dev-isolated/network_guard.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class NetworkPolicyTests(unittest.TestCase):
    def test_explicit_host_sources(self):
        self.assertEqual(guard.source_addresses('198.51.100.10/32,198.51.100.11/32'), ['198.51.100.10/32','198.51.100.11/32'])

    def test_global_address_is_not_assumed_private(self):
        self.assertEqual(guard.source_addresses('8.8.4.4/32'), ['8.8.4.4/32'])

    def test_broad_empty_ipv6_and_wildcard_sources_rejected(self):
        for raw in ['', '198.51.100.0/24', '0.0.0.0/0', '::1/128', '224.0.0.1/32']:
            with self.assertRaises(ValueError): guard.source_addresses(raw)

    def test_approved_https_target_is_pinned(self):
        with patch.object(guard.socket,'getaddrinfo',return_value=[(None,None,None,None,('198.51.100.10',0))]):
            self.assertEqual(guard.external_targets('[{"host":"identity.dev.invalid","ip":"198.51.100.10","ports":[7443]}]'), [('198.51.100.10','7443')])

    def test_name_resolution_drift_rejected(self):
        with patch.object(guard.socket,'getaddrinfo',return_value=[(None,None,None,None,('198.51.100.11',0))]):
            with self.assertRaises(ValueError): guard.external_targets('[{"host":"identity.dev.invalid","ip":"198.51.100.10","ports":[7443]}]')

    def test_unapproved_port_and_loopback_rejected(self):
        for ip,port in [('198.51.100.10',443),('127.0.0.1',7443),('0.0.0.0',7443),('224.0.0.1',7443)]:
            with self.assertRaises(ValueError): guard.external_targets('[{"host":"identity.dev.invalid","ip":"'+ip+'","ports":['+str(port)+']}]')

    def test_no_external_rules_by_default(self):
        self.assertEqual(guard.external_targets('[]'), [])

    def commands(self, extra):
        commands=[]
        env={'KM_ENV':'dev_isolated','KM_DEV_ALLOWED_SERVICE_HOSTS':'',**extra}
        with patch.dict(os.environ,env,clear=True), patch.object(guard.subprocess,'run',side_effect=lambda cmd,**kw:commands.append(list(cmd))), patch.object(guard.os,'execvp') as execute:
            guard.main()
            self.assertIn('--bounding-set=-net_admin,-setpcap',execute.call_args[0][1])
        return commands

    def test_lan_input_acl_is_in_namespace_and_drops_other_sources(self):
        commands=self.commands({'KM_DEV_INGRESS_MODE':'lan','KM_DEV_INGRESS_SOURCES':'198.51.100.10/32'})
        allow=['iptables','-A','INPUT','-p','tcp','--dport','8443','-s','198.51.100.10/32','-j','ACCEPT']
        deny=['iptables','-A','INPUT','-p','tcp','--dport','8443','-j','DROP']
        self.assertLess(commands.index(allow),commands.index(deny))
        self.assertIn(['ip6tables','-A','INPUT','-p','tcp','--dport','8443','-j','DROP'],commands)
        self.assertIn(['iptables','-P','OUTPUT','DROP'],commands)

    def test_lan_without_acl_fails_closed(self):
        with self.assertRaises(SystemExit): self.commands({'KM_DEV_INGRESS_MODE':'lan'})

    def test_proxy_ignores_forged_forwarding_source(self):
        conf=(ROOT/'deploy/dev-isolated/ingress/nginx.conf').read_text()
        self.assertIn('proxy_set_header X-Forwarded-For $remote_addr;',conf)
        self.assertNotIn('real_ip_header',conf)
        self.assertIn('include /tmp/dev-source-allow.conf;',conf)

    def test_oidc_public_path_preserves_transaction_cookie_path(self):
        conf=(ROOT/'deploy/dev-isolated/ingress/nginx.conf').read_text()
        self.assertIn('location /oidc/',conf)
        self.assertIn('proxy_pass https://dev_web:8000/_control/oidc/;',conf)

    def test_existing_scope_contract_covers_registered_scope(self):
        import ast
        tree=ast.parse((ROOT/'src/csit_integration_v1/v2_api.py').read_text())
        scope=next(n.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SCOPES' for t in n.targets))
        self.assertTrue(all(any(isinstance(v,ast.Name) and v.id=='SUBMIT_SCOPE' for v in accepted.elts) for accepted in scope.values))


class OIDCEntryRouteTests(unittest.TestCase):
    def test_binding_page_and_signed_out_do_not_fall_into_data_auth(self):
        conf=(ROOT/'deploy/dev-isolated/ingress/nginx.conf').read_text()
        self.assertIn('location = /signed-out',conf)
        self.assertIn('proxy_pass https://dev_web:8000/_control/signed-out;',conf)
        self.assertIn('location = /oidc/binding.html',conf)
        entry=(ROOT/'deploy/dev-isolated/dev_entry.py').read_text()
        self.assertIn('@app.get("/oidc/binding.html")',entry)
        self.assertIn('FileResponse("/app/frontend/oidc-binding.html")',entry)

    def test_oidc_return_login_is_public_before_data_plane_mount(self):
        import ast
        tree=ast.parse((ROOT/'deploy/dev-isolated/dev_entry.py').read_text())
        login=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='login_page')
        paths={n.args[0].value for n in login.decorator_list if isinstance(n,ast.Call)}
        self.assertEqual(paths,{'/login.html','/control-login.html'})
        # Execute the actual entry handler with an in-memory FileResponse so
        # the anonymous redirect target is tested without importing runtime DBs.
        from fastapi import FastAPI
        from fastapi.responses import HTMLResponse
        from fastapi.testclient import TestClient
        app=FastAPI()
        namespace={'app':app,'FileResponse':lambda path:HTMLResponse('<h1>選擇資料區</h1>' if path=='/app/frontend/control-login.html' else '',status_code=200)}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[login],type_ignores=[])),'dev-login','exec'),namespace)
        @app.get('/chat-v2.html')
        def protected():return HTMLResponse('denied',status_code=401)
        with TestClient(app) as client:
            self.assertEqual(client.get('/login.html').status_code,200)
            self.assertEqual(client.get('/control-login.html').status_code,200)
            self.assertEqual(client.get('/chat-v2.html').status_code,401)

    def test_rollback_does_not_require_new_routes_from_previous_image(self):
        script=(ROOT/'tools/km_dev_ready/browser_smoke.js').read_text()
        self.assertIn('if (c.oidc_entry_routes)',script)
        entry=(ROOT/'deploy/dev-isolated/dev_entry.py').read_text()
        self.assertNotIn('oidc_binding_verify',entry)
        self.assertNotIn('control_app.add_api_route',entry)
        # Canonical protected routes are included once by Control, not by a DEV alias.
        from app.control_main import app
        paths=[route.path for route in app.routes]
        for path in ['/api/auth/oidc/binding','/api/auth/admin/oidc-bindings',
                     '/api/auth/admin/oidc-bindings/{identity_id}/approve']:
            self.assertEqual(paths.count(path),1)
        self.assertNotIn('/api/auth/oidc/binding/verify',paths)

    def test_oidc_enable_is_opt_in_and_bound_to_release(self):
        backend=(ROOT/'tools/km_dev_ready/docker.py').read_text()
        self.assertIn("approval.get('approved') is True",backend)
        self.assertIn("'oidc_enabled': bool(release.get('oidc_enabled'))",backend)
        script=(ROOT/'tools/km_dev_ready/browser_smoke.js').read_text()
        self.assertIn('proof.oidc !== Boolean(c.oidc_enabled)',script)
        self.assertIn('input[type=password]',script)


class SharedLLMNetworkTests(unittest.TestCase):
 def env(self):return {'KM_DEV_SHARED_LLM_AUTHORIZED':'true','KM_CSIT_LLM_BASE_URL':'http://gateway.dev.invalid:18080/v1','KM_DEV_SHARED_LLM_EGRESS_JSON':'[{"host":"gateway.dev.invalid","ip":"198.51.100.10","ports":[18080]}]'}
 def test_exact_approved_gateway_without_expanding_csit_ports(self):
  with patch.object(guard.socket,'getaddrinfo',return_value=[(None,None,None,None,('198.51.100.10',0))]):
   self.assertEqual(guard.shared_llm_targets(self.env()),[('198.51.100.10','18080')])
   with self.assertRaises(ValueError):guard.external_targets(self.env()['KM_DEV_SHARED_LLM_EGRESS_JSON'])
 def test_default_deny_and_mismatched_endpoint(self):
  self.assertEqual(guard.shared_llm_targets({}),[])
  for key,value in [('KM_DEV_SHARED_LLM_AUTHORIZED','false'),('KM_CSIT_LLM_BASE_URL','http://other.invalid:18080/v1'),('KM_CSIT_LLM_BASE_URL','http://gateway.dev.invalid:18081/v1')]:
   with self.assertRaises(ValueError):guard.shared_llm_targets({**self.env(),key:value})
 def test_only_gateway_port_rule_is_added(self):
  env=self.env()
  with patch.object(guard.socket,'getaddrinfo',return_value=[(None,None,None,None,('198.51.100.10',0))]):
   commands=NetworkPolicyTests().commands(env)
  self.assertIn(['iptables','-A','OUTPUT','-d','198.51.100.10/32','-p','tcp','--dport','18080','-j','ACCEPT'],commands)
