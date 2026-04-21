import os
import tweepy


# ── Load credentials from .env (set these in your .env file) ──────────────────
TWITTER_API_KEY        = os.getenv("TWITTER_API_KEY")
TWITTER_API_SECRET     = os.getenv("TWITTER_API_SECRET")
TWITTER_ACCESS_TOKEN   = os.getenv("TWITTER_ACCESS_TOKEN")
TWITTER_ACCESS_SECRET  = os.getenv("TWITTER_ACCESS_SECRET")


def _get_v1_api() -> tweepy.API:
    """Returns authenticated Tweepy v1.1 API (needed for media upload)."""
    auth = tweepy.OAuth1UserHandler(
        TWITTER_API_KEY,
        TWITTER_API_SECRET,
        TWITTER_ACCESS_TOKEN,
        TWITTER_ACCESS_SECRET,
    )
    return tweepy.API(auth)


def _get_v2_client() -> tweepy.Client:
    """Returns authenticated Tweepy v2 Client (needed for create_tweet)."""
    return tweepy.Client(
        consumer_key=TWITTER_API_KEY,
        consumer_secret=TWITTER_API_SECRET,
        access_token=TWITTER_ACCESS_TOKEN,
        access_token_secret=TWITTER_ACCESS_SECRET,
    )


def post_tweet(text: str) -> bool:
    """
    Posts a plain text tweet.
    Returns True on success, False on failure.
    """
    if not all([TWITTER_API_KEY, TWITTER_API_SECRET, TWITTER_ACCESS_TOKEN, TWITTER_ACCESS_SECRET]):
        print("⚠️ Twitter credentials missing — check your .env file")
        return False

    try:
        client = _get_v2_client()
        response = client.create_tweet(text=text)
        tweet_id = response.data["id"]
        print(f"✅ Tweet posted: https://twitter.com/i/web/status/{tweet_id}")
        return True
    except tweepy.errors.TweepyException as e:
        print(f"❌ Twitter API error: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected Twitter error: {e}")
        return False


def post_tweet_with_image(text: str, image_path: str) -> bool:
    """
    Posts a tweet with an image attachment.
    Returns True on success, False on failure.
    """
    if not all([TWITTER_API_KEY, TWITTER_API_SECRET, TWITTER_ACCESS_TOKEN, TWITTER_ACCESS_SECRET]):
        print("⚠️ Twitter credentials missing — check your .env file")
        return False

    try:
        api = _get_v1_api()
        media = api.media_upload(image_path)

        client = _get_v2_client()
        response = client.create_tweet(text=text, media_ids=[media.media_id])
        tweet_id = response.data["id"]
        print(f"✅ Tweet with image posted: https://twitter.com/i/web/status/{tweet_id}")
        return True
    except tweepy.errors.TweepyException as e:
        print(f"❌ Twitter API error (image): {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected Twitter error (image): {e}")
        return False