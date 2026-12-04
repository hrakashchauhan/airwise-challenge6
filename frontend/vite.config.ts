import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  // Android packages the build in a file:// WebView; use relative asset URLs there.
  base: process.env.VITE_ANDROID_BUILD === 'true' ? './' : '/',
  plugins: [react()],
  optimizeDeps: {
    // MapLibre's separately bundled worker must stay outside the dependency
    // optimizer so `?worker&url` resolves to its real file in dev and preview.
    exclude: ['maplibre-gl'],
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/@supabase')) {
            return 'vendor-supabase';
          }
          if (id.includes('node_modules/react') || id.includes('node_modules/scheduler')) {
            return 'vendor-react';
          }
          return undefined;
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test-setup.ts',
  },
});
