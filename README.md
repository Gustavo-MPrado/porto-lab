# Porto Lab — Memória de Agentes de IA na AWS

Laboratório prático para aprender, construindo, como funciona a **memória de agentes de IA** em produção: cache, memória de curto prazo, memória de longo prazo com bancos vetoriais, recuperação, governança (LGPD) e dimensionamento de capacidade.

O cenário é um agente de **atendimento omnicanal de uma seguradora** (WhatsApp, app, voz e webchat). Tudo roda na AWS, criado com Terraform, e cada etapa traz o conceito explicado, o código, como validar e links para aprofundar.

> **Para quem é este guia:** analistas e engenheiros que já sabem o básico de Python, SQL e terminal, mas nunca montaram a memória de um agente. Nenhum conceito é assumido como conhecido: o glossário e as explicações de cada etapa cobrem o necessário.

---

## Sumário

1. [O que você vai aprender](#1-o-que-você-vai-aprender)
2. [Glossário rápido](#2-glossário-rápido)
3. [As quatro camadas de memória](#3-as-quatro-camadas-de-memória)
4. [Arquitetura na AWS](#4-arquitetura-na-aws)
5. [Estrutura do repositório](#5-estrutura-do-repositório)
6. [Pré-requisitos e custos](#6-pré-requisitos-e-custos)
7. [Guia de construção, etapa por etapa](#7-guia-de-construção-etapa-por-etapa)
8. [Plano de testes](#8-plano-de-testes)
9. [Resultados e achados do lab](#9-resultados-e-achados-do-lab)
10. [Arquiteturas de comparação para produção](#10-arquiteturas-de-comparação-para-produção)
11. [Problemas comuns e soluções](#11-problemas-comuns-e-soluções)
12. [Biblioteca de leitura](#12-biblioteca-de-leitura)

---

## 1. O que você vai aprender

Ao final do lab, você será capaz de:

- Explicar a diferença entre **cache técnico**, **memória de curto prazo**, **memória de longo prazo** e **histórico canônico**, e onde cada uma deve morar.
- Usar o **Valkey** (o Redis open source, no ElastiCache) com as estruturas certas, TTL, política de despejo, controle de concorrência e alta disponibilidade.
- Gravar e buscar memórias em **três bancos vetoriais** (pgvector, OpenSearch e Valkey Search) e comparar latência, qualidade e custo.
- Construir um **agente com LangGraph** que usa as quatro camadas em cada mensagem.
- Aplicar **LGPD** na prática: mascaramento de dados pessoais, retenção e direito ao esquecimento em todas as camadas.
- **Dimensionar** memória e custo a partir de dados de volumetria.
- Criar e destruir toda a infraestrutura com **Terraform**, com práticas de segurança de produção.

---

## 2. Glossário rápido

| Termo | Explicação simples |
| --- | --- |
| **Agente de IA** | Programa que usa um modelo de linguagem (LLM) para conversar e tomar decisões, como um atendente virtual. |
| **LLM** | *Large Language Model*: o modelo que gera texto (aqui, Amazon Nova ou Claude, via Amazon Bedrock). |
| **Token** | Pedaço de texto (mais ou menos ¾ de uma palavra). Os LLMs cobram por token de entrada e de saída. |
| **Embedding** | Lista de números (um **vetor**) que representa o significado de um texto. Textos com sentido parecido geram vetores próximos. |
| **Similaridade de cosseno** | Medida de quão "na mesma direção" dois vetores apontam: 1 = significado idêntico, 0 = sem relação. |
| **Banco vetorial** | Banco que guarda embeddings e encontra rapidamente os mais parecidos com uma pergunta. |
| **HNSW** | Algoritmo de índice vetorial: um "grafo de atalhos" entre vetores que permite achar vizinhos sem comparar com todos. É aproximado: troca um pouco de precisão por muita velocidade. |
| **Recall** | De todos os resultados certos, quantos a busca encontrou. Recall@10 = 0,95 significa que 95% dos 10 melhores reais apareceram. |
| **RAG** | *Retrieval-Augmented Generation*: buscar informação relevante e colocá-la no prompt antes de o LLM responder. |
| **BM25** | Algoritmo clássico de busca por palavras (como um buscador tradicional). Bom para termos exatos, como número de protocolo. |
| **Busca híbrida** | Combinação de busca vetorial (significado) com BM25 (palavras exatas). |
| **TTL** | *Time To Live*: tempo até um dado expirar sozinho. |
| **Eviction (despejo)** | O que o Valkey faz quando a memória enche: remove chaves segundo uma política. |
| **Failover** | Troca automática do servidor principal por uma réplica quando o principal falha. |
| **Multi-AZ** | Recursos espalhados em mais de uma *Availability Zone* (data centers separados na mesma região). |
| **Lei de Little** | Fórmula da teoria de filas: itens simultâneos = taxa de chegada × tempo de permanência. |
| **Percentil (p50, p95)** | p95 = 95% das medidas ficaram abaixo desse valor. Usa-se p95 e não a média para dimensionar picos. |
| **PII** | *Personally Identifiable Information*: dado que identifica uma pessoa (CPF, placa, telefone). |
| **LGPD** | Lei Geral de Proteção de Dados (Lei 13.709/2018). |
| **IaC / Terraform** | *Infrastructure as Code*: infraestrutura descrita em arquivos de código, criada e destruída por comando. |
| **Security group** | Firewall virtual da AWS que define quem pode conectar em qual porta. |
| **Instance profile / role IAM** | Identidade que uma máquina da AWS assume para chamar serviços sem guardar senhas ou chaves. |

---

## 3. As quatro camadas de memória

Uma boa analogia é um atendente humano de seguradora:

| Camada | Analogia | O que guarda | Onde mora no lab | Tempo de vida |
| --- | --- | --- | --- | --- |
| **Cache técnico** | O post-it com o telefone da oficina mais pedida | Respostas de sistemas lentos, perguntas frequentes, contadores de limite | Valkey (ElastiCache) | Segundos a 24 h |
| **Memória de curto prazo** | O que o atendente lembra **durante** a ligação | Os últimos turnos da conversa, o estado da sessão e um resumo acumulado | Valkey (Streams e Hashes) | 30 min de inatividade |
| **Memória de longo prazo** | A ficha do cliente com anotações de atendimentos anteriores | Fatos, preferências e episódios extraídos das conversas | pgvector, OpenSearch e Valkey Search | Meses (definido por política) |
| **Histórico canônico** | A gravação oficial da ligação, para auditoria | A conversa integral, imutável | S3 (no lab, arquivos JSONL no EC2) | Conforme obrigação regulatória |

> **Por que separar?** Cada camada tem uma regra diferente de **perda aceitável**. O cache pode sumir a qualquer momento (é só buscar de novo). A memória de curto prazo pode perder alguns segundos num failover. O histórico canônico **nunca** pode ser perdido nem alterado. Misturar as camadas no mesmo lugar obriga a aplicar a regra mais rígida a tudo, o que fica caro, ou a mais frouxa a tudo, o que fica arriscado.

### O ciclo de vida de uma memória

```mermaid
flowchart LR
    A[Conversa] --> B[Escrita<br/>turnos no Valkey]
    B --> C[Sumarização<br/>resumo a cada 10 turnos]
    C --> D[Extração<br/>LLM gera fatos, preferências<br/>e episódios]
    D --> E[Mascaramento de PII]
    E --> F[Embedding + deduplicação]
    F --> G[Gravação nos<br/>bancos vetoriais]
    G --> H[Recuperação<br/>similaridade + recência<br/>+ importância]
    G --> I[Retenção e expurgo<br/>TTL e direito ao esquecimento]
```

---

## 4. Arquitetura na AWS

### 4.1 Visão geral

```mermaid
flowchart LR
    dev["Notebook do analista<br/>Cursor + Terraform + AWS CLI"]

    subgraph AWS["AWS — região us-east-2 (Ohio)"]
        subgraph VPC["VPC porto-lab 10.42.0.0/16"]
            subgraph PUB["Subnets públicas — 10.42.0.0/24 e 10.42.1.0/24"]
                ec2["EC2 workstation<br/>Python + agente LangGraph<br/>role IAM porto-lab-workstation"]
            end
            subgraph PRIV["Subnets privadas — 10.42.10.0/24 e 10.42.11.0/24 (sem internet)"]
                vk1[("ElastiCache Valkey 9.0<br/>primário")]
                vk2[("Valkey réplica<br/>em outra AZ")]
                pgdb[("RDS PostgreSQL 17<br/>pgvector 0.8.1")]
                osd[("OpenSearch 2.19<br/>k-NN + BM25")]
            end
        end
        br["Amazon Bedrock<br/>LLM: Nova Lite / Claude Haiku 4.5<br/>Embeddings: Titan Text v2"]
    end

    dev -- "SSH 22 (apenas o seu IP)" --> ec2
    ec2 -- "6379 · TLS + AUTH" --> vk1
    vk1 -. "replicação assíncrona" .-> vk2
    ec2 -- "5432 · TLS" --> pgdb
    ec2 -- "443 · HTTPS + usuário" --> osd
    ec2 -- "HTTPS · credenciais da role" --> br
```

### 4.2 Componentes

| Componente | Serviço AWS | Configuração no lab | Papel | Em produção (recomendação) |
| --- | --- | --- | --- | --- |
| Rede | VPC | 2 subnets públicas + 2 privadas em 2 AZs, sem NAT Gateway | Isolar os bancos da internet | Igual, com VPC endpoints e sem IP público na aplicação |
| Workstation | EC2 | Amazon Linux 2023, tipo elegível ao Free Tier, disco criptografado, IMDSv2 | Rodar o código dentro da VPC | Agente em ECS/EKS/Lambda com a mesma ideia de role |
| Cache + curto prazo + vetores | ElastiCache for Valkey 9.0 | 2× `cache.t4g.small` (primário + réplica Multi-AZ), TLS, AUTH, `volatile-lfu` | Cache técnico, memória de sessão, semantic cache, busca vetorial | Cluster mode, autenticação IAM/RBAC, nós dimensionados pelo modelo de capacidade |
| Longo prazo (relacional) | RDS for PostgreSQL 17 + pgvector | `db.t4g.micro` (Free Tier), single-AZ, sem backup | Memórias com SQL, filtros e transações | **Aurora PostgreSQL** Multi-AZ, RDS Proxy, backups |
| Longo prazo (busca) | Amazon OpenSearch Service 2.19 | `t3.small.search`, 1 nó, fine-grained access control | Busca híbrida (vetor + BM25) | Vários nós em 2–3 AZs, autenticação IAM |
| LLM | Amazon Bedrock | Nova Lite (Claude Haiku 4.5 após o formulário da Anthropic) | Responder, sumarizar e extrair memórias | Modelo escolhido por avaliação de qualidade e custo; batch para extração |
| Embeddings | Amazon Bedrock | Titan Text Embeddings v2, **512 dimensões**, normalizado | Transformar texto em vetor | Dimensão escolhida pelo benchmark de qualidade × memória |
| Histórico canônico | (S3) | Arquivos JSONL no EC2, simulando o S3 | Registro integral para auditoria | S3 com Object Lock e ciclo de vida |
| Infraestrutura | Terraform 1.x + provider AWS 6.x | Estado local | Criar e destruir tudo | Estado remoto (S3 + DynamoDB), pipeline de CI |

### 4.3 O caminho de uma mensagem

```mermaid
sequenceDiagram
    participant C as Cliente (WhatsApp / voz)
    participant A as Agente (LangGraph)
    participant V as Valkey
    participant B as Bedrock
    participant P as pgvector

    C->>A: mensagem
    A->>V: rate limit + grava o turno (curto prazo)
    A->>B: embedding da pergunta (~80–120 ms)
    A->>V: consulta o semantic cache (só FAQ)
    alt resposta em cache
        V-->>A: resposta pronta (~1 ms)
    else sem cache
        A->>V: contexto da sessão (turnos + resumo)
        A->>P: memórias de longo prazo do cliente (~1,5 ms)
        A->>B: gera a resposta (~530 ms)
    end
    A->>V: grava a resposta e atualiza o resumo
    A-->>C: resposta
    Note over A,P: Ao fim da sessão (fora do caminho crítico):<br/>extração por LLM → PII → embedding → bancos vetoriais
```

### 4.4 Decisões de segurança

| Decisão | Por quê |
| --- | --- |
| Bancos em subnets privadas, sem rota para a internet | Ninguém de fora alcança os dados, mesmo com senha |
| Security group dos bancos aceita apenas o security group da workstation | Regra por **identidade de recurso**, não por faixa de IP |
| Security group dos bancos sem regra de saída | Mesmo comprometido, um banco não envia dados para fora |
| SSH liberado só para o IP do analista (`/32`) | Reduz a superfície de ataque da única porta pública |
| EC2 com role IAM, sem chaves de acesso no disco | Credenciais temporárias e automáticas |
| IMDSv2 obrigatório | Bloqueia ataques de SSRF que roubam credenciais da instância |
| Criptografia em repouso (EBS, ElastiCache, RDS, OpenSearch) e TLS em trânsito | Dado conversacional é dado pessoal |
| AUTH no Valkey e usuário no OpenSearch | Defesa em profundidade: rede isolada não basta |
| Mascaramento de PII antes de gerar embeddings | Embeddings também são dado pessoal e podem vazar informação |
| `default_tags` em todos os recursos | Custo rastreável por projeto (FinOps) |

---

## 5. Estrutura do repositório

```text
porto-lab/
├── README.md               # este guia
├── COMANDOS.md             # biblioteca de comandos e erros do lab
├── .gitignore              # nunca versionar segredos e estado
├── sync.ps1                # copia o código do Windows para o EC2
├── infra/                  # Terraform (roda no notebook do analista)
│   ├── versions.tf         # providers e tags padrão
│   ├── variables.tf        # parâmetros (região, tipos de instância, IP)
│   ├── network.tf          # VPC, subnets, rotas
│   ├── security.tf         # security groups
│   ├── workstation.tf      # EC2, key pair, role IAM
│   ├── valkey.tf           # ElastiCache for Valkey
│   ├── postgres.tf         # RDS PostgreSQL + pgvector
│   ├── opensearch.tf       # OpenSearch Service
│   └── outputs.tf          # endpoints e senhas (sensíveis)
├── lab/                    # código Python (roda no EC2)
│   ├── common.py           # conexões, embeddings e LLM
│   ├── test_common.py      # teste de conectividade
│   ├── gen_data.py         # gera o dataset sintético
│   ├── analyze_volume.py   # análise de volumetria
│   ├── tech_cache.py       # cache técnico
│   ├── test_cache.py
│   ├── stm.py              # memória de curto prazo
│   ├── test_stm.py
│   ├── pii.py              # mascaramento de dados pessoais
│   ├── ltm.py              # memória de longo prazo
│   ├── load_ltm.py         # popula a memória de longo prazo
│   ├── reset_ltm.py        # limpa os 3 stores (Etapa 12)
│   ├── retrieve.py         # recuperação nos 3 stores
│   ├── test_retrieve.py
│   ├── semantic_cache.py   # cache semântico
│   ├── agent.py            # agente LangGraph
│   ├── forget.py           # direito ao esquecimento (LGPD)
│   ├── test_forget.py      # expurgo + job de retenção
│   ├── reset_bench.py      # limpa os dados do benchmark (Etapa 14)
│   ├── bench.py            # benchmark vetorial (modos all, os, run)
│   ├── bench_curve.py      # curva recall x latência
│   └── capacity.py         # modelo de capacidade
├── data/                   # gerado no EC2 (não versionar)
└── results/                # logs e auditoria copiados do EC2 antes do destroy (Etapa 15)
```

**Onde cada coisa roda:**

| Onde | Prompt do terminal | O que roda |
| --- | --- | --- |
| Notebook (Windows) | `PS C:\Projects\porto-lab>` | Terraform, AWS CLI, `sync.ps1` |
| EC2 (via Cursor Remote-SSH) | `[ec2-user@ip-10-42-0-71 porto-lab]$` | Todo o código Python, o `.env` e os dados |

> **Por que o código precisa rodar no EC2?** Os bancos estão em subnets privadas e só aceitam conexões vindas da workstation. Do notebook, o código nunca vai alcançá-los. Isso é proposital: é a mesma regra que protege os dados em produção.

---

## 6. Pré-requisitos e custos

### 6.1 Ferramentas no notebook

| Ferramenta | Versão usada | Instalação (Windows) |
| --- | --- | --- |
| AWS CLI v2 | 2.42+ (precisa ter o `aws login`) | `winget install Amazon.AWSCLI` |
| Terraform | 1.14+ **64 bits** (`windows_amd64`) | Download manual do zip amd64 (ver [problemas comuns](#11-problemas-comuns-e-soluções)) |
| Cursor ou VS Code | Com a extensão **Remote - SSH** | Site oficial |
| OpenSSH | Nativo do Windows 10/11 | Já vem instalado |

### 6.2 Conta AWS

- Uma conta com permissão de administrador e acesso ao **Amazon Bedrock** em `us-east-2`.
- **Um alerta de orçamento** (Billing → Budgets → Monthly cost budget de US$ 30) **antes** de criar qualquer recurso.
- Contas no **Free plan** só aceitam tipos de instância elegíveis ao Free Tier, e não permitem trocar o tipo de uma instância existente. O lab já usa esses tipos.

### 6.3 Custo estimado

| Recurso | Cobrança |
| --- | --- |
| VPC, subnets, security groups, IAM | Gratuito |
| EC2 workstation (tipo elegível) | Free Tier |
| RDS `db.t4g.micro` | Free Tier (750 h/mês) |
| OpenSearch `t3.small.search` | Free Tier (750 h/mês) |
| ElastiCache 2× `cache.t4g.small` | ~US$ 0,04/hora (**não** é Free Tier) |
| Bedrock (lab inteiro) | Centavos de dólar |
| **Total com tudo ligado** | **~US$ 1 por dia**, se o Free Tier cobrir o resto |

> **Regra de ouro:** ElastiCache e OpenSearch não podem ser "pausados". Para pausas longas, rode `terraform destroy` e recrie com `terraform apply`: todo o ambiente está em código.

---

## 7. Guia de construção, etapa por etapa

Cada etapa segue o mesmo formato:

- **Objetivo:** o que você vai ter ao final.
- **Conceito:** o que você precisa entender (e saber explicar a outra pessoa).
- **Construção:** código e comandos.
- **Validação:** o que precisa aparecer para seguir em frente.
- **Para aprofundar:** leituras recomendadas.

| # | Etapa | Onde roda | Status no lab |
| --- | --- | --- | --- |
| 0 | Credenciais e região | Notebook | ✅ |
| 1 | Rede e segurança | Notebook (Terraform) | ✅ |
| 2 | Workstation EC2 + Cursor | Notebook + EC2 | ✅ |
| 3 | ElastiCache for Valkey + failover | Notebook + EC2 | ✅ |
| 4 | PostgreSQL (pgvector) + OpenSearch | Notebook + EC2 | ✅ |
| 5 | Código base e conectividade | EC2 | ✅ |
| 6 | Volumetria | EC2 | ✅ |
| 7 | Cache técnico | EC2 | ✅ |
| 8 | Memória de curto prazo | EC2 | ✅ |
| 9 | Memória de longo prazo | EC2 | ✅ |
| 10 | Recuperação nos três stores | EC2 | ✅ |
| 11 | Agente LangGraph + semantic cache | EC2 | ✅ |
| 12 | Prompt de extração v2 e reavaliação | EC2 | ✅ |
| 13 | Expurgo LGPD | EC2 | ✅ |
| 14 | Benchmark vetorial e modelo de capacidade | EC2 | ✅ |
| 15 | Salvar os resultados e destruir o ambiente | Notebook | ⏳ |

---

### Etapa 0 — Credenciais e região

**Objetivo:** o AWS CLI e o Terraform autenticados na conta, sem chaves permanentes no disco.

**Conceito.** O comando `aws login` usa a sua sessão do Console da AWS para gerar **credenciais temporárias**, renovadas automaticamente. É mais seguro do que chaves de acesso (`aws configure` com Access Key), que valem para sempre se vazarem. Como algumas versões do Terraform ainda não leem o `aws login` diretamente, criamos um profile "ponte" (`lab`) que pede as credenciais ao CLI com `credential_process`.

Contas que pertencem a uma **AWS Organization** podem ter **SCPs** (*Service Control Policies*): regras da organização que bloqueiam ações mesmo para administradores (por exemplo, criar usuários IAM ou usar certas regiões). Por isso testamos os serviços antes de escrever o Terraform.

**Construção (PowerShell):**

```powershell
# 1. Login pelo navegador (escolha a sessão do console e a região us-east-2)
aws login --profile signin

# 2. Profile "ponte" para o Terraform e o Python
Add-Content -Path "$HOME\.aws\config" -Value "`n[profile lab]`nregion = us-east-2`ncredential_process = aws configure export-credentials --profile signin --format process"

# 3. Usar o profile em todos os terminais novos
[Environment]::SetEnvironmentVariable("AWS_PROFILE", "lab", "User")
$env:AWS_PROFILE = "lab"
```

**Validação:**

```powershell
aws sts get-caller-identity
aws ec2 describe-instance-type-offerings --filters Name=instance-type,Values=t3.small --query "InstanceTypeOfferings[].InstanceType" --output text
aws elasticache describe-cache-engine-versions --engine valkey --query "CacheEngineVersions[].EngineVersion" --output text
aws rds describe-db-engine-versions --engine postgres --query "DBEngineVersions[-1].EngineVersion" --output text
aws opensearch list-domain-names
aws bedrock list-inference-profiles --query "inferenceProfileSummaries[?contains(inferenceProfileId, 'haiku-4-5')].inferenceProfileId" --output text
```

Todos precisam responder sem `AccessDenied`. O ElastiCache precisa listar a versão `9.0` (busca vetorial a partir da 8.2, busca híbrida a partir da 9.0).

**Bedrock:** para usar os modelos **Claude**, cada conta precisa enviar uma vez o formulário de caso de uso da Anthropic (console do Bedrock → Model catalog → Claude Haiku 4.5). Os modelos **Amazon Nova** e **Titan** não exigem formulário.

**Para aprofundar:**
[Login no AWS CLI com credenciais do console](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) ·
[Service Control Policies](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html) ·
[AWS Free Tier](https://aws.amazon.com/free/)

---

### Etapa 1 — Rede e segurança

**Objetivo:** uma VPC com subnets públicas (só a workstation) e privadas (os bancos), em duas zonas de disponibilidade.

**Conceito.** Antes de qualquer banco, decide-se **quem fala com quem**. As subnets privadas não têm rota para a internet: os bancos ficam invisíveis de fora. Usamos **duas AZs** desde o início porque o failover Multi-AZ do ElastiCache exige subnets em zonas diferentes. Não criamos **NAT Gateway**: os bancos não precisam acessar a internet, e o NAT é a cobrança escondida mais comum em labs.

**Construção.** Crie a pasta `infra/` e os arquivos abaixo.

<details>
<summary><code>infra/versions.tf</code></summary>

```hcl
terraform {
  required_version = ">= 1.9"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project   = "porto-lab"
      Owner     = "gustavo"
      Ephemeral = "true"   # tudo aqui pode ser destruído
    }
  }
}
```

</details>

<details>
<summary><code>infra/variables.tf</code></summary>

```hcl
variable "region" {
  type    = string
  default = "us-east-2"
}

variable "project" {
  type    = string
  default = "porto-lab"
}

variable "vpc_cidr" {
  type    = string
  default = "10.42.0.0/16"
}

variable "my_ip" {
  type        = string
  description = "Seu IP público, para liberar SSH só para você"
}

variable "ssh_public_key_path" {
  type    = string
  default = "~/.ssh/porto-lab.pub"
}

variable "workstation_type" {
  type    = string
  default = "m7i-flex.large"   # use um tipo elegível ao Free Tier da sua conta
}

variable "valkey_node_type" {
  type    = string
  default = "cache.t4g.small"
}

variable "opensearch_version" {
  type    = string
  default = "OpenSearch_2.19"
}
```

</details>

<details>
<summary><code>infra/network.tf</code></summary>

```hcl
data "aws_availability_zones" "az" {
  state = "available"
}

locals {
  azs = slice(data.aws_availability_zones.az.names, 0, 2)
}

resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true   # necessário para os endpoints dos serviços gerenciados
  tags                 = { Name = "${var.project}-vpc" }
}

resource "aws_internet_gateway" "igw" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "${var.project}-igw" }
}

resource "aws_subnet" "public" {
  count                   = 2
  vpc_id                  = aws_vpc.main.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, count.index)        # 10.42.0.0/24, 10.42.1.0/24
  availability_zone       = local.azs[count.index]
  map_public_ip_on_launch = true
  tags                    = { Name = "${var.project}-public-${count.index}" }
}

resource "aws_subnet" "private" {
  count             = 2
  vpc_id            = aws_vpc.main.id
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, count.index + 10)         # 10.42.10.0/24, 10.42.11.0/24
  availability_zone = local.azs[count.index]
  tags              = { Name = "${var.project}-private-${count.index}" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.igw.id
  }
  tags = { Name = "${var.project}-public-rt" }
}

resource "aws_route_table_association" "public" {
  count          = 2
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.main.id      # só a rota local: sem saída para a internet
  tags   = { Name = "${var.project}-private-rt" }
}

resource "aws_route_table_association" "private" {
  count          = 2
  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}
```

</details>

<details>
<summary><code>infra/security.tf</code></summary>

```hcl
resource "aws_security_group" "workstation" {
  name        = "${var.project}-workstation"
  description = "EC2 de trabalho: SSH apenas do meu IP"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["${var.my_ip}/32"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]   # sai para Bedrock, pip, GitHub
  }
}

resource "aws_security_group" "data" {
  name        = "${var.project}-data"
  description = "Bancos: aceitam apenas a workstation"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "Valkey"
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.workstation.id]
  }

  ingress {
    description     = "PostgreSQL"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.workstation.id]
  }

  ingress {
    description     = "OpenSearch HTTPS"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    security_groups = [aws_security_group.workstation.id]
  }
  # sem bloco egress: o Terraform remove a regra padrão de saída
}
```

</details>

Crie também o `.gitignore` na raiz do projeto:

```text
.terraform/
*.tfstate
*.tfstate.*
*.tfplan
.env
data/
```

> **Atenção:** o `terraform.tfstate` guarda **todas as senhas em texto puro**. Ele nunca pode ir para o Git.

**Aplicar:**

```powershell
cd infra
$myip = (Invoke-RestMethod https://checkip.amazonaws.com).Trim()
terraform init
terraform fmt
terraform validate
terraform plan -var "my_ip=$myip" -out plan.tfplan
terraform apply plan.tfplan
```

**Validação:** `Plan: 14 to add` e `Apply complete!`. No console, VPC → `porto-lab-vpc` → **Resource map** desenha a rede criada.

**Para aprofundar:**
[Terraform na AWS — tutorial oficial](https://developer.hashicorp.com/terraform/tutorials/aws-get-started) ·
[Provider AWS do Terraform](https://registry.terraform.io/providers/hashicorp/aws/latest/docs) ·
[Security groups](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html)

---

### Etapa 2 — Workstation EC2 e Cursor

**Objetivo:** uma máquina dentro da VPC, acessível pelo Cursor, que se autentica na AWS sem nenhuma chave salva.

**Conceito.** A instância recebe uma **role IAM** via *instance profile*. O SDK da AWS (boto3) busca credenciais temporárias no serviço de metadados da instância, sozinho. É exatamente como um agente em produção (ECS, EKS ou Lambda) deve se autenticar. O **IMDSv2** obrigatório exige um token de sessão para acessar esses metadados, o que bloqueia ataques de SSRF.

**Construção.** Gere a chave SSH no notebook:

```powershell
New-Item -ItemType Directory -Force -Path "$HOME\.ssh" | Out-Null
ssh-keygen -t ed25519 -f "$HOME\.ssh\porto-lab" -C "porto-lab"   # Enter duas vezes (sem senha)
```

<details>
<summary><code>infra/workstation.tf</code></summary>

```hcl
# AMI mais recente do Amazon Linux 2023, publicada pela AWS no Parameter Store
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_key_pair" "lab" {
  key_name   = "${var.project}-key"
  public_key = file(pathexpand(var.ssh_public_key_path))
}

data "aws_iam_policy_document" "ec2_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "workstation" {
  name               = "${var.project}-workstation"
  assume_role_policy = data.aws_iam_policy_document.ec2_trust.json
}

data "aws_iam_policy_document" "bedrock" {
  statement {
    actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = ["*"]   # em produção: restringir aos ARNs dos modelos aprovados
  }
}

resource "aws_iam_role_policy" "bedrock" {
  name   = "bedrock-invoke"
  role   = aws_iam_role.workstation.id
  policy = data.aws_iam_policy_document.bedrock.json
}

resource "aws_iam_role_policy_attachment" "ssm" {   # acesso de emergência sem SSH
  role       = aws_iam_role.workstation.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "workstation" {
  name = "${var.project}-workstation"
  role = aws_iam_role.workstation.name
}

resource "aws_instance" "workstation" {
  ami                    = nonsensitive(data.aws_ssm_parameter.al2023.value)
  instance_type          = var.workstation_type
  subnet_id              = aws_subnet.public[0].id
  vpc_security_group_ids = [aws_security_group.workstation.id]
  key_name               = aws_key_pair.lab.key_name
  iam_instance_profile   = aws_iam_instance_profile.workstation.name

  metadata_options {
    http_tokens = "required"   # IMDSv2 obrigatório
  }

  root_block_device {
    volume_size = 30
    volume_type = "gp3"
    encrypted   = true
  }

  user_data = <<-EOF
    #!/bin/bash
    dnf install -y git tmux htop jq
    dnf install -y postgresql16 || dnf install -y postgresql15 || true
    dnf install -y valkey || dnf install -y redis6 || true
    sudo -u ec2-user bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
  EOF

  tags = { Name = "${var.project}-workstation" }
}
```

</details>

**Aplicar e conectar:**

```powershell
terraform plan -var "my_ip=$myip" -out plan.tfplan
terraform apply plan.tfplan
$ip = terraform output -raw workstation_ip
ssh -i "$HOME\.ssh\porto-lab" ec2-user@$ip
```

**Validação (no EC2):**

```bash
cloud-init status --wait            # status: done
uv --version && psql --version && valkey-cli --version
aws sts get-caller-identity         # Arn: ...assumed-role/porto-lab-workstation/i-...
aws bedrock-runtime converse --region us-east-2 \
  --model-id us.amazon.nova-lite-v1:0 \
  --messages '[{"role":"user","content":[{"text":"Responda apenas: ok"}]}]' \
  --query "output.message.content[0].text" --output text
```

**Cursor via Remote-SSH.** Crie o atalho em `C:\Users\<você>\.ssh\config`:

```text
Host porto-lab
    HostName <workstation_ip>
    User ec2-user
    IdentityFile C:\Users\<você>\.ssh\porto-lab
    ServerAliveInterval 60
```

No Cursor: extensão **Remote - SSH** (Anysphere) → **Ctrl+Shift+P** → *Remote-SSH: Connect to Host* → `porto-lab` → abra `/home/ec2-user/porto-lab`.

**Sincronização do código (opcional).** Se preferir editar no Windows, use o `sync.ps1` na raiz do projeto:

```powershell
# Envia os arquivos de código do Windows para o EC2
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
ssh porto-lab "mkdir -p ~/porto-lab/lab ~/porto-lab/notebooks"
scp lab\*.py porto-lab:~/porto-lab/lab/
Write-Host "Sincronizado: $(Get-Date -Format HH:mm:ss)" -ForegroundColor Green
```

> **Regra:** os `.py` são editados num lugar só. O `.env`, os dados e as dependências (`pyproject.toml`, `uv.lock`) ficam **só no EC2**.

**Para aprofundar:**
[Roles IAM para EC2](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-ec2.html) ·
[IMDSv2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-service.html)

---

### Etapa 3 — ElastiCache for Valkey e failover

**Objetivo:** um Valkey com primário e réplica em zonas diferentes, criptografado, com senha, e um failover medido na prática.

**Conceito.** O **Valkey** é o fork open source do Redis, mantido pela Linux Foundation e padrão atual do ElastiCache. Ele guarda tudo em memória RAM, e por isso responde em menos de 1 ms. As decisões desta etapa:

| Decisão | Escolha | Por quê |
| --- | --- | --- |
| Topologia | 1 primário + 1 réplica, em AZs diferentes | Se uma zona cair, a réplica assume sozinha |
| Cluster mode | Desligado | O volume cabe em um nó. Com cluster mode, as chaves de um cliente precisariam de *hash tags* `{customer_id}` para ficar no mesmo nó |
| Versão | 9.0 | Busca vetorial (8.2+) e híbrida (9.0+) |
| `maxmemory-policy` | `volatile-lfu` | Quando a memória enche, só despeja chaves **com TTL**, as menos usadas primeiro. Chaves sem TTL nunca somem |
| `reserved-memory-percent` | 30% | Folga para replicação, buffers e exigência da busca vetorial em nós pequenos |
| Segurança | TLS + AUTH + criptografia em repouso | Defesa em profundidade |

A **replicação é assíncrona**: o primário confirma a escrita antes de a réplica recebê-la. Num failover, as últimas escritas podem se perder. A memória de curto prazo tolera isso; o histórico canônico não, e por isso não mora aqui.

<details>
<summary><code>infra/valkey.tf</code></summary>

```hcl
resource "aws_elasticache_subnet_group" "valkey" {
  name       = "${var.project}-valkey"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_elasticache_parameter_group" "valkey" {
  name   = "${var.project}-valkey9"
  family = "valkey9"

  parameter {
    name  = "maxmemory-policy"
    value = "volatile-lfu"
  }

  parameter {
    name  = "reserved-memory-percent"
    value = "30"
  }
}

resource "random_password" "valkey_auth" {
  length  = 32
  special = false
}

resource "aws_elasticache_replication_group" "valkey" {
  replication_group_id = "${var.project}-valkey"
  description          = "Cache tecnico + memoria de curto prazo + busca vetorial"

  engine               = "valkey"
  engine_version       = "9.0"
  node_type            = var.valkey_node_type
  parameter_group_name = aws_elasticache_parameter_group.valkey.name
  port                 = 6379

  num_cache_clusters         = 2      # primário + 1 réplica
  automatic_failover_enabled = true
  multi_az_enabled           = true

  subnet_group_name  = aws_elasticache_subnet_group.valkey.name
  security_group_ids = [aws_security_group.data.id]

  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  auth_token                 = random_password.valkey_auth.result

  snapshot_retention_limit = 0       # lab: sem backup
  apply_immediately        = true
}
```

</details>

**Aplicar:** `terraform init -upgrade`, `plan` e `apply` (6 a 15 minutos).

**Configurar o `.env` no EC2.** No notebook, copie a senha com `terraform output -raw valkey_auth_token | Set-Clipboard`. No EC2:

```bash
cat > ~/porto-lab/.env << 'EOF'
VALKEY_HOST=<valkey_primary_endpoint>
VALKEY_READER=<valkey_reader_endpoint>
VALKEY_PASSWORD=<cole_o_token>
AWS_REGION=us-east-2
EOF
chmod 600 ~/porto-lab/.env
echo 'set -a; source ~/porto-lab/.env; set +a' >> ~/.bashrc
source ~/.bashrc
```

**Validação:**

```bash
alias vk='valkey-cli --tls -h $VALKEY_HOST -p 6379 -a "$VALKEY_PASSWORD" --no-auth-warning'
vk PING                                                   # PONG
vk INFO replication | grep -E "role|connected_slaves"     # role:master, connected_slaves:1
vk INFO memory | grep maxmemory_policy                    # volatile-lfu
vk FT._LIST                                               # lista vazia (módulo de busca ativo)
```

**Teste de failover.** No EC2, deixe um escritor rodando:

```bash
while true; do
  r=$(timeout 2 valkey-cli --tls -h $VALKEY_HOST -p 6379 -a "$VALKEY_PASSWORD" --no-auth-warning INCR failover:counter 2>&1)
  echo "$(date +%T) $r"; sleep 0.5
done
```

No notebook, provoque a falha e depois confira quem virou primário:

```powershell
aws elasticache test-failover --replication-group-id porto-lab-valkey --node-group-id 0001
aws elasticache describe-replication-groups --replication-group-id porto-lab-valkey --query "ReplicationGroups[0].NodeGroups[0].NodeGroupMembers[].[CacheClusterId,PreferredAvailabilityZone,CurrentRole]" --output table
```

Anote **quantos segundos as escritas falharam** e **se o contador perdeu valores**.

> **Em produção:** guarde o token no **Secrets Manager** com rotação, ou use **autenticação IAM** do ElastiCache (sem senha nenhuma).

**Para aprofundar:**
[ElastiCache — guia do usuário](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html) ·
[ElastiCache — busca vetorial](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/vector-search.html) ·
[Políticas de eviction](https://redis.io/docs/latest/develop/reference/eviction/) ·
[Replicação no Valkey](https://valkey.io/topics/replication/)

---

### Etapa 4 — PostgreSQL (pgvector) e OpenSearch

**Objetivo:** os dois bancos vetoriais de longo prazo, em subnets privadas.

**Conceito.** Comparamos três "famílias" de banco vetorial:

| Família | No lab | Ponto forte | Ponto fraco |
| --- | --- | --- | --- |
| Relacional + vetor | PostgreSQL + **pgvector** | SQL, transações, filtros, expurgo simples, o time já conhece | Escala vetorial limitada |
| Motor de busca | **OpenSearch** | Busca híbrida (vetor + palavras), escala horizontal | Mais pesado para operar, custo da JVM |
| Em memória | **Valkey Search** | Latência mínima | Todo vetor ocupa RAM, que é cara |

> **Adaptação ao Free plan:** usamos **RDS PostgreSQL** `db.t4g.micro` no lugar do **Aurora**, que não é elegível. O pgvector funciona igual. Em produção, a recomendação é Aurora (storage distribuído, failover mais rápido, réplicas com pouco atraso).

Antes de aplicar, crie a role de serviço do OpenSearch (se já existir, ignore o aviso):

```powershell
aws iam create-service-linked-role --aws-service-name opensearchservice.amazonaws.com
aws opensearch list-versions --query "Versions[0:5]" --output text
```

<details>
<summary><code>infra/postgres.tf</code></summary>

```hcl
resource "aws_db_subnet_group" "pg" {
  name       = "${var.project}-pg"
  subnet_ids = aws_subnet.private[*].id
}

resource "random_password" "pg" {
  length  = 24
  special = false
}

resource "aws_db_instance" "pg" {
  identifier     = "${var.project}-pg"
  engine         = "postgres"
  engine_version = "17"
  instance_class = "db.t4g.micro"     # Free Tier; em produção: Aurora PostgreSQL

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = "lab"
  username = "lab"
  password = random_password.pg.result

  db_subnet_group_name   = aws_db_subnet_group.pg.name
  vpc_security_group_ids = [aws_security_group.data.id]
  publicly_accessible    = false

  multi_az                = false     # lab; em produção: true
  backup_retention_period = 0         # lab; em produção: conforme a política de retenção
  skip_final_snapshot     = true
  deletion_protection     = false
  apply_immediately       = true
}
```

</details>

<details>
<summary><code>infra/opensearch.tf</code></summary>

```hcl
resource "random_password" "os" {
  length           = 20
  min_upper        = 2
  min_lower        = 2
  min_numeric      = 2
  min_special      = 2
  override_special = "#!_-"
}

resource "aws_opensearch_domain" "os" {
  domain_name    = var.project
  engine_version = var.opensearch_version

  cluster_config {
    instance_type          = "t3.small.search"   # Free Tier
    instance_count         = 1
    zone_awareness_enabled = false
  }

  ebs_options {
    ebs_enabled = true
    volume_type = "gp3"
    volume_size = 10
  }

  vpc_options {
    subnet_ids         = [aws_subnet.private[0].id]
    security_group_ids = [aws_security_group.data.id]
  }

  encrypt_at_rest { enabled = true }
  node_to_node_encryption { enabled = true }

  domain_endpoint_options {
    enforce_https       = true
    tls_security_policy = "Policy-Min-TLS-1-2-2019-07"
  }

  advanced_security_options {
    enabled                        = true
    internal_user_database_enabled = true
    master_user_options {
      master_user_name     = "lab"
      master_user_password = random_password.os.result
    }
  }

  access_policies = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "*" }
      Action    = "es:*"
      Resource  = "arn:aws:es:${var.region}:*:domain/${var.project}/*"
    }]
  })
}
```

</details>

> **A `access_policy` aberta é segura aqui?** Sim, porque o controle está em três camadas: rede (VPC privada + security group), TLS obrigatório e *fine-grained access control* com usuário e senha. É o padrão recomendado pela AWS para domínios em VPC.

<details>
<summary><code>infra/outputs.tf</code> (completo)</summary>

```hcl
output "vpc_id"             { value = aws_vpc.main.id }
output "public_subnet_ids"  { value = aws_subnet.public[*].id }
output "private_subnet_ids" { value = aws_subnet.private[*].id }

