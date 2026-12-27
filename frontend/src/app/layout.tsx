import type { Metadata, Viewport } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: { default: 'LUMENOS, the creative intelligence operating system', template: '%s · LUMENOS' },
  description: 'Open-source infrastructure that gives every image model your brief, your brand, your characters and your past decisions.',
};
export const viewport: Viewport = { themeColor: '#0e1013' };

export default function Root({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
