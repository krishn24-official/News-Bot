from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval  import IntervalTrigger
from apscheduler.triggers.cron      import CronTrigger

scheduler = AsyncIOScheduler()


def start_scheduler(news_pipeline_fn, birthday_pipeline_fn):

    if not scheduler.running:

        # ── News pipeline — runs every 3 minutes ────────────────────────────────
        scheduler.add_job(
            news_pipeline_fn,
            IntervalTrigger(minutes=3),
            id="news_pipeline",
            replace_existing=True,
        )

        # ── Birthday pipeline — runs every day at 8:00 AM ─────────────────────
        scheduler.add_job(
            birthday_pipeline_fn,
            CronTrigger(hour=8, minute=0),
            id="birthday_pipeline",
            replace_existing=True,
        )

        scheduler.start()
        print("✅ Scheduler started")
        print("📌 Jobs:", [job.id for job in scheduler.get_jobs()])