output "workstation_id" { value = aws_instance.workstation.id }
output "workstation_ip" { value = aws_instance.workstation.public_ip }
output "ssh_command" {
  value = "ssh -i ~/.ssh/porto-lab ec2-user@${aws_instance.workstation.public_ip}"
}

output "valkey_primary_endpoint" {
  value = aws_elasticache_replication_group.valkey.primary_endpoint_address
}
output "valkey_reader_endpoint" {
  value = aws_elasticache_replication_group.valkey.reader_endpoint_address
}
output "valkey_auth_token" {
  value     = random_password.valkey_auth.result
  sensitive = true
}

output "pg_endpoint" { value = aws_db_instance.pg.address }
output "pg_password" {
  value     = random_password.pg.result
  sensitive = true
}

output "opensearch_endpoint" { value = aws_opensearch_domain.os.endpoint }
output "opensearch_password" {
  value     = random_password.os.result
  sensitive = true
}
```

</details>

**Completar o `.env` no EC2.** Para cada senha: no notebook, `terraform output -raw pg_password | Set-Clipboard` (e depois `opensearch_password`); no EC2, cole com o comando abaixo:

```bash
read -p "Senha do PostgreSQL: " P; echo "PG_PASSWORD=$P" >> ~/porto-lab/.env; unset P
read -p "Senha do OpenSearch: " P; echo "OS_PASSWORD=$P" >> ~/porto-lab/.env; unset P
cat >> ~/porto-lab/.env << 'EOF'
PG_HOST=<pg_endpoint>
OS_HOST=<opensearch_endpoint>
EOF
source ~/.bashrc
cut -d= -f1 ~/porto-lab/.env     # 8 variáveis
```

**Validação:**

```bash
psql "host=$PG_HOST dbname=lab user=lab password=$PG_PASSWORD sslmode=require" \
  -c "CREATE EXTENSION IF NOT EXISTS vector;" \
  -c "SELECT extversion FROM pg_extension WHERE extname = 'vector';"      # 0.8.1
