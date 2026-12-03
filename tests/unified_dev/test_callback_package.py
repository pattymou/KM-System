"""真實 canonical schemas 在原始／DEV 重定位套件皆可驗證。"""
import importlib.util
from pathlib import Path
import shutil,tempfile,unittest


class CallbackPackageTests(unittest.TestCase):
    def test_relocated_package_loads_canonical_schemas_without_cwd_dependency(self):
        root=Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'km_dev_integration';target.mkdir()
            shutil.copyfile(root/'src/csit_integration_v1/callbacks.py',target/'callbacks.py')
            shutil.copytree(root/'contracts',Path(directory)/'contracts')
            spec=importlib.util.spec_from_file_location('relocated_callback_fixture',target/'callbacks.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            for status in ('Processing','Completed','Failed'):
                validator=module._validator(status);validator.check_schema(validator.schema)
