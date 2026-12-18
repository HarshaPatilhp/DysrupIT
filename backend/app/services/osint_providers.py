import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import httpx


@dataclass
class OSINTRetrievedItem:
    source_key: str
    source_name: str
    source_url: str
    origin_type: str  # DEMONSTRATION | LIVE_PUBLIC_API
    is_synthetic: bool
    title: str
    retrieved_info: str
    category: str
    publication_timestamp: Optional[datetime]
    raw_payload: dict[str, Any]


# Synthetic curated demonstration records (clearly fictional, using RFC 2606 / RFC 5737 test spaces)
CURATED_DEMO_DATASET: list[dict[str, Any]] = [
    {
        "keywords": ["meridian", "meridian-pay", "portal", "invoice", "spoof", "203.0.113", "billing"],
        "source_key": "demo_curated",
        "source_name": "TOI Curated OSINT Demonstration Dataset",
        "source_url": "https://osint-demo.toi.example/rdap/meridian-pay-billing.example",
        "category": "Domain / Infrastructure",
        "publication_timestamp": "2026-11-18T09:15:00Z",
        "title": "[SYNTHETIC DEMO] Lookalike Domain Registration: meridian-pay-billing.example",
        "retrieved_info": (
            "SYNTHETIC DEMONSTRATION RECORD: Public RDAP snapshot indicates domain "
            "'meridian-pay-billing.example' was registered 14 days prior to the reported invoice dispute, "
            "resolving to documentation test block 203.0.113.45 (ASN-DEMO-64512). "
            "Administrative contact uses privacy proxy; distinct from legitimate corporate domain meridian-pay.example."
        ),
        "raw_payload": {
            "domain": "meridian-pay-billing.example",
            "registrar": "Example Registry Services LLC (Synthetic)",
            "resolved_ip": "203.0.113.45",
            "registration_date": "2026-11-18T09:15:00Z",
            "synthetic_record": True,
        },
    },
    {
        "keywords": ["meridian", "vendor", "invoice", "198.51.100", "relay", "apex", "logistics"],
        "source_key": "demo_gov_registry",
        "source_name": "Public Corporate & Registry Open Data (Demo)",
        "source_url": "https://registry-demo.toi.example/entities/APEX-LOG-9942",
        "category": "Government / Regulatory",
        "publication_timestamp": "2026-10-04T12:00:00Z",
        "title": "[SYNTHETIC DEMO] Registry Filing Notice: Apex Logistics Clearing Ltd.",
        "retrieved_info": (
            "SYNTHETIC DEMONSTRATION RECORD: Public business registry filing shows a recent registered-agent "
            "amendment and mismatch between the physical street address listed on disputed vendor invoice #INV-4092 "
            "and the statutory filing record."
        ),
        "raw_payload": {
            "entity_id": "APEX-LOG-9942",
            "filing_type": "Statutory Address Amendment (Synthetic)",
            "synthetic_record": True,
        },
    },
    {
        "keywords": ["meridian", "203.0.113", "198.51.100", "advisory", "relay", "supply", "telemetry"],
        "source_key": "demo_news_archive",
        "source_name": "Public Security Advisories & News Feed (Demo)",
        "source_url": "https://advisory-demo.toi.example/bulletins/TOI-ADV-2026-112",
        "category": "News / Media",
        "publication_timestamp": "2026-11-29T16:40:00Z",
        "title": "[SYNTHETIC DEMO] Industry Bulletin on Vendor Billing Impersonation Campaigns",
        "retrieved_info": (
            "SYNTHETIC DEMONSTRATION RECORD: Public sector CERT advisory documenting a recurring pattern of "
            "newly registered lookalike billing domains hosting altered PDF remittance documents targeting regional suppliers."
        ),
        "raw_payload": {
            "bulletin_id": "TOI-ADV-2026-112",
            "publisher": "Regional Cyber Information Sharing Bulletin (Synthetic)",
            "synthetic_record": True,
        },
    },
    {
        "keywords": ["telemetry", "supply", "cdn", "veritas", "certificate", "hash", "mirror"],
        "source_key": "demo_curated",
        "source_name": "TOI Curated OSINT Demonstration Dataset",
        "source_url": "https://osint-demo.toi.example/ct/veritas-mirror.example",
        "category": "Technical Advisory",
        "publication_timestamp": "2026-11-21T07:30:00Z",
        "title": "[SYNTHETIC DEMO] Public Certificate Transparency Log Entry: mirror.veritas-pkg.example",
        "retrieved_info": (
            "SYNTHETIC DEMONSTRATION RECORD: Public CT log observation records a short-lived TLS certificate "
            "issued for mirror.veritas-pkg.example outside the primary release engineering window."
        ),
        "raw_payload": {
            "cn": "mirror.veritas-pkg.example",
            "issuer": "Example Public CA (Synthetic)",
            "synthetic_record": True,
        },
    },
]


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
    def search(self, query: str, timeout_seconds: int = 10) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        """Execute search and return (items, warning_or_error_message)."""


