import scrapy
import re
from urllib.parse import urlparse, urljoin
from datetime import datetime

class DarkWebSpider(scrapy.Spider):
    name = "darkweb"
    custom_settings = {
        'HTTP_PROXY': 'http://127.0.0.1:8118',
        'CONCURRENT_REQUESTS': 4,
        'DOWNLOAD_TIMEOUT': 30,
        'RETRY_ENABLED': True,
        'RETRY_TIMES': 2,
        'LOG_LEVEL': 'INFO',
        'USER_AGENT': 'Mozilla/5.0 (compatible; DarkwebIntelBot/1.0)'
    }

    def __init__(self, keywords, mode, maxdepth, maxpages, maxsites, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = mode
        self.maxdepth = int(maxdepth)
        self.maxpages = int(maxpages)
        self.maxsites = int(maxsites)
        self.keywords = [k.strip() for k in keywords.split(",") if k.strip()]
        self.patterns = [re.compile(k, flags=re.IGNORECASE) for k in self.keywords] if mode == "regex" else None
        self.sites_crawled = 0
        self.site_page_count = {}

    def start_requests(self):
        try:
            with open("onions.txt", "r") as f:
                for onion in f:
                    onion = onion.strip()
                    if onion.endswith(".onion"):
                        url = onion if onion.startswith("http") else "http://" + onion
                        self.sites_crawled += 1
                        if self.sites_crawled > self.maxsites:
                            break
                        self.site_page_count[self._sitekey(url)] = 0
                        yield scrapy.Request(url, callback=self.parse_site, errback=self.handle_error, meta={
                            "sitekey": self._sitekey(url), 
                            "depth": 0, 
                            "root": url
                        })
        except Exception as e:
            self.logger.error(f"Failed to read onions.txt: {e}")
            yield from ()

    def parse_site(self, response):
        if not self._is_text_response(response):
            self.logger.info(f"Skipped non-text page: {response.url}")
            yield from ()
            return

        text = response.text
        sitekey = response.meta["sitekey"]
        depth = response.meta["depth"]
        root = response.meta["root"]
        url = response.url
        self.site_page_count[sitekey] += 1
        if self.site_page_count[sitekey] > self.maxpages:
            yield from ()
            return
        self.logger.info(f"Scanned: {url}")
        matches = self._match_keywords(text)
        snippets = [self._extract_snippet(text, k) for k in matches]
        yielded = False
        if matches:
            self.logger.info(f"[MATCH] {url} keywords: {matches}")
            yield {
                "site": sitekey,
                "url": url,
                "matched_keywords": matches,
                "snippets": snippets,
                "depth": depth,
                "content_type": response.headers.get('Content-Type', b'').decode(errors='ignore'),
                "timestamp": str(datetime.now())
            }
            yielded = True
        if depth < self.maxdepth:
            for href in response.css('a::attr(href)').getall():
                nexturl = urljoin(url, href)
                if self._is_internal_link(root, nexturl):
                    if self.site_page_count[sitekey] < self.maxpages:
                        yield scrapy.Request(nexturl, callback=self.parse_site, errback=self.handle_error, meta={
                            "sitekey": sitekey,
                            "depth": depth + 1,
                            "root": root
                        })
                        yielded = True
        if not yielded:
            yield from ()
        return

    def handle_error(self, failure):
        self.logger.error(repr(failure))
        yield from ()

    def _sitekey(self, url):
        return urlparse(url).netloc

    def _is_internal_link(self, root, url):
        banned_ext = ('.zip','.exe','.tar','.xz','.rar','.7z','.deb','.dmg','.mp3',
                      '.mp4','.avi','.png','.jpg','.jpeg','.pdf','.iso')
        return (urlparse(url).netloc == urlparse(root).netloc 
                and url.startswith(("http://", "https://")) 
                and not url.lower().endswith(banned_ext))

    def _is_text_response(self, response):
        ct = response.headers.get('Content-Type', b'').decode(errors='ignore').lower()
        return "text" in ct or "html" in ct

    def _match_keywords(self, text):
        res = []
        if self.mode == "substring":
            ltext = text.lower()
            for k in self.keywords:
                if k.lower() in ltext:
                    res.append(k)
        elif self.mode == "exact":
            for k in self.keywords:
                if re.search(r'\b{}\b'.format(re.escape(k)), text, flags=re.IGNORECASE):
                    res.append(k)
        elif self.mode == "regex":
            for pattern, k in zip(self.patterns, self.keywords):
                if pattern.search(text):
                    res.append(k)
        return res

    def _extract_snippet(self, text, keyword, window=80):
        idx = text.lower().find(keyword.lower())
        if idx == -1:
            return ""
        left = max(0, idx - window)
        right = min(len(text), idx + len(keyword) + window)
        snippet = text[left:right].replace('\n', ' ')
        return snippet

if __name__ == "__main__":
    from scrapy.crawler import CrawlerProcess

    print("==== Onion Crawler ====")
    keywords = input("Keywords/regex (comma separated): ").strip()
    mode = input('Mode [substring/exact/regex] (default substring): ').strip().lower() or "substring"
    maxdepth = input('Max depth per site (default 2): ').strip() or "2"
    maxpages = input('Max pages per site (default 20): ').strip() or "20"
    maxsites = input('Max onion sites to scan (default 10): ').strip() or "10"
    outfile = input('Output file (json) [results.json]: ').strip() or "results.json"

    process = CrawlerProcess(settings={
        "FEEDS": {outfile: {"format": "json"}}
    })
    process.crawl(
        DarkWebSpider,
        keywords=keywords,
        mode=mode,
        maxdepth=maxdepth,
        maxpages=maxpages,
        maxsites=maxsites
    )
    process.start()
