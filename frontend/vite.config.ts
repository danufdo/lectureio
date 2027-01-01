import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: false,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        // Keep multipart uploads and file downloads unmodified.
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq) => {
            // Disable compressed proxy responses for reliable progress / downloads.
            proxyReq.setHeader('Accept-Encoding', 'identity');
          });
        },
      },
    },
  },
  preview: {
    port: 4173,
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    globals: true,
    css: false,
    restoreMocks: true,
  },
});
