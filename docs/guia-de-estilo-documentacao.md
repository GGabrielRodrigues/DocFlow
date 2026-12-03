# Como escrever documentação

A documentação do DocFlow é lida em dois lugares: no GitHub, ao lado do código, e no
hub de documentação, que publica os mesmos arquivos. Este guia é o padrão para que os
documentos funcionem bem nos dois — vale para pessoas e para agentes de IA.

## Estrutura de um documento

Todo documento começa com um título e uma abertura curta:

```markdown
# Upload de mídias grandes

Como o DocFlow recebe vídeos de até 10 GB sem que eles passem pela API. Leia antes de
mexer no módulo de mídia ou na configuração do Silo.
```

- **Título**: o assunto, como alguém o procuraria. Sem o caminho do arquivo, sem
  numeração e sem "Documento de…".
- **Abertura**: uma a três frases dizendo o que o documento cobre e quando lê-lo.
- **Seções** (`##`) com títulos curtos, só com a primeira letra maiúscula e sem
  numeração — "Como funciona", não "## 2. Como Funciona o Fluxo".
- Não use `---` para separar seções: os títulos já fazem isso.

## Escrita

- Escreva para quem vai usar o documento, não para quem revisou a entrega. Explique o
  que é e como funciona; o histórico de como chegou lá fica no Git.
- Prefira frases diretas e curtas. Um parágrafo, uma ideia.
- Use **negrito** só para o termo que o leitor precisa achar ao bater o olho — nunca
  para frases inteiras.
- Escreva em português (pt-BR). Status, perfis e telas aparecem como na interface:
  *Rascunho*, *Em validação*, *Administrador*. O nome técnico, quando importa, vem em
  código: `IN_VALIDATION`.
- Caminhos, comandos, variáveis, nomes de arquivo e de campos vão em `código`.

## Listas, tabelas e diagramas

- **Lista numerada** para passos em ordem; **lista com marcadores** para itens sem
  ordem.
- **Tabela** para comparar coisas pelos mesmos critérios. Se cada linha precisar de um
  parágrafo, use seções.
- **Diagramas** em Mermaid, dentro de um bloco ` ```mermaid `. Rótulos curtos; o texto
  em volta explica o que o diagrama mostra.

## Avisos

Use os alertas do GitHub, que aparecem formatados também no hub:

```markdown
> [!NOTE]
> Informação útil que não cabe no fluxo do texto.

> [!TIP]
> Um atalho ou boa prática.

> [!IMPORTANT]
> Algo que o leitor precisa saber para não errar.

> [!WARNING]
> Uma ação com risco: perda de dados, indisponibilidade, custo.
```

Use com parcimônia: um documento com cinco avisos não tem nenhum.

## Links

- Para outro documento, use o caminho relativo: `[Multi-tenancy](multi-tenancy.md)`.
- Para código e arquivos de configuração, também o caminho relativo
  (`[jobs.py](../src/docflow/tasks/jobs.py)`). O hub transforma esses links em links
  para o arquivo no GitHub.
- O texto do link diz para onde ele leva. Evite "clique aqui".

## Referências a issues e requisitos

IDs de issue (`FE-12`), requisito (`RF-05`) e regra de negócio (`RN-08`) não entram
no corpo do texto. Quando a rastreabilidade importar, coloque-os numa seção final:

```markdown
## Referências

- Requisitos: RF-05, RF-06, RNF-04
- Issues: BE-07, FE-09
```

A exceção são os documentos que **definem** os IDs — os [Requisitos](docflow_requisitos.md)
e o backlog —, em que eles são o próprio conteúdo.

## Manter atualizado

- Um documento descreve o sistema **como ele é**. Mudou o comportamento, atualize o
  documento no mesmo pull request.
- Antes de afirmar algo sobre o código — uma biblioteca, um limite, um nome — confira
  no código.
- Documento novo precisa entrar no menu do hub, no `nav` de
  [`infra/tools/mkdocs/mkdocs.yml`](../infra/tools/mkdocs/mkdocs.yml). Sem isso, o
  build avisa que ele ficou de fora.
