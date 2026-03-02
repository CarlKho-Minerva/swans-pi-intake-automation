import os
import requests
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
import uvicorn
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("CLIO_CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIO_CLIENT_SECRET")
REDIRECT_URI = os.getenv("CLIO_REDIRECT_URI", "http://127.0.0.1:8080/oauth/callback")

if not CLIENT_ID or not CLIENT_SECRET:
    print("ERROR: CLIO_CLIENT_ID or CLIO_CLIENT_SECRET not found in environment!")
    # Hardcode as fallback for the hackathon context if env fails
    CLIENT_ID = "J8J2enqA8j1SsnjZINjEosUMV6RDCU1Z8hiYbzOg"
    CLIENT_SECRET = "XbG6bnsce63GhSeoD4ylnn2s2e1sRsqUhYEpkDtS"

# Clio uses eu.app.clio.com, ca.app.clio.com, or app.clio.com for US Global
CLIO_AUTH_URL = "https://app.clio.com/oauth/authorize"
CLIO_TOKEN_URL = "https://app.clio.com/oauth/token"
CLIO_API_BASE = "https://app.clio.com/api/v4"

app = FastAPI()

@app.get("/", response_class=HTMLResponse)
def index():
    auth_link = f"{CLIO_AUTH_URL}?response_type=code&client_id={CLIENT_ID}&redirect_uri={REDIRECT_URI}"
    return f"""
    <html>
        <body>
            <h1>Clio OAuth Setup</h1>
            <a href="{auth_link}">Click here to authorize the Swans Hackathon App</a>
        </body>
    </html>
    """

@app.get("/oauth/callback")
def oauth_callback(code: str):
    print(f"Received authorization code: {code}")

    # Exchange code for token
    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
    }

    response = requests.post(CLIO_TOKEN_URL, data=data)

    if response.status_code == 200:
        token_data = response.json()
        print("SUCCESS! Token Data:")
        print(token_data)

        # Save to a local file for the main script to use
        with open(".clio_tokens.json", "w") as f:
            f.write(response.text)

        return {"status": "success", "message": "Tokens acquired and saved to .clio_tokens.json. You can close this window."}
    else:
        print(f"Failed to get token: {response.text}")
        return {"status": "error", "error": response.json()}

if __name__ == "__main__":
    print(f"Starting server on port 8080...")
    print(f"Go to http://127.0.0.1:8080 to start the OAuth flow.")
    uvicorn.run(app, host="127.0.0.1", port=8080)
