
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// /desk and /room use a separate private entry point.
function privateEntry() {
  const rewrite = (req, _res, next) => {
    if (/^\/(desk|room)(\/|\?|$)/.test(req.url)) {
      req.url = '/private.html';
    }
    next();
  };

  return {
    name: 'private-entry',

    configureServer: (server) => {
      server.middlewares.use(rewrite);
    },

    configurePreviewServer: (server) => {
      server.middlewares.use(rewrite);
    },

    transformIndexHtml: {
      order: 'post',
      handler: (html, ctx) =>
        ctx.bundle && ctx.filename.endsWith('private.html')
          ? html.replace(
              '<meta charset="utf-8" />',
              `<meta charset="utf-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; font-src 'self' data:; connect-src 'self' https:; object-src 'none'; base-uri 'none'; form-action 'self'" />`
            )
          : html,
    },
  };
}

const API_TARGET = 'https://api.controlledmotives.com';

export default defineConfig({
  plugins: [react(), privateEntry()],

  base: '/',

    build: {
      rollupOptions: {
        input: {
          main: 'index.html',
          private: 'private.html',
        },
        output: {
          entryFileNames: 'assets/[name]-[hash].js',
          chunkFileNames: 'assets/[name]-[hash].js',
          assetFileNames: 'assets/[name]-[hash][extname]',
        },
      },
    },

  server: {
    proxy: {
      '^/api/.*': {
        target: API_TARGET,
        changeOrigin: true,
        secure: true,
      },

      '^/auth/.*': {
        target: API_TARGET,
        changeOrigin: true,
        secure: true,
      },

      '/itunes-search': {
        target: API_TARGET,
        changeOrigin: true,
        secure: true,
        rewrite: (path) =>
          path.replace(/^\/itunes-search/, '/api/itunes-search'),
      },

      '/genius-search': {
        target: API_TARGET,
        changeOrigin: true,
        secure: true,
        rewrite: (path) =>
          path.replace(/^\/genius-search/, '/api/genius-search'),
      },
    },
  },
});