curl -s -u "lab:$OS_PASSWORD" "https://$OS_HOST" | jq '.version.number'   # "2.19.0"
```

**Para aprofundar:**
[pgvector](https://github.com/pgvector/pgvector) ·
[OpenSearch Service em VPC](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/vpc.html) ·
[Fine-grained access control](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/fgac.html)

---

### Etapa 5 — Código base e conectividade

**Objetivo:** um módulo `common.py` com todas as conexões, e um teste que prova que tudo conversa.

**Conceito.**

- **Embeddings de 512 dimensões** (Titan v2 aceita 256, 512 ou 1024): metade da memória da versão de 1024, com perda pequena de qualidade. É um trade-off que o benchmark mede.
- **Vetores normalizados** (norma = 1): o produto interno passa a ser igual à similaridade de cosseno, que é mais barata de calcular.
- **Timeouts curtos no Valkey** (2 s): num failover de ~30 s, o agente não pode ficar travado esperando. É a base do "modo degradado".
- **Conexão persistente no PostgreSQL:** abrir conexão TLS a cada consulta custa ~20 ms. Em produção, usa-se um **pool de conexões** ou o **RDS Proxy**.
- **Leitura na réplica (`RR`):** útil para relatórios. Para a memória de curto prazo, leia sempre do primário: a réplica pode estar alguns milissegundos atrasada.

**Construção.** No EC2, crie o projeto Python:

```bash
cd ~/porto-lab
uv init --python 3.12 --no-readme
uv add boto3 redis "psycopg[binary]" pgvector opensearch-py langgraph pandas pyarrow duckdb numpy faker
mkdir -p lab data
```

<details>
<summary><code>lab/common.py</code></summary>

```python
import os, json
import boto3, numpy as np, redis, psycopg
from pgvector.psycopg import register_vector
from opensearchpy import OpenSearch

REGION = os.environ.get("AWS_REGION", "us-east-2")
DIM = 512                                             # Titan v2 aceita 256, 512 ou 1024
EMBED_MODEL = "amazon.titan-embed-text-v2:0"
LLM_MODEL = os.environ.get("LLM_MODEL", "us.amazon.nova-lite-v1:0")   # ou us.anthropic.claude-haiku-4-5-20251001-v1:0

bedrock = boto3.client("bedrock-runtime", region_name=REGION)

def _valkey(host, decode):
    return redis.Redis(host=host, port=6379, ssl=True,
                       password=os.environ["VALKEY_PASSWORD"],
                       decode_responses=decode,
                       socket_timeout=2, socket_connect_timeout=2,
                       retry_on_timeout=True)

R  = _valkey(os.environ["VALKEY_HOST"], False)     # bytes (vetores)
RS = _valkey(os.environ["VALKEY_HOST"], True)      # strings
RR = _valkey(os.environ["VALKEY_READER"], True)    # leituras na réplica

def embed(texts, kind=None):
    """Titan v2 normalizado: produto interno = cosseno. 'kind' mantido por compatibilidade."""
    out = []
    for t in texts:
        resp = bedrock.invoke_model(modelId=EMBED_MODEL, body=json.dumps(
            {"inputText": t, "dimensions": DIM, "normalize": True}))
        out.append(json.loads(resp["body"].read())["embedding"])
    return np.asarray(out, dtype=np.float32)

