from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from app.scheduler                   import start_scheduler
from app.services.pipeline           import run_pipeline
from app.services.birthday_pipeline  import run_birthday_pipeline
from app.db                          import get_all_news, create_indexes

app = FastAPI()


@app.get("/")
async def root():
    return {"status": "AI News Agent Running 🚀"}


@app.on_event("startup")
async def startup_event():
    try:
        print("🔥 Startup Event Triggered")

        # 1️⃣ Create DB indexes
        await create_indexes()

        # 2️⃣ Run news pipeline immediately on startup
        await run_pipeline()

        # 3️⃣ Run birthday pipeline immediately on startup
        await run_birthday_pipeline()

        # 4️⃣ Start scheduler for future runs
        start_scheduler(run_pipeline, run_birthday_pipeline)

    except Exception as e:
        print(f"❌ Error during startup: {e}")


# ── Manual endpoints ───────────────────────────────────────────────────────────

@app.get("/run-now")
async def run_now():
    """Manually trigger news pipeline."""
    await run_pipeline()
    return {"message": "News pipeline executed"}


@app.get("/birthdays-now")
async def birthdays_now():
    """Manually trigger today's birthday pipeline."""
    await run_birthday_pipeline()
    return {"message": "Birthday pipeline executed"}


@app.get("/birthdays/{month}/{day}")
async def birthdays_on_date(month: int, day: int):
    """Test birthday pipeline for a specific date e.g. /birthdays/4/19"""
    await run_birthday_pipeline(month=month, day=day)
    return {"message": f"Birthday pipeline executed for {month}/{day}"}


@app.get("/news")
async def get_news():
    return await get_all_news()

@app.get("/ping")
async def ping():
    return {"status": "alive"}