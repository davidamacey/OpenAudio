/**
 * Single site-identity module.
 *
 * Every project-specific value (name, repo, URLs, nav/footer links, sibling
 * cross-links, landing-page quick start) lives here so this whole docs-site/
 * directory stays a clone of the shared docs framework: a sibling project
 * edits ONLY this file, the data JSONs under `src/data/`, `docs/**`, and
 * `static/img/**`.
 *
 * Nothing here is client-only code (no browser APIs, no JSX) so it can be
 * imported by both `docusaurus.config.ts` (Node.js, build time) and React
 * components (browser, via `@site/site.config`).
 */

export type SiteLink = {label: string; to?: string; href?: string};
export type SiteLinkGroup = {title: string; items: SiteLink[]};

const githubRepo = 'https://github.com/davidamacey/OpenAudio';

export const siteConfig = {
  title: 'OpenAudio',
  tagline: 'Clean, extract, analyse and label audio on your own machine',
  favicon: 'img/favicon.svg',
  logo: 'img/logo.svg',

  // GitHub Pages deployment target.
  organizationName: new URL(githubRepo).pathname.split('/')[1],
  projectName: 'OpenAudio',
  url: 'https://davidamacey.github.io',
  baseUrl: '/OpenAudio/',

  githubRepo,
  editUrlBase: `${githubRepo}/tree/main/docs-site/`,

  license: 'AGPL-3.0-or-later',
  copyrightHolder: 'OpenAudio Contributors',

  // Hero walkthrough GIF. Set to null to hide it.
  heroDemo: null as {src: string; alt: string} | null,

  // Cross-links to sibling projects sharing this docs framework / product family.
  siblingProjects: [
    {
      label: 'OpenTranscribe',
      href: 'https://github.com/attevon-llc/OpenTranscribe',
      docs: 'https://docs.opentranscribe.app',
      description: 'Self-hosted transcription. OpenAudio can use it for words and timestamps.',
    },
    {
      label: 'OpenSpeakers',
      href: 'https://github.com/attevon-llc/OpenSpeakers',
      docs: 'https://attevon-llc.github.io/OpenSpeakers/',
      description: 'Self-hosted speech synthesis. OpenAudio shares its interface design.',
    },
    {
      label: 'OpenProcessor',
      href: 'https://github.com/davidamacey/OpenProcessor',
      docs: 'https://davidamacey.github.io/OpenProcessor/',
      description: 'Self-hosted visual AI.',
    },
  ],

  announcementBar: {
    id: 'no-auth-warning',
    content:
      'OpenAudio has <b>no user accounts</b>: keep it on a trusted network and never expose it ' +
      'to the public internet. ' +
      '<a href="/OpenAudio/docs/installation/security">Read the security notes</a>.',
    backgroundColor: '#2a1a1a',
    textColor: '#f5b5b5',
  },

  // Landing-page quick start (rendered by src/components/QuickStart).
  quickStart: {
    intro: 'Run the installer, start the stack, then open http://localhost:5473.',
    command:
      'curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/main/setup-openaudio.sh | bash\n' +
      'cd ~/openaudio\n' +
      './openaudio.sh start',
    guideLabel: 'Full quick-start guide',
    guidePath: '/docs/getting-started/quick-start',
  },

  // The "How it works" section's closing link.
  howItWorksMore: {
    prefix: 'Follow one recording through the app in',
    label: 'your first recording',
    to: '/docs/getting-started/first-recording',
  },

  navbar: {
    title: 'OpenAudio',
    items: [
      {to: '/docs/getting-started/introduction', position: 'left' as const, label: 'Docs'},
      {to: '/docs/user-guide/library', position: 'left' as const, label: 'User guide'},
      {to: '/docs/api-reference/overview', position: 'left' as const, label: 'API'},
      {to: '/docs/architecture/overview', position: 'left' as const, label: 'Architecture'},
      {href: githubRepo, position: 'right' as const, label: 'GitHub'},
    ],
  },

  footerLinkGroups: [
    {
      title: 'Documentation',
      items: [
        {label: 'Getting Started', to: '/docs/getting-started/introduction'},
        {label: 'User guide', to: '/docs/user-guide/library'},
        {label: 'Configuration', to: '/docs/configuration/environment-variables'},
        {label: 'Operations', to: '/docs/operations/commands'},
        {label: 'API Reference', to: '/docs/api-reference/overview'},
      ],
    },
    {
      title: 'Project',
      items: [
        {label: 'About and licences', to: '/docs/about'},
        {label: 'GitHub Issues', href: `${githubRepo}/issues`},
        {label: 'GitHub Repository', href: githubRepo},
      ],
    },
    {
      title: 'Related projects',
      items: [
        {label: 'OpenTranscribe', href: 'https://docs.opentranscribe.app'},
        {label: 'OpenSpeakers', href: 'https://attevon-llc.github.io/OpenSpeakers/'},
        {label: 'OpenProcessor', href: 'https://davidamacey.github.io/OpenProcessor/'},
      ],
    },
  ] satisfies SiteLinkGroup[],
};

export type SiteConfig = typeof siteConfig;