class CuratedDemoOSINTProvider(OSINTProvider):
    def __init__(self, source_key: str = "demo_curated", source_name: str = "TOI Curated OSINT Demonstration Dataset"):
        self.source_key = source_key
        self.source_name = source_name

    def search(self, query: str, timeout_seconds: int = 10) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        q_lower = query.lower().strip()
        tokens = [t for t in re.split(r"[\s,;]+", q_lower) if len(t) >= 2]
        matches: list[OSINTRetrievedItem] = []

        for entry in CURATED_DEMO_DATASET:
            if self.source_key != "demo_curated" and entry["source_key"] != self.source_key:
                continue
            kw_hit = any(tok in kw or kw in tok for tok in tokens for kw in entry["keywords"])
            text_hit = any(tok in entry["title"].lower() or tok in entry["retrieved_info"].lower() for tok in tokens)
            if kw_hit or text_hit:
                matches.append(
                    OSINTRetrievedItem(
                        source_key=entry["source_key"],
                        source_name=entry["source_name"],
                        source_url=entry["source_url"],
                        origin_type="DEMONSTRATION",
                        is_synthetic=True,
                        title=entry["title"],
                        retrieved_info=entry["retrieved_info"],
                        category=entry["category"],
                        publication_timestamp=_parse_iso_dt(entry.get("publication_timestamp")),
                        raw_payload=entry["raw_payload"],
                    )
                )

        if not matches:
            # Return a clearly labeled synthetic fallback item for arbitrary test queries
            slug = re.sub(r"[^a-z0-9-]+", "-", q_lower)[:40].strip("-") or "query"
            matches.append(
                OSINTRetrievedItem(
                    source_key=self.source_key,
                    source_name=self.source_name,
                    source_url=f"https://osint-demo.toi.example/search?q={slug}",
                    origin_type="DEMONSTRATION",
                    is_synthetic=True,
                    title=f"[SYNTHETIC DEMO] Open-Source Demonstration Record for '{query}'",
                    retrieved_info=(
                        f"SYNTHETIC DEMONSTRATION RECORD: Curated mock provider generated a synthetic reference "
                        f"entry matching query '{query}'. Configure live OSINT providers or add verified manual "
                        f"findings before relying on external intelligence in formal conclusions."
                    ),
                    category="Public Information (Synthetic)",
                    publication_timestamp=datetime.now(timezone.utc),
                    raw_payload={"query": query, "synthetic_record": True, "provider": self.source_key},
                )
            )
        return matches, None


class LivePublicWebOSINTProvider(OSINTProvider):
    source_key = "live_public_web"

    def search(self, query: str, timeout_seconds: int = 10) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        try:
            from ddgs import DDGS
        except ImportError:
            return [], "ddgs library unavailable for live web search."

        items: list[OSINTRetrievedItem] = []
        try:
            with DDGS(timeout=timeout_seconds) as ddgs:
                results = list(ddgs.text(query, max_results=5))
            for r in results:
                items.append(
                    OSINTRetrievedItem(
                        source_key=self.source_key,
                        source_name="Live Public Web Search (DuckDuckGo)",
                        source_url=r.get("href") or "",
                        origin_type="LIVE_PUBLIC_API",
                        is_synthetic=False,
                        title=r.get("title") or f"Web result for {query}",
                        retrieved_info=r.get("body") or "No snippet provided by search index.",
                        category="Public Web Search",
                        publication_timestamp=None,
                        raw_payload=dict(r),
                    )
                )
            return items, None
        except Exception as exc:
            return [], f"Live public web query failed safely without mocking: {exc}"


class LiveRDAPDomainProvider(OSINTProvider):
    source_key = "live_rdap_domain"
    DOMAIN_RE = re.compile(r"\b([A-Za-z0-9-]+\.[A-Za-z]{2,24})\b")

    def search(self, query: str, timeout_seconds: int = 10) -> tuple[list[OSINTRetrievedItem], Optional[str]]:
        match = self.DOMAIN_RE.search(query)
        if not match:
            return [], "RDAP lookup skipped: no domain name detected in query."
        domain = match.group(1).lower()
        if domain.endswith(".example") or domain.endswith(".local") or domain.endswith(".test"):
            return [], f"Skipped live RDAP query for reserved documentation/test domain '{domain}'."

        url = f"https://rdap.org/domain/{domain}"
        try:
            resp = httpx.get(url, timeout=timeout_seconds, follow_redirects=True)
            if resp.status_code != 200:
                return [], f"RDAP endpoint returned HTTP {resp.status_code} for {domain}."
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
            return [], f"Live RDAP lookup failed safely: {exc}"


def get_osint_provider(source_key: str) -> Optional[OSINTProvider]:
    mapping: dict[str, OSINTProvider] = {
        "demo_curated": CuratedDemoOSINTProvider("demo_curated", "TOI Curated OSINT Demonstration Dataset"),
        "demo_gov_registry": CuratedDemoOSINTProvider(
            "demo_gov_registry", "Public Corporate & Registry Open Data (Demo)"
        ),
        "demo_news_archive": CuratedDemoOSINTProvider(
            "demo_news_archive", "Public Security Advisories & News Feed (Demo)"
        ),
        "live_public_web": LivePublicWebOSINTProvider(),
        "live_rdap_domain": LiveRDAPDomainProvider(),
    }
    return mapping.get(source_key)
