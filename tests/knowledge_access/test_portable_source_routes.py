"""原 KM 入口的來源授權；合成 HTTP／Cookie fixtures，不連真實服務。"""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
from fastapi import Depends, FastAPI, WebSocket
from fastapi.testclient import TestClient
from src.knowledge_access import AccessContext, AccessDenied, current_access
from src.km_control import ControlAuthenticationError
from src.web_api.knowledge_boundary import source_authorization
from src.csit_access import authority_client
from test_authority import subject


class PortableSourceTests(unittest.TestCase):
    def setUp(self):
        self.identity = {'sub':'fixture', 'instance_id':'da40', 'role':'user', 'epoch':3}
        self.context = AccessContext(subject(), lambda _: True, lambda *_: None)
        self.app = FastAPI()
        @self.app.get('/read', dependencies=[Depends(source_authorization, scope='function')])
        def read():
            return {'account':current_access().principal.account}
        @self.app.websocket('/socket', dependencies=[Depends(source_authorization, scope='function')])
        async def socket(ws: WebSocket):
            await ws.accept(); await ws.send_json({'account':current_access().principal.account}); await ws.close()
        self.client = TestClient(self.app); self.addCleanup(self.client.close)

    def test_existing_cookie_and_source_authority_are_used_outside_isolated_dev(self):
        with patch.dict(os.environ, {'KM_ENV':'dev','KM_INSTANCE_ID':'da40'}), patch('src.web_api.knowledge_boundary.verify_entry_session', return_value=self.identity), patch('src.web_api.knowledge_boundary.ControlRegistry.from_environment') as registry, patch('src.web_api.knowledge_boundary.source_context', return_value=self.context) as source:
            response = self.client.get('/read')
        self.assertEqual(response.status_code, 200)
        registry.return_value.validate_entry_claims.assert_called_once_with('fixture','da40','user',3)
        source.assert_called_once_with(self.identity)
        with self.assertRaises(AccessDenied): current_access()

    def test_invalid_cookie_is_rejected_before_source_or_handler(self):
        with patch('src.web_api.knowledge_boundary.verify_entry_session', side_effect=ControlAuthenticationError('expired')), patch('src.web_api.knowledge_boundary.source_context') as source:
            self.assertEqual(self.client.get('/read').status_code,401)
        source.assert_not_called()

    def test_unbound_or_revoked_authority_is_not_replaced_by_anonymous_access(self):
        with patch('src.web_api.knowledge_boundary.verify_entry_session', return_value=self.identity), patch('src.web_api.knowledge_boundary.ControlRegistry.from_environment'), patch('src.web_api.knowledge_boundary.source_context',side_effect=AccessDenied('KM_SUBJECT_REVOKED')):
            response=self.client.get('/read')
        self.assertEqual(response.status_code,403)
        self.assertEqual(response.json()['detail'],'KM_SUBJECT_REVOKED')

    def test_websocket_requires_same_origin_and_uses_same_authority(self):
        from starlette.websockets import WebSocketDisconnect
        with patch('src.web_api.knowledge_boundary.verify_entry_session', return_value=self.identity), patch('src.web_api.knowledge_boundary.ControlRegistry.from_environment'), patch('src.web_api.knowledge_boundary.source_context', return_value=self.context):
            with self.assertRaises(WebSocketDisconnect) as error:
                with self.client.websocket_connect('/socket',headers={'origin':'https://foreign.test'}) as ws: ws.receive_json()
            self.assertEqual(error.exception.code,4403)
            with self.client.websocket_connect('/socket',headers={'origin':'https://testserver'}) as ws:
                self.assertEqual(ws.receive_json()['account'],'synthetic')

    def test_factory_uses_existing_integration_settings_and_credentials(self):
        authority_client.cache_clear(); self.addCleanup(authority_client.cache_clear)
        settings=SimpleNamespace(db_url='postgresql://metadata.example.test/km',csit_base_url='https://csit.example.test')
        with patch.dict(os.environ,{'KM_ENV':'dev'}), patch('src.csit_integration_v1.config.Settings.from_env',return_value=settings), patch('src.csit_integration_v1.auth.ClientCredentialsProvider') as provider, patch('src.csit_access.AuthorityClient') as client:
            self.assertIs(authority_client(),client.return_value)
        provider.assert_called_once_with(settings)
        self.assertEqual(client.call_args.args[0],settings.csit_base_url)

    def test_factory_does_not_fall_back_to_a_default_database(self):
        authority_client.cache_clear(); self.addCleanup(authority_client.cache_clear)
        with patch.dict(os.environ,{'KM_ENV':'dev'}), patch('src.csit_integration_v1.config.Settings.from_env',return_value=SimpleNamespace(db_url='')):
            with self.assertRaisesRegex(AccessDenied,'FENCE_UNAVAILABLE'):authority_client()

    def test_revocation_during_work_is_rejected_before_the_response_is_sent(self):
        active=[True]
        context=AccessContext(subject(),lambda _:active[0],lambda *_:None)
        app=FastAPI()
        @app.get('/compute',dependencies=[Depends(source_authorization,scope='function')])
        def compute():
            active[0]=False
            return {'value':'SENTINEL_REVOKED_DURING_COMPUTATION'}
        with patch('src.web_api.knowledge_boundary.verify_entry_session',return_value=self.identity),patch('src.web_api.knowledge_boundary.ControlRegistry.from_environment'),patch('src.web_api.knowledge_boundary.source_context',return_value=context):
            response=TestClient(app).get('/compute')
        self.assertEqual(response.status_code,403)
        self.assertNotIn('SENTINEL',response.text)


class ExistingQdrantConfigurationTests(unittest.TestCase):
    def _catalog(self, env):
        from src.web_api import zone_routes
        from src.collection_registry import CollectionRegistry
        zone_routes._catalog.cache_clear()
        self.addCleanup(zone_routes._catalog.cache_clear)
        with patch.dict(os.environ, env, clear=True), patch('qdrant_client.QdrantClient') as client, patch.object(CollectionRegistry,'from_environment',return_value=SimpleNamespace(sources=lambda:())):
            result=zone_routes._catalog()
            return result,client.call_args

    def test_existing_internal_store_without_key_uses_its_configured_authentication(self):
        _,call=self._catalog({'KM_INSTANCE_ID':'da40','QDRANT_URL':'http://qdrant:6333'})
        self.assertEqual(call.kwargs,{'url':'http://qdrant:6333','api_key':None,'timeout':10})

    def test_existing_configured_key_is_preserved(self):
        _,call=self._catalog({'KM_INSTANCE_ID':'test','QDRANT_URL':'http://qdrant:6333','QDRANT_API_KEY':'synthetic-key'})
        self.assertEqual(call.kwargs['api_key'],'synthetic-key')

    def test_isolated_key_remains_required(self):
        with self.assertRaises(KeyError):
            self._catalog({'KM_ENV':'dev_isolated','QDRANT_URL':'http://qdrant:6333'})
