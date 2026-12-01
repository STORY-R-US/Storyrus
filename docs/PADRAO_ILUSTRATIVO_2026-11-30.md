# Padrão ilustrativo aprovado em 30/11/2026

Estado: lote aprovado e integração autorizada em 01/12/2026. Publicação via GitHub
oficial após validação do Catálogo e do Estúdio.

Novos livros do Estúdio recebem `illustrative-2026-11-30` na ficha. A direção
chega à preparação dos textos, geração integrada de capa e páginas, revisão e
cena de leitura. Livros já existentes não recebem migração automática; seus
pacotes editoriais, desenhos congelados, títulos e pedidos permanecem intactos.

- Cenários acolhedores, ricos em elementos relevantes ao tema, inclusive interiores.
- Realista com pessoas reconhecíveis e tratamento ilustrativo leve; um personagem
  3D fofo quando pertinente. Cartoon suave no acabamento Amor de Bisavó.
- Nome da criança em maiúsculas, primeiro quando não estiver no título. O título
  completo é preservado e o nome não é repetido quando já estiver presente.
- Letras de capa arredondadas e azul-marinho, seguindo Meu Pai, Meu Herói.
- Sem logo. Mesmas cenas, roupas, personagens e elementos entre idiomas.
- Livro aberto com duas páginas quadradas; leitura externa fotográfica com a
  capa correta impressa, inclusive para Cartoon.

Os 29 educativos (119–147) foram apresentados e aprovados: 522 imagens, com
capa, livro aberto e leitura em Realista/Cartoon e PT/EN/ES. A exportação WebP
é sem perdas, conferida pixel a pixel contra os PNGs revisados. A auditoria
`catalog-illustrative-20261201.json` registra títulos completos e hashes.

Novos modelos usam a versão 8 e referências com data 20261201. A versão 7,
seus arquivos e todos os modelos anteriores permanecem intactos para livros
e pedidos já existentes. Apenas os 58 modelos educativos recebem novas artes.
As URLs públicas usam `educational-illustrative-20261201` para evitar cache
das imagens anteriores; a ordem, os IDs e as categorias continuam iguais.

O teste de personalização verifica que o nome em maiúsculas não substitui as
traduções EN/ES pelo título PT. Os testes de navegador percorrem os 29 livros
em ambos os estilos e três idiomas a 390 e 1440 pixels, incluindo a entrada
no Estúdio e suas três referências. Geração e pagamentos usam provedores
simulados nos testes, sem criar pedidos ou cobranças reais.

Validação local: 580 testes de direção, geração integrada, cenários e modelos;
187 testes do fluxo do Estúdio. Após o ajuste final de preservação dos prompts
antigos, 57 testes diretamente afetados passaram novamente. Os provedores são
simulados nesses testes; as artes de demonstração são verificadas separadamente.
