import asyncio
from app.services.birthday_pipeline import get_character_birthdays_today, fetch_anilist_image
from app.services.poster_generator import download_image

async def main():
    month, day = 4, 19
    chars = get_character_birthdays_today(month, day)
    print('Local chars:', len(chars))
    for c in chars:
        print('\nCHAR', c['name'], 'ID', c.get('anilist_id'), 'src', c.get('source'))
        url = await fetch_anilist_image(c.get('anilist_id'))
        print('  image_url', url)
        if url:
            img = await download_image(url)
            print('  downloaded', bool(img))

if __name__ == '__main__':
    asyncio.run(main())
