from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

scheduler = AsyncIOScheduler()

def start_scheduler(job_function):
    if not scheduler.running:
        scheduler.add_job(
            job_function,
            IntervalTrigger(minutes=10),
            id="news_pipeline",
            replace_existing=True,
        )
        scheduler.start()
        print("✅ Scheduler started")

        print("📌 Current Jobs:", scheduler.get_jobs())