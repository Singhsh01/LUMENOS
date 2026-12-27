'use client';

import { useMutation, useQuery } from '@tanstack/react-query';
import { Page, Problem } from '@/components/ui';
import { api, usd } from '@/lib/api';
import { useProject, useProjects } from '@/lib/project';

type Usage = {
  budget_usd: number | null; approval_threshold_usd: number; committed_usd: number; runs: number; assets: number; storage_bytes: number;
  models: { model: string; provider: string; runs: number; succeeded: number; failed: number; estimated_usd: number; unpriced: number; mean_seconds: number | null }[];
};
type Event = { id: string; at: string; actor: string; action: string; data: Record<string, unknown> };
const ACTIONS: Record<string, string> = {
  'generation.submit': 'Generation sent', 'generation.cancel': 'Generation cancelled', 'context.add': 'Context added', 'context.update': 'Context changed', 'context.delete': 'Context deleted',
  'memory.approved': 'Memory approved', 'memory.rejected': 'Memory rejected', 'memory.reset': 'Memory reset', 'asset.import': 'Image imported', 'asset.delete': 'Image deleted', 'project.create': 'Project created', 'project.update': 'Project changed',
};

export default function UsagePage() {
  const project = useProject();
  const { refresh } = useProjects();
  const usage = useQuery({ queryKey: ['usage', project.id], queryFn: () => api<Usage>(`/projects/${project.id}/usage`), staleTime: 0 });
  const activity = useQuery({ queryKey: ['activity', project.id], queryFn: () => api<Event[]>(`/projects/${project.id}/activity`), staleTime: 0 });
  const save = useMutation({ mutationFn: (body: object) => api(`/projects/${project.id}`, { method: 'PATCH', body }), onSuccess: () => { usage.refetch(); refresh(); } });
  const u = usage.data;
  const share = u?.budget_usd ? Math.min(100, (u.committed_usd / u.budget_usd) * 100) : 0;
  return (
    <Page title="Usage" intro="Costs are estimates from published prices. Your provider’s invoice is what counts.">
      <Problem error={usage.error ?? activity.error} />
      {u && (
        <div className="grid gap-10 lg:grid-cols-[1.3fr_1fr] lg:gap-16">
          <section>
            <p className="wide text-5xl font-medium tabular-nums">{usd(u.committed_usd)}</p>
            <p className="mt-1 text-ash">{u.budget_usd != null ? `committed of ${usd(u.budget_usd)}` : 'committed, with no budget set'}. Includes runs still in progress.</p>
            {u.budget_usd != null && <div className="mt-4 h-2 rounded-full bg-raised"><div className={`h-full rounded-full ${share > 85 ? 'bg-alert' : 'bg-amber'}`} style={{ width: `${share}%` }} /></div>}
            <p className="mt-6">{u.runs} {u.runs === 1 ? 'generation' : 'generations'}, {u.assets} {u.assets === 1 ? 'image' : 'images'}, {(u.storage_bytes / 1e6).toFixed(1)} MB stored</p>
          </section>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); const b = String(f.get('budget')); save.mutate({ budget_usd: b ? Number(b) : null, approval_threshold_usd: Number(f.get('ask')) }); }}>
            <h2 className="wide text-xl font-medium">Limits</h2>
            <label className="block">Project budget in US dollars<input name="budget" type="number" min="0" step="0.01" defaultValue={u.budget_usd ?? ''} className="field mt-1" /><span className="mt-1 block text-sm text-ash">Leave empty for no limit. Models without a verified price cannot run in a project with a budget.</span></label>
            <label className="block">Ask me above, in US dollars<input name="ask" type="number" min="0" step="0.01" required defaultValue={u.approval_threshold_usd} className="field mt-1" /></label>
            <Problem error={save.error} />
            <button className="btn">Save limits</button>{save.isSuccess && <span role="status" className="ml-3 text-ash">Saved</span>}
          </form>
        </div>
      )}
      {!!u?.models.length && (
        <div className="mt-12 overflow-x-auto"><table className="w-full min-w-[40rem] text-left tabular-nums">
          <thead className="text-ash"><tr>{['Model', 'Runs', 'Succeeded', 'Failed', 'Average time', 'Estimated cost'].map((h, n) => <th key={h} className={`py-2 font-normal ${n ? 'text-right' : ''}`}>{h}</th>)}</tr></thead>
          <tbody>{u.models.map((m) => <tr key={m.provider + m.model} className="border-t border-line"><td className="py-2.5">{m.model}</td>
            {[m.runs, m.succeeded, m.failed, m.mean_seconds == null ? '–' : `${m.mean_seconds.toFixed(1)} s`, m.unpriced ? `${usd(m.estimated_usd)} + ${m.unpriced} unpriced` : usd(m.estimated_usd)].map((v, n) => <td key={n} className="py-2.5 text-right">{v}</td>)}</tr>)}</tbody>
        </table></div>
      )}
      <h2 className="wide mt-12 text-xl font-medium">Activity</h2>
      <ul className="mt-3">{activity.data?.slice(0, 20).map((e) => (
        <li key={e.id} className="grid gap-x-6 border-t border-line py-2 sm:grid-cols-[12rem_5rem_1fr]"><time className="text-ash tabular-nums">{new Date(e.at).toLocaleString()}</time><span className="text-ash">{e.actor}</span><span>{ACTIONS[e.action] ?? e.action}{typeof (e.data.title ?? e.data.model) === 'string' && `: ${e.data.title ?? e.data.model}`}</span></li>
      ))}</ul>
    </Page>
  );
}
