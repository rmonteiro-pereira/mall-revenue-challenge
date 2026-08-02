import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import Operacao from './Operacao'
/* A folha do painel narrativo entra primeiro: dela vêm as variáveis dos dois temas, a
 * rampa ordinal e as classes de eixo, grade e dica. `operacao.css` só acrescenta o
 * layout de dashboard por cima — mesma paleta, cromo diferente. */
import '../painel/painel.css'
import './operacao.css'

createRoot(document.getElementById('raiz')!).render(
  <StrictMode>
    <Operacao />
  </StrictMode>,
)
