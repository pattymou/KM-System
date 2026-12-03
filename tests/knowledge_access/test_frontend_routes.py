"""靜態目錄入口不應被當成未適配資料 API；不擴大資料存取。"""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from src.web_api.knowledge_boundary import KnowledgeBoundary


class FrontendRoutesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'frontend';self.root.mkdir()
        (self.root/'hub').mkdir();(self.root/'hub/index.html').write_text('<h1>知識中樞</h1>')
        self.context=Mock(side_effect=AssertionError('靜態頁不得要求知識內容 Context'))
        app=Starlette(routes=[Mount('/',app=StaticFiles(directory=self.root,html=True))])
        self.client=TestClient(KnowledgeBoundary(app,self.context,str(self.root)))
        self.addCleanup(self.client.close)

    def test_directory_index_and_slash_redirect_load_real_html(self):
        for path in ['/hub','/hub/','/hub/index.html']:
            response=self.client.get(path)
            self.assertEqual(response.status_code,200);self.assertIn('<h1>知識中樞</h1>',response.text)
        self.context.assert_not_called()

    def test_missing_directory_index_is_not_exempted(self):
        (self.root/'missing').mkdir()
        self.assertEqual(self.client.get('/missing/').status_code,401)

    def test_api_file_and_outside_symlink_cannot_bypass_boundary(self):
        (self.root/'api').mkdir();(self.root/'api/private').write_text('private')
        outside=Path(self.temp.name)/'private';outside.write_text('private')
        (self.root/'outside').symlink_to(outside)
        for path in ['/api/private','/outside']:
            self.assertEqual(self.client.get(path).status_code,401)
