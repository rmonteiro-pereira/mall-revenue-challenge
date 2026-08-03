# Power BI

O projeto Power BI existente foi preservado em `powerbi/` sem regeneração durante a migração.
Ele continua sendo a entrega visual principal e será redesenhado em uma etapa acompanhada.

A referência visual dessa próxima etapa é a visão executiva fornecida para o projeto: navegação
azul-marinho, destaques teal, KPIs superiores, série mensal, ranking por loja, sazonalidade,
simulador e assistente preditivo.

Nesta migração, `shopping powerbi` verifica:

- presença do projeto `.pbip`;
- leitura de todos os JSONs;
- finais de linha CRLF nos arquivos TMDL.

O pipeline, a API e a aplicação web não escrevem em `powerbi/`.

