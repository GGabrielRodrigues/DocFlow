# Infraestrutura

Como o DocFlow roda em produção: um servidor próprio com Docker, gerenciado por
Terraform, com segredos no Infisical e acesso público pelo Cloudflare Tunnel. Este
documento explica a organização de `infra/` e como aplicar mudanças. Os detalhes estão
em:

- [Catálogo de módulos](docs/catalogo-modulos.md) — cada serviço, contêiner e porta.
- [Variáveis e segredos](docs/variaveis-e-segredos.md) — as chaves do Infisical.
- [Servidor](docs/servidor.md) — hardware, rede e capacidade.
- [`AGENTS.md`](AGENTS.md) — regras obrigatórias para alterar o Terraform.

## Como as peças se ligam

```mermaid
flowchart TD
  TF["Terraform"] <-->|estado e lock| HCP["HCP Terraform<br/>um workspace por domínio"]
  TF -->|lê segredos| INF["Infisical<br/>uma pasta por domínio"]
  TF -->|cria contêineres, volumes e redes| DK["Docker no servidor"]
  DK --> NET["Rede shared-network"]
  CF["Cloudflare Tunnel<br/>DNS e HTTPS"] -->|web, API e S3| NET
  TS["Tailscale<br/>acesso privado"] -->|SSH e ferramentas| DK
```

- **Servidor próprio.** Não há custo de nuvem para processamento ou armazenamento; em
  troca, energia, disco e backup externo ficam por nossa conta.
- **Tudo declarado no Terraform.** Contêineres, imagens, volumes, redes e arquivos de
  configuração são recursos do provider `kreuzwerker/docker`. Nada é criado à mão.
- **Estado no HCP Terraform.** O `.tfstate` fica na nuvem, com lock, num workspace por
  domínio. Nenhum estado fica no repositório.
- **Nenhum segredo no Git.** Senhas, chaves e endereços sensíveis são lidos do
  Infisical a cada execução.
- **Só três endereços públicos.** O Cloudflare Tunnel publica a web, a API e a API S3
  do Silo, sem abrir portas no roteador. Ferramentas e SSH ficam na rede privada do
  Tailscale.

## Os quatro domínios

`infra/` tem uma pasta por domínio. Cada uma é um projeto Terraform independente, com
seu workspace e sua pasta no Infisical:

| Domínio | Serviços |
| :--- | :--- |
| `databases` | PostgreSQL, Redis e Silo (armazenamento S3); cria a rede `shared-network` |
| `apps` | A web (`apps/web`) e o backend (`apps/server`): API e três workers |
| `tools` | pgAdmin, Portainer, SonarQube e o hub de documentação (MkDocs) |
| `observability` | Grafana, Loki, Alloy e Prometheus |

> [!IMPORTANT]
> Aplique `databases` primeiro: ele cria a `shared-network`, que os outros domínios
> apenas leem. Depois disso, a ordem entre os demais não importa.

## Três camadas por domínio

```mermaid
flowchart TD
  R["Root module — infra/&lt;domínio&gt;/<br/>backend, providers e leitura do Infisical"]
  E["Orquestrador — modules/env_base<br/>liga os serviços à shared-network"]
  A["Módulo atômico — modules/&lt;serviço&gt;<br/>imagem, volume e contêiner"]
  R --> E --> A
```

1. **Root module** (`<domínio>/`): configura o HCP Terraform e os providers, lê os
   segredos e chama o `env_base`. O `variables.tf` só tem as credenciais do Infisical e
   o `docker_host` — mais as tags de imagem que o CI sobrescreve no deploy.
2. **Orquestrador** (`modules/env_base`): instancia os serviços do domínio e os conecta
   à rede.
3. **Módulo atômico** (`modules/<serviço>`): uma imagem com `keep_locally = true`, os
   volumes nomeados e o contêiner. Arquivos de configuração ficam em `files/` e entram
   no contêiner pelo bloco `upload`.

> [!WARNING]
> Os contêineres têm `env` em `ignore_changes`. Mudar uma variável no Infisical e rodar
> `terraform apply` não atualiza o contêiner: é preciso recriá-lo com
> `-replace=<endereço do docker_container>`.

## Aplicar uma mudança

1. Autentique-se no HCP Terraform:

   ```bash
   terraform login
   ```

2. No domínio desejado, crie o `terraform.tfvars` (ignorado pelo Git) com as
   credenciais da identidade de máquina do Infisical:

   ```bash
   cd infra/databases
   cp terraform.tfvars.example terraform.tfvars
   ```

   ```hcl
   infisical_client_id     = "<client_id>"
   infisical_client_secret = "<client_secret>"
   infisical_workspace_id  = "<workspace_id>"
   ```

3. Planeje e aplique:

   ```bash
   terraform init
   terraform plan
   terraform apply
   ```

Da sua máquina, o Terraform fala com o Docker do servidor por SSH, pelo Tailscale, no
endereço `docker_ssh_host` do Infisical. No próprio servidor ou no runner do CI, use o
socket local:

```bash
export TF_VAR_docker_host="unix:///var/run/docker.sock"
```

## Validar antes do pull request

```bash
make -C infra check
```

O `check` roda as mesmas verificações do CI (`terraform-ci.yml`):

| Alvo | Ferramenta | O que confere |
| :--- | :--- | :--- |
| `fmt` | `terraform fmt` | Formatação dos `.tf` |
| `gitleaks` | Gitleaks | Segredos no histórico do Git (respeita `.gitleaksignore`) |
| `trufflehog` | TruffleHog | Credenciais nos arquivos |
| `tflint` | TFLint | Boas práticas de HCL (`.tflint.hcl`) |
| `trivy` | Trivy | Configurações inseguras e segredos, severidade alta ou crítica |
| `checkov` | Checkov | Políticas de segurança de IaC |

## Referências

- Issues: DOC-07, INF-05
