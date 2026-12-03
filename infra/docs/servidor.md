# Servidor

O servidor próprio que hospeda o DocFlow: hardware, sistema, rede, como os recursos
se dividem entre os serviços e o que falta endurecer. Consulte antes de mudar limites
de contêiner, aumentar o volume de mídias ou mexer no acesso ao servidor.

> [!NOTE]
> Os números de hardware e de versão vêm de um levantamento feito no servidor; o
> repositório não os verifica. Atualize esta página ao mudar a máquina.

## Máquina

Uma máquina virtual QEMU/KVM, criada com cloud-init (`VM1-ubuntu-2204-cloud-init`):

| Item | Especificação |
| :--- | :--- |
| CPU | Intel Core i3-12100T, 4 vCPUs |
| Memória | 7,8 GiB, **sem swap** |
| Disco | 102 GB (`/dev/sda`), com 99 GB na partição raiz (`ext4`) |
| Sistema | Ubuntu 22.04.5 LTS, kernel 5.15 |
| Contêineres | Docker Engine 29.9 |

## Rede e acesso

| Canal | Para quê |
| :--- | :--- |
| Cloudflare Tunnel | Acesso público à web, à API e à API S3 do Silo, com HTTPS, sem abrir portas no roteador |
| Tailscale (`100.102.165.104`) | SSH e ferramentas internas: console do Silo, Grafana, pgAdmin, Portainer, SonarQube e o hub de documentação |
| `shared-network` | Comunicação entre os contêineres, pelo nome |

O Terraform, quando roda fora do servidor, usa o SSH pelo Tailscale para falar com o
Docker. As portas de cada serviço estão no [Catálogo de módulos](catalogo-modulos.md).

## Divisão dos recursos

Com 7,8 GiB de memória e 4 vCPUs para todos os serviços, só os pontos de pico têm
limite explícito no Terraform:

| Serviço | Limite | Onde é definido |
| :--- | :--- | :--- |
| `docflow-worker-cpu` (FFmpeg e LibreOffice) | 2048 MB de memória, 1024 *CPU shares* | `apps/modules/server` |
| `redis` | `redis_memory_limit` (MB) e `redis_cpu_limit` | Infisical, pasta `/databases` |

Os demais contêineres — PostgreSQL, Silo, API, workers `io` e `ai`, ferramentas e
observabilidade — não têm limite e dividem o resto da memória. Os workers usam a
concorrência padrão do Celery, um processo por CPU.

> [!WARNING]
> Sem swap, um pico de memória faz o kernel matar processos (OOM). Criar um arquivo de
> swap de 4 GB dá margem para o FFmpeg e o LibreOffice.

## Disco e mídias

O disco comporta vários envios simultâneos de até 10 GB, mas as mídias se acumulam:

- A compressão **não substitui** o original: cria uma nova mídia, e as duas ocupam
  espaço até serem excluídas.
- A retenção (`retention_days` da instituição) e a limpeza de envios abandonados
  dependem do Celery Beat, que ainda não roda em produção (veja o
  [Catálogo de módulos](catalogo-modulos.md#uma-imagem-quatro-contêineres)).
- Não há alerta de disco no Grafana: os alertas provisionados cobrem a API fora do ar,
  a taxa de erros 5xx e a latência.

Se o volume de mídias crescer, um segundo disco virtual pode ser anexado à VM e
montado no volume `silo-data`.

## Segurança do acesso

- O SSH deve aceitar só chave pública (`PasswordAuthentication no`) e só pela
  interface do Tailscale.
- O firewall deve recusar entradas na interface pública (`ufw default deny incoming`)
  e liberar a `tailscale0`.

Estas regras são configuradas no sistema, fora do Terraform.

## Referências

- Issues: INF-05, INF-06, INF-08
