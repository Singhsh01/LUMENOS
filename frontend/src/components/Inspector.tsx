'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { api, file, usd, words, type Asset, type Manifest } from '@/lib/api';
import { Lineage, type Graph } from './Lineage';
import { PackageView } from './PackageView';
import { Dialog, Origin, Problem } from './ui';

const TABS = ['Details', 'Context', 'Lineage'] as const;

export function Inspector({ asset, onClose }: { asset: Asset; onClose: () => void }) {
  const client = useQueryClient();
  const [tab, setTab] = useState<(typeof TABS)[number]>('Details');
  const manifest = useQuery({ queryKey: ['manifest', asset.id], queryFn: () => api<Manifest>(`/assets/${asset.id}/manifest`) });
  const graph = useQuery({ queryKey: ['lineage', asset.id], enabled: tab === 'Lineage', queryFn: () => api<Graph>(`/assets/${asset.id}/lineage`) });
  const remove = useMutation({
    mutationFn: () => api(`/assets/${asset.id}`, { method: 'DELETE' }),
    onSuccess: () => { client.invalidateQueries(); onClose(); },
  });
  const g = manifest.data?.generation;
  const rows: [string, React.ReactNode][] = [
    ['Origin', <Origin key="o" origin={asset.origin} />], ['Size', `${asset.width} × ${asset.height}, ${(asset.bytes / 1024).toFixed(0)} KB`],
    ...(g ? [
      ['Model', `${g.model} (${g.provider})`],
      ['Settings', Object.entries(g.params).map(([k, v]) => `${words(k)}: ${v ?? 'none'}`).join(', ')],
      ['Cost', g.actual_cost_usd != null ? usd(g.actual_cost_usd) : `${usd(g.estimated_cost_usd)}, estimated`],
      ['Time', `${((+new Date(g.finished_at) - +new Date(g.started_at)) / 1000).toFixed(1)} s`],
    ] as [string, string][] : []),
    ['Repeatable?', manifest.data?.reproducibility ?? ''],
    ['Fingerprint', <code key="h" className="font-mono text-[13px] break-all">{manifest.data?.asset.sha256.slice(0, 24)}</code>],
  ];

  return (
    <Dialog title={asset.title} onClose={onClose} wide>
      <div className="flex flex-wrap items-center gap-1" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={`btn border-transparent ${tab === t ? 'bg-raised' : 'text-ash'}`}>{t}</button>
        ))}
        <span className="grow" />
        <a className="btn" href={`${file(asset.id)}?download=true`}>Download image</a>
        <a className="btn" href={`/api/v1/assets/${asset.id}/manifest`} download={`lumenos-${asset.id.slice(0, 8)}.json`}>Download manifest</a>
        <button className="btn btn-quiet !text-alert" disabled={remove.isPending} onClick={() => confirm('Delete this image? This cannot be undone.') && remove.mutate()}>Delete</button>
      </div>
      <Problem error={manifest.error ?? graph.error ?? remove.error} />
      <div className="mt-5">
        {tab === 'Details' && (
          <div className="grid gap-8 md:grid-cols-2">
            <img src={file(asset.id)} alt={asset.title} className="max-h-[60svh] w-full object-contain" />
            <div>
              {g && <p className="mb-5 border-l-2 border-amber pl-4 text-lg leading-snug">{g.original_prompt}</p>}
              <dl className="divide-y divide-line">{rows.map(([k, v]) => <div key={k} className="grid grid-cols-[7rem_1fr] gap-4 py-2"><dt className="text-ash">{k}</dt><dd>{v}</dd></div>)}</dl>
              <div className="mt-5 flex h-9 overflow-hidden rounded-sm" aria-label={`Dominant colours: ${asset.palette.join(', ')}`} role="img">
                {asset.palette.map((c, n) => <span key={n} className="grow" style={{ background: c }} title={c} />)}
              </div>
            </div>
          </div>
        )}
        {tab === 'Context' && (manifest.data?.context_package
          ? <PackageView data={manifest.data.context_package} />
          : <p className="text-ash">{g ? 'This image was made from the bare prompt, without project context.' : 'This image was imported, so no context was used.'}</p>)}
        {tab === 'Lineage' && graph.data && (graph.data.edges.length ? <Lineage graph={graph.data} /> : <p className="text-ash">Nothing has been made from this image yet.</p>)}
      </div>
    </Dialog>
  );
}
