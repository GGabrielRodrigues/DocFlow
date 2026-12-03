# Variáveis e segredos

Onde ficam as configurações e os segredos da infraestrutura e quais chaves cada
domínio lê do Infisical. Consulte ao criar um ambiente, trocar uma credencial ou
adicionar uma variável. Aqui há só os nomes das chaves, nunca os valores.

## No Terraform

O `variables.tf` de cada domínio tem só o que não pode vir do Infisical:

| Variável | Para quê |
| :--- | :--- |
| `infisical_client_id`, `infisical_client_secret` | Identidade de máquina do Infisical (Universal Auth); sensíveis |
| `infisical_workspace_id` | O projeto no Infisical |
| `docker_host` | Endereço do Docker; vazio usa o `docker_ssh_host` do Infisical |
| `server_image_tag`, `web_image_tag` (`apps`) e `mkdocs_image_tag` (`tools`) | Tag da imagem; vazia usa o valor do Infisical. Os workflows de deploy passam a tag do build |

As três credenciais do Infisical ficam no `terraform.tfvars` de cada domínio, que o Git
ignora. O `terraform.tfvars.example` versionado traz só o esqueleto.

> [!CAUTION]
> Nunca escreva senha, chave de API, token ou endereço sensível em um `.tf` ou em
> qualquer arquivo versionado. O `make -C infra check` roda Gitleaks e TruffleHog, mas
> um segredo que chega ao histórico precisa ser trocado.

## No Infisical

O projeto DocFlow usa o ambiente `prod`, com uma pasta por domínio. Cada domínio lê a
própria pasta e, quando precisa de algo compartilhado — acesso ao Docker, GHCR, banco
ou Silo —, também a `/databases`:

```hcl
data "infisical_secrets" "apps_secrets" {
  env_slug     = "prod"
  workspace_id = var.infisical_workspace_id
  folder_path  = "/apps"
}
```

> [!IMPORTANT]
> Os contêineres ignoram mudanças de `env` (`ignore_changes`). Depois de alterar uma
> chave usada como variável de ambiente, recrie o contêiner com
> `terraform apply -replace=<endereço do docker_container>`.

### `/databases`

| Chave | Para quê | Usada por |
| :--- | :--- | :--- |
| `docker_ssh_host` | Conexão SSH com o Docker do servidor, quando o Terraform roda fora dele | Todos os domínios |
| `ghcr_username`, `ghcr_token` | Leitura das imagens privadas no GitHub Container Registry | `databases`, `apps`, `tools` |
| `postgres_db`, `postgres_user`, `postgres_password` | Banco principal | `postgres`, `server` |
| `redis_password`, `redis_port` | Acesso ao Redis | `redis`, `server` |
| `redis_memory_limit`, `redis_cpu_limit` | Limites do contêiner do Redis (memória em MB) | `redis` |
| `silo_root_user`, `silo_root_password` | Administrador do Silo | `silo` |
| `silo_docflow_app_user`, `silo_docflow_app_password` | Usuário da aplicação no Silo, com leitura e escrita | `silo`, `server` |
| `silo_console_public_url` | Opcional: endereço público do console do Silo | `silo` |
| `silo_public_endpoint` | Endereço público da API S3, usado nas URLs assinadas | `server` |

### `/apps`

| Chave | Para quê | Padrão |
| :--- | :--- | :--- |
| `web_image_tag`, `server_image_tag` | Tag das imagens, quando o deploy não passa outra | — |
| `jwt_secret_key` | Assinatura dos tokens de acesso | — |
| `cors_allowed_origins` | Origens da web aceitas pela API | — |
| `web_base_url` | Endereço da web nos links dos e-mails | `https://docflow.gabrieldevops.dev.br` |
| `transcription_provider` | `deepgram` ou `fake` | — |
| `deepgram_api_key` | Chave do Deepgram | — |
| `llm_provider` | `gemini` ou `fake` | — |
| `gemini_api_key` | Chave do Gemini | — |
| `gemini_model` | Modelo do Gemini | `gemini-3.5-flash-lite` |
| `smtp_host`, `smtp_port` | Servidor de e-mail | `localhost`, `1025` |
| `smtp_user`, `smtp_password` | Credenciais do e-mail | vazios |
| `smtp_from_email` | Remetente | `noreply@docflow.local` |
| `smtp_use_tls` | STARTTLS (`true` na porta 587) | `false` |

As chaves com padrão são opcionais. A troca de provedor de IA está em
[Provedores de IA](../../apps/server/docs/provedores-ia.md#trocar-de-provedor).

### `/tools`

| Chave | Para quê | Padrão |
| :--- | :--- | :--- |
| `pgadmin_default_email`, `pgadmin_default_password` | Login inicial do pgAdmin | — |
| `pgadmin_port`, `pgadmin_image_tag` | Porta e versão do pgAdmin | — |
| `portainer_port` | Porta do Portainer | — |
| `portainer_db_connection_url`, `portainer_license_key` | Opcionais do Portainer (podem ser vazios) | — |
| `mkdocs_port` | Porta do hub de documentação | — |
| `mkdocs_image_tag` | Tag da imagem do hub | `latest` |

O SonarQube usa os padrões do módulo (porta 9002, imagem `community`) e não lê chaves
do Infisical.

### `/observability`

| Chave | Para quê |
| :--- | :--- |
| `grafana_admin_user`, `grafana_admin_password` | Administrador do Grafana |
| `grafana_port` | Porta do Grafana |
| `loki_port` | Porta do Loki |
| `silo_internal_url` | Endereço do Silo na rede interna (`http://silo:9000`) |
| `silo_loki_user`, `silo_loki_password` | Credenciais do Loki no Silo |
| `silo_loki_bucket` | Bucket dos logs; precisa ser `loki-data`, o criado pelo setup do Silo |

> [!WARNING]
> O setup do Silo não cria um usuário para o Loki: `silo_loki_user` e
> `silo_loki_password` são as mesmas credenciais de `silo_docflow_app_user`. Trocar a
> senha da aplicação sem atualizar as duas pastas derruba a API e os logs.
