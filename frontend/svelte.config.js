import adapter from "@sveltejs/adapter-static";
import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";

/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess(),

  kit: {
    // Use static adapter for SPA mode - served by NGINX in production
    adapter: adapter({
      pages: "dist",
      assets: "dist",
      fallback: "index.html",
      precompress: false,
      strict: true,
    }),

    // SPA mode configuration
    prerender: {
      handleHttpError: "warn",
      handleMissingId: "warn",
    },

    // Alias configuration
    alias: {
      $lib: "./src/lib",
      $components: "./src/components",
    },
  },
};

export default config;
