import feedparser

# Test Crunchyroll alternatives
crunchyroll_urls = [
    'https://www.crunchyroll.com/newsrss',
    'https://www.crunchyroll.com/news/rss.xml',
    'https://www.crunchyroll.com/rss',
]

# Test IMDb alternatives
imdb_urls = [
    'https://www.imdb.com/news/movie?rss=1',
    'https://www.imdb.com/news/movie/rss.xml',
    'https://www.imdb.com/news/rss/',
]

# Test Studio Press alternatives
studio_urls = [
    'https://about.netflix.com/en/newsroom/rss',
    'https://www.crunchyroll.com/news/rss',
]

# Alternative entertainment sources
alt_urls = [
    'https://www.screenrant.com/feed/',
    'https://collider.com/feed/',
    'https://ign.com/news.rss',
]

print('=== CRUNCHYROLL ===')
for url in crunchyroll_urls:
    feed = feedparser.parse(url)
    print(f'{url}: {len(feed.entries)} entries')

print('\n=== IMDB ===')
for url in imdb_urls:
    feed = feedparser.parse(url)
    print(f'{url}: {len(feed.entries)} entries')

print('\n=== STUDIO PRESS ===')
for url in studio_urls:
    feed = feedparser.parse(url)
    print(f'{url}: {len(feed.entries)} entries')

print('\n=== ALTERNATIVES ===')
for url in alt_urls:
    feed = feedparser.parse(url)
    print(f'{url}: {len(feed.entries)} entries')
