import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// base './' porque o FastAPI serve o dist/ da raiz; caminho relativo faz o SPA
// funcionar igual servido de / ou aberto de um pacote de entrega.
//
// Nada de CDN e nada de fonte remota: a demo roda offline e isso é parte do
// argumento. Todo asset entra no bundle.
export default defineConfig({
  plugins: [react()],
  base: './',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    // Sem code splitting: um JS e um CSS. A tela é pequena, e um único arquivo
    // remove qualquer chance de um chunk não carregar na hora da apresentação.
    rollupOptions: {
      output: {
        manualChunks: undefined,
      },
    },
  },
  server: {
    // Só para `npm run dev`. Em produção é o FastAPI que serve tudo na 8000.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
