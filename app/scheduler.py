from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval  import IntervalTrigger

scheduler = AsyncIOScheduler()


def start_scheduler(news_pipeline_fn):

    if not scheduler.running:

        # ── News pipeline — runs every 10 minutes ────────────────────────────────
        scheduler.add_job(
            news_pipeline_fn,
            IntervalTrigger(minutes=10),
            id="news_pipeline",
            replace_existing=True,
        )

        scheduler.start()
        print("✅ Scheduler started")
        print("📌 Jobs:", [job.id for job in scheduler.get_jobs()])