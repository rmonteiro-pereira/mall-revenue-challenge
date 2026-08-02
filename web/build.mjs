// Constrói o SPA uma entrada por vez.
//
// Por quê: o entregável tem que abrir com duplo clique, por `file://`, sem
// servidor — e o Chrome bloqueia qualquer sub-recurso de um documento `file://`
// ("blocked by CORS policy ... origin 'null'"). A saída de cada página precisa,
// então, caber dentro do próprio HTML. Isso só é possível se cada página for um
// único chunk, e o Rollup extrai um chunk compartilhado assim que um módulo
// (aqui, o React) é alcançável por duas entradas. Um passe por entrada resolve
// pela raiz; o plugin `inlinar-no-html` em vite.config.ts costura o resultado.
//
// O custo é o React sair duplicado em disco, uma cópia por página. É barato e é
// deliberado: o alternativo é a tela preta que isto conserta.

import { spawnSync } from 'node:child_process'
import { existsSync, readdirSync, rmSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const aqui = dirname(fileURLToPath(import.meta.url))
const dist = resolve(aqui, 'dist')
const vite = resolve(aqui, 'node_modules/vite/bin/vite.js')

if (!existsSync(vite)) {
  console.error(`vite não encontrado em ${vite} — rode "npm ci" primeiro.`)
  process.exit(1)
}

// Uma limpeza só, aqui: cada passe roda com emptyOutDir:false para não apagar
// o que o passe anterior escreveu.
//
// Esvazia o dist/ em vez de removê-lo. No Windows, apagar a própria pasta falha
// com EPERM/EBUSY se qualquer processo estiver com ela aberta (um servidor de
// preview, o Explorer); o conteúdo sai do mesmo jeito e o build não trava por
// causa de uma janela esquecida aberta.
if (existsSync(dist)) {
  for (const item of readdirSync(dist)) {
    rmSync(resolve(dist, item), { recursive: true, force: true })
  }
}

for (const entrada of ['index', 'painel', 'operacao']) {
  console.log(`\n--- vite build (ENTRADA=${entrada}) ---`)
  const passe = spawnSync(process.execPath, [vite, 'build'], {
    cwd: aqui,
    stdio: 'inherit',
    env: { ...process.env, ENTRADA: entrada },
  })
  if (passe.status !== 0) {
    console.error(`build falhou na entrada "${entrada}".`)
    process.exit(passe.status ?? 1)
  }
}
