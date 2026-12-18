import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

import httpx

from app.config import get_settings


@dataclass
class OSINTRetrievedItem:
    source_key: str
    source_name: str
    source_url: str
    origin_type: str  # LIVE_PUBLIC_API | MANUAL_ENTRY
    is_synthetic: bool
    title: str
    retrieved_info: str
    category: str
    publication_timestamp: Optional[datetime]
    raw_payload: dict[str, Any]


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class OSINTProvider(ABC):
    source_key: str

    @abstractmethod
    def search(self, query: str, timeout_seconds: int = 12) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        """Execute live retrieval from permitted public sources. Returns (items, warning_or_error)."""


class LivePublicWebOSINTProvider(OSINTProvider):
    source_key = "live_public_web"

    def search(self, query: str, timeout_seconds: int = 12) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        try:
            from ddgs import DDGS
        except ImportError:
            return [], "ddgs library is not installed for DuckDuckGo live search."

        items: list[OSINTRetrievedItem] = []
        try:
            with DDGS(timeout=timeout_seconds) as ddgs:
                results = list(ddgs.text(query, max_results=6))
            for r in results:
                href = r.get("href") or ""
                if not href:
                    continue
                items.append(
                    OSINTRetrievedItem(
                        source_key=self.source_key,
                        source_name="Live Public Web Search (DuckDuckGo)",
                        source_url=href,
                        origin_type="LIVE_PUBLIC_API",
                        is_synthetic=False,
                        title=r.get("title") or f"Web result for {query}",
                        retrieved_info=r.get("body") or "No snippet returned by search index.",
                        category="Public Web Search",
                        publication_timestamp=None,
                        raw_payload=dict(r),
                    )
                )
            if not items:
                return [], f"DuckDuckGo live search returned 0 results for '{query}'."
            return items, None
        except Exception as exc:
            return [], f"Live DuckDuckGo search failed: {exc}"


class LiveRDAPDomainProvider(OSINTProvider):
    source_key = "live_rdap_domain"
    DOMAIN_RE = re.compile(r"\b([A-Za-z0-9-]+\.[A-Za-z]{2,24})\b")

    def search(self, query: str, timeout_seconds: int = 12) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        match = self.DOMAIN_RE.search(query)
        if not match:
            return [], "RDAP lookup skipped: no domain name detected in query."
        domain = match.group(1).lower()
        if domain.endswith(".example") or domain.endswith(".local") or domain.endswith(".test"):
            return [], f"RDAP lookup skipped for reserved test domain '{domain}'."

        url = f"https://rdap.org/domain/{domain}"
        try:
            resp = httpx.get(
                url,
                timeout=timeout_seconds,
                follow_redirects=True,
                headers={"User-Agent": "TOI-Platform/1.0 (lawful-rdap-lookup)"},
            )
            if resp.status_code != 200:
                return [], f"RDAP registry returned HTTP {resp.status_code} for '{domain}'."
            data = resp.json()
            statuses = ", ".join(data.get("status", [])) or "Unknown"
            nameservers = ", ".join(
                ns.get("ldhName", "") for ns in data.get("nameservers", []) if ns.get("ldhName")
            )
            events = {ev.get("eventAction"): ev.get("eventDate") for ev in data.get("events", [])}
            reg_date = _parse_iso_dt(events.get("registration"))
            summary = (
                f"Domain: {data.get('ldhName', domain)} | Status: {statuses} | "
                f"Registered: {events.get('registration', 'N/A')} | "
                f"Last Changed: {events.get('last changed', 'N/A')} | "
                f"Nameservers: {nameservers or 'N/A'}"
            )
            return [
                OSINTRetrievedItem(
                    source_key=self.source_key,
                    source_name="Public RDAP Domain Registry (rdap.org)",
                    source_url=url,
                    origin_type="LIVE_PUBLIC_API",
                    is_synthetic=False,
                    title=f"RDAP Registration Record: {domain}",
                    retrieved_info=summary,
                    category="Domain / Infrastructure",
                    publication_timestamp=reg_date,
                    raw_payload={"ldhName": data.get("ldhName"), "status": data.get("status"), "events": events},
                )
            ], None
        except Exception as exc:
            return [], f"Live RDAP lookup failed: {exc}"


class LiveWikipediaOSINTProvider(OSINTProvider):
    source_key = "live_wikipedia"

    def search(self, query: str, timeout_seconds: int = 12) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        api_url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": 5,
            "format": "json",
        }
        try:
            resp = httpx.get(
                api_url,
                params=params,
                timeout=timeout_seconds,
                headers={"User-Agent": "TOI-Platform/1.0 (https://github.com/HarshaPatilhp/DysrupIT; investigation-research)"},
            )
            if resp.status_code != 200:
                return [], f"Wikipedia API returned HTTP {resp.status_code}."
            data = resp.json()
            hits = data.get("query", {}).get("search", [])
            items: list[OSINTRetrievedItem] = []
            for h in hits:
                title = h.get("title", "")
                snippet = re.sub(r"<[^>]+>", "", h.get("snippet", "")).strip()
                page_url = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
                items.append(
                    OSINTRetrievedItem(
                        source_key=self.source_key,
                        source_name="Wikipedia Public Knowledge API",
                        source_url=page_url,
                        origin_type="LIVE_PUBLIC_API",
                        is_synthetic=False,
                        title=title,
                        retrieved_info=snippet or f"Wikipedia article: {title}",
                        category="Public Reference",
                        publication_timestamp=_parse_iso_dt(h.get("timestamp")),
                        raw_payload=dict(h),
                    )
                )
            if not items:
                return [], f"Wikipedia returned 0 results for '{query}'."
            return items, None
        except Exception as exc:
            return [], f"Wikipedia live query failed: {exc}"


