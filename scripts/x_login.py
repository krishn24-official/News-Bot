"""
Get X access tokens for one account, so the app can post as it.

One developer app (TWITTER_API_KEY / TWITTER_API_SECRET in .env) can post for
all of your accounts. Run this once per account:

    python scripts/x_login.py anime

1. Open the printed link in a browser where you are logged in as THAT account
   (use a private window, or log out first, so you authorize the right one).
2. Click "Authorize app" and copy the PIN.
3. Paste the PIN here. Copy the printed lines into .env.

The app needs "Read and write" permission in the X developer portal
(User authentication settings). Change that before running this script,
because tokens made earlier keep their old permission.
"""

import os
import sys

import tweepy
from dotenv import load_dotenv

ACCOUNTS = ["anime", "hollywood", "indian", "dev", "india_news"]


def main() -> None:
    load_dotenv()
    if len(sys.argv) != 2 or sys.argv[1] not in ACCOUNTS:
        print(f"Usage: python scripts/x_login.py <{'|'.join(ACCOUNTS)}>")
        sys.exit(1)
    account = sys.argv[1]

    key, secret = os.getenv("TWITTER_API_KEY"), os.getenv("TWITTER_API_SECRET")
    if not key or not secret:
        print("Set TWITTER_API_KEY and TWITTER_API_SECRET in .env first.")
        sys.exit(1)

    handler = tweepy.OAuth1UserHandler(key, secret, callback="oob")
    print("\nOpen this link while logged in as the account for", account, "\n")
    print(handler.get_authorization_url(signin_with_twitter=False))
    pin = input("\nPIN: ").strip()

    token, token_secret = handler.get_access_token(pin)
    me = tweepy.Client(
        consumer_key=key, consumer_secret=secret,
        access_token=token, access_token_secret=token_secret,
    ).get_me().data

    suffix = account.upper()
    print(f"\nAuthorized as @{me.username}. Add these lines to .env:\n")
    print(f"X_ACCESS_TOKEN_{suffix}={token}")
    print(f"X_ACCESS_SECRET_{suffix}={token_secret}")
    print(f"X_HANDLE_{suffix}={me.username}")
    print(f"X_MODE_{suffix}=approve")


if __name__ == "__main__":
    main()
