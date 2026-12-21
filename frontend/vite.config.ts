import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vitest/config';

const api = { target: 'http://backend:8080', changeOrigin: true };

export default defineConfig({
  // SvelteKit 3 takes its options here; svelte.config.js is gone.
  // https://svelte.dev/docs/kit/migrating-to-sveltekit-3
  plugins: [
    tailwindcss(),
    sveltekit({
      preprocess: vitePreprocess(),
      // Writes build/, which the production image serves.
      adapter: adapter({ fallback: 'index.html' }),
    }),
  ],
  // Component tests mount in jsdom and need Svelte's browser build.
  // https://svelte.dev/docs/svelte/testing
  resolve: process.env.VITEST ? { conditions: ['browser'] } : {},
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': api,
      '/v1': api,
      '/health': api,
      '/docs': api,
      '/redoc': api,
      '/openapi.json': api,
    },
  },
});
