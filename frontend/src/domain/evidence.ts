export type EvidenceMetadata = {
  id: string;
  title: string;
  publisher: string;
  publicationDate: string;
  url: string;
  jurisdiction: string;
  keyFinding: string;
  limitations: string;
};

/**
 * Verified public citation metadata mirroring `backend/app/data/evidence.py`.
 * Allows frontend action cards and explanations to render full human-readable provenance.
 */
export const EVIDENCE_CATALOG: Record<string, EvidenceMetadata> = {
  E001: {
    id: 'E001',
    title: 'National Air Quality Index Methodology',
    publisher: 'Central Pollution Control Board (CPCB)',
    publicationDate: '2014-12',
    url: 'https://app.cpcbccr.com/ccr_docs/FINAL-REPORT_AQI_.pdf',
    jurisdiction: 'India',
    keyFinding:
      'Official Indian AQI requires pollutant-specific 24h/8h averaging periods, minimum pollutant coverage, and sub-index breakpoint rules.',
    limitations: 'Must not be calculated from incomplete or 1-hour model-step concentrations.',
  },
  E002: {
    id: 'E002',
    title: 'Real-time Air Quality Index from Various Locations',
    publisher: 'CPCB via Open Government Data (OGD) India',
    publicationDate: '2026-11',
    url: 'https://data.gov.in/resource/real-time-air-quality-index-various-locations',
    jurisdiction: 'India',
    keyFinding:
      'Hourly station feed where available; raw field-instrument values require quality validation.',
    limitations: 'Requires verified OGD API key and station coverage check before live enablement.',
  },
  E003: {
    id: 'E003',
    title: 'Air Pollution: Personal Interventions and Risk Communication',
    publisher: 'World Health Organization (WHO)',
    publicationDate: '2024-10-04',
    url: 'https://www.who.int/news-room/questions-and-answers/item/air-pollution-personal-interventions-and-risk-communication',
    jurisdiction: 'Global',
    keyFinding:
      'Personal protective steps should remain practical, non-alarmist, and tailored to livelihood and indoor context.',
    limitations: 'General public-health guidance; does not replace clinical care or guarantee zero exposure.',
  },
  E004: {
    id: 'E004',
    title: 'Open-Meteo Air Quality API / Copernicus CAMS Global Forecast',
    publisher: 'Open-Meteo / Copernicus CAMS',
    publicationDate: '2026-11',
    url: 'https://open-meteo.com/en/docs/air-quality-api',
    jurisdiction: 'Global',
    keyFinding:
      'Provides CAMS Global modelled pollutant concentration forecasts (~0.4° / ~45 km grid, 3-hourly base runs).',
    limitations: 'Coarse modelled forecast, not a local ground-station measurement or official CPCB AQI.',
  },
  E005: {
    id: 'E005',
    title: 'OpenAQ API v3 Documentation',
    publisher: 'OpenAQ',
    publicationDate: '2026-11',
    url: 'https://docs.openaq.org/using-the-api/api-key',
    jurisdiction: 'Global',
    keyFinding: 'Aggregates ground-station and sensor observations with varying spatial coverage.',
    limitations: 'Requires verified API key and Indian station metadata review.',
  },
  E006: {
    id: 'E006',
    title: 'IMD API Management Platform',
    publisher: 'India Meteorological Department (IMD)',
    publicationDate: '2026-11',
    url: 'https://api.imd.gov.in/public/',
    jurisdiction: 'India',
    keyFinding: 'Supplies meteorological context rather than direct pollutant concentration measurements.',
    limitations: 'Requires approved API registration.',
  },
  E007: {
    id: 'E007',
    title: 'PRANA — National Clean Air Programme (NCAP) Portal',
    publisher: 'CPCB / MoEFCC',
    publicationDate: '2026-11',
    url: 'https://prana.cpcb.gov.in/',
    jurisdiction: 'India',
    keyFinding: 'Tracks city-level clean-air action plans and structural source-control programmes.',
    limitations: 'Policy context rather than a real-time exposure feed.',
  },
  E008: {
    id: 'E008',
    title: 'National Clean Air Programme Progress Update',
    publisher: 'PIB / MoEFCC',
    publicationDate: '2026-09',
    url: 'https://www.pib.gov.in/PressReleasePage.aspx?PRID=2288316&lang=1&reg=48',
    jurisdiction: 'India',
    keyFinding: 'Summarises multi-city annual PM10/PM2.5 trends across NCAP cities.',
    limitations: 'Annual city aggregate; does not describe daily street-level exposure.',
  },
  E010: {
    id: 'E010',
    title: 'Types of Pollutants and Air Quality Health Guidance',
    publisher: 'World Health Organization (WHO)',
    publicationDate: '2024',
    url: 'https://www.who.int/teams/environment-climate-change-and-health/air-quality-and-health/health-impacts/types-of-pollutants',
    jurisdiction: 'Global',
    keyFinding:
      'Documents ambient pollutants (PM2.5, PM10, NO₂, O₃, SO₂, CO) and household combustion sources.',
    limitations: 'Compare guideline values only across matching averaging periods.',
  },
  E011: {
    id: 'E011',
    title: 'Household Air Pollution & Clean Cooking Advisory',
    publisher: 'MoHFW / NCDC India',
    publicationDate: '2025-11',
    url: 'https://ncdc.mohfw.gov.in/wp-content/uploads/2025/11/Ministrys-DO-dated-01.11.2025.pdf',
    jurisdiction: 'India',
    keyFinding:
      'Highlights practical indoor source reduction and conditional kitchen ventilation tailored to Indian households.',
    limitations: 'Indoor pollutant concentrations remain unmeasured without calibrated indoor sensors.',
  },
};

export function resolveEvidenceList(ids: string[]): EvidenceMetadata[] {
  const seen = new Set<string>();
  const resolved: EvidenceMetadata[] = [];
  for (const rawId of ids) {
    const id = rawId.trim();
    if (!seen.has(id) && EVIDENCE_CATALOG[id]) {
      seen.add(id);
      resolved.push(EVIDENCE_CATALOG[id]);
    }
  }
  return resolved;
}
