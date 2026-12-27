export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details: Record<string, unknown> = {}) {
    super(message);
  }
}

export async function api<T>(path: string, init: { method?: string; body?: unknown; headers?: Record<string, string> } = {}): Promise<T> {
  const form = init.body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method: init.method ?? (init.body === undefined ? 'GET' : 'POST'),
      headers: { ...(init.body !== undefined && !form && { 'Content-Type': 'application/json' }), ...init.headers },
      body: init.body === undefined ? undefined : form ? (init.body as FormData) : JSON.stringify(init.body),
    });
  } catch {
    throw new ApiError(0, 'offline', 'The LUMENOS server cannot be reached. Check that it is running.');
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = data?.error;
    const invalid = Array.isArray(data?.detail) ? `${data.detail[0].loc.at(-1)}: ${data.detail[0].msg}` : null;
    throw new ApiError(response.status, error?.code ?? 'http', error?.message ?? invalid ?? 'The server could not handle this request. Is the backend running?', error?.details);
  }
  return data as T;
}

export type Project = { id: string; name: string; description: string; budget_usd: number | null; approval_threshold_usd: number; is_demo: boolean };
export type Item = {
  id: string; kind: string; title: string; body: string; authority: 'explicit' | 'approved'; pinned: boolean; excluded: boolean;
  version: number; history: { version: number; title: string; body: string; at: string }[]; updated_at: string;
};
export type Entry = {
  id: string; kind: string; title: string; authority: string; pinned: boolean; score: number | null; why: string[];
  text?: string; tokens?: number; compressed?: boolean; trimmed?: boolean; reason?: string; detail?: string;
};
export type Conflict = {
  about: string; left_title: string; left_text: string; right_title: string; right_text: string;
  resolution: 'prompt_wins' | 'higher_authority_wins' | 'unresolved'; winner: string | null; left: string; right: string;
};
export type Package = {
  prompt: string; included: Entry[]; excluded: Entry[]; conflicts: Conflict[]; final_prompt: string; strategy: string; budget: number;
  constraints: { kind: string; text: string; source_title: string }[]; digest: string;
  tokens: { prompt: number; context: number; final: number; available: number };
};
export type Param = { type: 'choice' | 'int'; options?: string[]; min?: number; max?: number; default: string | number | null };
export type Model = {
  id: string; provider: string; name: string; summary: string; aspect_ratios: string[]; params: Record<string, Param>; max_references: number;
  max_outputs: number; prices: Record<string, number> | null; price_param: string | null; price_source: string; price_checked: string; limits: string[]; is_fixture: boolean;
};
export type Provider = { id: string; name: string; needs_key: boolean; key_url: string; is_fixture: boolean; configured: boolean; status: string; hint: string | null };
export type Asset = {
  id: string; project_id: string; generation_id: string | null; origin: 'generated' | 'imported' | 'fixture'; title: string; mime: string;
  width: number; height: number; bytes: number; favourite: boolean; tags: string[]; palette: string[]; created_at: string;
};
export type Generation = {
  id: string; parent_id: string | null; group_id: string | null; prompt: string; final_prompt: string; context_mode: 'assembled' | 'none';
  provider: string; model: string; params: Record<string, string | number | null>; reference_ids: string[];
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'interrupted'; cancel_requested: boolean; error_message: string | null;
  estimated_cost_usd: number | null; actual_cost_usd: number | null; created_at: string; started_at: string | null; finished_at: string | null; outputs: Asset[];
};
export type Route = { provider: string; model: string; name: string; eligible: boolean; score: number; price: number | null; reasons: string[]; blockers: string[]; parts: Record<string, number> };
export type Proposal = { id: string; kind: string; text: string; evidence: string[]; status: 'proposed' | 'approved' | 'rejected'; created_at: string };
export type Manifest = {
  asset: { sha256: string }; reproducibility: string; feedback: { verdict: string; aspect: string; note: string }[];
  generation: null | { original_prompt: string; final_prompt: string; provider: string; model: string; params: Record<string, unknown>; estimated_cost_usd: number | null; actual_cost_usd: number | null; started_at: string; finished_at: string };
  context_package: Package | null;
};

export const usd = (n: number | null | undefined) =>
  n == null ? 'not verified' : n === 0 ? '$0' : `$${n.toFixed(n < 0.1 ? 3 : 2)}`;
export const KINDS: Record<string, string> = {
  brief: 'Brief', brand: 'Brand', style: 'Style', palette: 'Palette', audience: 'Audience', technical: 'Technical', constraint: 'Rules',
  preference: 'Preference', character: 'Character', world: 'Place', scene: 'Scene', reference: 'Object', note: 'Note',
};
export const thumb = (id: string) => `/api/v1/assets/${id}/file?thumb=true`;
export const file = (id: string) => `/api/v1/assets/${id}/file`;
export const words = (s: string) => s.replaceAll('_', ' ');
