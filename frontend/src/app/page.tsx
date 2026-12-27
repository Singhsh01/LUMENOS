import Link from 'next/link';
import { Mark, Wordmark } from '@/components/Mark';
import { SuspendedCrystal } from '@/components/SuspendedCrystal';
import example from '@/lib/example.json';

const LAYERS = [
  ['Memory management', 'Context engine', 'Decides which parts of your project a prompt needs, fits them to a budget and lists what it left out.'],
  ['Long-term storage', 'Creative memory', 'Turns your feedback into proposed preferences. Nothing is remembered until you approve it.'],
  ['Device drivers', 'Provider gateway', 'OpenAI, Gemini and FLUX behind one contract. Settings a model does not support are refused, not ignored.'],
  ['Scheduler', 'Router and job queue', 'Ranks models on price, your own timings and your own ratings. Jobs survive a restart without being paid for twice.'],
  ['File system', 'Assets and lineage', 'Every image keeps its prompt, context, model, settings and ancestry, and can be exported as JSON.'],
  ['Permissions', 'Budgets and approvals', 'Hard project budgets, a price limit above which you are asked, and scoped tokens for agents.'],
  ['System calls', 'API, MCP, CLI, SDK', 'Studio, scripts and AI agents use the same services and obey the same limits.'],
];

const NEXT = ['Infinite canvas', 'Visual workflows', 'Creative Director and agents', 'Storyboards', 'Video and audio', 'Image quality evaluation'];

export default function Home() {
  return (
    <main>
      <section className="relative flex min-h-svh flex-col">
        <SuspendedCrystal className="absolute inset-x-0 top-0 h-[64svh] md:h-full" />
        <div aria-hidden className="absolute inset-x-0 bottom-0 h-[52%] bg-linear-to-t from-ink from-70% to-transparent md:hidden" />
        <div aria-hidden className="absolute inset-y-0 left-0 hidden w-3/5 bg-linear-to-r from-ink/85 via-ink/45 to-transparent md:block" />
        <header className="relative flex items-center justify-between px-5 py-5 md:px-12">
          <Link href="/" className="text-lg" aria-label="LUMENOS home"><Wordmark /></Link>
          <nav className="flex items-center gap-1 text-[15px]">
            <a href="#system" className="btn btn-quiet max-sm:hidden !text-bone">The system</a>
            <Link href="/login" className="btn btn-quiet !text-bone">Sign in</Link>
          </nav>
        </header>
        {/* On wide screens the light passes between the headline and the text. */}
        <div className="relative flex grow flex-col gap-y-6 px-5 pb-10 max-md:justify-end md:justify-between md:px-12 md:pt-[9svh] md:pb-14">
          <h1 className="wide max-w-[10em] text-[clamp(2.1rem,3.9vw,4.25rem)] leading-[1.02] font-medium tracking-[-0.025em]">
            The operating system for creative intelligence
          </h1>
          <div className="max-w-[33rem]">
            <p className="text-[17px] leading-relaxed">
              An image generator answers one prompt and forgets it. LUMENOS holds the brief, the brand, the characters and every
              decision you made, and gives each model exactly the part it needs.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link href="/studio" className="btn btn-main px-5 py-2.5">Open the studio</Link>
              <a href="#compiled" className="btn border-bone/40 bg-ink/50 px-5 py-2.5">See what a model receives</a>
            </div>
          </div>
        </div>
      </section>

      <section id="compiled" className="mx-auto max-w-[1360px] px-5 py-20 md:px-12 md:py-28">
        <h2 className="wide max-w-3xl text-3xl leading-tight font-medium tracking-[-0.015em] md:text-[2.6rem]">You write one line. The model receives a briefing.</h2>
        <p className="mt-4 max-w-2xl text-lg text-ash">
          This is the engine’s own output for the example project, not a mock-up. Amber is what you typed. Blue is what LUMENOS assembled from the project.
        </p>
        <div className="mt-12 grid gap-10 lg:grid-cols-[1fr_1.35fr] lg:gap-16">
          <div>
            <p className="border-l-2 border-amber pl-5 text-xl leading-snug text-amber">{example.prompt}</p>
            <h3 className="mt-10 font-semibold">Settled along the way</h3>
            {example.conflicts.map((c) => (
              <p key={c.about} className="mt-2 text-ash">
                {c.left_title === 'Your prompt' ? c.right_title : c.left_title} says “{c.left_title === 'Your prompt' ? c.right_text : c.left_text}” Your prompt asks for {c.about}, so your prompt wins and the clash is shown to you.
              </p>
            ))}
            <h3 className="mt-8 font-semibold">Left out</h3>
            <ul className="mt-2 space-y-1.5 text-ash">
              {example.excluded.map((e) => <li key={e.title}>{e.title}: not relevant to this prompt</li>)}
            </ul>
          </div>
          <div className="border-l-2 border-ice pl-5 md:pl-7">
            {example.final_prompt.split('\n').filter(Boolean).map((line, n) => {
              if (n === 0) return <p key={n} className="text-amber">{line}</p>;
              const [head, ...rest] = line.replace(/^- /, '').split(': ');
              return line.startsWith('- ')
                ? <p key={n} className="mt-3 leading-relaxed"><span className="text-ice">{head}.</span> {rest.join(': ')}</p>
                : <p key={n} className="mt-5 text-ash">{line}</p>;
            })}
          </div>
        </div>
      </section>

      <section id="system" className="border-t border-line bg-panel">
        <div className="mx-auto max-w-[1360px] px-5 py-20 md:px-12 md:py-28">
          <h2 className="wide max-w-3xl text-3xl leading-tight font-medium tracking-[-0.015em] md:text-[2.6rem]">Why we call it an operating system</h2>
          <p className="mt-4 max-w-2xl text-lg text-ash">Models are interchangeable devices. What lasts is the layer above them, and it has the same jobs an operating system has.</p>
          <dl className="mt-12">
            {LAYERS.map(([os, name, text]) => (
              <div key={os} className="grid gap-x-8 gap-y-1 border-t border-line py-5 md:grid-cols-[13rem_16rem_1fr] md:items-baseline">
                <dt className="text-ash">{os}</dt>
                <dd className="wide text-xl font-medium">{name}</dd>
                <dd className="max-w-2xl text-ash">{text}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className="mx-auto grid max-w-[1360px] gap-10 px-5 py-20 md:grid-cols-2 md:gap-16 md:px-12 md:py-28">
        <div>
          <h2 className="wide text-3xl leading-tight font-medium tracking-[-0.015em]">What is not here yet</h2>
          <p className="mt-4 max-w-lg text-lg text-ash">Version 0.1 covers still images. These parts are planned but not built, so the studio does not show them.</p>
          <ul className="mt-6 grid gap-x-8 gap-y-2 sm:grid-cols-2">{NEXT.map((n) => <li key={n}>{n}</li>)}</ul>
        </div>
        <div className="md:justify-self-end">
          <h2 className="wide text-3xl leading-tight font-medium tracking-[-0.015em]">Run it yourself</h2>
          <p className="mt-4 max-w-lg text-lg text-ash">Open source under Apache 2.0. It runs on a laptop with 8 GB of memory, with your own provider keys, encrypted on your machine.</p>
          <Link href="/studio" className="btn btn-main mt-6 px-5 py-2.5">Open the studio</Link>
        </div>
      </section>
      <footer className="flex items-end justify-between border-t border-line px-5 pb-8 md:px-12">
        <div className="-mt-px"><Mark size={84} cord={26} /></div>
        <p className="text-sm text-ash">LUMENOS 0.1</p>
      </footer>
    </main>
  );
}
