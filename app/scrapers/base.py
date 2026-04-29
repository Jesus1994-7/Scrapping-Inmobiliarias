"""
Scraper base — todos los scrapers concretos heredan de BaseScraper.
"""
import hashlib
import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Dict, List, Optional
from urllib.parse import urljoin

import cloudscraper
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    SOURCE_NAME: str = ""
    BASE_URL: str = ""

    def __init__(self, delay: float = 1.5):
        self.session = cloudscraper.create_scraper(
            browser={"browser": "chrome", "platform": "windows", "mobile": False}
        )
        self.delay = delay

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    def get_listing_urls(self) -> List[str]:
        """Returns the list of paginated listing URLs to crawl."""

    @abstractmethod
    def get_property_links(self, soup: BeautifulSoup, listing_url: str) -> List[str]:
        """Extracts individual property URLs from a listing page."""

    @abstractmethod
    def parse_property(self, soup: BeautifulSoup, url: str) -> Optional[Dict]:
        """Parses a property detail page and returns a data dict (or None)."""

    # ------------------------------------------------------------------
    # Orchestrator
    # ------------------------------------------------------------------

    def scrape(self) -> List[Dict]:
        """
        Full scrape cycle:
          1. Fetch listing pages
          2. Extract property URLs
          3. Fetch and parse each property
        Returns list of property dicts.
        """
        results: List[Dict] = []
        seen_urls: set = set()

        for listing_url in self.get_listing_urls():
            soup = self.fetch(listing_url)
            if soup is None:
                continue
            links = self.get_property_links(soup, listing_url)
            for url in links:
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                time.sleep(self.delay)
                prop_soup = self.fetch(url)
                if prop_soup is None:
                    continue
                data = self.parse_property(prop_soup, url)
                if data:
                    data["url"] = url
                    data["source"] = self.SOURCE_NAME
                    data["external_id"] = self.generate_external_id(url)
                    results.append(data)
            time.sleep(self.delay)

        logger.info("[%s] %d properties scraped.", self.SOURCE_NAME, len(results))
        return results

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    def fetch(self, url: str, retries: int = 2) -> Optional[BeautifulSoup]:
        for attempt in range(retries + 1):
            try:
                resp = self.session.get(url, timeout=15)
                resp.raise_for_status()
                return BeautifulSoup(resp.text, "html.parser")
            except Exception as exc:
                try:
                    status = resp.status_code
                    body_snippet = resp.text[:300].replace("\n", " ")
                    logger.warning(
                        "[%s] fetch %s attempt %d failed: %s | status=%s | body=%s",
                        self.SOURCE_NAME, url, attempt + 1, exc, status, body_snippet,
                    )
                except Exception:
                    logger.warning("[%s] fetch %s attempt %d failed: %s", self.SOURCE_NAME, url, attempt + 1, exc)
                if attempt < retries:
                    time.sleep(2)
        return None

    def absolute_url(self, href: str) -> str:
        if href.startswith("http"):
            return href
        return urljoin(self.BASE_URL + "/", href.lstrip("/"))

    def generate_external_id(self, url: str) -> str:
        return hashlib.md5(f"{self.SOURCE_NAME}:{url}".encode()).hexdigest()

    @staticmethod
    def clean_price(text: str) -> Optional[float]:
        """Parses Spanish-formatted price strings like '95.000€' or '1.200 €/mes'."""
        if not text:
            return None
        cleaned = re.sub(r"[^\d.,]", "", text)
        if not cleaned:
            return None
        # Spanish format: dots as thousands separators, comma as decimal
        if "," in cleaned and "." in cleaned:
            # e.g. "1.200,50" → 1200.50
            cleaned = cleaned.replace(".", "").replace(",", ".")
        elif "," in cleaned:
            parts = cleaned.split(",")
            if len(parts) == 2 and len(parts[1]) <= 2:
                cleaned = cleaned.replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        else:
            # Dots as thousands separators: "95.000" → 95000
            if cleaned.count(".") >= 1:
                last_dot = cleaned.rfind(".")
                if len(cleaned) - last_dot - 1 == 3:
                    cleaned = cleaned.replace(".", "")
        try:
            return float(cleaned)
        except ValueError:
            return None

    @staticmethod
    def clean_float(text: str) -> Optional[float]:
        if not text:
            return None
        cleaned = re.sub(r"[^\d.,]", "", text).replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return None

    @staticmethod
    def clean_int(text: str) -> Optional[int]:
        if not text:
            return None
        m = re.search(r"\d+", text)
        return int(m.group()) if m else None
