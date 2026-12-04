import tempfile
import unittest
import urllib.parse
from pathlib import Path
import core.gdrive_manager as gdrive_mod
from core.gdrive_manager import GoogleDriveManager

class TestGoogleDriveIntegration(unittest.TestCase):
    """
    Tests for Google Drive cloud sync and mobile TikTok export workflow.
    """

    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._orig_config = gdrive_mod.CONFIG_FILE
        self._orig_token = gdrive_mod.TOKEN_FILE
        self._orig_instance = GoogleDriveManager._instance
        gdrive_mod.CONFIG_FILE = Path(self._tmp_dir.name) / "gdrive_config.json"
        gdrive_mod.TOKEN_FILE = Path(self._tmp_dir.name) / "gdrive_token.json"
        GoogleDriveManager._instance = None
        self.gdm = GoogleDriveManager.get_instance()

    def tearDown(self):
        gdrive_mod.CONFIG_FILE = self._orig_config
        gdrive_mod.TOKEN_FILE = self._orig_token
        GoogleDriveManager._instance = self._orig_instance
        self._tmp_dir.cleanup()

    def test_gdrive_status(self):
        data = self.gdm.get_status()
        self.assertIn("connected", data)
        self.assertIn("folder_name", data)
        self.assertIn("has_credentials", data)

    def test_gdrive_configure_and_auth_url(self):
        test_cid = "123456789-testclient.apps.googleusercontent.com"
        test_sec = "GOCSPX-testsecret123"
        test_folder = "TikTok Viral Clips"

        cfg = self.gdm.configure(
            client_id=test_cid,
            client_secret=test_sec,
            folder_name=test_folder
        )
        self.assertTrue(cfg["has_credentials"])
        self.assertEqual(cfg["folder_name"], test_folder)

        auth_url = self.gdm.get_auth_url()
        self.assertIn("accounts.google.com/o/oauth2/v2/auth", auth_url)
        
        parsed = urllib.parse.urlparse(auth_url)
        qs = urllib.parse.parse_qs(parsed.query)
        self.assertEqual(qs["client_id"][0], test_cid)
        self.assertIn("drive.file", qs["scope"][0])

    def test_gdrive_upload_unauthorized_when_not_connected(self):
        self.gdm.disconnect()
        self.assertFalse(self.gdm.is_connected())
        with self.assertRaises(RuntimeError) as ctx:
            self.gdm.upload_file("storage/outputs/test_rendered_padding.mp4")
        self.assertIn("Google Drive is not connected", str(ctx.exception))

    def test_gdrive_disconnect(self):
        self.gdm.disconnect()
        self.assertFalse(self.gdm.is_connected())

if __name__ == "__main__":
    unittest.main()
