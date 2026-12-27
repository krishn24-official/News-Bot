from bs4 import BeautifulSoup
import re
from app.services.article_fetcher import fetch_html

async def extract_list_items(url: str, raw_html: str = None, limit: int = 20) -> list[str]:
    """
    Pulls ordered list-item headings from a listicle article's HTML
    (h2/h3 tags inside the main content area). Returns cleaned heading
    text, most-important-first.
    Returns [] on any failure — never raises.
    """
    if not raw_html:
        raw_html = await fetch_html(url)
        
    if not raw_html:
        return []
        
    try:
        soup = BeautifulSoup(raw_html, 'html.parser')
        
        # Try to find the main article container
        main_content = soup.find(class_=re.compile(r'article-body|entry-content|post-content', re.I))
        if not main_content:
            main_content = soup.find('article') or soup.body
            
        if not main_content:
            return []
            
        items = []
        # Find all h2 and h3
        headings = main_content.find_all(['h2', 'h3'])
        
        for h in headings:
            text = h.get_text(strip=True)
            if len(text) < 3:
                continue
            
            # Filter boilerplate
            if text.isupper() and text in ["RELATED", "READ MORE", "SUBSCRIBE", "ALSO READ"]:
                continue
                
            # Strip leading numbering like "16. ", "#15 - ", "15)"
            clean_text = re.sub(r'^(#?\d+\s*[\.\-\)]\s*)+', '', text).strip()
            
            if clean_text:
                items.append(clean_text)
                
            if len(items) >= limit:
                break
                
        return items
        
    except Exception as e:
        print(f"⚠️ List extraction failed for {url}: {e}")
        return []
