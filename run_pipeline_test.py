import asyncio
from app.services.birthday_pipeline import run_birthday_pipeline

async def main():
    await run_birthday_pipeline(month=4, day=19)

if __name__ == '__main__':
    asyncio.run(main())