def llm(prompt, max_tokens=512, temperature=0.0):
    r = bedrock.converse(modelId=LLM_MODEL,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": temperature})
    return r["output"]["message"]["content"][0]["text"], r["usage"]

_pg = None
def pg():
    """Conexão persistente reutilizada (em produção: pool de conexões ou RDS Proxy).
    Use 'c = pg()' e nunca 'with pg() as c:', que fecharia a conexão compartilhada."""
    global _pg
    if _pg is None or _pg.closed:
        _pg = psycopg.connect(host=os.environ["PG_HOST"], dbname="lab", user="lab",
                              password=os.environ["PG_PASSWORD"], sslmode="require",
                              autocommit=True)
        register_vector(_pg)
    return _pg

_os = None
def os_client():
    global _os
    if _os is None:
        _os = OpenSearch(hosts=[{"host": os.environ["OS_HOST"], "port": 443}],
                         http_auth=("lab", os.environ["OS_PASSWORD"]),
                         use_ssl=True, verify_certs=True, timeout=30)
    return _os
```

</details>

<details>
<summary><code>lab/test_common.py</code></summary>

```python
from common import RS, RR, embed, llm, pg, os_client

print("valkey primary:", RS.ping(), "| reader:", RR.ping())
v = embed(["Bati o carro hoje, como abro o sinistro?"])
print("embedding:", v.shape, "norma²:", round(float((v ** 2).sum()), 3))
txt, usage = llm("Responda apenas a palavra: ok")
print("llm:", repr(txt), usage)
print("pgvector:", pg().execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()[0])
print("opensearch:", os_client().info()["version"]["number"])
```

</details>

**Validação:** `uv run python lab/test_common.py` mostra `True | True`, `(1, 512)` com norma² 1.0, a resposta do LLM com contagem de tokens, a versão do pgvector e a do OpenSearch.

**Para aprofundar:**
[Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html) ·
[Titan Text Embeddings](https://docs.aws.amazon.com/bedrock/latest/userguide/titan-embedding-models.html) ·
[Pool de conexões no psycopg](https://www.psycopg.org/psycopg3/docs/advanced/pool.html) ·
[RDS Proxy](https://aws.amazon.com/rds/proxy/)

---

### Etapa 6 — Volumetria

**Objetivo:** um dataset sintético com a forma de um atendimento real, e os números que alimentam o dimensionamento.

**Conceito.** Dimensiona-se pela **forma da carga**, não pela média:

- **Chegadas seguem um processo de Poisson com curva horária:** há pico no horário comercial. O **fator de pico** é a hora mais cheia dividida pela média.
- **Turnos por conversa seguem uma lognormal:** a maioria é curta, mas existe uma cauda de conversas longas. Por isso usamos p95.
- **Clientes seguem uma distribuição de Zipf limitada:** poucos voltam muito, a maioria vem uma vez. A taxa de recorrência decide quanto vale a memória de longo prazo.
- **Lei de Little:** sessões simultâneas = taxa de chegada no pico × tempo de vida da sessão na memória.

```latex
L = \lambda_{pico} \times W \qquad W = \text{duração da conversa} + \text{TTL de inatividade}
```

> **Valide sempre a distribuição do dado sintético.** A primeira versão do gerador usava `rng.zipf(1.6, N)`, uma distribuição de cauda sem limite: **um único cliente ficou com 83% dos turnos**. O problema só foi descoberto na Etapa 13 e distorceu a taxa de recorrência e a avaliação da Etapa 12 (a deduplicação aparecia como 42%, quando o valor real era 1%). A versão abaixo usa pesos por ranking (Zipf limitado) e imprime uma validação da distribuição no final.

<details>
<summary><code>lab/gen_data.py</code></summary>

```python
import numpy as np, pandas as pd, uuid
from datetime import datetime, timedelta
from faker import Faker

fake, rng = Faker("pt_BR"), np.random.default_rng(42)
N_CUSTOMERS, DAYS, SESSIONS_PER_DAY = 5_000, 7, 3_000
CHANNELS = {"whatsapp": .55, "app": .20, "voz": .15, "webchat": .10}
INTENTS = {
    "sinistro_auto": ["Bati o carro hoje, placa {placa}, como abro o sinistro?",
                      "Preciso de guincho, estou na {rua}", "Prefiro oficina perto de casa"],
    "segunda_via": ["Quero a segunda via do boleto, meu CPF é {cpf}",
                    "O boleto venceu ontem, ainda posso pagar?", "Prefiro receber por e-mail"],
    "assistencia": ["Estourou um cano aqui em casa", "Preciso de chaveiro urgente",
                    "Só consigo atender depois das 18h"],
    "cotacao": ["Quero cotar seguro para meu carro novo", "Tenho dois filhos que dirigem"],
    "status_sinistro": ["Qual o status do meu sinistro?", "Já liberaram o conserto?"],
}
BOT = ["Entendi. Vou verificar isso para você agora mesmo.",
       "Certo! Para seguir, preciso confirmar alguns dados da sua apólice.",
       "Pronto, registrei sua solicitação. O protocolo foi enviado por mensagem."]
HOURLY = np.array([1,1,1,1,1,2,4,7,9,10,10,9,8,9,9,8,7,7,6,5,4,3,2,1], float)
HOURLY /= HOURLY.sum()

# Distribuição de clientes: Zipf LIMITADO por ranking.
# Cada cliente recebe um peso pela posição num ranking aleatório (1º, 2º, ..., 5.000º).
# (A versão anterior, rng.zipf(1.6, N), tinha cauda sem limite: um cliente chegou a 83% do volume.)
customers = [f"C{i:06d}" for i in range(N_CUSTOMERS)]
ranks = rng.permutation(np.arange(1, N_CUSTOMERS + 1))
weights = 1.0 / ranks ** 1.1
weights /= weights.sum()

sessions, turns = [], []
start = datetime(2026, 11, 2)
for d in range(DAYS):
    for _ in range(rng.poisson(SESSIONS_PER_DAY)):
        sid, cid = str(uuid.uuid4()), str(rng.choice(customers, p=weights))
        ch = str(rng.choice(list(CHANNELS), p=list(CHANNELS.values())))
        intent = str(rng.choice(list(INTENTS)))
        ts = start + timedelta(days=d, hours=int(rng.choice(24, p=HOURLY)),
                               seconds=int(rng.integers(0, 3600)))
        n_turns = int(np.clip(round(rng.lognormal(np.log(8), 0.5)), 2, 60))
        sessions.append(dict(session_id=sid, customer_id=cid, channel=ch,
                             intent=intent, started_at=ts, turns=n_turns))
        for t in range(n_turns):
            user = t % 2 == 0
            text = (rng.choice(INTENTS[intent]) if user else rng.choice(BOT)).format(
                placa=fake.license_plate(), cpf=fake.cpf(), rua=fake.street_name())
            ts += timedelta(seconds=float(rng.exponential(25 if user else 3)))
            turns.append(dict(session_id=sid, customer_id=cid, turn=t,
                              role="user" if user else "assistant", text=str(text), ts=ts))

s_df, t_df = pd.DataFrame(sessions), pd.DataFrame(turns)
s_df.to_parquet("data/sessions.parquet")
t_df.to_parquet("data/turns.parquet")
print(len(sessions), "sessões,", len(turns), "turnos")

# Validação da distribuição: o que faltou na primeira versão
por_cliente = s_df.customer_id.value_counts()
print(f"Clientes distintos: {len(por_cliente)} de {N_CUSTOMERS}")
print(f"Maior cliente: {por_cliente.iloc[0]} sessões ({100 * por_cliente.iloc[0] / len(s_df):.1f}% do volume)")
print(f"Top 10 clientes: {100 * por_cliente.head(10).sum() / len(s_df):.1f}% do volume")
print(f"Clientes com 1 sessão: {100 * (por_cliente == 1).mean():.1f}%")
```

</details>

<details>
<summary><code>lab/analyze_volume.py</code></summary>

```python
import duckdb

Q = {
    "1. Sessões por hora (média diária)": """
        SELECT hour(started_at) AS h, round(count(*) / 7.0) AS sessoes
        FROM 'data/sessions.parquet' GROUP BY 1 ORDER BY 1""",
    "2. Turnos por sessão (p50, p95, p99)": """
        SELECT quantile_cont(turns, [0.5, 0.95, 0.99]) FROM 'data/sessions.parquet'""",
    "3. Bytes por turno (p50, p95, p99)": """
        SELECT quantile_cont(strlen(text), [0.5, 0.95, 0.99]) FROM 'data/turns.parquet'""",
    "4. Duração da sessão em segundos (p50, p95)": """
        SELECT quantile_cont(dur, [0.5, 0.95]) FROM (
            SELECT epoch(max(ts)) - epoch(min(ts)) AS dur
            FROM 'data/turns.parquet' GROUP BY session_id)""",
    "5. % de clientes recorrentes": """
        SELECT round(100 * avg((n > 1)::INT), 1) FROM (
            SELECT customer_id, count(*) n FROM 'data/sessions.parquet' GROUP BY 1)""",
    "6. Mix por canal (%)": """
        SELECT channel, round(count(*) * 100.0 / sum(count(*)) OVER (), 1)
        FROM 'data/sessions.parquet' GROUP BY 1 ORDER BY 2 DESC""",
}

for title, sql in Q.items():
    print(f"\n{title}")
    for row in duckdb.sql(sql).fetchall():      # nas versões novas do DuckDB não existe .fetchone() em relations
        print("  ", row)
```

</details>

**Validação:** `uv run python lab/gen_data.py` gera ~21 mil sessões e ~190 mil turnos, e imprime a validação da distribuição. Depois, `uv run python lab/analyze_volume.py`.

**Como ler os resultados** (valores obtidos no lab, com o gerador corrigido):

| Métrica | Valor | Uso |
| --- | --- | --- |
| Sessões e turnos | 20.959 e 189.592 | Volume de 7 dias |
| Média e pico por hora | 124,8 e 236 | Fator de pico = **1,9** |
| Turnos por sessão (p95) | 18 | Tamanho da janela de curto prazo |
| Bytes por turno (p95) | 74 | Tamanho bruto da sessão (~1,3 KB) |
| Duração (p50 / p95) | 87 s / 267 s | Entra no W da Lei de Little |
| Clientes recorrentes | **50,4%** | Justifica a memória de longo prazo |
| Maior cliente / 10 maiores | 15,6% / 42,7% do volume | Valida a distribuição (era 83% na versão com erro) |
| Clientes com uma única sessão | 49,6% | Metade dos clientes nunca volta |
| Concorrência no pico | 0,066/s × (267 + 1.800) s ≈ **136 sessões** | Dimensiona a memória de curto prazo |

> **O insight desta etapa:** a conversa dura 87 s, mas a sessão fica 30 min na memória por causa do TTL. **O TTL responde por 87% do tempo de vida.** A decisão de negócio "quanto esperar o cliente voltar" pesa mais no dimensionamento do que o tamanho da conversa.

> **Limitação do dado sintético:** os textos são frases curtas de template. Respostas reais de LLM têm de 300 a 1.500 bytes. Com dados reais, a sessão pode ser 10 a 20 vezes maior.

**Para aprofundar:**
[Lei de Little](https://en.wikipedia.org/wiki/Little%27s_law) ·
[DuckDB — funções de agregação](https://duckdb.org/docs/stable/sql/functions/aggregates)

---


### Etapa 7 — Cache técnico

**Objetivo:** um cache que protege sistemas lentos e o LLM, com os três problemas clássicos resolvidos.

**Conceito.** O padrão é o **cache-aside**: a aplicação procura no cache; se não achar (*miss*), busca na origem e grava com TTL. Os três problemas de produção:

| Problema | O que acontece | Solução |
| --- | --- | --- |
| **Expiração sincronizada** | Muitas chaves criadas juntas expiram juntas e derrubam a origem | Somar um *jitter* aleatório ao TTL |
| **Cache stampede** | Uma chave muito acessada expira e centenas de requisições vão à origem ao mesmo tempo | Um lock curto (`SET NX PX`): só um processo recalcula |
| **Abuso ou loop** | Um cliente ou bot dispara mensagens sem parar | Rate limit com `INCR` + `EXPIRE` por janela de tempo |

<details>
<summary><code>lab/tech_cache.py</code></summary>

```python
import json, random, time
from common import RS

CALLS = {"api": 0}

def fake_policy_api(policy_id):            # simula um sistema legado lento
    CALLS["api"] += 1
    time.sleep(0.4)
    return {"policy_id": policy_id, "status": "ativa", "produto": "Auto", "franquia": 3500}

def get_policy(policy_id, ttl=300):
    key = f"cache:policy:{policy_id}"
    if (hit := RS.get(key)) is not None:
        return json.loads(hit), "HIT"
    lock = f"lock:{key}"
    if RS.set(lock, "1", nx=True, px=2000):        # só um processo recalcula
        try:
            data = fake_policy_api(policy_id)
            RS.set(key, json.dumps(data), ex=ttl + random.randint(0, ttl // 10))  # TTL + jitter
            return data, "MISS"
        finally:
            RS.delete(lock)
    time.sleep(0.05)                                 # outro processo está recalculando
    return get_policy(policy_id, ttl)

def allow_request(customer_id, limit=20, window=60):   # rate limit por janela fixa
    key = f"rl:{customer_id}:{int(time.time() // window)}"
    pipe = RS.pipeline()
    pipe.incr(key)
    pipe.expire(key, window)
    count, _ = pipe.execute()
    return count <= limit
```

</details>

<details>
<summary><code>lab/test_cache.py</code></summary>

```python
import time
from concurrent.futures import ThreadPoolExecutor
from tech_cache import get_policy, allow_request, CALLS
from common import RS

RS.delete("cache:policy:AP-1")
with ThreadPoolExecutor(50) as ex:
    results = list(ex.map(lambda _: get_policy("AP-1")[1], range(50)))
print(f"1. Stampede: {results.count('MISS')} MISS, {results.count('HIT')} HIT, "
      f"chamadas à API legada: {CALLS['api']}")

RS.delete("cache:policy:AP-2")
t = time.perf_counter(); get_policy("AP-2"); miss = (time.perf_counter() - t) * 1000
t = time.perf_counter(); get_policy("AP-2"); hit = (time.perf_counter() - t) * 1000
print(f"2. Latência: MISS {miss:.0f} ms | HIT {hit:.2f} ms | {miss / hit:.0f}x mais rápido")

ttls = []
for i in range(20):
    RS.delete(f"cache:policy:J{i}")
    get_policy(f"J{i}")
    ttls.append(RS.ttl(f"cache:policy:J{i}"))
print(f"3. TTLs (base 300 s + jitter): min {min(ttls)} s, max {max(ttls)} s")

ok = sum(allow_request("C-TESTE") for _ in range(25))
print(f"4. Rate limit: {ok} de 25 aceitas (limite 20/min)")
```

</details>

**Validação:** 1 chamada à API em 50 requisições; HIT centenas de vezes mais rápido que MISS; TTLs entre 300 e 330 s; 20 de 25 aceitas.

**Para aprofundar:**
[AWS — caching best practices](https://aws.amazon.com/caching/best-practices/) ·
[EXPIRE e como a expiração funciona](https://redis.io/docs/latest/commands/expire/) ·
[Lock distribuído e seus limites (Martin Kleppmann)](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)

---

### Etapa 8 — Memória de curto prazo

**Objetivo:** guardar a conversa ativa de forma omnicanal, com expiração automática e sem conflitos entre canais.

**Conceito.**

- **Estruturas:** um **Stream** para os turnos (lista ordenada, só cresce, limitada por `MAXLEN`), um **Hash** para o estado (canal atual, contadores, slots preenchidos) e uma **String** para o resumo.
- **Chave por cliente, não por canal:** `stm:{customer_id}:{session_id}:...`. O cliente que começa no WhatsApp e liga para a central mantém o contexto.
- **Hash tag `{customer_id}`:** em cluster mode, tudo entre chaves vai para o mesmo nó, o que permite transações e expurgo do cliente inteiro de uma vez.
- **TTL deslizante:** cada mensagem renova o tempo de vida de todas as chaves da sessão.
- **Controle otimista de concorrência:** `WATCH` + número de versão. Se dois canais alteram o mesmo dado ao mesmo tempo, o segundo recebe "falhou" em vez de sobrescrever em silêncio.

<details>
<summary><code>lab/stm.py</code></summary>

```python
import time, redis
from common import RS

SESSION_TTL = 1800        # 30 min de inatividade
MAX_TURNS = 40            # janela bruta; o que sai daqui vira resumo

def k(cid, sid, kind):
    return f"stm:{{{cid}}}:{sid}:{kind}"      # -> stm:{C000123}:<sid>:turns

def append_turn(cid, sid, role, text, channel):
    pipe = RS.pipeline(transaction=True)                   # MULTI/EXEC
    pipe.xadd(k(cid, sid, "turns"), {"role": role, "text": text, "channel": channel},
              maxlen=MAX_TURNS, approximate=True)
    pipe.hset(k(cid, sid, "state"), mapping={"last_channel": channel, "updated_at": time.time()})
    pipe.hincrby(k(cid, sid, "state"), "turn_count", 1)
    for kind in ("turns", "state", "summary"):
        pipe.expire(k(cid, sid, kind), SESSION_TTL)        # TTL deslizante
    pipe.sadd(f"idx:{{{cid}}}:sessions", sid)              # índice para o expurgo LGPD
    pipe.execute()

def get_context(cid, sid, last_n=10):
    turns = RS.xrevrange(k(cid, sid, "turns"), count=last_n)[::-1]
    return {"summary": RS.get(k(cid, sid, "summary")) or "",
            "state": RS.hgetall(k(cid, sid, "state")),
            "turns": [f"{f['role']}: {f['text']}" for _, f in turns]}

def set_slot(cid, sid, slot, value, expected_version):
    """Controle otimista: falha se outro canal mudou o estado antes."""
    key = k(cid, sid, "state")
    with RS.pipeline() as pipe:
        while True:
            try:
                pipe.watch(key)
                if int(pipe.hget(key, "version") or 0) != expected_version:
                    pipe.unwatch()
                    return False
                pipe.multi()
                pipe.hset(key, mapping={slot: value, "version": expected_version + 1})
                pipe.execute()
                return True
            except redis.WatchError:
                continue
```

</details>

<details>
<summary><code>lab/test_stm.py</code></summary>

```python
import threading, time, uuid
import pandas as pd
from stm import append_turn, get_context, set_slot, k, SESSION_TTL
from common import RS

t = pd.read_parquet("data/turns.parquet")
s = pd.read_parquet("data/sessions.parquet")[["session_id", "channel"]]
day = t.merge(s, on="session_id")
day = day[day.ts.dt.date == day.ts.dt.date.min()]
n = day.session_id.nunique()

before = RS.info("memory")["used_memory"]
t0 = time.perf_counter()
for r in day.itertuples():
    append_turn(r.customer_id, r.session_id, r.role, r.text, r.channel)
secs = time.perf_counter() - t0
after = RS.info("memory")["used_memory"]

medido = (after - before) / n
bruto = day.groupby("session_id").text.apply(lambda x: x.str.len().sum()).mean()
print(f"1. {n} sessões, {len(day)} turnos em {secs:.0f} s ({len(day) / secs:.0f} escritas/s)")
print(f"   Memória medida: {medido:.0f} B/sessão | texto bruto: {bruto:.0f} B | overhead {medido / bruto:.1f}x")
r0 = day.iloc[0]
for kind in ("turns", "state"):
    print(f"   MEMORY USAGE {kind}: {RS.memory_usage(k(r0.customer_id, r0.session_id, kind))} B")

cid, sid = "C-OMNI", str(uuid.uuid4())
append_turn(cid, sid, "user", "Bati o carro, como abro o sinistro?", "whatsapp")
append_turn(cid, sid, "assistant", "Vou abrir o sinistro para você.", "whatsapp")
append_turn(cid, sid, "user", "Oi, falei com vocês no WhatsApp agora há pouco", "voz")
ctx = get_context(cid, sid)
print(f"2. Omnicanal: {len(ctx['turns'])} turnos | último canal: {ctx['state']['last_channel']}")

RS.hset(k(cid, sid, "state"), "version", 0)
results = {}
def worker(canal, placa):
    results[canal] = set_slot(cid, sid, "placa", placa, expected_version=0)
threads = [threading.Thread(target=worker, args=a) for a in [("whatsapp", "ABC1D23"), ("voz", "XYZ9K88")]]
[th.start() for th in threads]; [th.join() for th in threads]
print(f"3. Concorrência: {results} | valor final: {RS.hget(k(cid, sid, 'state'), 'placa')}")

time.sleep(3)
print(f"4. TTL antes da nova mensagem: {RS.ttl(k(cid, sid, 'turns'))} s", end=" | ")
append_turn(cid, sid, "user", "Ainda está aí?", "voz")
print(f"depois: {RS.ttl(k(cid, sid, 'turns'))} s (máximo {SESSION_TTL})")
```

</details>

**Validação:** omnicanal com 3 turnos e último canal `voz`; concorrência com um `True` e um `False`; TTL voltando a 1800 s.

> **O achado desta etapa:** o lab mediu **7.944 bytes por sessão para 437 bytes de texto (overhead de 18×)**. Não é desperdício: o Stream reserva blocos de ~4 KB. A memória por sessão segue **custo fixo + custo variável**, e não "texto × fator". Com mensagens reais (maiores), o overhead cai para 1,3× a 2×.
>
> ```latex
> B_{sessão} \approx C_{fixo} (4 \text{ a } 8 \text{ KB}) + k \cdot B_{texto}
> ```

**Para aprofundar:**
[Streams](https://redis.io/docs/latest/develop/data-types/streams/) ·
[Transações e WATCH](https://redis.io/docs/latest/develop/interact/transactions/) ·
[Especificação do Cluster (slots e hash tags)](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/) ·
[Otimização de memória](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/memory-optimization/)

---

### Etapa 9 — Memória de longo prazo

**Objetivo:** ao fim de cada sessão, transformar a conversa em memórias úteis e gravá-las nos três bancos vetoriais.

**Conceito.** Os tipos de memória de longo prazo (classificação do paper CoALA, usada também pelo LangGraph e pelo AgentCore):

| Tipo | O que guarda | Exemplo |
| --- | --- | --- |
| **Fato** (semântica) | Característica estável do cliente | "Tem dois filhos que dirigem o carro segurado" |
| **Preferência** | Como o cliente gosta de ser atendido | "Prefere receber boletos por e-mail" |
| **Episódio** | O que aconteceu e como terminou | "Em 05/11/2026 abriu sinistro de colisão; aguarda vistoria" |

O pipeline: **mascarar PII → LLM extrai as memórias em JSON → embedding → deduplicação → gravação**. A deduplicação compara a nova memória com a mais parecida do mesmo cliente: acima de 0,92 de similaridade, atualiza em vez de inserir.

A extração roda **fora do caminho crítico** (depois que a sessão termina), porque custa ~1 s e tokens de LLM.

<details>
<summary><code>lab/pii.py</code></summary>

```python
import re
PATTERNS = {
    "CPF":      r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b",
    "PLACA":    r"\b[A-Z]{3}-?\d[A-Z0-9]\d{2}\b",
    "EMAIL":    r"\b[\w.+-]+@[\w-]+\.[\w.]+\b",
    "TELEFONE": r"\(?\b\d{2}\)?\s?9?\d{4}-?\d{4}\b",
}

def mask(text):
    found = []
    for label, rx in PATTERNS.items():
        found += [label] * len(re.findall(rx, text))
        text = re.sub(rx, f"<{label}>", text)
    return text, found
```

</details>

<details>
<summary><code>lab/ltm.py</code></summary>

```python
import json, re, time, uuid
from common import R, RS, pg, os_client, embed, llm, DIM
from pii import mask
from stm import k, get_context, SESSION_TTL

def setup():
    c = pg()
    c.execute(f"""CREATE TABLE IF NOT EXISTS memories (
        id uuid PRIMARY KEY, customer_id text NOT NULL, kind text NOT NULL,
        content text NOT NULL, embedding vector({DIM}) NOT NULL,
        embed_model text DEFAULT 'titan-embed-text-v2-{DIM}',
        importance real DEFAULT 0.5, created_at timestamptz DEFAULT now(),
        last_access timestamptz DEFAULT now(), expires_at timestamptz,
        source_session text, legal_basis text DEFAULT 'execucao_contrato')""")
    c.execute("""CREATE INDEX IF NOT EXISTS memories_hnsw ON memories
        USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)""")
    c.execute("CREATE INDEX IF NOT EXISTS memories_cust ON memories (customer_id, created_at DESC)")
    OS = os_client()
    if not OS.indices.exists(index="memories"):
        OS.indices.create(index="memories", body={
            "settings": {"index": {"knn": True}},
            "mappings": {"properties": {
                "customer_id": {"type": "keyword"}, "kind": {"type": "keyword"},
                "content": {"type": "text", "analyzer": "brazilian"},
                "importance": {"type": "float"}, "created_at": {"type": "date"},
                "embedding": {"type": "knn_vector", "dimension": DIM, "method": {
                    "name": "hnsw", "engine": "faiss", "space_type": "innerproduct",
                    "parameters": {"m": 16, "ef_construction": 128}}}}}})
    try:
        R.execute_command("FT.CREATE", "idx:ltm", "ON", "HASH", "PREFIX", "1", "ltm:",
            "SCHEMA", "customer_id", "TAG", "kind", "TAG", "importance", "NUMERIC",
            "created_at", "NUMERIC", "embedding", "VECTOR", "HNSW", "6",
            "TYPE", "FLOAT32", "DIM", str(DIM), "DISTANCE_METRIC", "COSINE")
    except Exception as e:
        print("valkey:", e)
    print("setup ok")

def write_memory(cid, kind, content, importance, sid, days=365):
    content, _ = mask(content)
    vec = embed([content])[0]
    c = pg()
    row = c.execute("""SELECT id, 1 - (embedding <=> %s) FROM memories
        WHERE customer_id = %s ORDER BY embedding <=> %s LIMIT 1""", (vec, cid, vec)).fetchone()
    if row and row[1] > 0.92:            # dedup: quase igual vira atualização
        c.execute("""UPDATE memories SET content = %s, last_access = now(),
            importance = GREATEST(importance, %s) WHERE id = %s""", (content, importance, row[0]))
        return "updated"                 # atenção: só o PostgreSQL é atualizado (ver achados)
    mid = uuid.uuid4()
    c.execute("""INSERT INTO memories (id, customer_id, kind, content, embedding,
        importance, expires_at, source_session)
        VALUES (%s, %s, %s, %s, %s, %s, now() + make_interval(days => %s), %s)""",
        (mid, cid, kind, content, vec, importance, days, sid))
    ts = time.time()
    os_client().index(index="memories", id=str(mid), body={"customer_id": cid, "kind": kind,
        "content": content, "importance": importance, "created_at": int(ts * 1000),
        "embedding": vec.tolist()})
    key = f"ltm:{{{cid}}}:{mid}"
    R.hset(key, mapping={"customer_id": cid, "kind": kind, "content": content,
        "importance": importance, "created_at": ts, "embedding": vec.tobytes()})
    R.expire(key, days * 86400)          # o Valkey expira junto com o expires_at
    R.sadd(f"idx:{{{cid}}}:ltm", str(mid))
    return "inserted"

EXTRACT = """Você extrai memórias de longo prazo de um atendimento de seguros.
Responda SOMENTE com JSON válido, sem texto antes ou depois:
{"memories": [{"kind": "fato|preferencia|episodio", "content": "...", "importance": 0.0}]}
Regras: guarde só o que for útil em atendimentos futuros; nunca inclua CPF, placa,
telefone ou e-mail; um único episodio resume o que aconteceu e como terminou;
no máximo 5 itens; importance entre 0.0 e 1.0.
Conversa:
<CONVERSA>"""

def parse_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)        # modelos menores às vezes escrevem texto em volta
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}

def end_session(cid, sid):
    turns = [f"{f[b'role'].decode()}: {f[b'text'].decode()}"
             for _, f in R.xrange(k(cid, sid, "turns"))]
    conv, _ = mask("\n".join(turns))
    txt, usage = llm(EXTRACT.replace("<CONVERSA>", conv), max_tokens=800)
    items = parse_json(txt).get("memories", [])
    results = [write_memory(cid, m.get("kind", "fato"), m["content"],
                            float(m.get("importance", 0.5)), sid)
               for m in items if m.get("content")]
    with open(f"data/canonical_{time.strftime('%Y%m%d')}.jsonl", "a") as f:   # simula o S3
        f.write(json.dumps({"customer_id": cid, "session_id": sid, "turns": turns}) + "\n")
    return results, usage, len(items) == 0 and bool(txt.strip())

def maybe_summarize(cid, sid, every=10):
    count = int(RS.hget(k(cid, sid, "state"), "turn_count") or 0)
    if count == 0 or count % every:
        return
    ctx = get_context(cid, sid, last_n=every)
    prompt = (f"Resumo anterior: {ctx['summary']}\nNovos turnos:\n" + "\n".join(ctx["turns"]) +
              "\nAtualize o resumo em até 5 linhas: pendências, decisões e dados do caso, sem CPF ou placa.")
    RS.set(k(cid, sid, "summary"), mask(llm(prompt)[0])[0], ex=SESSION_TTL)
```

</details>

<details>
<summary><code>lab/load_ltm.py</code></summary>

```python
import time
import pandas as pd
from stm import append_turn, k
from ltm import setup, end_session
from common import RS

setup()
s = pd.read_parquet("data/sessions.parquet")
t = pd.read_parquet("data/turns.parquet")

freq = s.customer_id.value_counts()
recorrentes = freq[freq >= 3].index
amostra = (s[s.customer_id.isin(recorrentes) & (s.started_at.dt.day >= 5)]
           .sort_values("started_at").head(60))

stats = {"inserted": 0, "updated": 0, "falhas_json": 0, "in": 0, "out": 0}
t0 = time.perf_counter()
for sess in amostra.itertuples():
    RS.delete(k(sess.customer_id, sess.session_id, "turns"), k(sess.customer_id, sess.session_id, "state"))
    for r in t[t.session_id == sess.session_id].itertuples():
        append_turn(r.customer_id, r.session_id, r.role, r.text, sess.channel)
    results, usage, falhou = end_session(sess.customer_id, sess.session_id)
    for x in results:
        stats[x] += 1
    stats["falhas_json"] += falhou
    stats["in"] += usage["inputTokens"]; stats["out"] += usage["outputTokens"]
    print(".", end="", flush=True)

n = len(amostra)
print(f"\n{n} sessões em {time.perf_counter() - t0:.0f} s | {stats}")
print(f"Tokens por sessão: {stats['in'] / n:.0f} entrada, {stats['out'] / n:.0f} saída")
```

</details>

**Validação e avaliação de qualidade:**

```bash
uv run python lab/load_ltm.py
psql "host=$PG_HOST dbname=lab user=lab password=$PG_PASSWORD sslmode=require" \
  -c "SELECT kind, count(*) FROM memories GROUP BY 1;" \
  -c "SELECT customer_id, kind, round(importance::numeric, 2) AS imp, left(content, 80) FROM memories ORDER BY customer_id LIMIT 15;" \
  -c "SELECT count(*) AS possivel_pii FROM memories WHERE content ~ '\d{3}\.?\d{3}\.?\d{3}-?\d{2}' OR content ~ '[A-Z]{3}-?\d[A-Z0-9]\d{2}';"
```

Leia as memórias e classifique cada uma: **útil**, **ruído sobre o bot**, **redundante** ou **com tempo relativo** ("ontem"). Esse é o jeito mais simples de avaliar um prompt de extração.

> **Custo da extração (o achado mais importante do lab):** 272 tokens de entrada e 97 de saída por sessão. Com Claude Haiku 4.5 (US$ 1 / US$ 5 por milhão de tokens), dá ~US$ 0,00076 por sessão. Em 500 mil sessões/dia, são **~US$ 11 mil por mês só para extrair memórias**, muito mais do que a infraestrutura de memória. Alavancas: extrair só de sessões relevantes, usar o modelo mais barato que mantenha a qualidade e usar **inferência em lote** (50% de desconto).

**Para aprofundar:**
[LangGraph — conceitos de memória](https://docs.langchain.com/oss/python/langgraph/memory) ·
[CoALA: Cognitive Architectures for Language Agents](https://arxiv.org/abs/2309.02427) ·
[MemGPT](https://arxiv.org/abs/2310.08560) ·
[AgentCore — memória de longo prazo em detalhe](https://aws.amazon.com/blogs/machine-learning/building-smarter-ai-agents-agentcore-long-term-memory-deep-dive) ·
[Bedrock — inferência em lote](https://docs.aws.amazon.com/bedrock/latest/userguide/batch-inference.html)

---

### Etapa 10 — Recuperação nos três stores

**Objetivo:** buscar as memórias certas de um cliente nos três bancos e comparar qualidade e latência.

**Conceito.**

1. **Filtro por cliente é obrigatório.** Sem ele, a memória de um cliente aparece para outro: vazamento de dados.
2. **Ranking combinado** (inspirado no paper *Generative Agents*):

    ```latex
    \text{score} = 0{,}6 \cdot \text{similaridade} + 0{,}25 \cdot 0{,}5^{\,idade/90\,dias} + 0{,}15 \cdot \text{importância}
    ```

3. **Busca híbrida com RRF** (*Reciprocal Rank Fusion*): combina as posições da busca vetorial e da BM25, sem precisar que os scores estejam na mesma escala.
4. **O planejador do PostgreSQL decide sozinho:** com poucas linhas por cliente, ele ignora o HNSW e faz uma busca exata (recall de 100%). O HNSW só entra em tabelas grandes.

<details>
<summary><code>lab/retrieve.py</code></summary>

```python
import time
from common import R, pg, os_client, embed

def qv(text):
    """Embedding da pergunta (uma chamada ao Bedrock)."""
    return embed([text])[0]

def score(sim, created_at, importance, half_life_days=90, w=(0.6, 0.25, 0.15)):
    recency = 0.5 ** (((time.time() - created_at) / 86400) / half_life_days)
    return w[0] * sim + w[1] * recency + w[2] * importance

def search_pg(cid, q, text=None, k=5, candidates=20, iterative=True, ef=40):
    c = pg()
    c.execute(f"SET hnsw.ef_search = {int(ef)}")
    c.execute(f"SET hnsw.iterative_scan = {'relaxed_order' if iterative else 'off'}")
    rows = c.execute("""SELECT content, 1 - (embedding <=> %s), extract(epoch FROM created_at), importance
        FROM memories
        WHERE customer_id = %s AND (expires_at IS NULL OR expires_at > now())
        ORDER BY embedding <=> %s LIMIT %s""", (q, cid, q, candidates)).fetchall()
    ranked = [(r[0], score(float(r[1]), float(r[2]), float(r[3]))) for r in rows]
    return sorted(ranked, key=lambda x: -x[1])[:k]

def rrf(result_lists, c=60):
    scores, docs = {}, {}
    for hits in result_lists:
        for rank, h in enumerate(hits):
            scores[h["_id"]] = scores.get(h["_id"], 0) + 1 / (c + rank + 1)
            docs[h["_id"]] = h["_source"]["content"]
    return [(docs[i], s) for i, s in sorted(scores.items(), key=lambda x: -x[1])]

def search_os(cid, q, text=None, k=5, candidates=20):
    OS, flt = os_client(), {"term": {"customer_id": cid}}
    knn = OS.search(index="memories", body={"size": candidates, "_source": ["content"],
        "query": {"knn": {"embedding": {"vector": q.tolist(), "k": candidates, "filter": flt}}}})["hits"]["hits"]
    lists = [knn]
    if text:                                   # parte léxica (BM25) da busca híbrida
        lists.append(OS.search(index="memories", body={"size": candidates, "_source": ["content"],
            "query": {"bool": {"filter": [flt], "must": [{"match": {"content": text}}]}}})["hits"]["hits"])
    return rrf(lists)[:k]

def search_valkey(cid, q, text=None, k=5):
    res = R.execute_command("FT.SEARCH", "idx:ltm",
        f"(@customer_id:{{{cid}}})=>[KNN {k} @embedding $v]",
        "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
    out = []
    for i in range(1, len(res), 2):            # [total, chave, [campo, valor, ...], ...]
        f = dict(zip(res[i + 1][::2], res[i + 1][1::2]))
        dist = next(v for kk, v in f.items() if kk.endswith(b"score"))
        out.append((f[b"content"].decode(), 1 - float(dist)))   # distância cosseno → similaridade
    return out
```

</details>

<details>
<summary><code>lab/test_retrieve.py</code></summary>

```python
import time, numpy as np
from common import pg
from retrieve import qv, search_pg, search_os, search_valkey

STORES = [("pgvector", search_pg), ("opensearch", search_os), ("valkey", search_valkey)]

custs = [r[0] for r in pg().execute("""SELECT customer_id FROM memories
    GROUP BY 1 ORDER BY count(*) DESC LIMIT 2""").fetchall()]

for cid in custs:
    for text in ["Como está o meu sinistro?", "Como prefiro receber o boleto?"]:
        q = qv(text)
        print(f"\n=== {cid} | {text}")
        for name, fn in STORES:
            for content, s in fn(cid, q, text, k=3):
                print(f"  {name:10s} {s:.3f}  {content[:70]}")

text = "Como está o meu sinistro?"
q, cid = qv(text), custs[0]
print("\nLatência (30 consultas, vetor pronto):")
for name, fn in STORES:
    lat = []
    for _ in range(30):
        t = time.perf_counter(); fn(cid, q, text, k=5); lat.append((time.perf_counter() - t) * 1000)
    print(f"  {name:10s} p50 {np.percentile(lat, 50):6.1f} ms | p95 {np.percentile(lat, 95):6.1f} ms")

lat = []
for _ in range(10):
    t = time.perf_counter(); qv(text); lat.append((time.perf_counter() - t) * 1000)
print(f"  {'embedding':10s} p50 {np.percentile(lat, 50):6.1f} ms | p95 {np.percentile(lat, 95):6.1f} ms")

plan = pg().execute("""EXPLAIN SELECT id FROM memories WHERE customer_id = %s
    ORDER BY embedding <=> %s LIMIT 20""", (cid, q)).fetchall()
print("\nPlano do PostgreSQL:")
for row in plan:
    print("  ", row[0][:120])
```

</details>

**Validação:** os três stores retornam memórias do cliente certo. Compare **a ordem** dos resultados, não os scores (cada banco usa uma escala diferente).

| Etapa (lab) | p50 | p95 |
| --- | --- | --- |
| pgvector (conexão persistente) | 1,5 ms | 2,5 ms |
| pgvector (conexão nova por consulta) | 24,8 ms | 39,7 ms |
| Valkey | 1,2 ms | 1,5 ms |
| OpenSearch (k-NN + BM25) | 44,8 ms | 67,5 ms |
| Embedding da pergunta (Bedrock) | 80,8 ms | 111,6 ms |

> **Lições:** (1) o **embedding da pergunta é a etapa mais lenta** da recuperação; (2) no volume de memórias de um cliente, **pgvector e Valkey empatam**; (3) reutilizar conexões reduziu a latência do pgvector em **16×**, um viés de medição que precisa ser controlado em qualquer benchmark.

**Para aprofundar:**
[Generative Agents (recência, importância, relevância)](https://arxiv.org/abs/2304.03442) ·
[pgvector — iterative index scans](https://github.com/pgvector/pgvector#iterative-index-scans) ·
[Reciprocal Rank Fusion (paper original)](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf) ·
[Valkey Search](https://valkey.io/topics/search/)

---

### Etapa 11 — Agente LangGraph e semantic cache

**Objetivo:** um agente que usa as quatro camadas em cada mensagem, com tempo medido por etapa.

**Conceito.** O **LangGraph** descreve o agente como um **grafo de estados**: cada nó faz uma coisa e passa o estado adiante. Isso deixa explícito **quando** cada camada de memória é lida e escrita.

```text
guard → embed → try_cache ─(hit)───────────────→ persist → FIM
                    └─(miss)→ load_memory → respond ↗
```

O **semantic cache** guarda respostas de perguntas frequentes e as reaproveita para perguntas parecidas, sem chamar o LLM. Ele **só é seguro para respostas genéricas** (FAQ, primeiro turno, cliente sem memória). Nunca para respostas personalizadas.

<details>
<summary><code>lab/semantic_cache.py</code></summary>

```python
import hashlib
from common import R, DIM

THRESHOLD = 0.93

def setup():
    try:
        R.execute_command("FT.CREATE", "idx:scache", "ON", "HASH", "PREFIX", "1", "sc:",
            "SCHEMA", "intent", "TAG", "embedding", "VECTOR", "HNSW", "6",
            "TYPE", "FLOAT32", "DIM", str(DIM), "DISTANCE_METRIC", "COSINE")
    except Exception as e:
        print("valkey:", e)

def lookup(q, intent):
    """Devolve (resposta ou None, similaridade do vizinho mais próximo)."""
    res = R.execute_command("FT.SEARCH", "idx:scache",
        f"(@intent:{{{intent}}})=>[KNN 1 @embedding $v]",
        "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
    if res[0] == 0:
        return None, 0.0
    f = dict(zip(res[2][::2], res[2][1::2]))
    sim = 1 - float(next(v for kk, v in f.items() if kk.endswith(b"score")))
    return (f[b"answer"].decode() if sim >= THRESHOLD else None), sim

def store(question, intent, answer, q, ttl=86400):
    key = "sc:" + hashlib.sha1(question.encode()).hexdigest()
    R.hset(key, mapping={"intent": intent, "question": question,
                         "answer": answer, "embedding": q.tobytes()})
    R.expire(key, ttl)
```

</details>

<details>
<summary><code>lab/agent.py</code></summary>

```python
import time, uuid
from typing import TypedDict
import numpy as np
from langgraph.graph import StateGraph, START, END
from common import llm
from stm import append_turn, get_context
from ltm import maybe_summarize
from retrieve import qv, search_pg
from semantic_cache import setup as sc_setup, lookup, store
from tech_cache import allow_request

FAQ_INTENTS = {"segunda_via", "cotacao"}     # em produção, vem de um classificador
TIMINGS = {}

def timed(name):
    def deco(fn):
        def wrap(s):
            t = time.perf_counter()
            out = fn(s)
            TIMINGS.setdefault(name, []).append((time.perf_counter() - t) * 1000)
            return out
        return wrap
    return deco

class S(TypedDict, total=False):
    cid: str; sid: str; channel: str; intent: str; message: str
    q: object; context: dict; memories: list; answer: str
    cached: bool; cache_sim: float; tokens: dict

@timed("guard")
def guard(s):
    if not allow_request(s["cid"]):
        return {"answer": "Recebi muitas mensagens seguidas. Aguarde um instante, por favor."}
    append_turn(s["cid"], s["sid"], "user", s["message"], s["channel"])
    return {}

@timed("embed")
def embed_q(s):
    return {"q": qv(s["message"])}

@timed("try_cache")
def try_cache(s):
    if s["intent"] not in FAQ_INTENTS:
        return {"cache_sim": 0.0}
    hit, sim = lookup(s["q"], s["intent"])
    return {"answer": hit, "cached": True, "cache_sim": sim} if hit else {"cache_sim": sim}

@timed("load_memory")
def load_memory(s):
    return {"context": get_context(s["cid"], s["sid"]),
            "memories": search_pg(s["cid"], s["q"], s["message"])}

@timed("respond")
def respond(s):
    mem = "\n".join(f"- {m}" for m, _ in s["memories"]) or "(nenhuma)"
    ctx = s["context"]
    prompt = ("Você é o assistente de atendimento de uma seguradora. Seja breve e cordial, em até 3 frases.\n"
              "Nunca afirme que uma ação foi realizada (protocolo enviado, sinistro aberto) se isso "
              "não aparecer explicitamente nos últimos turnos.\n"
              "Memórias do cliente (podem estar desatualizadas; confirme antes de agir):\n"
              f"{mem}\nResumo da conversa: {ctx['summary'] or '(início)'}\n"
              "Últimos turnos:\n" + "\n".join(ctx["turns"]) +
              "\nResponda à última mensagem do cliente.")
    ans, usage = llm(prompt, max_tokens=300, temperature=0.2)
    first_turn_faq = s["intent"] in FAQ_INTENTS and len(ctx["turns"]) <= 1 and not s["memories"]
    if first_turn_faq:                      # só cacheia resposta sem personalização
        store(s["message"], s["intent"], ans, s["q"])
    return {"answer": ans, "tokens": usage}

@timed("persist")
def persist(s):
    append_turn(s["cid"], s["sid"], "assistant", s["answer"], s["channel"])
    maybe_summarize(s["cid"], s["sid"])
    return {}

g = StateGraph(S)
for name, fn in [("guard", guard), ("embed", embed_q), ("try_cache", try_cache),
                 ("load_memory", load_memory), ("respond", respond), ("persist", persist)]:
    g.add_node(name, fn)
g.add_edge(START, "guard")
g.add_conditional_edges("guard", lambda s: "end" if s.get("answer") else "go",
                        {"end": END, "go": "embed"})
g.add_edge("embed", "try_cache")
g.add_conditional_edges("try_cache", lambda s: "hit" if s.get("answer") else "miss",
                        {"hit": "persist", "miss": "load_memory"})
g.add_edge("load_memory", "respond")
g.add_edge("respond", "persist")
g.add_edge("persist", END)
agent = g.compile()

def ask(cid, sid, channel, intent, message):
    out = agent.invoke({"cid": cid, "sid": sid, "channel": channel, "intent": intent, "message": message})
    tag = "CACHE" if out.get("cached") else "LLM"
    print(f"[{channel:8s}|{tag:5s}|sim={out.get('cache_sim', 0):.3f}] {message}\n   → {out['answer']}\n")

if __name__ == "__main__":
    sc_setup()
    print("=== Cenário 1: semantic cache (clientes novos, pergunta de FAQ) ===")
    ask("C-NOVO-1", str(uuid.uuid4()), "whatsapp", "segunda_via", "Quero a segunda via do boleto")
    ask("C-NOVO-2", str(uuid.uuid4()), "app", "segunda_via", "Quero a segunda via do boleto")
    ask("C-NOVO-3", str(uuid.uuid4()), "webchat", "segunda_via", "Preciso da segunda via do meu boleto")

    print("=== Cenário 2: omnicanal com memória de longo prazo (cliente recorrente) ===")
    cid, sid = "C000868", str(uuid.uuid4())
    ask(cid, sid, "whatsapp", "sinistro_auto", "Bati o carro agora, como abro o sinistro?")
    ask(cid, sid, "voz", "status_sinistro", "Oi, falei com vocês no WhatsApp agora há pouco sobre a batida. E aí?")

    print("=== Latência por nó (ms) ===")
    for name, v in TIMINGS.items():
        print(f"  {name:12s} p50 {np.percentile(v, 50):7.1f} | máx {max(v):7.1f} | n={len(v)}")
```

</details>

> **Nota:** o prompt do `respond` acima já inclui a regra "nunca afirme que uma ação foi realizada". Ela foi adicionada **depois** do teste, como correção do achado de alucinação descrito na [seção 9](#9-resultados-e-achados-do-lab). Rode o agente com e sem essa linha para ver a diferença.

**Validação:** `uv run python lab/agent.py`. Esperado: o 2º cliente recebe a resposta do cache (similaridade 1,0); a resposta pelo canal de voz conhece o contato pelo WhatsApp; o `respond` (LLM) concentra a maior parte do tempo.

**Para aprofundar:**
[LangGraph — Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) ·
[Anthropic — Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) ·
[AWS — vector search e semantic cache no ElastiCache](https://aws.amazon.com/blogs/database/announcing-vector-search-for-amazon-elasticache)

---

### Etapa 12 — Prompt de extração v2 e reavaliação ✅

**Objetivo:** corrigir os problemas de qualidade encontrados na Etapa 9 e **medir** a melhoria.

**Conceito.** Prompt é código: toda mudança precisa ser avaliada contra uma amostra antes de ir para produção. Cada problema observado vira uma regra:

| Problema observado | Regra no prompt v2 |
| --- | --- |
| Memórias sobre ações do bot ("protocolo enviado") | Nunca registrar ações do assistente ou do sistema |
| Tempo relativo ("venceu ontem") | Converter para data absoluta usando a data do atendimento |
| A mesma informação em fato e episódio | Não repetir informação entre tipos |
| Importância sempre entre 0,7 e 0,9 | Rubrica explícita: 0,9 / 0,5 / 0,2 |
| "Solicitou a segunda via" classificado como fato | Definições e exemplos de cada tipo |
| Memória transitória guardada por 1 ano | O LLM propõe `ttl_days`, que vira o `expires_at` |

**Construção.** No `lab/ltm.py`, substitua o `EXTRACT` e o `end_session`:

```python
EXTRACT = """Você extrai memórias de longo prazo SOBRE O CLIENTE a partir de um atendimento de seguros.
Data do atendimento: <DATA>.
Responda SOMENTE com JSON válido:
{"memories": [{"kind": "fato|preferencia|episodio", "content": "...", "importance": 0.0, "ttl_days": 0}]}

Tipos:
- fato: característica ESTÁVEL do cliente ou da apólice (ex.: "Tem dois filhos que dirigem o carro segurado").
- preferencia: como o cliente gosta de ser atendido (ex.: "Prefere receber boletos por e-mail").
- episodio: UM resumo do que aconteceu e como terminou, com a data absoluta (ex.: "Em 05/11/2026 abriu sinistro de colisão; guincho enviado; aguarda vistoria").

Regras:
1. Nunca registre ações do assistente ou do sistema (protocolos enviados, dados a confirmar).
2. Nunca use tempo relativo (hoje, ontem, amanhã): converta para data absoluta usando a data do atendimento.
3. Não repita a mesma informação em tipos diferentes.
4. importance: 0.9 = muda como atender (preferência explícita, sinistro aberto); 0.5 = contexto útil; 0.2 = detalhe menor. Use a escala inteira.
5. ttl_days: por quanto tempo a memória é verdadeira (preferência: 365; sinistro em andamento: 90; boleto: 30).
6. Nunca inclua CPF, placa, telefone ou e-mail. No máximo 4 itens; se nada for útil, retorne {"memories": []}.

Conversa:
<CONVERSA>"""

def end_session(cid, sid, date_str=None):
    turns = [f"{f[b'role'].decode()}: {f[b'text'].decode()}"
             for _, f in R.xrange(k(cid, sid, "turns"))]
    conv, _ = mask("\n".join(turns))
    prompt = EXTRACT.replace("<DATA>", date_str or time.strftime("%d/%m/%Y")).replace("<CONVERSA>", conv)
    txt, usage = llm(prompt, max_tokens=800)
    items = parse_json(txt).get("memories", [])
    results = [write_memory(cid, m.get("kind", "fato"), m["content"],
                            float(m.get("importance", 0.5)), sid,
                            days=max(1, min(int(m.get("ttl_days", 365)), 365)))
               for m in items if m.get("content")]
    with open(f"data/canonical_{time.strftime('%Y%m%d')}.jsonl", "a") as f:
        f.write(json.dumps({"customer_id": cid, "session_id": sid, "turns": turns}) + "\n")
    return results, usage, len(items) == 0 and bool(txt.strip())
```

No `lab/load_ltm.py`, passe a data da sessão:

```python
    results, usage, falhou = end_session(sess.customer_id, sess.session_id,
                                         sess.started_at.strftime("%d/%m/%Y"))
```

<details>
<summary><code>lab/reset_ltm.py</code> — limpa os três stores antes de rodar de novo</summary>

```python
from common import R, pg, os_client

pg().execute("TRUNCATE memories")
if os_client().indices.exists(index="memories"):
    os_client().indices.delete(index="memories")
try:
    R.execute_command("FT.DROPINDEX", "idx:ltm")
except Exception as e:
    print("valkey:", e)
n = 0
for pattern in ("ltm:*", "idx:*:ltm"):          # SCAN só em lab; em produção, use os índices por cliente
    for key in R.scan_iter(match=pattern, count=500):
        R.unlink(key); n += 1
print(f"stores limpos | {n} chaves removidas do Valkey")
```

</details>

**Execução e medição:**

```bash
uv run python lab/reset_ltm.py
uv run python lab/load_ltm.py
psql "host=$PG_HOST dbname=lab user=lab password=$PG_PASSWORD sslmode=require" \
  -c "SELECT count(*) AS total,
             count(*) FILTER (WHERE content ~* 'protocolo|assistente|atendente') AS ruido_bot,
             count(*) FILTER (WHERE content ~* '\m(hoje|ontem|amanhã)\M') AS tempo_relativo,
             round(stddev(importance)::numeric, 2) AS desvio_importancia,
             round(avg(extract(epoch FROM expires_at - created_at) / 86400)) AS ttl_medio_dias
      FROM memories;"
```

**Critério de aceite:** `ruido_bot` e `tempo_relativo` próximos de 0; desvio da importância maior que no v1; TTL médio menor que 365 dias. Compare também a leitura manual das 15 memórias com a avaliação do v1 (~50% úteis).

**Resultados obtidos no lab** (amostra de 40 sessões):

| Métrica | v1 (dado com erro) | v2 (dado com erro) | v2 (dado corrigido) |
| --- | --- | --- | --- |
| Memórias gravadas | 98 | 66 | 111 |
| Memórias por sessão | 2,5 | 1,9 | 1,9 |
| Deduplicadas | 35% | 42% | **1%** |
| Ruído sobre o bot | 31% | 18% | 13% |
| Tempo relativo | 12% | 8% | 4% |
| Desvio da importância | 0,10 | 0,19 | 0,19 |
| TTL médio (dias) | 365 | 166 | 193 |
| Tipos (episódio / fato / preferência) | 50 / 37 / 11 | 47 / 6 / 13 | 65 / 18 / 28 |
| Úteis na leitura manual | ~50% | ~73% | — |
| Tokens por sessão (entrada / saída) | 272 / 97 | 544 / 128 | 530 / 125 |
| Custo por sessão (Claude Haiku 4.5) | US$ 0,00076 | US$ 0,00118 | US$ 0,00116 |

> **Como ler esta tabela:**
>
> - O v2 **reduziu** o ruído e o tempo relativo, mas **não zerou**. A importância passou a usar a escala (desvio dobrou) e o TTL deixou de ser fixo em 1 ano.
> - A qualidade custou **~50% a mais de tokens** por sessão, porque o prompt v2 é maior. Em 500 mil sessões/dia, isso é cerca de US$ 6 mil/mês a mais. Toda melhoria de prompt precisa ser pesada contra o custo.
> - A coluna "v2 (dado corrigido)" foi medida depois da correção do gerador (Etapa 6). A deduplicação caiu de 42% para 1% porque, com o dado errado, um único cliente concentrava as conversas e as memórias se repetiam. **A comparação v1 × v2 foi feita sobre o dado com erro**: é uma limitação do lab que precisa ser declarada.

> **Lição principal: "o prompt reduz, o código garante".** Nenhum prompt elimina 100% do ruído. Em produção, a defesa é em camadas:
>
> 1. **Validação determinística** depois do LLM: regex para tempo relativo, lista de termos do bot, PII de novo.
> 2. **Consolidação** em vez de inserção cega: o LLM compara a memória nova com as existentes e decide ADD / UPDATE / NOOP (o padrão do mem0 e do AgentCore).
> 3. **Avaliação contínua:** uma amostra rotulada, métricas como as desta tabela a cada versão do prompt.

**Para aprofundar:**
[mem0 — documentação](https://docs.mem0.ai) ·
[AWS Well-Architected — Agentic AI Lens (ciclo de vida da memória)](https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentperf03-bp01.html)

---

### Etapa 13 — Expurgo LGPD ✅

**Objetivo:** apagar um cliente de todas as camadas, provar que nada sobrou, registrar a operação e testar o job de retenção.

**Conceito.** Os pontos da LGPD que pesam na arquitetura de memória:

| Ponto | Artigo | O que significa para o agente |
| --- | --- | --- |
| Finalidade e necessidade | Art. 6º | Cada tipo de memória precisa de um motivo escrito. "Guardar tudo para o caso de precisar" viola a minimização |
| Bases legais | Art. 7º | Histórico canônico: obrigação legal ou contrato. Personalização: pode exigir outra base (decisão do jurídico) |
| Dados sensíveis | Art. 11 | Saúde aparece em sinistros de vida e acidentes pessoais |
| Eliminação | Art. 16 | A lei permite conservar dados para cumprir obrigação legal |
| Direitos do titular | Art. 18 | Inclui pedir a eliminação |
| Registro das operações | Art. 37 | Exige saber **onde** estão os dados pessoais (mapa de dados) |
| Relatório de impacto (RIPD) | Art. 38 | Esperado para tratamento com IA em larga escala |

Na prática:

- A **memória do agente é apagada**.
- O **histórico canônico é pseudonimizado** (o identificador é trocado por um código), porque pode haver obrigação legal de guarda.
- **Embeddings são dado pessoal:** existem ataques que reconstroem parte do texto a partir do vetor.
- Há **dois caminhos de eliminação**: o pedido do titular (expurgo imediato) e o **job de retenção** (memórias vencidas pelo `expires_at`). Os dois precisam ser testados.

<details>
<summary><code>lab/forget.py</code></summary>

```python
import glob, hashlib, json, time
from common import R, pg, os_client

def forget_customer(cid, reason="pedido_titular"):
    report = {}
    # Valkey: usa os índices por cliente (nunca SCAN no keyspace inteiro em produção)
    sids = [s.decode() for s in R.smembers(f"idx:{{{cid}}}:sessions")]
    mids = [m.decode() for m in R.smembers(f"idx:{{{cid}}}:ltm")]
    keys = [f"stm:{{{cid}}}:{s}:{kind}" for s in sids for kind in ("turns", "state", "summary")]
    keys += [f"ltm:{{{cid}}}:{m}" for m in mids]
    keys += [f"idx:{{{cid}}}:sessions", f"idx:{{{cid}}}:ltm"]
    report["valkey_chaves"] = R.unlink(*keys)    # mesmo slot (hash tag): funciona em cluster mode
    report["pgvector"] = pg().execute("DELETE FROM memories WHERE customer_id = %s", (cid,)).rowcount
    report["opensearch"] = os_client().delete_by_query(index="memories", refresh=True,
        body={"query": {"term": {"customer_id": cid}}})["deleted"]
    # Histórico canônico: pseudonimiza (a guarda legal pode impedir a exclusão)
    h = hashlib.sha256(cid.encode()).hexdigest()[:16]
    n = 0
    for path in glob.glob("data/canonical_*.jsonl"):
        rows = [json.loads(line) for line in open(path)]
        for r in rows:
            if r["customer_id"] == cid:
                r["customer_id"] = f"anon:{h}"; n += 1
        with open(path, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
    report["canonico_pseudonimizado"] = n
    with open("data/forget_audit.jsonl", "a") as f:       # trilha de auditoria
        f.write(json.dumps({"subject": f"anon:{h}", "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            "reason": reason, **report}) + "\n")
    return report

def expire_job():
    """Rodar diariamente: remove memórias de longo prazo vencidas dos três stores."""
    gone = pg().execute("DELETE FROM memories WHERE expires_at < now() RETURNING id, customer_id").fetchall()
    for mid, cid in gone:
        R.unlink(f"ltm:{{{cid}}}:{mid}")
        R.srem(f"idx:{{{cid}}}:ltm", str(mid))
        os_client().delete(index="memories", id=str(mid), ignore=[404])
    os_client().indices.refresh(index="memories")
    return len(gone)
```

</details>

> **Melhoria para produção:** o `ts` da auditoria não tem fuso horário. Use `time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())` (UTC explícito). Uma trilha de auditoria sem fuso é ambígua numa investigação.

<details>
<summary><code>lab/test_forget.py</code></summary>

```python
import glob, json
from common import R, RR, pg, os_client
from retrieve import qv, search_pg, search_os, search_valkey
from forget import forget_customer, expire_job

def contar(cid):
    return {"pgvector": pg().execute("SELECT count(*) FROM memories WHERE customer_id = %s", (cid,)).fetchone()[0],
            "opensearch": os_client().count(index="memories", body={"query": {"term": {"customer_id": cid}}})["count"],
            "valkey_ltm": R.scard(f"idx:{{{cid}}}:ltm"),
            "valkey_stm_sessoes": R.scard(f"idx:{{{cid}}}:sessions"),
            "replica": RR.exists(f"idx:{{{cid}}}:ltm")}      # a réplica também precisa estar limpa

# Parte 1 — direito ao esquecimento (o cliente com mais memórias)
cid = pg().execute("SELECT customer_id FROM memories GROUP BY 1 ORDER BY count(*) DESC LIMIT 1").fetchone()[0]
print("=== Parte 1: expurgo do cliente", cid, "===")
print("Antes: ", contar(cid))
print("Expurgo:", forget_customer(cid))
print("Depois:", contar(cid))
q = qv("Como está o meu sinistro?")
print("Buscas após o expurgo:",
      {"pgvector": len(search_pg(cid, q)), "opensearch": len(search_os(cid, q, "sinistro")),
       "valkey": len(search_valkey(cid, q))})
print("Histórico com o ID original:",
      sum(cid in line for f in glob.glob("data/canonical_*.jsonl") for line in open(f)))
print("Última auditoria:", open("data/forget_audit.jsonl").readlines()[-1].strip())

# Parte 2 — job de retenção (força o vencimento das memórias de outro cliente)
cid2 = pg().execute("SELECT customer_id FROM memories GROUP BY 1 ORDER BY count(*) DESC LIMIT 1").fetchone()[0]
print("\n=== Parte 2: retenção do cliente", cid2, "===")
pg().execute("UPDATE memories SET expires_at = now() - interval '1 day' WHERE customer_id = %s", (cid2,))
print("Antes: ", contar(cid2))
print("expire_job removeu:", expire_job())
print("Depois:", contar(cid2))
```

</details>

**Execução e verificação da cópia analítica:**

```bash
uv run python lab/test_forget.py
# A cópia analítica (parquet) também tem dados do cliente? O forget não a conhece.
uv run python -c "import duckdb; print(duckdb.sql(r\"SELECT count(*) FROM 'data/turns.parquet' WHERE regexp_matches(text, '\d{3}\.\d{3}\.\d{3}-\d{2}')\").fetchall())"
```

**Critério de aceite:** contagens e buscas iguais a **0** depois do expurgo (inclusive na réplica); histórico canônico sem o ID original; uma linha nova em `data/forget_audit.jsonl`; o `expire_job` zera as memórias vencidas nos três stores.

**Resultados obtidos no lab:**

| Verificação | Antes | Depois |
| --- | --- | --- |
| Memórias no pgvector / OpenSearch / Valkey | 46 / 46 / 46 | 0 / 0 / 0 |
| Sessões de curto prazo no Valkey | 48 | 0 |
| Chave na réplica | existe | não existe |
| Chaves removidas do Valkey | — | 144 |
| Linhas do histórico canônico pseudonimizadas | — | 96 |
| Buscas nos três stores | — | 0 resultados |
| Auditoria | — | `anon:39df157c9e210c6b`, 16:37:17 (sem fuso) |
| **Retenção** (cliente C000868): memórias vencidas | 6 | 0 |
| **Retenção**: sessões de curto prazo | mantidas | mantidas (têm TTL próprio) |

**Achados do teste:**

1. **Concentração por cliente.** Na primeira execução (com o dado errado), um cliente tinha 70% das memórias de longo prazo. Mesmo com o dado correto, defina um **limite de memórias por cliente** (por exemplo, 50, mantendo as de maior importância).
2. **O histórico canônico não é idempotente.** 48 sessões geraram 96 linhas: rodar a extração duas vezes duplicou o histórico. Em produção, grave com chave `session_id` (S3 com o ID no nome do objeto, ou `INSERT ... ON CONFLICT`).
3. **A trilha de auditoria não tem fuso horário** (veja a melhoria acima).
4. **A cópia analítica ficou de fora.** O `data/turns.parquet` ainda tinha **159.322 turnos, 5.668 CPFs e 5.585 placas** depois do expurgo. O `forget_customer` só apaga o que conhece. A solução é um **mapa de dados** (LGPD, art. 37) com todas as cópias: data lake, BI, exportações, logs.

> **Cópias residuais (discuta com Segurança):**
>
> - O OpenSearch Service faz **snapshots automáticos** que não podem ser desligados.
> - Backups do RDS e snapshots do ElastiCache.
> - Logs de prompt do Bedrock e logs da aplicação.
>
> A política de retenção de backups precisa ser compatível com o prazo de atendimento ao titular. **A trilha de auditoria serve também como lista de reaplicação:** depois de restaurar um backup, o expurgo precisa ser executado de novo para cada `subject` registrado.

**Para aprofundar:**
[LGPD — Lei 13.709/2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm) ·
[ANPD](https://www.gov.br/anpd/pt-br) ·
[Amazon Comprehend — detecção de PII](https://docs.aws.amazon.com/comprehend/latest/dg/how-pii.html) ·
[Amazon Bedrock Guardrails](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails.html) ·
[Microsoft Presidio](https://microsoft.github.io/presidio/) ·
[OpenSearch Service — snapshots](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/managedomains-snapshots.html)

---

### Etapa 14 — Benchmark vetorial e modelo de capacidade ✅

**Objetivo:** medir latência, recall e memória dos três bancos com 50 mil vetores, e projetar o dimensionamento para produção.

**Conceito.** Um benchmark de banco vetorial só é honesto quando mede **três coisas juntas**: latência em percentis, **recall** contra a busca exata e **memória por vetor**. Melhorar uma quase sempre piora outra.

- **O parâmetro `ef` (ef_search / EF_RUNTIME)** controla quantos candidatos o HNSW visita na busca. Mais `ef` = mais recall e mais latência. **Cada banco tem um padrão diferente**, então comparar bancos com os padrões é comparar coisas diferentes. A forma justa é comparar a **latência com o mesmo recall**: a **curva recall × latência**.
- **Filtro seletivo:** o índice encontra os vizinhos no grafo inteiro, o filtro descarta quase todos, e a busca devolve menos resultados do que o pedido. Os bancos resolvem de formas diferentes: o pgvector 0.8 tem *iterative index scans*; o planner do PostgreSQL e o OpenSearch (*efficient filtering*) podem trocar para **busca exata** quando o filtro deixa poucos candidatos.
- **Vieses de medição:** a primeira consulta paga o custo de carregar o índice (*warm-up*); a ordem dos testes importa; instâncias burstable (t3/t4g) perdem CPU quando os créditos acabam.

A estimativa de memória do HNSW publicada pela AWS para o OpenSearch:

```latex
RAM_{HNSW} \approx 1{,}1 \times (4 \cdot d + 8 \cdot M) \times N_{vetores}
```

Com d = 512, M = 16 e 50 mil vetores: ~120 MB (2.394 bytes por vetor). O lab usa 50 mil (e não 100 mil) por causa das instâncias pequenas do Free Tier.

> **Rode o benchmark dentro do `tmux`.** A carga leva vários minutos; se a conexão SSH cair, um processo rodando direto no terminal morre junto e deixa os stores pela metade. Dentro do `tmux`, ele continua rodando no EC2:
>
> ```bash
> tmux new -s bench          # cria a sessão (se já existir: tmux attach -t bench)
> # ... rode os comandos ...
> # Ctrl+B e depois D        -> sai da sessão sem parar o processo
> tmux attach -t bench       # volta para a sessão depois de reconectar
> ```

<details>
<summary><code>lab/reset_bench.py</code> — limpa os dados do benchmark nos três stores</summary>

```python
from common import R, pg, os_client

try:
    R.execute_command("FT.DROPINDEX", "idx:bench")
except Exception as e:
    print("valkey:", e)
n = 0
for key in R.scan_iter(match="bench:*", count=1000):
    R.unlink(key); n += 1
pg().execute("DROP TABLE IF EXISTS bench")
if os_client().indices.exists(index="bench"):
    os_client().indices.delete(index="bench")
print(f"benchmark limpo | {n} chaves removidas do Valkey")
```

</details>

<details>
<summary><code>lab/bench.py</code> — carga e medição, com modos <code>all</code>, <code>os</code> e <code>run</code></summary>

```python
import sys, time, numpy as np
from opensearchpy import helpers
from common import R, pg, os_client, DIM

rng = np.random.default_rng(0)
N, NQ, NC = 50_000, 100, 5_000
def norm(a): return (a / np.linalg.norm(a, axis=1, keepdims=True)).astype(np.float32)
centers = rng.normal(size=(500, DIM))
X = norm(centers[rng.integers(0, 500, N)] + 0.3 * rng.normal(size=(N, DIM)))
CUST = np.array([f"B{c:04d}" for c in rng.integers(0, NC, N)])   # ~10 vetores por cliente
QI = rng.integers(0, N, NQ)
Q = norm(X[QI] + 0.1 * rng.normal(size=(NQ, DIM)))
QC = CUST[QI]

def load_valkey():
    t0, m0 = time.time(), R.info("memory")["used_memory"]
    pipe = R.pipeline(transaction=False)
    for i, v in enumerate(X):
        pipe.hset(f"bench:{i}", mapping={"cust": CUST[i], "embedding": v.tobytes()})
        if i % 2000 == 0: pipe.execute()
    pipe.execute()
    R.execute_command("FT.CREATE", "idx:bench", "ON", "HASH", "PREFIX", "1", "bench:",
        "SCHEMA", "cust", "TAG", "embedding", "VECTOR", "HNSW", "10", "TYPE", "FLOAT32",
        "DIM", str(DIM), "DISTANCE_METRIC", "COSINE", "M", "16", "EF_CONSTRUCTION", "128")
    time.sleep(30)                                  # aguarda a construção do índice em segundo plano
    print(f"valkey: {(R.info('memory')['used_memory'] - m0) / N:.0f} bytes/vetor (RAM) | "
          f"{time.time() - t0:.0f} s", flush=True)

def load_pg():
    t0, c = time.time(), pg()
    c.execute(f"CREATE TABLE IF NOT EXISTS bench (id int PRIMARY KEY, cust text, embedding vector({DIM}))")
    with c.cursor().copy("COPY bench (id, cust, embedding) FROM STDIN") as cp:
        for i, v in enumerate(X):
            cp.write_row((i, CUST[i], "[" + ",".join(map(str, v)) + "]"))
    c.execute("CREATE INDEX IF NOT EXISTS bench_hnsw ON bench USING hnsw "
              "(embedding vector_cosine_ops) WITH (m = 16, ef_construction = 128)")
    c.execute("CREATE INDEX IF NOT EXISTS bench_cust ON bench (cust)")
    idx = c.execute("SELECT pg_relation_size('bench_hnsw')").fetchone()[0]
    tbl = c.execute("SELECT pg_table_size('bench')").fetchone()[0]
    print(f"pgvector: índice {idx / N:.0f} bytes/vetor | tabela {tbl / N:.0f} bytes/vetor (disco) | "
          f"{time.time() - t0:.0f} s", flush=True)

def load_os():
    t0, OS = time.time(), os_client()
    if OS.indices.exists(index="bench"):
        OS.indices.delete(index="bench")
    # 1 shard e 0 réplicas: o domínio do lab tem 1 nó (com 1 réplica o índice fica "yellow")
    # refresh -1 durante a carga: menos trabalho para o nó pequeno
    OS.indices.create(index="bench", body={
        "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0,
                               "refresh_interval": "-1"}},
        "mappings": {"properties": {"cust": {"type": "keyword"},
            "embedding": {"type": "knn_vector", "dimension": DIM,
                "method": {"name": "hnsw", "engine": "faiss", "space_type": "innerproduct",
                           "parameters": {"m": 16, "ef_construction": 128}}}}}})
    # lotes pequenos + retry com backoff exponencial: trata o erro 429 (backpressure)
    ok, _ = helpers.bulk(OS, ({"_index": "bench", "_id": i, "cust": CUST[i], "embedding": v.tolist()}
                              for i, v in enumerate(X)),
                         chunk_size=200, max_retries=10, initial_backoff=2, max_backoff=60,
                         request_timeout=120)
    OS.indices.put_settings(index="bench", body={"index": {"refresh_interval": "1s"}})
    OS.indices.refresh(index="bench")
    print(f"opensearch: {ok} documentos | {time.time() - t0:.0f} s "
          "(veja graph_memory_usage em _plugins/_knn/stats)", flush=True)

def truth(q, c):
    if c is None:
        return set(np.argsort(-(X @ q))[:10].tolist())
    idx = np.where(CUST == c)[0]
    return set(idx[np.argsort(-(X[idx] @ q))[:10]].tolist())

def run(name, fn, filtered):
    lat, rec, got = [], [], []
    for q, c in zip(Q, QC):
        c = c if filtered else None
        t = time.perf_counter(); ids = fn(q, c); lat.append((time.perf_counter() - t) * 1000)
        tr = truth(q, c)
        rec.append(len(tr & set(ids)) / len(tr)); got.append(len(ids))
    print(f"{name:28s} p50 {np.percentile(lat, 50):6.1f} ms | p95 {np.percentile(lat, 95):6.1f} ms"
          f" | recall@10 {np.mean(rec):.3f} | resultados {np.mean(got):.1f}", flush=True)
    return np.percentile(lat, 50), np.percentile(lat, 95), np.mean(rec)

def pg_fn(iterative):
    def fn(q, c):
        conn = pg()
        conn.execute("SET hnsw.ef_search = 40")
        conn.execute(f"SET hnsw.iterative_scan = {'relaxed_order' if iterative else 'off'}")
        if c:
            rows = conn.execute("SELECT id FROM bench WHERE cust = %s ORDER BY embedding <=> %s LIMIT 10", (c, q))
        else:
            rows = conn.execute("SELECT id FROM bench ORDER BY embedding <=> %s LIMIT 10", (q,))
        return [r[0] for r in rows.fetchall()]
    return fn

def os_fn(q, c):
    knn = {"vector": q.tolist(), "k": 10}
    if c: knn["filter"] = {"term": {"cust": c}}
    hits = os_client().search(index="bench", body={"size": 10, "_source": False,
                              "query": {"knn": {"embedding": knn}}})["hits"]["hits"]
    return [int(h["_id"]) for h in hits]

def vk_fn(q, c):
    query = f"(@cust:{{{c}}})=>[KNN 10 @embedding $v]" if c else "*=>[KNN 10 @embedding $v]"
    res = R.execute_command("FT.SEARCH", "idx:bench", query, "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
    return [int(key.split(b":")[1]) for key in res[1::2]]

def measure():
    for filtered in (False, True):
        print(f"\n=== {'COM filtro por cliente' if filtered else 'SEM filtro'} ===", flush=True)
        run("pgvector (iterative off)", pg_fn(False), filtered)
        run("pgvector (iterative on)", pg_fn(True), filtered)
        run("opensearch", os_fn, filtered)
        run("valkey", vk_fn, filtered)

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "all":                 # carrega os três e mede
        load_valkey(); load_pg(); load_os(); measure()
    elif mode == "os":                # recarrega só o OpenSearch (depois de um erro 429) e mede
        load_os(); measure()
    elif mode == "run":               # só mede (os dados já estão carregados)
        measure()
```

</details>

<details>
<summary><code>lab/bench_curve.py</code> — curva recall × latência, variando o <code>ef</code></summary>

```python
"""Compara os stores com o MESMO recall: mede cada um com ef = 10, 40, 100 e 200."""
from bench import Q, QC, run, R, pg, os_client

def pg_ef(ef):
    def fn(q, c):
        conn = pg()
        conn.execute(f"SET hnsw.ef_search = {ef}")
        rows = conn.execute("SELECT id FROM bench ORDER BY embedding <=> %s LIMIT 10", (q,))
        return [r[0] for r in rows.fetchall()]
    return fn

def vk_ef(ef):
    def fn(q, c):
        res = R.execute_command("FT.SEARCH", "idx:bench", f"*=>[KNN 10 @embedding $v EF_RUNTIME {ef}]",
                                "PARAMS", "2", "v", q.tobytes(), "DIALECT", "2")
        return [int(key.split(b":")[1]) for key in res[1::2]]
    return fn

def os_ef(ef):
    def fn(q, c):
        knn = {"vector": q.tolist(), "k": 10, "method_parameters": {"ef_search": ef}}
        hits = os_client().search(index="bench", body={"size": 10, "_source": False,
                                  "query": {"knn": {"embedding": knn}}})["hits"]["hits"]
        return [int(h["_id"]) for h in hits]
    return fn

# Warm-up: 20 consultas em cada store antes de medir (remove o viés da primeira consulta)
for fn in (pg_ef(40), vk_ef(40), os_ef(40)):
    for q in Q[:20]:
        fn(q, None)

print("=== Curva recall x latência (SEM filtro) ===")
for ef in (10, 40, 100, 200):
    print(f"\n--- ef = {ef} ---")
    run(f"pgvector ef={ef}", pg_ef(ef), False)
    run(f"valkey ef={ef}", vk_ef(ef), False)
    run(f"opensearch ef={ef}", os_ef(ef), False)
```

</details>

<details>
<summary><code>lab/capacity.py</code> — modelo de capacidade (cenários hipotéticos)</summary>

```python
"""Modelo de capacidade. Os valores de entrada são HIPOTÉTICOS:
substitua pelos dados reais de volumetria e pelos números medidos no lab."""

BASE = dict(
    sessoes_dia=500_000, fator_pico=1.9,          # volume hipotético; pico da Etapa 6
    duracao_s=267, ttl_s=1800,                    # Etapa 6
    turnos=18, bytes_turno=600,                   # p95; bytes de respostas reais de LLM (hipotético)
    stm_fixo=8_000, stm_k=1.3,                    # Etapa 8 (custo fixo + variável)
    replicas=1, folga=0.25,
    clientes_ativos=8_000_000, mem_por_cliente=15,
    dim=512, hnsw_m=16,
    tokens_in=530, tokens_out=125,                # Etapa 12 (prompt v2), por sessão
    preco_in=1.0, preco_out=5.0,                  # US$ por milhão de tokens (Claude Haiku 4.5)
    frac_extracao=1.0,                            # fração das sessões que passam pela extração
)

def calc(p):
    lam = p["sessoes_dia"] * p["fator_pico"] / 86_400
    L = lam * (p["duracao_s"] + p["ttl_s"])
    b_sess = p["stm_fixo"] + p["stm_k"] * p["turnos"] * p["bytes_turno"]
    ram_stm = L * b_sess * (1 + p["replicas"]) / (1 - p["folga"])
    n_vet = p["clientes_ativos"] * p["mem_por_cliente"]
    ram_hnsw = 1.1 * (4 * p["dim"] + 8 * p["hnsw_m"]) * n_vet * (1 + p["replicas"])
    llm_mes = p["sessoes_dia"] * 30 * p["frac_extracao"] * (
        p["tokens_in"] * p["preco_in"] + p["tokens_out"] * p["preco_out"]) / 1e6
    return L, ram_stm / 1e9, n_vet / 1e6, ram_hnsw / 1e9, llm_mes

CENARIOS = {
    "base": {},
    "crescimento (+50%)": {"sessoes_dia": 750_000, "clientes_ativos": 12_000_000},
    "estresse (pico 3,5x)": {"fator_pico": 3.5},
    "otimizado": {"ttl_s": 600, "dim": 256, "frac_extracao": 0.3},
}

print(f"{'cenário':22s} {'sessões simult.':>15s} {'RAM STM (GB)':>13s} "
      f"{'vetores (mi)':>13s} {'RAM HNSW (GB)':>14s} {'LLM extração (US$/mês)':>23s}")
for nome, delta in CENARIOS.items():
    L, stm, nv, hnsw, llm = calc({**BASE, **delta})
    print(f"{nome:22s} {L:15,.0f} {stm:13.2f} {nv:13.0f} {hnsw:14.0f} {llm:23,.0f}")
```

</details>

**Execução** (no EC2, dentro do `tmux`):

```bash
uv run python lab/reset_bench.py            # começa do zero (stores limpos)
uv run python lab/bench.py                  # carga + medição (~5 minutos)
uv run python lab/bench.py os               # só se o OpenSearch falhou com 429: recarrega e mede
uv run python lab/bench_curve.py            # curva recall x latência
curl -s -u "lab:$OS_PASSWORD" "https://$OS_HOST/_plugins/_knn/stats" | jq '.nodes[].graph_memory_usage'
curl -s -u "lab:$OS_PASSWORD" "https://$OS_HOST/_cat/indices/bench?v"   # health deve ser green
uv run python lab/capacity.py
```

**Critério de aceite:** uma tabela com p50/p95, recall@10 e bytes por vetor para cada store, com e sem filtro; a curva recall × latência; e a tabela de cenários do modelo de capacidade.

**Resultados obtidos no lab — memória e carga:**

| Store | Bytes por vetor (medido) | Fórmula (d=512, M=16) | Onde fica | Tempo de carga |
| --- | --- | --- | --- | --- |
| Valkey | **7.133** | ~2.394 | RAM | 32 s (inclui 30 s de espera do índice) |
| pgvector | 2.731 (índice) + ~2.100 (tabela) | ~2.394 | Disco (com cache em RAM) | 111 s |
| OpenSearch | ~2.394 (grafo) + documento | ~2.394 | RAM fora do heap (grafo) + disco | 132 s |

> **O Valkey usou ~3× a fórmula** porque o vetor fica guardado **duas vezes**: no hash (`bench:{i}`) e no índice HNSW, além do overhead das chaves. A fórmula da AWS é para o OpenSearch; **sempre meça no seu store**.

**Resultados — busca COM filtro por cliente** (~10 vetores por cliente):

| Store | Recall@10 | Observação |
| --- | --- | --- |
| pgvector (iterative off e on) | 1,000 | O planner trocou para busca exata pelo índice `bench_cust` |
| OpenSearch | 1,000 | *Efficient filtering* fez busca exata no subconjunto |
| Valkey | 1,000 | Pré-filtro pela TAG e busca exata no subconjunto |

> **O insight mais importante do benchmark:** na memória de agente, **toda busca é filtrada por cliente**, e cada cliente tem dezenas de memórias, não milhões. Os três bancos fazem **busca exata** nesse subconjunto, com recall perfeito. **A precisão do índice HNSW quase não importa para este caso de uso**: o que decide é custo, governança e operação.

**Resultados — busca SEM filtro, curva recall × latência** (com warm-up):

| Ponto da curva | Store e `ef` | Recall@10 | Latência |
| --- | --- | --- | --- |
| Padrão do banco | Valkey, `EF_RUNTIME` = 10 | **0,41** | a mais baixa (mas inútil) |
| Mesmo recall (≥ 0,95) | Valkey, ef = 200 | ≥ 0,95 | **p50 2,7 ms / p95 3,2 ms** |
| Mesmo recall (≥ 0,95) | OpenSearch, ef = 100 a 200 | ≥ 0,95 | p50 de 12,6 a 28,1 ms |
| Melhor ponto medido | pgvector, ef = 200 | **0,89** | não chegou a 0,95 |

> A curva completa (todos os `ef`) fica no log do `bench_curve.py`, salvo em `results/`. A tabela destaca os pontos usados nas conclusões.

**Como ler a curva:**

- **Compare com o mesmo recall.** Com os padrões, o Valkey parecia o mais rápido de todos, mas tinha recall 0,41 (`EF_RUNTIME` padrão = 10). Com recall ≥ 0,95, o Valkey continua o mais rápido (2,7 ms), o OpenSearch fica entre 12,6 e 28,1 ms, e o pgvector **não chegou** a 0,95 com `ef = 200` (precisaria de `ef` maior ou de um índice com `m`/`ef_construction` maiores).
- **Vieses que você precisa declarar no relatório:**
  1. **Padrões diferentes de `ef`** em cada banco.
  2. **Warm-up e ordem:** a mesma consulta caiu de 15,7 ms para 1,8 ms depois do aquecimento.
  3. **Segmentos do OpenSearch:** vários segmentos aumentam o recall (cada um tem o próprio grafo). Em produção, faça *force merge* depois da carga e meça de novo.
  4. **Instâncias burstable** (t3/t4g): créditos de CPU geram ruído entre execuções.
  5. **Dado sintético "difícil":** clusters gaussianos são mais difíceis que embeddings reais.

**Resultados — projeção para 120 milhões de vetores** (8 mi clientes × 15 memórias, uma cópia, com os bytes medidos):

| Store | Memória necessária | Tipo |
| --- | --- | --- |
| Valkey | **~856 GB** | RAM (por cópia; dobra com réplica) |
| pgvector | ~580 GB | Disco (índice + tabela) |
| OpenSearch | ~287 GB | RAM do grafo (+ disco dos documentos) |

> **Conclusão para a arquitetura:** com 120 milhões de vetores, o Valkey como banco vetorial de longo prazo custaria quase 1 TB de RAM por cópia. Isso confirma **Valkey para cache e curto prazo** e **arquitetura C (pgvector) ou B (OpenSearch) para o longo prazo** (veja a seção 10).

**Modelo de capacidade (`capacity.py`)**: a tabela de cenários fica no log da execução. As entradas são hipotéticas (500 mil sessões/dia, 600 bytes por turno, 8 mi clientes ativos), mas a **estrutura do modelo** é o que vai para o assessment: trocar as entradas pelos dados reais do workshop de volumetria.

**Para aprofundar:**
[AWS — algoritmos k-NN no OpenSearch e memória do HNSW](https://aws.amazon.com/blogs/big-data/choose-the-k-nn-algorithm-for-your-billion-scale-use-case-with-opensearch) ·
[OpenSearch — filtros em busca k-NN](https://docs.opensearch.org/latest/vector-search/filter-search-knn/index/) ·
[OpenSearch — tuning de indexação](https://docs.opensearch.org/latest/tuning-your-cluster/performance/) ·
[pgvector — iterative index scans](https://github.com/pgvector/pgvector#iterative-index-scans) ·
[HNSW (paper original)](https://arxiv.org/abs/1603.09320) ·
[HNSW explicado (Pinecone)](https://www.pinecone.io/learn/series/faiss/hnsw/) ·
[VectorDBBench](https://github.com/zilliztech/VectorDBBench) ·
[tmux — guia rápido](https://github.com/tmux/tmux/wiki/Getting-Started)

---

### Etapa 15 — Salvar os resultados e destruir o ambiente ⏳

**Objetivo:** guardar as evidências do lab no notebook, apagar tudo e parar a cobrança.

**15.1 — Salvar os resultados (antes do destroy!).** Tudo o que está no EC2 morre com ele. No notebook (PowerShell), na pasta do projeto:

```powershell
cd C:\Projects\porto-lab
mkdir results -Force
scp "porto-lab:~/porto-lab/data/*.log" results\
scp porto-lab:~/porto-lab/data/forget_audit.jsonl results\
```

> Se você não salvou a saída dos scripts em `.log`, rode de novo com `| tee data/<nome>.log` (por exemplo, `uv run python lab/capacity.py | tee data/capacity.log`) ou copie a saída do terminal para um arquivo em `results\`.

**15.2 — Destruir:**

```powershell
cd C:\Projects\porto-lab\infra
$env:AWS_PROFILE = "lab"
$myip = (Invoke-RestMethod https://checkip.amazonaws.com).Trim()
terraform destroy -var "my_ip=$myip"
```

**15.3 — Conferir:**

- No console: nenhum recurso com a tag `Project = porto-lab` (Resource Groups → Tag Editor, região us-east-2).
- `terraform state list` não lista nada.
- Remova o bloco `Host porto-lab` do `~/.ssh/config`.
- No Cost Explorer, filtre pela tag `Project = porto-lab` para ver o custo total do lab (os dados aparecem em até 24 h).

> **Se as senhas foram expostas** (num chat, num print), destruir o ambiente resolve: elas morrem junto. Se for manter o ambiente, rotacione com `terraform apply -replace="random_password.pg" -replace="random_password.os" -replace="random_password.valkey_auth"`.

> **Antes de publicar o repositório:** o `terraform.tfstate` guarda as senhas em texto puro (nunca vai para o Git), e o `COMANDOS.md` tem o ID da conta, endpoints e IP. Troque por placeholders.

---


## 8. Plano de testes

**Legenda:** ✅ aprovado · ⚠️ aprovado com achado · ❌ reprovado (achado registrado) · ⏳ pendente

| ID | Camada | O que testa | Como executar | Critério de aceite | Resultado no lab |
| --- | --- | --- | --- | --- | --- |
| T01 | Acesso | Credenciais temporárias | `aws sts get-caller-identity` | Retorna a conta e a role | ✅ |
| T02 | Acesso | Bloqueios de SCP | 6 comandos da Etapa 0 | Nenhum `AccessDenied` | ✅ us-east-2 liberada |
| T03 | Rede | Criação da rede | `terraform plan/apply` | 14 recursos, sem erro | ✅ |
| T04 | Identidade | EC2 sem chaves | `aws sts get-caller-identity` no EC2 | `assumed-role/porto-lab-workstation` | ✅ |
| T05 | LLM | Bedrock pela role | `aws bedrock-runtime converse` | Resposta do modelo | ⚠️ Nova OK; Claude aguarda formulário |
| T06 | Valkey | Conectividade e configuração | `PING`, `INFO` | TLS + AUTH, réplica conectada, `volatile-lfu` | ✅ |
| T07 | Valkey | Failover Multi-AZ | Etapa 3 | Escritas voltam sozinhas; endpoint `master` segue o novo primário | ✅ ~30 s sem escrita, 0 perda |
| T08 | Bancos | Conectividade dos 3 stores | `test_common.py` | Todos respondem | ✅ pgvector 0.8.1, OpenSearch 2.19.0 |
| T09 | Volumetria | Forma da carga | `analyze_volume.py` | Pico, p95 e recorrência calculados | ✅ pico 1,9×; 136 sessões simultâneas; 50,4% recorrentes (após corrigir o gerador, T33) |
| T10 | Cache | Anti-stampede | `test_cache.py` | 1 chamada à origem em 50 requisições | ✅ 1/50 |
| T11 | Cache | Ganho de latência | `test_cache.py` | HIT muito mais rápido que MISS | ✅ 404 ms → 0,82 ms (495×) |
| T12 | Cache | TTL com jitter | `test_cache.py` | TTLs espalhados | ✅ 300–326 s |
| T13 | Cache | Rate limit | `test_cache.py` | 20 de 25 aceitas | ✅ |
| T14 | Curto prazo | Memória por sessão | `test_stm.py` | Overhead medido | ⚠️ 7.944 B/sessão, 18× (custo fixo do Stream) |
| T15 | Curto prazo | Omnicanal | `test_stm.py` | Contexto atravessa canais | ✅ |
| T16 | Curto prazo | Concorrência otimista | `test_stm.py` | Um `True`, um `False` | ✅ |
| T17 | Curto prazo | TTL deslizante | `test_stm.py` | TTL renovado a cada mensagem | ✅ 1797 → 1800 s |
| T18 | Longo prazo | Pipeline de extração | `load_ltm.py` | Memórias gravadas, sem falha de JSON | ✅ 150 memórias, 35% deduplicadas, 0 falhas |
| T19 | LGPD | PII nas memórias | Consulta regex | 0 ocorrências | ✅ 0 |
| T20 | Longo prazo | Qualidade das memórias | Leitura manual de 15 | Maioria útil | ⚠️ ~50% úteis (Etapa 12 corrige) |
| T21 | Recuperação | Latência por store | `test_retrieve.py` | p95 < 100 ms | ✅ pgvector 2,5 ms; Valkey 1,5 ms; OpenSearch 67,5 ms |
| T22 | Recuperação | Consistência entre stores | Comparar resultados | Mesmas memórias nos 3 stores | ❌ Divergência após deduplicação (escrita dupla) |
| T23 | Agente | Semantic cache | `agent.py` | Acerta repetição; não acerta pergunta diferente | ⚠️ Exata 1,000; paráfrase 0,785 (limiar 0,93) |
| T24 | Agente | Omnicanal com memória | `agent.py` | Canal de voz conhece o WhatsApp | ✅ |
| T25 | Agente | Fidelidade das respostas | `agent.py` | Nenhuma ação inventada | ❌ Afirmou "protocolo enviado" (corrigido no prompt) |
| T26 | Agente | Latência por etapa | `agent.py` | Memória < 10% do total | ✅ Memória < 2%; LLM 80%; embedding 18% |
| T27 | Longo prazo | Prompt v2 | Etapa 12 | Menos ruído e tempo relativo | ⚠️ Ruído 31% → 13%; tempo relativo 12% → 4%; +50% de tokens |
| T28 | LGPD | Direito ao esquecimento | `test_forget.py` | 0 registros nos 3 stores + réplica + auditoria | ✅ 46/46/46 → 0; 144 chaves; 96 linhas pseudonimizadas |
| T29 | Escala | Benchmark 50 mil vetores | `bench.py` + `bench_curve.py` | Recall@10 ≥ 0,9 com filtro; curva com o mesmo recall | ⚠️ Filtro: 1,000 nos 3 (busca exata); sem filtro, pgvector parou em 0,89 |
| T30 | Capacidade | Modelo de cenários | `capacity.py` | Tabela de 4 cenários | ✅ |
| T31 | Custo | Destruição | `terraform destroy` | Nenhum recurso com a tag do projeto | ⏳ |
| T32 | LGPD | Job de retenção | `test_forget.py` (parte 2) | Memórias vencidas removidas dos 3 stores | ✅ 6 → 0 (sessões de curto prazo seguem pelo TTL) |
| T33 | Dados | Distribuição do dado sintético | Validação no `gen_data.py` | Nenhum cliente acima de ~20% do volume | ❌ → ✅ 83% num cliente; corrigido para 15,6% (Zipf limitado) |
| T34 | LGPD | Cópias fora dos stores de memória | Consulta DuckDB no parquet | 0 dados do cliente após o expurgo | ❌ 159.322 turnos, 5.668 CPFs, 5.585 placas no parquet |
| T35 | Escala | Carga em lote no OpenSearch | `bench.py os` | Carga completa sem erro | ❌ → ✅ Erro 429; corrigido com lotes de 200 + backoff |
| T36 | LGPD | Idempotência do histórico canônico | Contar linhas por sessão | 1 linha por sessão | ❌ 48 sessões → 96 linhas |

---

## 9. Resultados e achados do lab

Os números abaixo foram medidos em 27 e 28/11/2026, nas instâncias pequenas do Free Tier. Em produção, os valores absolutos mudam; **as conclusões se mantêm**.

| # | Achado | Evidência | Implicação para produção |
| --- | --- | --- | --- |
| 1 | Failover Multi-AZ causa indisponibilidade de escrita | ~30 s sem escrita, sem perda observada (com 2 escritas/s) | O agente precisa de **modo degradado**: retry com backoff, contexto em memória do processo, escritas enfileiradas |
| 2 | A memória de curto prazo é barata | 7,9 KB/sessão; ~500 MB num cenário de 23 mil sessões simultâneas | Um nó pequeno basta; o dimensionamento é guiado por throughput e disponibilidade |
| 3 | O TTL domina o tempo de vida da sessão | TTL = 87% do W da Lei de Little | O TTL é uma **decisão de negócio** que precisa ser validada no workshop |
| 4 | O custo de LLM da extração supera o da infraestrutura | ~US$ 0,00076/sessão; ~US$ 11 mil/mês em 500 mil sessões/dia | Extração seletiva, modelo barato e inferência em lote |
| 5 | Só metade das memórias extraídas é útil | 4 de 15 eram ruído sobre o bot; 1 com tempo relativo | Prompt de extração versionado e avaliado; TTL por tipo de memória |
| 6 | Memória ruim vira resposta falsa | O agente afirmou um "protocolo enviado" inexistente | Regra no prompt + ações só por ferramentas + testes de fidelidade |
| 7 | Escrita dupla gera divergência entre stores | 52 atualizações chegaram só ao PostgreSQL | **Uma fonte da verdade** + índices derivados por outbox/CDC |
| 8 | A latência está no LLM, não na memória | LLM 80%, embedding 18%, memória < 2% | A escolha do banco vetorial deve priorizar custo, governança e qualidade |
| 9 | Reutilizar conexões muda o benchmark | pgvector: 24,8 ms → 1,5 ms (16×) | Pool de conexões ou RDS Proxy; controlar vieses de medição |
| 10 | O limiar do semantic cache decide a utilidade | Paráfrase óbvia com similaridade 0,785 | Calibrar com pares rotulados; cachear por intenção + pergunta canônica |
| 11 | Dado sintético sem validação distorce as conclusões | Um cliente com 83% dos turnos; dedup 42% (real: 1%) | Validar a distribuição antes de medir; declarar a limitação no relatório |
| 12 | Qualidade de extração custa tokens | Prompt v2: ruído 31% → 13%, +50% de tokens (US$ 0,00116/sessão) | Avaliar cada versão de prompt em qualidade **e** custo |
| 13 | O prompt reduz, o código garante | O v2 não zerou ruído nem tempo relativo | Validação determinística + consolidação ADD/UPDATE/NOOP + avaliação contínua |
| 14 | O expurgo só apaga o que conhece | Parquet analítico com 5.668 CPFs após o forget | **Mapa de dados** (LGPD art. 37) com todas as cópias |
| 15 | Histórico canônico não idempotente | 48 sessões → 96 linhas | Gravar com chave `session_id` |
| 16 | Auditoria sem fuso horário | `ts` 16:37:17 sem `Z` | Timestamps em UTC explícito (ISO 8601 com `Z`) |
| 17 | Valkey usa ~3× a fórmula em RAM | 7.133 bytes/vetor (fórmula 2.394) | Medir no próprio store; 120 mi vetores ≈ 856 GB de RAM por cópia |
| 18 | Com filtro por cliente, o recall do índice não importa | Recall 1,000 nos 3 stores (busca exata no subconjunto) | Decidir o store de longo prazo por custo e governança |
| 19 | Comparar bancos só com o mesmo recall | Valkey com padrão: recall 0,41; pgvector parou em 0,89 com ef = 200 | Curva recall × latência; declarar ef, warm-up e vieses |
| 20 | OpenSearch exige ajuste de carga e de índice | Erro 429 no bulk; índice "yellow" com 5 shards/1 réplica num nó | Lotes menores + backoff, `refresh_interval -1` na carga, shards/réplicas pelo tamanho do domínio |
| 21 | Concentração de memórias por cliente | Um cliente com 70% das memórias (dado com erro) | Limite de memórias por cliente, mantendo as mais importantes |

---

## 10. Arquiteturas de comparação para produção

Em todas as opções, o histórico canônico fica no S3 com Object Lock e o LLM é servido pelo Bedrock.

| | A — Centrada no Valkey | B — Especializada | C — Relacional | D — Gerenciada |
| --- | --- | --- | --- | --- |
| Cache + semantic cache | ElastiCache for Valkey | ElastiCache for Valkey | ElastiCache for Valkey | ElastiCache for Valkey |
| Curto prazo | ElastiCache for Valkey | ElastiCache for Valkey | ElastiCache for Valkey | AgentCore Memory |
| Longo prazo | Valkey 9 (vetor + híbrido em RAM) | OpenSearch Service | Aurora PostgreSQL + pgvector | AgentCore Memory (estratégias de longo prazo) |
| Ponto forte | Menor latência, uma tecnologia só | Busca híbrida madura, escala horizontal | Consistência, SQL, expurgo simples, time conhece | Tempo de entrega, extração pronta |
| Ponto fraco | RAM cara acima de dezenas de milhões de vetores; limite de índices | Operação mais pesada; escrita dupla exige outbox | Escala vetorial limitada | Menos controle de custo e armazenamento; dependência do fornecedor |
| Quando escolher | Base pequena ou média, latência crítica | Centenas de milhões de vetores, busca por termos | Volume moderado, governança como prioridade | Prazo curto, equipe pequena |

### Matriz de decisão ponderada

Notas preliminares de 1 (pior) a 5 (melhor), recalibradas com os achados do lab:

| Critério | Peso | A | B | C | D |
| --- | --- | --- | --- | --- | --- |
| Latência p95 de recuperação | 15% | 5 | 3 | 5 | 3 |
| Custo em escala (100 mi+ vetores) | 20% | 2 | 4 | 3 | 3 |
| Governança e LGPD (expurgo, auditoria) | 25% | 3 | 3 | 5 | 2 |
| Qualidade de recuperação (híbrida, filtros) | 15% | 4 | 5 | 4 | 4 |
| Complexidade operacional | 15% | 4 | 2 | 4 | 5 |
| Aderência ao time e dependência de fornecedor | 10% | 4 | 3 | 5 | 2 |
| **Total ponderado** | 100% | **3,50** | **3,35** | **4,30** | **3,10** |

> **O que o benchmark (Etapa 14) acrescentou à matriz:** com os bytes medidos, 120 milhões de vetores exigem ~856 GB de RAM no Valkey, ~287 GB de RAM de grafo no OpenSearch e ~580 GB de **disco** no pgvector. Como toda busca de memória é filtrada por cliente (recall 1,000 nos três), a nota de "custo em escala" pesa mais que a de "latência": isso reforça a nota baixa da arquitetura A nesse critério.

> **Por que os pesos mudaram em relação à versão inicial:** o lab mostrou que a camada de memória responde por menos de 2% da latência (achado 8), então a latência perdeu peso; e mostrou que escrita dupla e expurgo são onde os riscos estão (achados 7 e LGPD), então governança ganhou peso. **A recomendação típica:** Valkey para cache e curto prazo em qualquer cenário, e o longo prazo condicionado ao volume projetado pelo modelo de capacidade (C até dezenas de milhões de vetores, B acima disso).

---

## 11. Problemas comuns e soluções

Todos estes problemas aconteceram durante a construção do lab:

| Sintoma | Causa | Solução |
| --- | --- | --- |
| `terraform -version` mostra `windows_386` | Instalação 32 bits | Baixar o zip `windows_amd64` de releases.hashicorp.com, extrair em `C:\tools\terraform` e colocar no início do PATH |
| `explicit deny in a service control policy` ao criar usuário IAM | Conta dentro de uma AWS Organization com SCP | Não criar usuário: usar `aws login` com a sessão federada |
| `The config profile (lab) could not be found` | O bloco `[profile lab]` não foi salvo no `config` | Recriar com `Add-Content` (Etapa 0) |
| `Unable to locate credentials` / `no EC2 IMDS role found` no Terraform | Terminal novo sem `AWS_PROFILE`, ou sessão do `aws login` expirada | `$env:AWS_PROFILE = "lab"`; se preciso, `aws login --profile signin` |
| `The specified instance type is not eligible for Free Tier` | Conta no Free plan | `aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true` e usar um tipo da lista |
| `FreeTierRestrictionError` ao mudar a instância | `plan` sem o `-var` do tipo; o Free plan bloqueia a troca | Gravar o tipo no `variables.tf`; ligar a instância com `aws ec2 start-instances` se ela parou |
| `Value for undeclared variable "my_ip"` | `variables.tf` fora da pasta, com outra extensão ou não salvo | `Get-ChildItem` e `Select-String -Path *.tf -Pattern 'variable "'` |
| Bloco `random` sublinhado em vermelho | Declarado fora do `required_providers` | `terraform fmt` + `terraform validate` |
| `Saving key ... failed: No such file or directory` | A pasta `.ssh` não existe | `New-Item -ItemType Directory -Force -Path "$HOME\.ssh"` |
| `hostname contains invalid characters` | Rodou o comando com o texto `<workstation_ip>` | `$ip = terraform output -raw workstation_ip` |
| `ssh: connect ... Connection timed out` | Seu IP público mudou | Novo `$myip` + `plan` + `apply` (só o security group muda) |
| `set -a` / `source` não reconhecidos | Comando de bash rodado no PowerShell | Rodar no terminal do EC2 (prompt `[ec2-user@...]$`) |
| `password authentication failed for user "lab"` | `.env` com senha errada ou não recarregado | Conferir o tamanho (`echo ${#PG_PASSWORD}` = 24) e recarregar com `source` |
| `Model use case details have not been submitted` | Formulário da Anthropic pendente | Enviar no console do Bedrock ou usar Nova (`LLM_MODEL`) |
| `SyntaxError` em `with c = pg()` | Mistura de `with ... as` e atribuição | Usar `c = pg()` |
| Latência do pgvector ~25 ms | Conexão nova a cada consulta | Conexão persistente (`pg()` do `common.py`) |
| Comando com `2>/dev/null \| grep` falha sem mensagem | Os erros estão sendo descartados | Rodar o script sem filtros para ver o traceback |
| `No configuration files` no `terraform apply` | Comando rodado fora da pasta `infra` | `cd C:\Projects\porto-lab\infra` ou `terraform -chdir=infra apply` |
| `could not translate host name "dbname=lab"` no psql | `PG_HOST` vazio: o `.env` não foi carregado no terminal novo | `set -a; source .env; set +a` (e conferir o `~/.bashrc`) |
| `'DuckDBPyRelation' object has no attribute 'fetchone'` | API mudou nas versões novas do DuckDB | Usar `.fetchall()` |
| `SyntaxWarning: invalid escape sequence '\d'` | Regex em string normal dentro de `python -c` | Inofensivo; nos scripts, use raw string (`r"..."`) |
| Um cliente com 83% dos turnos | `rng.zipf` sem limite no gerador | Zipf por ranking (Etapa 6) + validação da distribuição |
| Conexão SSH caiu no meio do benchmark | IP mudou ou rede instável; o processo morreu junto | Reconectar (conferir o IP no security group), `reset_bench.py` e rodar dentro do `tmux` |
| `duplicate session: bench` no tmux | A sessão já existe | `tmux attach -t bench` ou `tmux kill-session -t bench` |
| Script termina na hora, sem saída | Arquivo vazio no EC2 (não foi salvo/sincronizado) | `wc -l lab/bench.py`; recriar o arquivo e sincronizar |
| `TransportError(429)` no bulk do OpenSearch | Backpressure: o nó pequeno não acompanha a carga | `chunk_size=200`, `max_retries` com backoff, `refresh_interval -1`; `bench.py os` |
| Índice do OpenSearch `yellow` | 1 réplica num domínio de 1 nó (réplica sem onde ficar) | `number_of_shards: 1`, `number_of_replicas: 0` |

---

## 12. Biblioteca de leitura

**Memória de agentes**
- [LangGraph — conceitos de memória](https://docs.langchain.com/oss/python/langgraph/memory)
- [Amazon Bedrock AgentCore Memory](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html)
- [AgentCore — memória de longo prazo em detalhe](https://aws.amazon.com/blogs/machine-learning/building-smarter-ai-agents-agentcore-long-term-memory-deep-dive)
- [AWS Well-Architected — Agentic AI Lens](https://docs.aws.amazon.com/wellarchitected/latest/agentic-ai-lens/agentperf03-bp01.html)
- Papers: [CoALA](https://arxiv.org/abs/2309.02427) · [MemGPT](https://arxiv.org/abs/2310.08560) · [Generative Agents](https://arxiv.org/abs/2304.03442)
- [Anthropic — Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)

**Valkey / Redis e ElastiCache**
- [ElastiCache — guia do usuário](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html) · [busca vetorial](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/vector-search.html) · [busca híbrida no Valkey 9.0](https://aws.amazon.com/about-aws/whats-new/2026/05/amazon-elasticache-hybrid-search/)
- [Eviction](https://redis.io/docs/latest/develop/reference/eviction/) · [Streams](https://redis.io/docs/latest/develop/data-types/streams/) · [Transações](https://redis.io/docs/latest/develop/interact/transactions/) · [Cluster](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/) · [Otimização de memória](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/memory-optimization/)
- [Valkey Bundle](https://valkey.io/topics/valkey-bundle/) · [Valkey Search](https://valkey.io/topics/search/) · [Replicação](https://valkey.io/topics/replication/)
- [Lock distribuído segundo Martin Kleppmann](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)

**Bancos vetoriais**
- [pgvector](https://github.com/pgvector/pgvector)
- [OpenSearch Service em VPC](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/vpc.html) · [Fine-grained access control](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/fgac.html)
- [AWS — algoritmos k-NN e memória do HNSW](https://aws.amazon.com/blogs/big-data/choose-the-k-nn-algorithm-for-your-billion-scale-use-case-with-opensearch)
- [HNSW (paper)](https://arxiv.org/abs/1603.09320) · [HNSW explicado](https://www.pinecone.io/learn/series/faiss/hnsw/) · [Reciprocal Rank Fusion](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf)
- [VectorDBBench](https://github.com/zilliztech/VectorDBBench) · [Amazon S3 Vectors](https://aws.amazon.com/s3/features/vectors/)

**Amazon Bedrock**
- [Converse API](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html) · [Titan Text Embeddings](https://docs.aws.amazon.com/bedrock/latest/userguide/titan-embedding-models.html) · [Inferência em lote](https://docs.aws.amazon.com/bedrock/latest/userguide/batch-inference.html) · [Guardrails](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails.html)

**Infraestrutura e segurança**
- [Terraform na AWS](https://developer.hashicorp.com/terraform/tutorials/aws-get-started) · [Provider AWS](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [Login no AWS CLI com credenciais do console](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html) · [Roles IAM para EC2](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-ec2.html) · [IMDSv2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-service.html)
- [Security groups](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html) · [RDS Proxy](https://aws.amazon.com/rds/proxy/) · [Pool de conexões no psycopg](https://www.psycopg.org/psycopg3/docs/advanced/pool.html)
- [Padrão Transactional Outbox](https://microservices.io/patterns/data/transactional-outbox.html) · [AWS — caching best practices](https://aws.amazon.com/caching/best-practices/)

**Governança e LGPD**
- [LGPD — Lei 13.709/2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm) · [ANPD](https://www.gov.br/anpd/pt-br)
- [Amazon Comprehend — PII](https://docs.aws.amazon.com/comprehend/latest/dg/how-pii.html) · [Microsoft Presidio](https://microsoft.github.io/presidio/)

**Fundamentos**
- [Lei de Little](https://en.wikipedia.org/wiki/Little%27s_law) · [DuckDB](https://duckdb.org/docs/stable/sql/functions/aggregates)
