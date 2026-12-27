'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { PackageView } from '@/components/PackageView';
import { Dialog, Page, Problem } from '@/components/ui';
import { api, KINDS, type Item, type Package } from '@/lib/api';
import { useProject } from '@/lib/project';

export default function Context() {
  const project = useProject();
  const client = useQueryClient();
  const key = ['context', project.id];
  const items = useQuery({ queryKey: key, queryFn: () => api<Item[]>(`/projects/${project.id}/context`) });
  const [editing, setEditing] = useState<Item | 'new' | null>(null);
  const refresh = () => { client.invalidateQueries({ queryKey: key }); client.invalidateQueries({ queryKey: ['compile'] }); client.invalidateQueries({ queryKey: ['memory'] }); };
  const patch = useMutation({ mutationFn: ({ id, ...body }: Partial<Item> & { id: string }) => api(`/context/${id}`, { method: 'PATCH', body }), onSuccess: refresh });
  const preview = useMutation({ mutationFn: (body: object) => api<Package>(`/projects/${project.id}/context/compile`, { body }) });

  return (
    <Page title="Context" intro="What this project knows. Each prompt draws on the parts it needs; you decide what is always sent and what never is."
      action={<button className="btn btn-main" onClick={() => setEditing('new')}>Add an item</button>}>
      <Problem error={items.error ?? patch.error} />
      {items.data?.length === 0 && <p className="text-lg text-ash">Nothing here yet. A one-paragraph brief is the best first item.</p>}
      <ul>
        {items.data?.map((i) => (
          <li key={i.id} className={`grid gap-x-8 gap-y-1 border-t border-line py-4 md:grid-cols-[7rem_1fr_auto] ${i.excluded ? 'opacity-60' : ''}`}>
            <span className="text-ash">{KINDS[i.kind]}{i.authority === 'approved' && <span className="block text-sm text-ice">Learned</span>}</span>
            <div>
              <h2 className="text-lg font-medium">{i.title}</h2>
              <p className="max-w-3xl text-ash">{i.body.replace(/\[\[|\]\]/g, '')}</p>
            </div>
            <div className="flex items-start gap-1">
              <button className={`btn py-1 ${i.pinned ? 'border-amber text-amber' : ''}`} aria-pressed={i.pinned} onClick={() => patch.mutate({ id: i.id, pinned: !i.pinned })}>{i.pinned ? 'Always sent' : 'Pin'}</button>
              <button className={`btn py-1 ${i.excluded ? 'border-alert text-alert' : ''}`} aria-pressed={i.excluded} onClick={() => patch.mutate({ id: i.id, excluded: !i.excluded })}>{i.excluded ? 'Never sent' : 'Exclude'}</button>
              <button className="btn py-1" onClick={() => setEditing(i)}>Edit</button>
            </div>
          </li>
        ))}
      </ul>
      {!!items.data?.length && (
        <section className="mt-12 border-t-2 border-ice pt-6">
          <h2 className="wide text-2xl font-medium">Try a prompt</h2>
          <p className="mt-1 text-ash">See what a model would receive. Nothing is sent.</p>
          <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); preview.mutate({ prompt: f.get('prompt'), strategy: f.get('strategy'), budget: Number(f.get('budget')) }); }}>
            <label className="min-w-64 flex-1">Prompt<input name="prompt" required className="field mt-1" /></label>
            <label>Selection<select name="strategy" className="field mt-1" defaultValue="task">
              <option value="task">Project-aware</option><option value="graph">Words and links</option><option value="hybrid">Words and spelling</option><option value="keyword">Words only</option><option value="subword">Spelling only</option>
            </select></label>
            <label>Token budget<input name="budget" type="number" min={50} max={4000} defaultValue={600} className="field mt-1 w-28" /></label>
            <button className="btn" disabled={preview.isPending}>Assemble</button>
          </form>
          <Problem error={preview.error} />
          {preview.data && <div className="mt-8 max-w-4xl"><PackageView data={preview.data} /></div>}
        </section>
      )}
      {editing && <Editor item={editing === 'new' ? null : editing} project={project.id} onDone={() => { refresh(); setEditing(null); }} onClose={() => setEditing(null)} />}
    </Page>
  );
}

function Editor({ item, project, onDone, onClose }: { item: Item | null; project: string; onDone: () => void; onClose: () => void }) {
  const save = useMutation({ mutationFn: (body: object) => (item ? api(`/context/${item.id}`, { method: 'PATCH', body }) : api(`/projects/${project}/context`, { body })), onSuccess: onDone });
  const remove = useMutation({ mutationFn: () => api(`/context/${item!.id}`, { method: 'DELETE' }), onSuccess: onDone });
  return (
    <Dialog title={item ? `Edit ${item.title}` : 'Add an item'} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(Object.fromEntries(new FormData(e.currentTarget))); }}>
        <div className="grid gap-4 sm:grid-cols-[9rem_1fr]">
          <label>Kind<select name="kind" defaultValue={item?.kind ?? 'brief'} className="field mt-1">{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Name<input name="title" required maxLength={160} defaultValue={item?.title} className="field mt-1" /></label>
        </div>
        <label className="block">Text<textarea name="body" required rows={7} maxLength={8000} defaultValue={item?.body} className="field mt-1" />
          <span className="mt-1 block text-sm text-ash">Short sentences work best. “Never …” and “No …” are treated as rules. Link another item with [[its name]].</span></label>
        <Problem error={save.error ?? remove.error} />
        <div className="flex justify-between"><button className="btn btn-main" disabled={save.isPending}>Save</button>
          {item && <button type="button" className="btn btn-quiet !text-alert" onClick={() => confirm(`Delete ${item.title}?`) && remove.mutate()}>Delete</button>}</div>
      </form>
      {!!item?.history.length && (
        <details className="mt-6"><summary className="text-ash">{item.history.length} earlier {item.history.length === 1 ? 'version' : 'versions'}</summary>
          {[...item.history].reverse().map((h) => <div key={h.version} className="mt-3 border-l-2 border-line pl-3 text-ash"><b className="text-bone">Version {h.version}</b><p>{h.body}</p></div>)}</details>
      )}
    </Dialog>
  );
}
