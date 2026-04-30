"""
Tavily search and page extraction client.

Tavily is a search API built for AI agents — it returns clean, structured results
and can extract full text content from any URL. Used here for grant discovery.

Docs: https://docs.tavily.com
"""
import logging
from typing import Optional

from tavily import TavilyClient

logger = logging.getLogger(__name__)


class TavilySearch:
    """Thin wrapper around the Tavily API for grant discovery."""

    def __init__(self, api_key: str):
        self._client = TavilyClient(api_key=api_key)

    def search(self, query: str, max_results: int = 10) -> list[dict]:
        """Search the web and return a list of result summaries.

        Returns list of dicts with keys: url, title, content (snippet), score.
        """
        logger.debug("Tavily search: %r (max_results=%d)", query, max_results)
        try:
            response = self._client.search(
                query,
                max_results=min(max_results, 20),
                search_depth="advanced",
            )
            results = response.get("results", [])
            logger.debug("Tavily search returned %d results", len(results))
            return [
                {
                    "url": r.get("url", ""),
                    "title": r.get("title", ""),
                    "content": r.get("content", ""),
                    "score": r.get("score", 0),
                }
                for r in results
            ]
        except Exception as e:
            logger.error("Tavily search failed: %s", e)
            return []

    def extract(self, url: str) -> Optional[str]:
        """Fetch and extract the full text content of a URL.

        Returns the raw text content, or None on failure.
        """
        logger.debug("Tavily extract: %s", url)
        try:
            response = self._client.extract(urls=[url])
            results = response.get("results", [])
            if results:
                return results[0].get("raw_content", "")
            return None
        except Exception as e:
            logger.error("Tavily extract failed for %s: %s", url, e)
            return None
