"""Run locally with the same development app credentials as Render."""
import os
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

from app.integrations.quickbooks import authorization_url

if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    uri = urlparse(os.environ["QBO_REDIRECT_URI"])
    if uri.scheme != "https" or not uri.hostname or uri.path != "/integrations/quickbooks/callback":
        raise SystemExit("Set the registered HTTPS sandbox callback URL.")
    if not webbrowser.open(authorization_url()):
        raise SystemExit("A desktop browser is required.")
