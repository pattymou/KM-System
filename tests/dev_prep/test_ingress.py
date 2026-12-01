"""入口只做離線契約驗證；不變更 Serve／網路／正式服務。"""
from pathlib import Path
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "deploy/dev-isolated/ingress"


class IngressSafetyTests(unittest.TestCase):
    def setUp(self):
        self.doc = yaml.safe_load((DIR / "docker-compose.ingress.yml").read_text())
        self.service = self.doc["services"]["ingress"]
        self.conf = (DIR / "nginx.conf").read_text()

    def test_tls_tailnet_only_and_http_loopback(self):
        self.assertEqual(self.service["ports"][0], "127.0.0.1:28081:8080")
        self.assertIn("KM_DEV_TAILSCALE_IP:?", self.service["ports"][1])
        self.assertTrue(self.service["ports"][1].endswith(":28443:8443"))
        self.assertEqual(list(self.doc["services"]), ["ingress"])

    def test_existing_dev_network_is_explicit(self):
        self.assertEqual(self.service["networks"], ["dev_edge"])
        self.assertIn("KM_DEV_EDGE_NETWORK:?", self.doc["networks"]["dev_edge"]["name"])
        self.assertEqual(self.service["environment"]["KM_DEV_ALLOWED_SERVICE_HOSTS"], "dev_web")

    def test_upstream_tls_verification_cannot_be_disabled(self):
        self.assertIn("proxy_ssl_verify on;", self.conf)
        self.assertIn("proxy_ssl_name localhost;", self.conf)
        self.assertIn("proxy_ssl_trusted_certificate /run/dev-upstream-cert.pem;", self.conf)
        self.assertNotIn("proxy_ssl_verify off", self.conf)

    def test_only_web_backend_and_login_rate_limit(self):
        self.assertEqual(self.conf.count("proxy_pass https://dev_web:8000;"), 3)
        self.assertIn("location = /health", self.conf)
        self.assertIn("location / { return 404; }", self.conf)
        self.assertNotIn("dev_csit_stub", self.conf)
        self.assertIn("limit_req zone=dev_login", self.conf)
        self.assertIn("proxy_set_header X-Forwarded-Proto https;", self.conf)

    def test_readonly_namespace_guard_and_no_host_secrets(self):
        self.assertTrue(self.service["read_only"])
        self.assertEqual(self.service["cap_drop"], ["ALL"])
        self.assertIn("no-new-privileges:true", self.service["security_opt"])
        self.assertEqual(len(self.service["volumes"]), 2)
        self.assertTrue(self.service["volumes"][1].endswith(":/run/dev-ingress-tls:ro"))
        self.assertTrue(self.service["volumes"][0].endswith(":/run/dev-upstream-cert.pem:ro"))
        self.assertIn('ENTRYPOINT ["python3", "/opt/km-dev/network_guard.py"]', (DIR / "Dockerfile").read_text())

    def test_all_temp_paths_are_tmpfs(self):
        for name in ["client_body", "proxy", "fastcgi", "uwsgi", "scgi"]:
            self.assertIn("/tmp/" + name, self.conf)
        self.assertEqual(self.service["tmpfs"], ["/tmp:size=32m"])

    def test_windows_shortcut_does_not_weaken_tls_or_change_system_network(self):
        script = (DIR / "new-browser-shortcut.ps1").read_text(encoding="utf-8-sig")
        for forbidden in ["ignore-certificate-errors", "ExecutionPolicy", "Set-DnsClient", "New-NetFirewallRule", "-Verb RunAs"]:
            self.assertNotIn(forbidden, script)
        self.assertIn("--user-data-dir=", script)
        self.assertIn("--host-resolver-rules=", script)

    def test_authenticated_pages_cannot_remain_in_browser_cache(self):
        self.assertIn('add_header Cache-Control "no-store" always;', self.conf)
        self.assertIn('proxy_hide_header ETag;', self.conf)
