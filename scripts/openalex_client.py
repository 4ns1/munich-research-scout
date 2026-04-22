"""
OpenAlex API client — adapted from K-Dense-AI/claude-scientific-skills.
Adds TUM/LMU institution filtering via ROR IDs.
"""
from __future__ import annotations
import time
import requests
from typing import Optional

BASE = "https://api.openalex.org"

# ROR IDs for Munich institutions
ROR = {
    "TUM":  "https://ror.org/02kkvpp62",
    "LMU":  "https://ror.org/05591te55",
    "HMGU": "https://ror.org/0518vms39",  # Helmholtz Zentrum München
}


class OpenAlexClient:
    def __init__(self, email: str = "research@munich-scout.local", rate: float = 10.0):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": f"munich-research-scout/2.0 ({email})"})
        self.params_base = {"mailto": email}
        self._min_interval = 1.0 / rate
        self._last = 0.0

    def _rate_limit(self):
        elapsed = time.time() - self._last
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last = time.time()

    def _get(self, endpoint: str, params: dict) -> dict:
        params = {**self.params_base, **params}
        for attempt in range(5):
            self._rate_limit()
            try:
                r = self.session.get(f"{BASE}{endpoint}", params=params, timeout=30)
                if r.status_code == 200:
                    return r.json()
                if r.status_code in (429, 403):
                    time.sleep(2 ** attempt)
                    continue
                r.raise_for_status()
            except requests.RequestException as e:
                if attempt == 4:
                    raise
                time.sleep(2 ** attempt)
        return {}

    def search_works(
        self,
        search: str,
        filter_params: Optional[dict] = None,
        sort: str = "relevance_score:desc",
        per_page: int = 100,
        max_results: int = 200,
    ) -> list[dict]:
        filters = []
        if filter_params:
            for k, v in filter_params.items():
                filters.append(f"{k}:{v}")
        params = {
            "search": search,
            "sort": sort,
            "per-page": min(per_page, 200),
            "select": (
                "id,doi,title,authorships,publication_year,"
                "primary_location,abstract_inverted_index,"
                "cited_by_count,keywords,concepts,type"
            ),
        }
        if filters:
            params["filter"] = ",".join(filters)

        results = []
        cursor = "*"
        while len(results) < max_results:
            params["cursor"] = cursor
            data = self._get("/works", params)
            batch = data.get("results", [])
            if not batch:
                break
            results.extend(batch)
            meta = data.get("meta", {})
            cursor = meta.get("next_cursor")
            if not cursor:
                break
        return results[:max_results]

    def get_institution_researchers(
        self,
        ror_id: str,
        topic: str,
        year_from: int = 2020,
        max_results: int = 50,
    ) -> list[dict]:
        """Find researchers at an institution publishing on a topic recently."""
        results = self.search_works(
            search=topic,
            filter_params={
                "authorships.institutions.ror": ror_id,
                "publication_year": f">{year_from - 1}",
                "has_abstract": "true",
            },
            sort="cited_by_count:desc",
            max_results=max_results,
        )
        return results

    def get_author_works(self, openalex_author_id: str, max_results: int = 20) -> list[dict]:
        """Get recent works by a specific author."""
        return self.search_works(
            search="",
            filter_params={"author.id": openalex_author_id},
            sort="publication_year:desc",
            max_results=max_results,
        )

    def get_author_profile(self, openalex_author_id: str) -> dict:
        data = self._get(f"/authors/{openalex_author_id}", {})
        return data

    def check_existing_reviews(
        self,
        topic: str,
        year_from: int = 2021,
    ) -> list[dict]:
        """Find existing review articles on a topic."""
        return self.search_works(
            search=topic,
            filter_params={
                "type": "review",
                "publication_year": f">{year_from - 1}",
                "has_abstract": "true",
            },
            sort="cited_by_count:desc",
            max_results=50,
        )


def reconstruct_abstract(inv: dict) -> str:
    if not inv:
        return ""
    try:
        max_pos = max(max(v) for v in inv.values()) + 1
        words = [""] * max_pos
        for word, positions in inv.items():
            for pos in positions:
                if pos < max_pos:
                    words[pos] = word
        return " ".join(w for w in words if w)
    except Exception:
        return ""
