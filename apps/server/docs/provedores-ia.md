# Provedores de IA

Quais serviços de IA o DocFlow usa, por que foram escolhidos e como o código fica
independente deles. Leia antes de trocar de provedor, ajustar modelos ou mexer na
transcrição e na geração de documentos.

## Como a IA entra no fluxo

A IA em nuvem aparece em duas etapas, cada uma atrás de uma interface no backend:

```mermaid
flowchart LR
  V["Vídeo no Silo"] --> F["FFmpeg extrai o áudio<br/>FLAC mono 16 kHz"]
  F --> TP["TranscriptionProvider"]
  TP --> DG["Deepgram"]
  TP -.-> FT["Fake (testes)"]
  DG --> T["Transcrição<br/>com falantes"]
  T --> LP["LLMProvider"]
  LP --> GM["Gemini"]
  LP -.-> FL["Fake (testes)"]
  GM --> D["Rascunho com campos,<br/>evidências e pendências"]
```

1. **Transcrição.** O worker extrai só o áudio do vídeo e o envia ao provedor, que
   devolve o texto com falantes, tempos e confiança por trecho.
2. **Geração.** O provedor de LLM lê a transcrição e preenche os campos do modelo de
   documento, citando o trecho que sustenta cada valor. Sem evidência, o campo fica
   pendente.

> [!NOTE]
> Quase todo o tamanho de um vídeo de reunião é imagem. Duas horas e meia de áudio
> mono a 16 kHz em FLAC ficam em torno de 100 MB, então um vídeo de 10 GB nunca
> esbarra no limite de 2 GB por requisição do Deepgram. O vídeo original não sai do
> nosso armazenamento.

## O que está em uso

| Etapa | Provedor | Configuração padrão |
| :--- | :--- | :--- |
| Transcrição | Deepgram | modelo `nova-3`, `pt-BR`, diarização e *smart format* |
| Geração e revisão de documentos | Google Gemini | modelo `gemini-3.5-flash-lite`, saída estruturada validada com Pydantic |
| Testes e desenvolvimento offline | `FakeTranscriptionProvider` e `FakeLLMProvider` | respostas determinísticas, sem rede nem custo |

