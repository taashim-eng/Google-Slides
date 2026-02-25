"""Google OAuth credential management for Slides and Drive APIs."""
from __future__ import annotations

import os
import pathlib
import pickle
from typing import Any

from google.auth.credentials import Credentials
from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/presentations",
    "https://www.googleapis.com/auth/drive.file",
]

SECRETS_DIR = pathlib.Path(__file__).resolve().parent.parent / "secrets"


def get_service_credentials(key_path: str | None = None) -> Credentials:
    """Load credentials from a service account JSON key file."""
    if key_path is None:
        key_path = str(SECRETS_DIR / "service-account.json")
        env_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        if env_path:
            key_path = env_path
    if not pathlib.Path(key_path).exists():
        raise FileNotFoundError(f"Service account key not found: {key_path}")
    return service_account.Credentials.from_service_account_file(key_path, scopes=SCOPES)


def get_user_credentials(
    client_secrets_path: str | None = None,
    token_path: str | None = None,
) -> Credentials:
    """Load or create user OAuth credentials (interactive flow)."""
    if client_secrets_path is None:
        client_secrets_path = str(SECRETS_DIR / "client_secret.json")
    if token_path is None:
        token_path = str(SECRETS_DIR / "token.pickle")

    if not pathlib.Path(client_secrets_path).exists():
        raise FileNotFoundError(
            f"Client secrets not found: {client_secrets_path}. "
            "Download from Google Cloud Console > APIs & Services > Credentials."
        )

    creds: Credentials | None = None

    # Try loading cached token
    if pathlib.Path(token_path).exists():
        with open(token_path, "rb") as f:
            creds = pickle.load(f)

    # Refresh or run new auth flow
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(client_secrets_path, SCOPES)
            creds = flow.run_local_server(port=0)

        # Save for next time
        pathlib.Path(token_path).parent.mkdir(parents=True, exist_ok=True)
        with open(token_path, "wb") as f:
            pickle.dump(creds, f)

    return creds


def get_credentials(config: dict[str, Any] | None = None) -> Credentials:
    """Get credentials based on config. Auto-detects auth mode if not specified."""
    if config is None:
        config = {}

    auth_mode = config.get("auth_mode", "user")

    if auth_mode == "service_account":
        return get_service_credentials(config.get("service_account_key_path"))
    else:
        return get_user_credentials(
            client_secrets_path=config.get("client_secrets_path"),
            token_path=config.get("token_path"),
        )
