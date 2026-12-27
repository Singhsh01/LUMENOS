'use client';

import { useEffect, useRef, useState } from 'react';
import { mountCrystal, type Crystal } from '@/lib/crystal';

/** Full-bleed hero. The still picture is always underneath, so reduced motion and missing WebGL both look finished. */
export function SuspendedCrystal({ className = '' }: { className?: string }) {
  const holder = useRef<HTMLDivElement>(null);
  const [live, setLive] = useState(false);

  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    // A fresh canvas per mount: a WebGL context that was released cannot be used again.
    const canvas = document.createElement('canvas');
    canvas.className = 'absolute inset-0 size-full';
    holder.current!.append(canvas);
    let crystal: Crystal | undefined, gone = false;
    mountCrystal(canvas, { plate: '/hero/plate.webp', crystal: '/hero/crystal.webp' }, () => !gone && setLive(true))
      .then((c) => {
        if (gone) return c.destroy();
        crystal = c;
        Object.assign(canvas, { crystal: c }); // lets the screenshot run stop the clock at a chosen moment
      })
      .catch((error) => { console.warn('Showing the still picture instead:', error); canvas.remove(); });
    return () => { gone = true; crystal?.destroy(); canvas.remove(); };
  }, []);

  return (
    <div className={`overflow-hidden bg-ink ${className}`} role="img"
      aria-label="A crystal hangs on cables in a round concrete hall under an open skylight. A stream of amber sparks runs into it from the left and leaves on the right as arcs of blue light.">
      <img src="/hero/poster.webp" alt="" className="absolute inset-0 size-full object-cover object-[77.3%_50%] landscape:object-[74%_50%]" />
      <div ref={holder} className={`absolute inset-0 transition-opacity duration-700 ${live ? 'opacity-100' : 'opacity-0'}`} />
    </div>
  );
}
