import { KINDS, type Entry, type Package } from '@/lib/api';

const VERDICT = { prompt_wins: 'Your prompt wins. The stored line is left out this time.', higher_authority_wins: 'What you wrote wins over what was inferred.', unresolved: 'Both are sent. Change one of them to settle it.' };

/** Exactly what a model will receive, what was held back and why. */
export function PackageView({ data }: { data: Package }) {
  const share = Math.min(100, (data.tokens.context / data.budget) * 100);
  return (
    <div className="space-y-8">
      <div>
        <div className="flex items-baseline justify-between gap-4">
          <h3 className="font-semibold">Context budget</h3>
          <span className="text-ash tabular-nums">about {data.tokens.context} of {data.budget} tokens</span>
        </div>
        <div className="mt-2 h-1.5 rounded-full bg-raised"><div className="h-full rounded-full bg-ice" style={{ width: `${share}%` }} /></div>
      </div>
      {data.conflicts.length > 0 && (
        <section>
          <h3 className="font-semibold">Conflicts</h3>
          {data.conflicts.map((c, n) => (
            <div key={n} className="mt-3 border-l-2 border-alert pl-4">
              <p><b className="font-semibold">{c.left_title}</b> “{c.left_text}”</p>
              <p><b className="font-semibold">{c.right_title}</b> “{c.right_text}”</p>
              <p className="mt-1 text-ash">{VERDICT[c.resolution]}</p>
            </div>
          ))}
        </section>
      )}
      <section>
        <h3 className="font-semibold">Sent to the model</h3>
        <div className="mt-3 border-l-2 border-ice pl-4 leading-relaxed whitespace-pre-line">
          <span className="text-amber">{data.prompt}</span>{data.final_prompt.slice(data.prompt.length)}
        </div>
      </section>
      <section>
        <h3 className="font-semibold">Why each item is in</h3>
        <ul className="mt-2 divide-y divide-line">{data.included.map((e) => <Line key={e.id} e={e} note={[e.why.join(', '), e.compressed && 'shortened to fit', e.trimmed && 'a conflicting line was removed'].filter(Boolean).join('; ')} />)}</ul>
      </section>
      {data.excluded.length > 0 && (
        <section>
          <h3 className="font-semibold">Left out</h3>
          <ul className="mt-2 divide-y divide-line">{data.excluded.map((e) => <Line key={e.id} e={e} note={e.detail ?? ''} />)}</ul>
        </section>
      )}
    </div>
  );
}

const Line = ({ e, note }: { e: Entry; note: string }) => (
  <li className="grid gap-x-4 py-2 sm:grid-cols-[6.5rem_1fr]">
    <span className="text-ash">{KINDS[e.kind]}</span>
    <span>{e.title}<span className="block text-ash first-letter:uppercase">{note}</span></span>
  </li>
);
