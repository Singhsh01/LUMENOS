'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Inspector } from '@/components/Inspector';
import { Origin, Page, Problem } from '@/components/ui';
import { api, thumb, type Asset } from '@/lib/api';
import { useProject } from '@/lib/project';

export default function Library() {
  const project = useProject();
  const client = useQueryClient();
  const [q, setQ] = useState('');
  const [origin, setOrigin] = useState('');
  const [favourite, setFavourite] = useState(false);
  const [open, setOpen] = useState<Asset | null>(null);
  const query = new URLSearchParams({ q, origin, favourite: String(favourite) }).toString();
  const assets = useQuery({ queryKey: ['assets', project.id, query], queryFn: () => api<Asset[]>(`/projects/${project.id}/assets?${query}`), placeholderData: (old) => old });
  const refresh = () => client.invalidateQueries({ queryKey: ['assets'] });
  const star = useMutation({ mutationFn: (a: Asset) => api(`/assets/${a.id}`, { method: 'PATCH', body: { favourite: !a.favourite } }), onSuccess: refresh });
  const upload = useMutation({
    mutationFn: async (files: File[]) => { for (const f of files) { const d = new FormData(); d.append('file', f); await api(`/projects/${project.id}/assets`, { body: d }); } },
    onSettled: refresh,
  });
  const filtered = q || origin || favourite;

  return (
    <Page title="Library" intro="Every image in the project, with where it came from."
      action={<div className="flex gap-2">
        <a className="btn" href={`/api/v1/projects/${project.id}/export`}>Export project</a>
        <label className="btn btn-main focus-within:outline-2">{upload.isPending ? 'Importing' : 'Import images'}<input type="file" multiple accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={(e) => { if (e.target.files?.length) upload.mutate([...e.target.files]); e.target.value = ''; }} /></label>
      </div>}>
      <div className="flex flex-wrap items-center gap-3">
        <input className="field max-w-sm" type="search" aria-label="Search" placeholder="Search titles and prompts" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="field w-auto" aria-label="Origin" value={origin} onChange={(e) => setOrigin(e.target.value)}><option value="">Any origin</option><option value="generated">Generated</option><option value="imported">Imported</option><option value="fixture">Test fixture</option></select>
        <label className="flex items-center gap-2"><input type="checkbox" className="size-4 accent-amber" checked={favourite} onChange={(e) => setFavourite(e.target.checked)} />Favourites only</label>
      </div>
      <Problem error={assets.error ?? upload.error ?? star.error} />
      {assets.data?.length === 0 && <p className="mt-10 text-lg text-ash">{filtered ? 'Nothing matches. Search looks for words in titles and prompts, not for what is in the picture.' : 'No images yet. Make one in the studio or import your own.'}</p>}
      <ul className="mt-6 columns-2 gap-4 md:columns-3 xl:columns-4">
        {assets.data?.map((a) => (
          <li key={a.id} className="mb-5 break-inside-avoid">
            <button onClick={() => setOpen(a)} className="block w-full" aria-label={`Inspect ${a.title}`}><img src={thumb(a.id)} alt="" width={a.width} height={a.height} loading="lazy" className="h-auto w-full rounded-sm" /></button>
            <div className="mt-2 flex items-start justify-between gap-2">
              <p className="line-clamp-2 leading-snug">{a.title}</p>
              <button aria-label="Favourite" aria-pressed={a.favourite} onClick={() => star.mutate(a)} className={`px-1 text-xl leading-none ${a.favourite ? 'text-amber' : 'text-ash'}`}>{a.favourite ? '★' : '☆'}</button>
            </div>
            <div className="mt-1"><Origin origin={a.origin} /></div>
          </li>
        ))}
      </ul>
      {open && <Inspector asset={open} onClose={() => setOpen(null)} />}
    </Page>
  );
}
