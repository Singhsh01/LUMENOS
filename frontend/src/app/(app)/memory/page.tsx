'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Page, Problem } from '@/components/ui';
import { api, KINDS, type Item, type Proposal } from '@/lib/api';
import { useProject } from '@/lib/project';

type Memory = { proposals: Proposal[]; approved: Item[]; stale: Record<string, string> };

export default function MemoryPage() {
  const project = useProject();
  const client = useQueryClient();
  const memory = useQuery({ queryKey: ['memory', project.id], queryFn: () => api<Memory>(`/projects/${project.id}/memory`) });
  const refresh = () => { for (const k of ['memory', 'context', 'compile']) client.invalidateQueries({ queryKey: [k] }); };
  const reset = useMutation({ mutationFn: () => api(`/projects/${project.id}/memory`, { method: 'DELETE' }), onSuccess: refresh });
  const forget = useMutation({ mutationFn: (id: string) => api(`/context/${id}`, { method: 'DELETE' }), onSuccess: refresh });
  const waiting = memory.data?.proposals.filter((p) => p.status === 'proposed') ?? [];
  const rejected = memory.data?.proposals.filter((p) => p.status === 'rejected') ?? [];

  return (
    <Page title="Memory" intro="Preferences LUMENOS drew from your feedback. Suggestions stay out of every prompt until you approve them."
      action={memory.data && (memory.data.proposals.length || memory.data.approved.length) ? <button className="btn" onClick={() => confirm('Forget every learned preference in this project? What you wrote yourself stays.') && reset.mutate()}>Forget everything</button> : null}>
      <Problem error={memory.error ?? reset.error ?? forget.error} />
      <h2 className="wide text-xl font-medium">Waiting for you</h2>
      {memory.data && !waiting.length && <p className="mt-2 text-ash">No suggestions. Rate an image in the studio and say what works or what is wrong.</p>}
      <ul className="mt-3 space-y-3">{waiting.map((p) => <Suggestion key={p.id} proposal={p} onDone={refresh} />)}</ul>
      <h2 className="wide mt-12 text-xl font-medium">Approved</h2>
      {memory.data && !memory.data.approved.length && <p className="mt-2 text-ash">Nothing approved yet.</p>}
      <ul className="mt-3">
        {memory.data?.approved.map((i) => (
          <li key={i.id} className="flex items-start justify-between gap-6 border-t border-line py-4">
            <div><p className="text-lg">{i.body}</p>{memory.data.stale[i.id] && <p className="mt-1 text-alert">Possibly out of date. {memory.data.stale[i.id]}</p>}</div>
            <button className="btn py-1" onClick={() => forget.mutate(i.id)}>Forget</button>
          </li>
        ))}
      </ul>
      {rejected.length > 0 && <details className="mt-10"><summary className="text-ash">{rejected.length} rejected, and not suggested again</summary><ul className="mt-2 space-y-1 text-ash">{rejected.map((p) => <li key={p.id}>{p.text}</li>)}</ul></details>}
    </Page>
  );
}

function Suggestion({ proposal, onDone }: { proposal: Proposal; onDone: () => void }) {
  const [text, setText] = useState(proposal.text);
  const decide = useMutation({ mutationFn: (approve: boolean) => api(`/memory/${proposal.id}/decision`, { body: { approve, text: approve ? text : null } }), onSuccess: onDone });
  return (
    <li className="rounded-md border-l-2 border-ice bg-panel p-4">
      <label className="block"><span className="text-ash">{KINDS[proposal.kind]}, {proposal.evidence.length ? `from ${proposal.evidence.length} ${proposal.evidence.length === 1 ? 'rating' : 'ratings'}` : 'an example that comes with this project'}. Edit it if the wording is off.</span>
        <input className="field mt-2 text-lg" value={text} onChange={(e) => setText(e.target.value)} /></label>
      <div className="mt-3 flex gap-2"><button className="btn btn-main" disabled={!text.trim() || decide.isPending} onClick={() => decide.mutate(true)}>Approve</button><button className="btn" disabled={decide.isPending} onClick={() => decide.mutate(false)}>Reject</button></div>
      <Problem error={decide.error} />
    </li>
  );
}
