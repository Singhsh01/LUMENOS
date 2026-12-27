/** The mark: the crystal on its line. It swings while work is running, so it doubles as the activity indicator. */
export function Mark({ size = 40, swinging = false, cord = 14 }: { size?: number; swinging?: boolean; cord?: number }) {
  const h = 34 + cord;
  return (
    <svg viewBox={`0 0 20 ${h}`} height={size} width={(size * 20) / h} aria-hidden className="overflow-visible">
      <g className={swinging ? 'swing' : ''} style={{ transformOrigin: '10px 0px' }}>
        <path d={`M10 0V${cord}`} stroke="currentColor" strokeWidth=".9" opacity=".55" />
        <g transform={`translate(0 ${cord})`} strokeLinejoin="round">
          <path d="M10 0 18 8.5V25L10 33.5 2 25V8.5Z" fill="var(--color-ink)" />
          <path d="M10 0 2 8.5V25L10 33.5 7.6 24.4V9.8Z" fill="var(--color-amber)" />
          <path d="M10 0 18 8.5V25L10 33.5 12.4 24.4V9.8Z" fill="var(--color-ice)" />
          <path d="M10 0 7.6 9.8V24.4L10 33.5 12.4 24.4V9.8Z" fill="var(--color-bone)" />
        </g>
      </g>
    </svg>
  );
}

export function Wordmark({ className = '' }: { className?: string }) {
  return <span className={`wide font-semibold tracking-[0.16em] ${className}`}>LUMENOS</span>;
}
