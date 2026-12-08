import { defineConfig } from 'astro/config';
import tailwind from '@astrojs/tailwind';

export default defineConfig({
  site: 'https://clippia.suevich.com',
  output: 'static',
  integrations: [tailwind()],
  trailingSlash: 'always',
  build: {
    assets: 'assets',
  },
});