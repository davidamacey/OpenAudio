import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

const sidebars: SidebarsConfig = {
  docsSidebar: [
    {
      type: 'category',
      label: 'Getting Started',
      items: [
        'getting-started/introduction',
        'getting-started/quick-start',
        'getting-started/first-recording',
      ],
    },
    {
      type: 'category',
      label: 'Installation',
      items: [
        'installation/requirements',
        'installation/install',
        'installation/gpu-cards',
        'installation/download-models',
        'installation/without-a-gpu',
        'installation/security',
      ],
    },
    {
      type: 'category',
      label: 'User Guide',
      items: [
        'user-guide/library',
        'user-guide/adding-audio',
        'user-guide/workbench',
        'user-guide/cleaning',
        'user-guide/extract',
        'user-guide/editing',
        'user-guide/analysis',
        'user-guide/transcription',
        'user-guide/search',
        'user-guide/clips-and-duplicates',
        'user-guide/ask',
        'user-guide/labelling',
        'user-guide/import-export',
        'user-guide/speakers',
        'user-guide/collections',
        'user-guide/jobs',
        'user-guide/verify',
      ],
    },
    {type: 'category', label: 'Integrations', items: ['integrations/open-webui']},
    {
      type: 'category',
      label: 'API Reference',
      items: ['api-reference/overview', 'api-reference/routes'],
    },
    {
      type: 'category',
      label: 'Configuration',
      items: ['configuration/environment-variables', 'configuration/app-settings'],
    },
    {
      type: 'category',
      label: 'Operations',
      items: [
        'operations/commands',
        'operations/update',
        'operations/backup-restore',
        'operations/uninstall',
        'operations/second-instance',
        'operations/troubleshooting',
      ],
    },
    {type: 'category', label: 'Models', items: ['models/overview']},
    {type: 'category', label: 'Architecture', items: ['architecture/overview']},
    {
      type: 'category',
      label: 'Developer Guide',
      items: [
        'developer-guide/development',
        'developer-guide/testing',
        'developer-guide/api-types',
        'developer-guide/releasing',
        'developer-guide/contributing',
      ],
    },
    'faq',
    'about',
  ],
};

export default sidebars;
