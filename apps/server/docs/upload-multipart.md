# Upload de mídias grandes

Como o DocFlow recebe vídeos e áudios de até 10 GB sem que eles passem pela API: o
navegador envia o arquivo em partes, direto para o Silo. Leia antes de mexer no módulo
de mídia, nos limites de envio ou na configuração do armazenamento.

## Por que enviar em partes, direto ao armazenamento

- **A API não carrega o arquivo.** Ela troca só metadados em JSON e assina URLs
  temporárias; os bytes vão do navegador para o Silo.
- **O Cloudflare Tunnel limita cada requisição a 100 MB.** Acima disso, a borda
  responde `413 Payload Too Large`. Partes de 50 MB passam com folga.
- **Uma queda de conexão não perde o que já foi enviado.** Só as partes que faltam
  precisam ser reenviadas.

## Limites e parâmetros

| Parâmetro | Valor | Observação |
| :--- | :--- | :--- |
| Tamanho máximo | 10 GiB | Conferido no navegador e na API |
| Duração máxima | 2h30 (9.000 s) | Conferida no navegador, na API e pelo worker |
| Formatos | Vídeo: `mp4`, `mkv`, `mov`, `webm` · Áudio: `mp3`, `wav`, `m4a`, `flac`, `ogg` | Extensão e tipo MIME |
| Tamanho da parte | 50 MiB | No máximo 205 partes para 10 GB — bem abaixo do limite de 10.000 do S3 |
| Partes em paralelo | 3 | Usa a banda sem travar a aba |
| Novas tentativas por parte | 3, com espera de 1 s, 3 s e 9 s | Depois disso, o usuário pode retomar manualmente |
| Validade das URLs assinadas | 15 minutos | Novas URLs são pedidas conforme o envio avança |
| Validade da sessão de envio | 24 horas | Envios abandonados são descartados depois disso |

Os limites estão em [`domain/media.py`](../src/docflow/domain/media.py) (backend) e em
[`multipart-upload.ts`](../../web/src/modules/media/multipart-upload.ts) (frontend).

## Fluxo completo

```mermaid
sequenceDiagram
  autonumber
  participant W as Navegador
  participant A as API
  participant S as Silo
  participant K as Worker (fila io)

  W->>W: Confere tamanho, formato e duração
  W->>A: POST /media/uploads/init
  A->>A: Revalida limites e cota, cria a mídia (UPLOADING)
  A->>S: Inicia o upload multipart em media-raw
  A-->>W: media_id, tamanho da parte e total de partes

  loop Até enviar todas as partes, 3 por vez
    W->>A: POST /media/{id}/uploads/presign-parts
    A-->>W: URLs assinadas
    W->>S: PUT de cada parte
    S-->>W: ETag da parte
  end

  W->>A: POST /media/{id}/uploads/complete (partes e ETags)
  A->>S: Conclui o upload
  A->>K: Job de validação da mídia
  A-->>W: Mídia em PROCESSING
  K->>S: ffprobe lê o arquivo pela URL assinada
  K->>A: Mídia fica READY ou FAILED, com o motivo
```

Todos os endpoints ficam sob `/api/v1`.

## Validação antes e depois do envio

**Antes de começar**, o navegador confere tamanho, extensão e tipo, e lê a duração
abrindo o arquivo num elemento de mídia temporário. Se algo violar os limites, o envio
nem começa. A API refaz as mesmas verificações antes de falar com o Silo, já que dados
vindos do navegador não são confiáveis.

**Depois de concluir**, um worker roda o `ffprobe` direto sobre o arquivo no Silo,
sem baixá-lo para a memória. Ele confirma a integridade, a presença de áudio e a
duração real, e registra codecs e resolução. Arquivos corrompidos, sem áudio ou longos
demais ficam como *Falhou*, com o motivo visível no detalhe da mídia, e o objeto é
removido.

## Cancelamento e envios abandonados

- **Cancelar** chama `POST /media/{id}/uploads/abort`, que aborta o upload no Silo —
  liberando o espaço das partes já enviadas — e marca a mídia como cancelada.
- **Envios abandonados** expiram em 24 horas. Uma tarefa agendada do Celery Beat
  aborta os uploads expirados no Silo e limpa as sessões órfãs no banco.

## CORS no Silo

O navegador envia as partes direto ao Silo e precisa ler o cabeçalho `ETag` de cada
resposta para concluir o upload. Por isso a API S3 do Silo aceita requisições de outra
origem.

> [!WARNING]
> Hoje o Silo libera **qualquer origem** (`MINIO_API_CORS_ALLOW_ORIGIN=*`, em
> [`infra/databases/modules/silo`](../../../infra/databases/modules/silo/main.tf)). O
> acesso continua protegido pelas URLs assinadas, mas restringir às origens da
> aplicação (o domínio da web e `http://localhost:8443`) reduz a superfície de ataque.

## Referências

- Requisitos e regras: RF-05, RF-06, RN-05, RNF-03
- Issues: WK-02, WK-11, BE-28, INF-06
