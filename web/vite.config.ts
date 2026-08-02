import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'

const aqui = fileURLToPath(new URL('.', import.meta.url))

// TRÊS entradas, três telas independentes. `index.html` é a demo do agente;
// `painel.html` é o painel narrativo da análise; `operacao.html` é a tela
// descritiva com filtro cruzado e o pipeline à mostra. Separá-las é deliberado:
// são públicos e ritmos diferentes, e um erro numa não pode apagar a outra.
//
// Mas elas são construídas UMA POR PASSE (`node build.mjs`), não juntas: o
// Rollup só extrai um chunk compartilhado quando um módulo é alcançável por
// duas entradas. Com uma entrada por passe, cada página sai como um único chunk
// — que é a condição para costurar tudo dentro do HTML.
const ENTRADAS = {
  index: 'index.html',
  painel: 'painel.html',
  operacao: 'operacao.html',
} as const

type Entrada = keyof typeof ENTRADAS

/**
 * Costura JS e CSS dentro do HTML.
 *
 * O motivo é concreto e foi medido: o Chrome bloqueia qualquer sub-recurso de um
 * documento `file://` — o erro literal é `has been blocked by CORS policy:
 * Cross origin requests are only supported for protocol schemes: chrome,
 * chrome-extension, chrome-untrusted, data, http, https, isolated-app`. Um
 * `<script type="module" src="./assets/…">` some, e quem abre o entregável com
 * duplo clique vê tela preta. Script e style INLINE não são buscados, então não
 * passam por CORS: a página renderiza igual por `file://` e por HTTP.
 *
 * Os arquivos em `dist/assets/` continuam sendo emitidos de propósito — o
 * FastAPI monta `/assets` a partir deles e o CI confere que a pasta existe. O
 * HTML é que deixa de depender deles.
 */
function inlinarNoHtml(): Plugin {
  const escaparScript = (js: string) => js.replace(/<\/script/gi, '<\\/script')

  return {
    name: 'inlinar-no-html',
    enforce: 'post',
    apply: 'build',
    generateBundle(_opcoes, pacote) {
      // `base: './'` faz os src virem como `./assets/x.js`; a chave no pacote é
      // `assets/x.js`.
      const chaveDe = (caminho: string) => caminho.replace(/^\.?\//, '')

      for (const saida of Object.values(pacote)) {
        if (saida.type !== 'asset' || !saida.fileName.endsWith('.html')) continue

        let html = String(saida.source)

        // modulepreload/preload apontam para arquivos que ninguém mais vai
        // buscar, e por `file://` viram erro de console. Fora.
        html = html.replace(
          /\s*<link\b[^>]*\brel=["'](?:modulepreload|preload)["'][^>]*>/gi,
          '',
        )

        html = html.replace(
          /<script\b[^>]*\bsrc=["']([^"']+)["'][^>]*><\/script>/gi,
          (tag, src: string) => {
            const pedaco = pacote[chaveDe(src)]
            if (!pedaco || pedaco.type !== 'chunk') return tag
            // Se o chunk ainda importa outro chunk, inlinar não resolve nada: o
            // import seria resolvido contra o documento e cairia no mesmo CORS.
            // Melhor quebrar o build agora do que entregar uma tela preta.
            if (pedaco.imports.length > 0) {
              this.error(
                `${saida.fileName}: o chunk ${pedaco.fileName} ainda importa ` +
                  `[${pedaco.imports.join(', ')}]. Inlinar não sobrevive a isso ` +
                  `por file://. Construa uma entrada por passe (node build.mjs).`,
              )
            }
            return `<script type="module">\n${escaparScript(pedaco.code)}</script>`
          },
        )

        html = html.replace(
          /<link\b[^>]*\brel=["']stylesheet["'][^>]*\bhref=["']([^"']+)["'][^>]*>/gi,
          (tag, href: string) => {
            const folha = pacote[chaveDe(href)]
            if (!folha || folha.type !== 'asset') return tag
            const css = String(folha.source)
            if (/<\/style/i.test(css)) {
              this.error(`${folha.fileName} contém "</style>" e não pode ser inlinado.`)
            }
            return `<style>\n${css}</style>`
          },
        )

        // Rede zero é parte do argumento da entrega, então é verificado aqui e
        // não só na revisão: nada de src/href sobrando para fora do documento.
        const externo = html.match(
          /<(?:script|link|img|iframe)\b[^>]*\b(?:src|href)=["'](?!#|data:)[^"']+["'][^>]*>/gi,
        )
        if (externo) {
          this.error(
            `${saida.fileName} ainda referencia recurso externo: ${externo.join(' | ')}`,
          )
        }

        saida.source = html
      }
    },
  }
}

// Nada de CDN e nada de fonte remota: a demo roda offline e isso é parte do
// argumento. Todo asset entra no bundle.
export default defineConfig(({ command }) => {
  const pedida = process.env.ENTRADA as Entrada | undefined

  if (command === 'build' && (!pedida || !(pedida in ENTRADAS))) {
    throw new Error(
      `ENTRADA precisa ser uma de: ${Object.keys(ENTRADAS).join(', ')}. ` +
        'O build passa uma entrada por ' +
        'vez para que cada página vire um único chunk inlinável — use ' +
        '`npm run build` (que chama `node build.mjs`), não `vite build` cru.',
    )
  }

  return {
    plugins: [react(), inlinarNoHtml()],
    base: './',
    build: {
      outDir: 'dist',
      // build.mjs limpa o dist/ uma vez antes do primeiro passe; se cada passe
      // limpasse, o segundo apagaria o primeiro.
      emptyOutDir: false,
      rollupOptions: {
        input: pedida
          ? { [pedida]: resolve(aqui, ENTRADAS[pedida]) }
          : Object.fromEntries(
              Object.entries(ENTRADAS).map(([nome, arquivo]) => [
                nome,
                resolve(aqui, arquivo),
              ]),
            ),
      },
    },
    server: {
      // Só para `npm run dev`. Em produção é o FastAPI que serve tudo na 8000.
      proxy: {
        '/api': 'http://127.0.0.1:8000',
      },
    },
  }
})
