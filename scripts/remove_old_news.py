"""
Delete news articles published more than 5 days ago.

Run from the project root:

    python scripts/remove_old_news.py
    python scripts/remove_old_news.py --dry-run
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pymongo.errors import ConfigurationError, ServerSelectionTimeoutError

from app.db import collection


async def remove_old_news(days: int, dry_run: bool) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    query = {"published_at": {"$lt": cutoff}}

    try:
        matched = await collection.count_documents(query)
    except (ConfigurationError, ServerSelectionTimeoutError) as exc:
        raise SystemExit(
            "Could not reach MongoDB.\n"
            f"{exc}\n"
            "Check that the Atlas cluster is running and this network is allowed to connect."
        ) from exc
    print(f"Cutoff: {cutoff.isoformat()}")
    print(f"Articles older than {days} days: {matched}")

    if dry_run:
        print("Dry run. Nothing deleted.")
        return

    result = await collection.delete_many(query)
    print(f"Deleted: {result.deleted_count}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Remove news older than 5 days.")
    parser.add_argument("--days", type=int, default=5, help="Delete articles older than this many days.")
    parser.add_argument("--dry-run", action="store_true", help="Count matches without deleting.")
    args = parser.parse_args()

    if args.days < 1:
        raise SystemExit("--days must be at least 1")

    asyncio.run(remove_old_news(args.days, args.dry_run))


if __name__ == "__main__":
    main()
