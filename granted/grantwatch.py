"""
GrantWatch API client.

GrantWatch provides a searchable database of grant opportunities via a paid subscription API.

API documentation: https://www.grantwatch.com/api/
To get an API key, you need a GrantWatch subscription with API access.

IMPORTANT: Verify the exact endpoint paths and authentication method against your
GrantWatch documentation, as these may vary by subscription tier. The endpoints
below follow common REST API conventions and should be confirmed before use.
"""
import logging
from typing import Optional

import httpx

from .models import GrantResult

logger = logging.getLogger(__name__)

# Base URL for the GrantWatch API.
# Verify at: https://www.grantwatch.com/api/
GRANTWATCH_API_BASE = "https://www.grantwatch.com/api"


class GrantWatchClient:
    """Client for the GrantWatch paid API."""

    def __init__(self, api_key: str):
        self.api_key = api_key
        self._client = httpx.Client(
            base_url=GRANTWATCH_API_BASE,
            timeout=30.0,
        )

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }

    def search_grants(
        self,
        query: str,
        state: Optional[str] = None,
        category: Optional[str] = None,
        min_amount: Optional[float] = None,
        max_amount: Optional[float] = None,
        deadline_within_days: Optional[int] = None,
        org_type: str = "nonprofit",
        limit: int = 20,
    ) -> list[GrantResult]:
        """Search for grants matching the given criteria.

        Args:
            query: Keywords to search for.
            state: Two-letter US state code (e.g. "CA") or None for national grants.
            category: Grant category (e.g. "education", "health", "arts").
            min_amount: Minimum award amount in dollars.
            max_amount: Maximum award amount in dollars.
            deadline_within_days: Only return grants with deadlines within this many days.
            org_type: Organization type (default: "nonprofit").
            limit: Maximum number of results to return.
        """
        params: dict = {
            "keyword": query,
            "org_type": org_type,
            "limit": min(limit, 50),
        }
        if state:
            params["state"] = state
        if category:
            params["category"] = category
        if min_amount is not None:
            params["amount_min"] = min_amount
        if max_amount is not None:
            params["amount_max"] = max_amount
        if deadline_within_days is not None:
            from datetime import datetime, timedelta
            cutoff = (datetime.now() + timedelta(days=deadline_within_days)).strftime("%Y-%m-%d")
            params["deadline_before"] = cutoff

        logger.debug("GrantWatch search: %s", params)
        response = self._client.get("/v1/grants/search", params=params, headers=self._headers())
        response.raise_for_status()
        data = response.json()

        grants = data.get("grants", data.get("results", data.get("data", [])))
        return [self._parse_grant(g) for g in grants]

    def get_grant_details(self, grant_id: str) -> GrantResult:
        """Get detailed information about a specific grant."""
        response = self._client.get(f"/v1/grants/{grant_id}", headers=self._headers())
        response.raise_for_status()
        data = response.json()
        return self._parse_grant(data.get("grant", data))

    def _parse_grant(self, data: dict) -> GrantResult:
        """Map raw API response fields to GrantResult, handling common field name variations."""
        return GrantResult(
            grant_id=str(data.get("id", data.get("grant_id", ""))),
            title=data.get("title", data.get("name", data.get("grant_title", ""))),
            funder=data.get("funder", data.get("organization", data.get("grantor", data.get("sponsor", "")))),
            deadline=data.get("deadline", data.get("due_date", data.get("close_date", None))),
            amount_min=data.get("amount_min", data.get("min_award", data.get("award_min", None))),
            amount_max=data.get("amount_max", data.get("max_award", data.get("amount", data.get("award_max", None)))),
            description=data.get("description", data.get("summary", data.get("abstract", ""))),
            eligibility=data.get("eligibility", data.get("who_can_apply", data.get("eligible_applicants", None))),
            focus_areas=data.get("categories", data.get("focus_areas", data.get("tags", []))),
            url=data.get("url", data.get("link", data.get("grant_url", None))),
            raw=data,
        )

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
