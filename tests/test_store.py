import unittest
from unittest.mock import patch
from pathlib import Path
import xml.etree.ElementTree as ET
from fastapi import HTTPException
import main

class StoreTests(unittest.TestCase):
    def test_store_identity(self):
        root=ET.parse(Path(__file__).resolve().parents[1]/"desktop/store/AppxManifest.xml").getroot()
        identity=root.find("{http://schemas.microsoft.com/appx/manifest/foundation/windows10}Identity")
        self.assertEqual(identity.attrib["Name"],"DT-Studios.ClipsHunter")
        self.assertEqual(identity.attrib["Publisher"],"CN=BD31E370-E973-4DC5-BCDC-B2F6E1A914A0")
    def test_store_cannot_use_exe_updates(self):
        with patch.object(main,"DESKTOP",True),patch.object(main,"STORE_EDITION",True):
            for endpoint in (main.check_update,main.prepare_update,main.update_progress,main.update_install,main.update_folder):
                with self.assertRaises(HTTPException) as e:
                    endpoint()
                self.assertEqual(e.exception.status_code,404)
