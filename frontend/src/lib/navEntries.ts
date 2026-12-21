import type { IconName } from './components/ui/iconRegistry';

export interface NavGroup {
  label: string;
  items: { href: string; label: string; icon: IconName }[];
}

export const NAV: NavGroup[] = [
  {
    label: 'Audio',
    items: [
      { href: '/library', label: 'Library', icon: 'library' },
      { href: '/collections', label: 'Collections', icon: 'folder-open' },
      { href: '/speakers', label: 'Speakers', icon: 'users' },
      { href: '/search', label: 'Search', icon: 'search' },
    ],
  },
  {
    label: 'Work',
    items: [
      { href: '/jobs', label: 'Jobs', icon: 'list-checks' },
      { href: '/review', label: 'Review', icon: 'clipboard-check' },
      { href: '/exports', label: 'Exports', icon: 'download' },
    ],
  },
  {
    label: 'System',
    items: [
      { href: '/models', label: 'Models', icon: 'cpu' },
      { href: '/settings', label: 'Settings', icon: 'settings' },
    ],
  },
];

/** The nav entry a path belongs to; a recording is part of the library. */
export function currentEntry(pathname: string): string {
  const path = pathname.startsWith('/r/') ? '/library' : pathname;
  return (
    NAV.flatMap((g) => g.items).find((i) => path === i.href || path.startsWith(`${i.href}/`))
      ?.href ?? ''
  );
}
