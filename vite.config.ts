import { defineConfig } from 'vite';

export default defineConfig({
  // .ait 번들은 토스 WebView 안에서 file/상대 경로로 열리므로 상대 경로 자산을 쓴다.
  base: './',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    target: 'es2020',
    assetsDir: 'assets',
    modulePreload: false,
    rollupOptions: {
      input: 'index.html',
    },
  },
});
