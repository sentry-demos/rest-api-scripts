import requests
import os
from dotenv import load_dotenv

def request(url, method, payload = None, authenticated = None):
    load_dotenv()
    try:
        token = os.environ["SAAS_AUTH_TOKEN"] if "sentry.io" in url else os.environ["ON_PREM_AUTH_TOKEN"]
        headers = {
                "Content-Type": "application/json",
            }
        # By default GET/PUT requests are authenticated with a bearer token.
        # POST is unauthenticated by default because the store/ingest endpoint
        # authenticates via the sentry_key in the URL, not a bearer token.
        # Callers that POST to a REST endpoint (e.g. creating a comment) must
        # pass authenticated=True.
        if authenticated is None:
            authenticated = method in ("GET", "PUT")
        if authenticated:
            headers["Authorization"] = "Bearer " + token
        if method == "GET":
            return requests.get(url, headers = headers)
        elif method == "POST":
            return requests.post(url, json = payload, headers = headers)
        elif method == "PUT":
            return requests.put(url, json = payload, headers = headers)
    except Exception as e:
        raise Exception(f'Could not make request to {url} - Reason: {str(e)}')
