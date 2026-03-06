from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from app.scheduler import start_scheduler
from app.services.pipeline import run_pipeline
from app.db import get_all_news, create_indexes

app = FastAPI()


@app.get("/")
async def root():
    return {"status": "AI News Agent Running"}


@app.on_event("startup")
async def startup_event():
    print("🔥 Startup Event Triggered")

    # 1️⃣ Ensure indexes are created
    await create_indexes()

    # 2️⃣ Run pipeline once immediately
    await run_pipeline()

    # 3️⃣ Start scheduler for future runs
    start_scheduler(run_pipeline)


@app.get("/run-now")
async def run_now():
    await run_pipeline()
    return {"message": "Pipeline executed manually"}


@app.get("/news")
async def get_news():
    return await get_all_news()

@app.on_event("startup")
async def startup_event():
    try:
        print("🔥 Startup Event Triggered")
        start_scheduler(run_pipeline)
        # Ensure the index is created at startup
        await create_indexes()  
    except Exception as e:
        print(f"❌ Error during startup: {e}")