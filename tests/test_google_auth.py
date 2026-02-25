"""Tests for Google auth module."""
import pathlib
import sys
import unittest
from unittest.mock import MagicMock, patch

SCRIPTS_DIR = (
    pathlib.Path(__file__).resolve().parents[1]
    / "skills"
    / "google-slides-hitl-mcp"
    / "scripts"
)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from google_auth import get_service_credentials, get_user_credentials, get_credentials


class TestServiceAccountAuth(unittest.TestCase):
    def test_missing_key_file_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            get_service_credentials("/nonexistent/path/key.json")

    @patch("google_auth.service_account.Credentials.from_service_account_file")
    def test_loads_service_account(self, mock_from_file: MagicMock) -> None:
        mock_from_file.return_value = MagicMock()
        # Create a temp file to pass the existence check
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            creds = get_service_credentials(f.name)
        self.assertIsNotNone(creds)
        mock_from_file.assert_called_once()


class TestUserOAuth(unittest.TestCase):
    def test_missing_client_secrets_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            get_user_credentials("/nonexistent/client_secret.json")

    @patch("google_auth.pickle.load")
    @patch("builtins.open")
    @patch("google_auth.pathlib.Path.exists", return_value=True)
    def test_loads_cached_token(
        self, mock_exists: MagicMock, mock_open: MagicMock, mock_pickle: MagicMock
    ) -> None:
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_pickle.return_value = mock_creds
        creds = get_user_credentials("client.json", "token.pickle")
        self.assertEqual(creds, mock_creds)


class TestGetCredentials(unittest.TestCase):
    @patch("google_auth.get_service_credentials")
    def test_service_account_mode(self, mock_get: MagicMock) -> None:
        mock_get.return_value = MagicMock()
        creds = get_credentials({"auth_mode": "service_account"})
        mock_get.assert_called_once()

    @patch("google_auth.get_user_credentials")
    def test_user_mode(self, mock_get: MagicMock) -> None:
        mock_get.return_value = MagicMock()
        creds = get_credentials({"auth_mode": "user"})
        mock_get.assert_called_once()

    @patch("google_auth.get_user_credentials")
    def test_default_mode_is_user(self, mock_get: MagicMock) -> None:
        mock_get.return_value = MagicMock()
        creds = get_credentials({})
        mock_get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
