"""One-time helper: turns a short-lived token from Meta's Graph API Explorer into a
Page access token that does not expire, and finds the Instagram account id.

Usage (on any computer with Python):
  pip install requests
  python setup_token.py APP_ID APP_SECRET SHORT_LIVED_USER_TOKEN

Then copy the two printed values into GitHub secrets IG_USER_ID and IG_ACCESS_TOKEN.
"""
import sys

import requests

API = "https://graph.facebook.com/v25.0"


def main(app_id, app_secret, short_token):
    r = requests.get(f"{API}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": app_id,
        "client_secret": app_secret, "fb_exchange_token": short_token}, timeout=30).json()
    if "access_token" not in r:
        sys.exit(f"Could not exchange token: {r}")
    long_user = r["access_token"]
    pages = requests.get(f"{API}/me/accounts", params={"access_token": long_user}, timeout=30).json()
    found = False
    for page in pages.get("data", []):
        info = requests.get(f"{API}/{page['id']}", params={
            "fields": "instagram_business_account{id,username}", "access_token": page["access_token"]},
            timeout=30).json()
        ig = info.get("instagram_business_account")
        if ig:
            found = True
            print(f"\nFacebook Page: {page['name']}")
            print(f"Instagram:     @{ig.get('username')}")
            print(f"\nIG_USER_ID      = {ig['id']}")
            print(f"IG_ACCESS_TOKEN = {page['access_token']}\n")
    if not found:
        sys.exit("No Instagram professional account is linked to your Facebook Pages. "
                 "Link it in Instagram > Settings > Accounts Center, then try again.")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
