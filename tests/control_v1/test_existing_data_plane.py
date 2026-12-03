"""對帳原資料面入口；不建立 Control DB、不啟動排程或呼叫 IdP。"""
import importlib
import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.core.config import AppSettings


class ExistingDataPlaneTests(unittest.TestCase):
    def entry(self):
        # The pre-fix module creates a database at import time; prevent that even
        # while demonstrating the source drift.
        with patch.dict(os.environ, {'KM_INSTANCE_ID':'da40','KM_OIDC_ENABLED':'false'}), patch('app.auth.control.ControlStore'):
            return importlib.import_module('app.main')

    def test_configured_data_plane_never_initializes_a_second_identity_store(self):
        entry=self.entry()
        with patch.dict(os.environ,{'KM_INSTANCE_ID':'da40'}),patch('app.main.ControlStore') as store:
            app=entry.create_app(AppSettings(environment='test'))
        store.assert_not_called()
        self.assertFalse(hasattr(app.state,'control_store'))
        self.assertNotIn('/oidc/callback',[getattr(r,'path',None) for r in app.routes])

    def test_real_instance_auth_is_preserved_in_the_legacy_compatibility_layer(self):
        entry=self.entry()
        with patch.dict(os.environ,{'KM_INSTANCE_ID':'da40'}),patch('app.main.ControlStore'):
            app=entry.create_app(AppSettings(environment='test'))
            names=[m.cls.__name__ for m in app.user_middleware]
            self.assertIn('InstanceAuthMiddleware',names)
            self.assertNotIn('AnonymousIdentityMiddleware',names)
            paths=[getattr(r,'path',None) for r in app.routes]
            self.assertIn('/api/auth/callback',paths)
            self.assertIn('/api/auth/login-url',paths)
            with patch('src.web_api.instance_auth_routes.verify_entry_session',side_effect=__import__('src.km_control',fromlist=['ControlAuthenticationError']).ControlAuthenticationError('missing')):
                response=TestClient(app).get('/api/auth/me')
            self.assertEqual(response.status_code,401)

    def test_valid_entry_uses_existing_grants_and_preserves_feature_routes(self):
        entry=self.entry()
        identity={'sub':'existing-user','instance_id':'da40','role':'user','epoch':4}
        with patch.dict(os.environ,{'KM_INSTANCE_ID':'da40'}),patch('app.main.ControlStore'):
            app=entry.create_app(AppSettings(environment='test'))
            with patch('src.web_api.instance_auth_routes.verify_entry_session',return_value=identity),patch('src.web_api.instance_auth_routes.ControlRegistry.from_environment') as registry:
                response=TestClient(app).get('/api/auth/me')
            registry.return_value.validate_entry_claims.assert_called_once_with('existing-user','da40','user',4)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['user_id'],'existing-user')
        paths={getattr(r,'path',None) for r in app.routes}
        for path in ['/search','/tasks/{task_id}','/api/upload/ingest','/api/zones/{zone}/agent','/api/auth/logout']:
            self.assertIn(path,paths)

    def test_data_plane_settings_do_not_require_the_control_services_oidc_secret(self):
        with patch.dict(os.environ,{'KM_INSTANCE_ID':'da40','KM_OIDC_ENABLED':'true','KM_OIDC_CLIENT_SECRET':'','KM_OIDC_ISSUER':''}):
            settings=AppSettings.from_env()
        self.assertFalse(settings.oidc.enabled)