class LiveCRTShProvider(OSINTProvider):
    source_key = "live_crtsh"
    DOMAIN_RE = re.compile(r"\b([A-Za-z0-9-]+\.[A-Za-z]{2,24})\b")

    def search(self, query: str, timeout_seconds: int = 12) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        match = self.DOMAIN_RE.search(query)
        if not match:
            return [], "crt.sh lookup skipped: no domain name detected in query."
        domain = match.group(1).lower()
        if domain.endswith(".example") or domain.endswith(".local") or domain.endswith(".test"):
            return [], f"crt.sh lookup skipped for reserved test domain '{domain}'."

        url = f"https://crt.sh/?q={domain}&output=json"
        try:
            resp = httpx.get(
                url,
                timeout=timeout_seconds,
                headers={"User-Agent": "TOI-Platform/1.0 (certificate-transparency-lookup)"},
            )
            if resp.status_code != 200:
                return [], f"crt.sh returned HTTP {resp.status_code} for '{domain}'."
            records = resp.json()
            if not isinstance(records, list) or not records:
                return [], f"crt.sh returned 0 certificate transparency records for '{domain}'."

            seen_cn: set[str] = set()
            items: list[OSINTRetrievedItem] = []
            for rec in records:
                cn = rec.get("common_name") or rec.get("name_value") or domain
                if cn in seen_cn:
                    continue
                seen_cn.add(cn)
                cert_id = rec.get("id")
                items.append(
                    OSINTRetrievedItem(
                        source_key=self.source_key,
                        source_name="Public Certificate Transparency Logs (crt.sh)",
                        source_url=f"https://crt.sh/?id={cert_id}" if cert_id else url,
                        origin_type="LIVE_PUBLIC_API",
                        is_synthetic=False,
                        title=f"TLS Certificate Transparency Entry: {cn}",
                        retrieved_info=(
                            f"Issuer: {rec.get('issuer_name', 'N/A')} | "
                            f"Not Before: {rec.get('not_before', 'N/A')} | "
                            f"Not After: {rec.get('not_after', 'N/A')} | "
                            f"SAN/Names: {rec.get('name_value', cn)}"
                        ),
                        category="Domain / Infrastructure",
                        publication_timestamp=_parse_iso_dt(rec.get("entry_timestamp")),
                        raw_payload=dict(rec),
                    )
                )
                if len(items) >= 5:
                    break
            return items, None
        except Exception as exc:
            return [], f"crt.sh live lookup failed: {exc}"


class LiveSerpAPIProvider(OSINTProvider):
    source_key = "configured_serpapi"

    def search(self, query: str, timeout_seconds: int = 12) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        api_key = get_settings().SERPAPI_API_KEY.strip()
        if not api_key:
            return [], "SerpAPI requires SERPAPI_API_KEY to be configured in environment settings."
        try:
            resp = httpx.get(
                "https://serpapi.com/search.json",
                params={"q": query, "api_key": api_key, "num": 5},
                timeout=timeout_seconds,
            )
            if resp.status_code != 200:
                return [], f"SerpAPI returned HTTP {resp.status_code}."
            data = resp.json()
            items: list[OSINTRetrievedItem] = []
            for r in data.get("organic_results", [])[:5]:
                items.append(
                    OSINTRetrievedItem(
                        source_key=self.source_key,
                        source_name="SerpAPI Search",
                        source_url=r.get("link") or "",
                        origin_type="LIVE_PUBLIC_API",
                        is_synthetic=False,
                        title=r.get("title") or query,
                        retrieved_info=r.get("snippet") or "",
                        category="Public Web Search",
                        publication_timestamp=None,
                        raw_payload=dict(r),
                    )
                )
            return items, None
        except Exception as exc:
            return [], f"SerpAPI query failed: {exc}"


class LiveBingSearchProvider(OSINTProvider):
    source_key = "configured_bing"

    def search(self, query: str, timeout_seconds: int = 12) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        api_key = get_settings().BING_SEARCH_API_KEY.strip()
        if not api_key:
            return [], "Bing Web Search requires BING_SEARCH_API_KEY to be configured in environment settings."
        try:
            resp = httpx.get(
                "https://api.bing.microsoft.com/v7.0/search",
                params={"q": query, "count": 5},
                headers={"Ocp-Apim-Subscription-Key": api_key},
                timeout=timeout_seconds,
            )
            if resp.status_code != 200:
                return [], f"Bing Web Search API returned HTTP {resp.status_code}."
            data = resp.json()
            items: list[OSINTRetrievedItem] = []
            for r in data.get("webPages", {}).get("value", [])[:5]:
                items.append(
                    OSINTRetrievedItem(
                        source_key=self.source_key,
                        source_name="Bing Web Search API",
                        source_url=r.get("url") or "",
                        origin_type="LIVE_PUBLIC_API",
                        is_synthetic=False,
                        title=r.get("name") or query,
                        retrieved_info=r.get("snippet") or "",
                        category="Public Web Search",
                        publication_timestamp=None,
                        raw_payload=dict(r),
                    )
                )
            return items, None
        except Exception as exc:
            return [], f"Bing Web Search failed: {exc}"


def get_osint_provider(source_key: str) -> Optional[OSINTProvider]:
    mapping: dict[str, OSINTProvider] = {
        "live_public_web": LivePublicWebOSINTProvider(),
        "live_rdap_domain": LiveRDAPDomainProvider(),
        "live_wikipedia": LiveWikipediaOSINTProvider(),
        "live_crtsh": LiveCRTShProvider(),
        "configured_serpapi": LiveSerpAPIProvider(),
        "configured_bing": LiveBingSearchProvider(),
    }
    return mapping.get(source_key)
