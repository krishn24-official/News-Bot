def verify_source(source: str):
    trusted_sources = ["reddit", "google_news"]
    return source in trusted_sources