O provedor e o modelo são escolhidos por variáveis de ambiente (veja
[Trocar de provedor](#trocar-de-provedor)).

## Por que esses provedores

A escolha foi feita comparando os provedores com os requisitos do MVP. Preços e
prazos abaixo são as referências da época da decisão — confira os valores atuais
antes de usá-los em orçamento.

### Transcrição

Requisitos: português do Brasil, separação de falantes, tempos de início e fim, e
confiança por trecho.

| Critério | Deepgram (escolhido) | AssemblyAI (reserva) | Google Cloud STT v2 | Whisper (OpenAI/Groq) |
| :--- | :--- | :--- | :--- | :--- |
| Português + falantes | Excelente, com diarização nativa | Excelente, bom em reuniões com ruído | Muito boa, configuração mais complexa | Boa transcrição, **sem diarização** |
| Tempo para 2h30 | 1 a 2 min | 2 a 4 min | 3 a 6 min | 2 a 5 min, com o áudio fatiado |
| Custo por reunião de 2h30 | ~US$ 0,80 | ~US$ 0,92 | ~US$ 2,40 | Descartado |
| Limite por arquivo | 2 GB | 5 GB | Ilimitado via bucket | 25 a 100 MB |
| Privacidade | DPA, SOC 2, opção de não usar dados em treino | DPA, SOC 2, não treina com dados da API | Contrato LGPD do Google Cloud | Não treina via API |
| Região dos dados | EUA ou UE | EUA ou UE | **Brasil** (São Paulo), EUA ou UE | EUA ou UE |

> [!TIP]
> Se uma instituição exigir em contrato que o áudio não saia do Brasil, o Google
> Cloud STT v2 na região `southamerica-east1` atende — basta implementar o adaptador.

### Geração de documentos

Requisitos: ler a transcrição inteira de uma reunião de 2h30 (cerca de 40 mil tokens),
extrair os campos sem inventar dados, citar a evidência e devolver JSON validado.

| Critério | Gemini (escolhido) | OpenAI `gpt-4o-mini` (reserva) | Anthropic Claude |
| :--- | :--- | :--- | :--- |
| Contexto | 1 milhão de tokens | 128 mil tokens | 200 mil tokens |
| Saída estruturada | Nativa, com schema derivado do Pydantic | Nativa (*Structured Outputs*) | Via *tool use*, exige validação extra |
| Custo por documento | ~US$ 0,02 a 0,04 | ~US$ 0,02 a 0,05 | ~US$ 0,08 a 0,30 |
| Privacidade | Na modalidade paga, não treina com os dados | Não treina por padrão | Não treina por padrão |
| Região dos dados | Global, EUA ou **Brasil** (Vertex AI) | EUA ou UE | EUA ou UE |

## As interfaces

O domínio conhece só os protocolos internos e nunca importa o SDK de um fornecedor:

```python
class LLMProvider(Protocol):
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_content: str,
        response_model: type[T],
        temperature: float = 0.1,
    ) -> LLMGenerationResult[T]: ...
```

- **`LLMGenerationResult[T]`** traz a saída já validada pelo Pydantic, o provedor e o
  modelo usados, os tokens de entrada e saída (somando as tentativas de correção) e o
  número de tentativas.
- O **adaptador Gemini** aplica timeout e limite de tokens de saída. Uma resposta
  inválida é reenviada com o erro de validação, até o máximo configurado. O schema
  enviado ao Gemini omite `additionalProperties`, que a API não aceita; a validação
  estrita continua sendo feita localmente.
- **`TranscriptionResult`** traz o texto, a duração, os falantes com nomes neutros
  (*Falante 1*, *Falante 2*…) e os trechos com tempos em milissegundos, falante e
  confiança entre 0 e 1.
- O **adaptador Deepgram** usa a API REST com utterances, envia o arquivo em streaming
  e recusa áudio acima de 2 GB. O Deepgram descobre sozinho quantos falantes há: o
  parâmetro `expected_speakers` do contrato é só uma dica e não é repassado. Limites de
  taxa viram `TranscriptionRateLimitError`, com o `Retry-After` quando houver, para o
  worker tentar de novo.

## Trocar de provedor

As variáveis ficam no Infisical e também são aceitas com o prefixo `DOCFLOW_`:

| Variável | Padrão | Valores |
| :--- | :--- | :--- |
| `TRANSCRIPTION_PROVIDER` | `deepgram` | `deepgram`, `fake` |
| `LLM_PROVIDER` | `gemini` | `gemini`, `fake` |
| `DEEPGRAM_API_KEY` | — | chave do Deepgram |
| `GEMINI_API_KEY` | — | chave do Gemini |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | qualquer modelo Gemini com saída estruturada |
| `LLM_TIMEOUT_SECONDS` | `120` | timeout por chamada |
| `LLM_MAX_RETRIES` | `2` | tentativas para corrigir JSON inválido |
| `LLM_MAX_OUTPUT_TOKENS` | `4096` | limite de custo por resposta |

Para trocar entre provedores já implementados:

1. Ajuste as variáveis e a chave de API no Infisical.
2. Recrie os contêineres que chamam a IA — o worker da fila `ai` (transcrição e
   geração) e a API (regeneração de seção e revisão automática):

   ```bash
   cd infra/apps
   terraform apply \
     -replace=module.apps_env.module.server.docker_container.worker_ai \
     -replace=module.apps_env.module.server.docker_container.api
   ```

> [!IMPORTANT]
> Um `terraform apply` simples não basta: o `env` desses contêineres está em
> `ignore_changes`, então as variáveis novas só entram com `-replace`.

Casos de uso, banco e telas não mudam. AssemblyAI, Google STT e OpenAI são reservas
planejadas: ainda não têm adaptador, que precisa ser implementado antes da troca.

## Consentimento da instituição

O processamento por IA só acontece se a instituição tiver dado consentimento. Um
administrador habilita ou revoga em `PATCH /api/v1/institutions/ai-processing-consent`,
e cada mudança vai para a auditoria. A geração e a regeneração de seções conferem o
consentimento antes de enviar qualquer conteúdo ao provedor.

## Referências

- Requisitos e regras: RF-20, RN-05, RN-08
