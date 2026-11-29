"""Curated, reviewed evidence registry derived from research/EVIDENCE_LEDGER.csv and docs/04."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EvidenceEntry:
    evidence_id: str
    title: str
    publisher: str
    publication_date: str
    url: str
    jurisdiction: str
    key_finding: str
    limitations: str


EVIDENCE_REGISTRY: dict[str, EvidenceEntry] = {
    "E001": EvidenceEntry(
        evidence_id="E001",
        title="National Air Quality Index methodology",
        publisher="CPCB",
        publication_date="2014-12",
        url="https://app.cpcbccr.com/ccr_docs/FINAL-REPORT_AQI_.pdf",
        jurisdiction="India",
        key_finding="Official Indian AQI requires pollutant-specific averaging periods, minimum pollutant coverage, and sub-index breakpoint rules.",
        limitations="Must not be calculated from incomplete or incompatible averaging intervals.",
    ),
    "E002": EvidenceEntry(
        evidence_id="E002",
        title="Real time Air Quality Index from various locations",
        publisher="CPCB via OGD India",
        publication_date="2026-11-23",
        url="https://data.gov.in/resource/real-time-air-quality-index-various-locations",
        jurisdiction="India",
        key_finding="Hourly station feed where available; provider warns raw field-instrument values may contain abnormal readings.",
        limitations="Requires verified API key, resource ID, and quality validation before live use.",
    ),
    "E003": EvidenceEntry(
        evidence_id="E003",
        title="Air pollution: Personal interventions and risk communication",
        publisher="WHO",
        publication_date="2024-10-04",
        url="https://www.who.int/news-room/questions-and-answers/item/air-pollution-personal-interventions-and-risk-communication",
        jurisdiction="Global",
        key_finding="Structural source reduction takes precedence over individual protective steps; personal measures should remain feasible, non-alarmist, and mindful of work and indoor context.",
        limitations="General global guidance; does not replace local clinical advice or guarantee zero exposure.",
    ),
    "E004": EvidenceEntry(
        evidence_id="E004",
        title="Open-Meteo Air Quality API / CAMS Global Forecast",
        publisher="Open-Meteo / Copernicus CAMS",
        publication_date="2026-11-29",
        url="https://open-meteo.com/en/docs/air-quality-api",
        jurisdiction="Global",
        key_finding="Provides CAMS Global modelled pollutant concentration forecasts (~0.4 degree / ~45 km grid, 3-hourly base runs).",
        limitations="Coarse modelled forecast, not a local ground-station measurement or Indian CPCB AQI.",
    ),
    "E005": EvidenceEntry(
        evidence_id="E005",
        title="OpenAQ API v3 Documentation",
        publisher="OpenAQ",
        publication_date="2026-11-29",
        url="https://docs.openaq.org/using-the-api/api-key",
        jurisdiction="Global",
        key_finding="Aggregates station and community sensor observations with varying provider coverage and metadata.",
        limitations="Requires verified API key and Indian station coverage/quality check.",
    ),
    "E006": EvidenceEntry(
        evidence_id="E006",
        title="IMD API Management Platform",
        publisher="India Meteorological Department",
        publication_date="2026-11-29",
        url="https://api.imd.gov.in/public/",
        jurisdiction="India",
        key_finding="Provides official Indian weather context rather than ambient air-pollutant measurements.",
        limitations="Requires approved registration and access credentials.",
    ),
    "E007": EvidenceEntry(
        evidence_id="E007",
        title="PRANA / National Clean Air Programme (NCAP) Portal",
        publisher="CPCB / MoEFCC",
        publication_date="2026-11-29",
        url="https://prana.cpcb.gov.in/",
        jurisdiction="India",
        key_finding="Tracks city-level clean-air action plan implementation and structural source-control interventions across NCAP cities.",
        limitations="Policy and city-program context; not a personal exposure feed.",
    ),
    "E008": EvidenceEntry(
        evidence_id="E008",
        title="NCAP Progress Update",
        publisher="PIB / MoEFCC",
        publication_date="2026-09",
        url="https://www.pib.gov.in/PressReleasePage.aspx?PRID=2288316&lang=1&reg=48",
        jurisdiction="India",
        key_finding="Reports multi-city annual PM10/PM2.5 trends under the National Clean Air Programme.",
        limitations="Annual city-level policy context; cannot predict an individual's daily exposure.",
    ),
    "E010": EvidenceEntry(
        evidence_id="E010",
        title="WHO Types of Pollutants and Air Quality Health Guidance",
        publisher="WHO",
        publication_date="2024",
        url="https://www.who.int/teams/environment-climate-change-and-health/air-quality-and-health/health-impacts/types-of-pollutants",
        jurisdiction="Global",
        key_finding="Describes health-relevant ambient pollutants (PM2.5, PM10, NO2, O3, SO2, CO) and indoor combustion sources such as cooking smoke.",
        limitations="WHO guideline values differ from Indian NAAQS and CPCB AQI frameworks; compare only with matching averaging periods.",
    ),
    "E011": EvidenceEntry(
        evidence_id="E011",
        title="MoHFW / NCDC Household Air Pollution Advisory",
        publisher="MoHFW / NCDC India",
        publication_date="2025-11",
        url="https://ncdc.mohfw.gov.in/wp-content/uploads/2025/11/Ministrys-DO-dated-01.11.2025.pdf",
        jurisdiction="India",
        key_finding="Highlights indoor combustion and cooking-smoke risks and the need for practical ventilation and clean-cooking measures tailored to household realities.",
        limitations="General public-health advisory; indoor pollutant levels remain unmeasured without calibrated indoor sensors.",
    ),
}


def validate_evidence_ids(ids: list[str]) -> list[str]:
    """Filter a list to known, unique evidence IDs preserving order."""
    seen: set[str] = set()
    valid: list[str] = []
    for eid in ids:
        if eid in EVIDENCE_REGISTRY and eid not in seen:
            seen.add(eid)
            valid.append(eid)
    return valid


def all_evidence_ids_valid(ids: list[str]) -> bool:
    """Return True if non-empty and every citation ID exists in EVIDENCE_REGISTRY."""
    return bool(ids) and all(eid in EVIDENCE_REGISTRY for eid in ids)
