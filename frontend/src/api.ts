import type { AirSummary, ForecastResponse, PlanResponse, Pollutant } from './types';

function getBase(): string {
  const raw = import.meta.env.VITE_API_BASE_URL?.trim() ?? '';
  return raw.replace(/\/$/, '').replace(/\/api\/v1$/, '');
}
export function isLiveConfigured(): boolean { return import.meta.env.VITE_DATA_MODE === 'live' && Boolean(getBase()); }
const controllerTimeout = 9000;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), controllerTimeout);
  try {
    const response = await fetch(`${getBase()}${path}`, { ...init, signal: controller.signal, headers: { 'Content-Type': 'application/json', ...init?.headers } });
    if (!response.ok) throw new Error(`AIRWISE service returned ${response.status}`);
    return await response.json() as T;
  } finally { window.clearTimeout(timeout); }
}
export const api = {
  health: () => request<{status:'ok';api_version:string}>('/api/v1/health'),
  summary: (lat:number, lon:number) => request<AirSummary>(`/api/v1/air/summary?latitude=${lat}&longitude=${lon}`),
  forecast: (lat:number, lon:number) => request<ForecastResponse>(`/api/v1/air/forecast?latitude=${lat}&longitude=${lon}&hours=24`),
  plan: (body:unknown) => request<PlanResponse>('/api/v1/plan', { method:'POST', body:JSON.stringify(body) }),
  ask: (body:unknown) => request<{answer:string;evidence_ids:string[];limitations:string[];ai_enabled:boolean}>('/api/v1/assistant/message', { method:'POST', body:JSON.stringify(body) }),
  sources: () => request<{sources:{provider:string;status:string;note:string|null;last_success_at:string|null}[]}>('/api/v1/source-status'),
};

export function demoSummary(city:string,lat:number,lon:number):AirSummary {
  return { location:{latitude:lat,longitude:lon,display_name:city}, record_type:'demo', source:{provider:'AIRWISE',source_name:'Illustrative demo fixture',data_kind:'demo_fixture',model_name:null,grid_resolution_km:null,time_step_hours:null,licence_note:'Synthetic example only'}, retrieved_at:new Date().toISOString(), valid_time:null, quality_status:'demo', pollutants:[], limitations:['DEMO — NOT LIVE DATA. No pollutant measurements are shown.','Choose live mode and connect the AIRWISE API to load verified data.','A city-centre selection is approximate and cannot describe street-level conditions.'] };
}
export function demoPlan(type:'demo'|'unknown'='demo'):PlanResponse {
  return { plan_id:'demo-plan',rule_version:'general-preparedness',record_type:type,limitations:['General preparedness only; not triggered by local air measurements.'],actions:[
    {id:'routine-check',title:'Check conditions before changing your routine',why:'This demo has no verified local readings. Use a trusted local source before making a location-specific decision.',timing:'Before travel or outdoor activity',effort:'low',cost_band:'no_cost',evidence_ids:[],limitations:['AIRWISE demo mode does not establish whether outdoor air is clean or polluted.']},
    {id:'source-control',title:'Reduce smoke at its source indoors',why:'Avoiding unnecessary indoor combustion can reduce pollution generated inside the home.',timing:'When cooking or using household combustion',effort:'low',cost_band:'no_cost',evidence_ids:[],limitations:['Indoor air has not been measured; household conditions differ.']},
  ]};
}
export function toPlanBody(persona:string,budget:string,routine:string[],summary:AirSummary,indoor:{cooking_or_combustion_present:boolean;visible_smoke:boolean;ventilation_limited:boolean}) {
  return {persona,budget_preference:budget,routine,indoor_context:indoor,air_record_type:summary.record_type,pollutants:summary.pollutants as Pollutant[]};
}
