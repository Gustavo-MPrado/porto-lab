# Biblioteca de comandos — Porto Lab na AWS

Todos os comandos usados para criar a infraestrutura do Porto Lab, executar as etapas do lab e resolver os erros que apareceram no caminho, na ordem em que foram executados (dia 1: seções 1 a 15; dia 2: seções 16 a 21).

Cada comando traz:

- **Onde:** em que interface ele é executado.
- **O que faz:** o efeito do comando.
- **Por quê:** o motivo de ter sido executado naquele momento.

---

## Legenda das interfaces

| Interface | Como reconhecer | Para que serve no lab |
| --- | --- | --- |
| **PowerShell (notebook)** | Prompt `PS C:\...>`; terminal do Windows ou do Cursor local | Terraform, AWS CLI, SSH e cópia de arquivos |
| **Terminal do EC2 (bash)** | Prompt `[ec2-user@ip-10-42-0-71 ...]$`; janela do Cursor com **SSH: porto-lab** no canto inferior esquerdo | Código Python, `.env`, clientes dos bancos |
| **Console AWS** | Navegador, em console.aws.amazon.com | Ações visuais: orçamento, Bedrock, IAM |
| **CloudShell** | Ícone `>_` na barra superior do Console AWS | Terminal Linux já autenticado na conta, sem instalar nada |
| **Cursor** | Editor de código | Editar arquivos e conectar ao EC2 por Remote-SSH |

> **Regra prática:** se o comando tem `$env:`, `Get-`, `Set-` ou caminhos com `C:\`, ele é de **PowerShell**. Se tem `export`, `source`, `set -a`, `~/` ou `chmod`, ele é de **bash** (EC2). Misturar os dois foi a causa de um dos erros da sessão.

---

## Sumário

1. [Verificação do ambiente local](#1-verificação-do-ambiente-local)
2. [Correção do Terraform 32 bits](#2-correção-do-terraform-32-bits)
3. [Credenciais da AWS](#3-credenciais-da-aws)
4. [Testes de permissão (SCP) e do Bedrock](#4-testes-de-permissão-scp-e-do-bedrock)
5. [Terraform: rede e segurança](#5-terraform-rede-e-segurança)
6. [Workstation EC2](#6-workstation-ec2)
7. [Acesso SSH e diagnóstico de conexão](#7-acesso-ssh-e-diagnóstico-de-conexão)
8. [Validação do EC2 por dentro](#8-validação-do-ec2-por-dentro)
9. [Cursor via Remote-SSH e sincronização de código](#9-cursor-via-remote-ssh-e-sincronização-de-código)
10. [ElastiCache for Valkey](#10-elasticache-for-valkey)
11. [Teste de failover](#11-teste-de-failover)
12. [RDS PostgreSQL e OpenSearch](#12-rds-postgresql-e-opensearch)
13. [Credenciais dos bancos no `.env` e correção de senha](#13-credenciais-dos-bancos-no-env-e-correção-de-senha)
14. [Execução dos scripts do lab](#14-execução-dos-scripts-do-lab)
15. [Consultas de verificação nos bancos](#15-consultas-de-verificação-nos-bancos)
16. [Retomar o ambiente no dia seguinte](#16-retomar-o-ambiente-no-dia-seguinte)
17. [Etapa 12: prompt de extração v2](#17-etapa-12-prompt-de-extração-v2)
18. [Correção do gerador de dados (Zipf)](#18-correção-do-gerador-de-dados-zipf)
19. [Etapa 13: expurgo LGPD e retenção](#19-etapa-13-expurgo-lgpd-e-retenção)
20. [Etapa 14: benchmark vetorial](#20-etapa-14-benchmark-vetorial)
21. [Salvar os resultados antes do destroy](#21-salvar-os-resultados-antes-do-destroy)
22. [Custo, pausa, rotação de senhas e destruição](#22-custo-pausa-rotação-de-senhas-e-destruição)
23. [Tabela rápida de erros e comandos de correção](#23-tabela-rápida-de-erros-e-comandos-de-correção)
---

## 1. Verificação do ambiente local

### 1.1 Ferramentas instaladas

```powershell
python --version
uv --version
docker --version
docker compose version
```

- **Onde:** PowerShell (notebook).
- **O que faz:** mostra a versão de cada ferramenta.
- **Por quê:** conferir os pré-requisitos antes de começar. O Docker foi verificado para a versão local do lab, que depois foi trocada pela AWS.

### 1.2 Criar as pastas do projeto

```powershell
mkdir lab, data, notebooks
```

- **Onde:** PowerShell (notebook), em `C:\Projects\porto-lab`.
- **O que faz:** cria as três pastas de uma vez.
- **Por quê:** o `mkdir -p lab data notebooks` é sintaxe do Linux. No PowerShell, os nomes são separados por vírgula.

### 1.3 Ferramentas da AWS

```powershell
aws --version
aws sts get-caller-identity
aws configure get region
terraform -version
```

- **Onde:** PowerShell (notebook).
- **O que faz:** mostra a versão do AWS CLI, quem está autenticado, a região padrão e a versão do Terraform.
- **Por quê:** primeira checagem para trabalhar na AWS. Revelou dois problemas: **sem credenciais** (`NoCredentials`) e **Terraform 32 bits** (`windows_386`).

---

## 2. Correção do Terraform 32 bits

### 2.1 Tentativa pelo winget

```powershell
winget uninstall Hashicorp.Terraform
winget install Hashicorp.Terraform --architecture x64
```

- **Onde:** PowerShell (notebook).
- **O que faz:** remove o Terraform e tenta instalar a versão 64 bits.
- **Por quê:** o provider da AWS é grande e pode estourar o limite de memória de um processo 32 bits. **Não resolveu:** continuou `windows_386`.

### 2.2 Diagnóstico

```powershell
Get-Command terraform -All | Select-Object Source
[Environment]::Is64BitProcess
```

- **Onde:** PowerShell (notebook).
- **O que faz:** o primeiro lista todos os `terraform.exe` que o PowerShell encontra, na ordem de prioridade. O segundo confirma se o próprio PowerShell é 64 bits.
- **Por quê:** descobrir se havia outro executável no PATH aparecendo antes do novo.

### 2.3 Instalação manual em 64 bits (solução definitiva)

```powershell
winget uninstall Hashicorp.Terraform
$v = "1.17.2"
$dir = "C:\tools\terraform"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Invoke-WebRequest "https://releases.hashicorp.com/terraform/$v/terraform_${v}_windows_amd64.zip" -OutFile "$env:TEMP\tf.zip"
Expand-Archive "$env:TEMP\tf.zip" -DestinationPath $dir -Force
[Environment]::SetEnvironmentVariable("Path", "$dir;" + [Environment]::GetEnvironmentVariable("Path", "User"), "User")
```

- **Onde:** PowerShell (notebook). Depois, **feche e reabra** todos os terminais e o Cursor.
- **O que faz:** baixa o zip oficial **amd64**, extrai o executável em `C:\tools\terraform` e coloca essa pasta **no início** do PATH do usuário.
- **Por quê:** controlar exatamente qual binário é usado, com prioridade sobre qualquer outro `terraform.exe`.

---

## 3. Credenciais da AWS

### 3.1 Tentativa de criar usuário IAM (bloqueada)

- **Onde:** Console AWS → IAM → Users → Create user.
- **O que faz:** cria um usuário IAM com senha de console.
- **Por quê:** ter um usuário administrador para o `aws login`. **Falhou** com `explicit deny in a service control policy`: a conta pertence a uma **AWS Organization** que proíbe criar senha de console para usuários IAM.

### 3.2 Confirmar a conta e a identidade

```bash
aws sts get-caller-identity
aws iam create-login-profile --user-name gustavo-admin --password 'SENHA' --no-password-reset-required
```

- **Onde:** **CloudShell**.
- **O que faz:** o primeiro mostra a conta e a identidade em uso. O segundo tenta criar a senha de console do usuário.
- **Por quê:** confirmar em qual conta o console estava. O resultado mostrou a conta `<ACCOUNT_ID>` com a role `AccountFullAccessRole`, e o segundo comando foi negado pela mesma SCP. **Conclusão:** usar a própria sessão federada, sem usuário IAM.

> **Alternativa não usada:** `aws iam create-access-key --user-name gustavo-admin` gera uma chave permanente. Funciona em contas pessoais, mas é menos seguro.

### 3.3 Login com a sessão do console

```powershell
aws login --profile signin
```

- **Onde:** PowerShell (notebook). Abre o navegador para escolher a sessão.
- **O que faz:** gera **credenciais temporárias** a partir da sessão do console e grava o profile `signin` em `$HOME\.aws\config`.
- **Por quê:** autenticar sem guardar chave permanente no disco.

```powershell
aws logout --profile signin
```

- **Onde:** PowerShell (notebook).
- **O que faz:** encerra a sessão do profile.
- **Por quê:** trocar de conta (usado ao tentar a conta nova).

### 3.4 Inspecionar a configuração

```powershell
cursor $HOME\.aws\config
Get-Content $HOME\.aws\config
$env:AWS_CONFIG_FILE
aws sts get-caller-identity --profile signin
```

- **Onde:** PowerShell (notebook).
- **O que faz:** abre o arquivo no Cursor, mostra o conteúdo, mostra se o CLI está lendo outro arquivo e testa o login base.
- **Por quê:** diagnosticar o erro `The config profile (lab) could not be found`. O arquivo só tinha o `[profile signin]`, com a região `us-east-2`.

### 3.5 Criar o profile "ponte" para o Terraform

```powershell
Add-Content -Path "$HOME\.aws\config" -Value "`n[profile lab]`nregion = us-east-2`ncredential_process = aws configure export-credentials --profile signin --format process"
```

- **Onde:** PowerShell (notebook).
- **O que faz:** acrescenta o profile `lab` no final do arquivo. O `` `n `` é a quebra de linha do PowerShell.
- **Por quê:** algumas versões do Terraform não leem o `aws login` diretamente. O `credential_process` faz o Terraform pedir as credenciais ao CLI, que as renova sozinho.

### 3.6 Ativar o profile

```powershell
$env:AWS_PROFILE = "lab"
[Environment]::SetEnvironmentVariable("AWS_PROFILE", "lab", "User")
aws sts get-caller-identity
```

- **Onde:** PowerShell (notebook).
- **O que faz:** o primeiro ativa o profile **só no terminal atual**. O segundo grava como variável **permanente** do usuário. O terceiro confirma a identidade.
- **Por quê:** sem a variável, cada terminal novo fica sem credenciais (causa do erro `No valid credential sources found` no Terraform).

---

## 4. Testes de permissão (SCP) e do Bedrock

### 4.1 Testar cada serviço do lab

```powershell
aws ec2 describe-vpcs --query "Vpcs[].VpcId" --output text
aws ec2 describe-instance-type-offerings --filters Name=instance-type,Values=t3.large --query "InstanceTypeOfferings[].InstanceType" --output text
aws elasticache describe-cache-engine-versions --engine valkey --query "CacheEngineVersions[].EngineVersion" --output text
aws rds describe-db-engine-versions --engine aurora-postgresql --query "DBEngineVersions[-1].EngineVersion" --output text
aws opensearch list-domain-names
aws bedrock list-inference-profiles --query "inferenceProfileSummaries[?contains(inferenceProfileId, 'haiku-4-5')].inferenceProfileId" --output text
```

- **Onde:** PowerShell (notebook), com `AWS_PROFILE=lab`.
- **O que faz:** consulta, sem criar nada, os serviços EC2, ElastiCache, RDS, OpenSearch e Bedrock.
- **Por quê:** descobrir **antes do Terraform** se alguma SCP da organização bloqueia algum serviço. Todos responderam.

### 4.2 Testar a invocação do LLM

Arquivo `msg.json`:

```json
[{"role": "user", "content": [{"text": "Responda apenas: ok"}]}]
```

```powershell
aws bedrock-runtime converse --model-id us.anthropic.claude-haiku-4-5-20251001-v1:0 --messages file://msg.json --query "output.message.content[0].text" --output text
```

- **Onde:** PowerShell (notebook).
- **O que faz:** envia uma mensagem ao Claude Haiku 4.5. O `file://` lê o JSON de um arquivo, o que evita problemas de aspas no PowerShell.
- **Por quê:** listar o modelo não prova que se pode **invocá-lo**, que é outra permissão.

### 4.3 Ações no Console AWS

- **Budget:** Billing and Cost Management → Budgets → *Monthly cost budget* de US$ 30. **Por quê:** alerta de custo antes de criar recursos.
- **Formulário da Anthropic:** Amazon Bedrock → Model catalog → Claude Haiku 4.5. **Por quê:** a Anthropic exige um formulário de caso de uso por conta antes do primeiro uso dos modelos Claude.

---

## 5. Terraform: rede e segurança

### 5.1 Descobrir o IP público

```powershell
$myip = (Invoke-RestMethod https://checkip.amazonaws.com).Trim()
$myip
```

- **Onde:** PowerShell (notebook).
- **O que faz:** consulta um serviço da AWS que devolve o IP público da sua conexão e guarda na variável `$myip`.
- **Por quê:** liberar o SSH no security group **só para esse IP**. Desconecte a VPN antes, senão o IP detectado será o da VPN.

### 5.2 Ciclo do Terraform

```powershell
cd C:\Projects\porto-lab\infra
terraform init
terraform fmt
terraform validate
terraform plan -var "my_ip=$myip" -out plan.tfplan
terraform apply plan.tfplan
```

- **Onde:** PowerShell (notebook), na pasta `infra`.
- **O que faz:**
    - `init` baixa os providers (AWS e random).
    - `fmt` corrige a indentação dos arquivos `.tf`.
    - `validate` aponta erros de sintaxe, com a linha exata, sem chamar a AWS.
    - `plan` mostra o que será criado, alterado ou destruído e salva o plano.
    - `apply` executa exatamente o plano salvo.
- **Por quê:** é o fluxo seguro: revisar o plano antes de aplicar. A rede gerou **14 recursos**.

### 5.3 Diagnóstico de variável não declarada

```powershell
Get-ChildItem -Force | Select-Object Name, Length
Select-String -Path *.tf -Pattern 'variable "'
```

- **Onde:** PowerShell (notebook), na pasta `infra`.
- **O que faz:** lista os arquivos com o tamanho e procura declarações de variável em todos os `.tf`.
- **Por quê:** resolver o erro `Value for undeclared variable "my_ip"`. A causa costuma ser o `variables.tf` em outra pasta, com outra extensão ou não salvo.

### 5.4 Atualizar o provider após adicionar o `random`

```powershell
terraform init -upgrade
```

- **Onde:** PowerShell (notebook).
- **O que faz:** baixa providers novos ou atualizados.
- **Por quê:** o provider `random` (para gerar senhas) foi adicionado ao `versions.tf` na etapa do ElastiCache.

---

## 6. Workstation EC2

### 6.1 Criar a chave SSH

```powershell
New-Item -ItemType Directory -Force -Path "$HOME\.ssh" | Out-Null
ssh-keygen -t ed25519 -f "$HOME\.ssh\porto-lab" -C "porto-lab"
Get-ChildItem "$HOME\.ssh"
```

- **Onde:** PowerShell (notebook). Aperte **Enter duas vezes** quando pedir a passphrase.
- **O que faz:** cria a pasta `.ssh`, gera o par de chaves (`porto-lab` privada, `porto-lab.pub` pública) e lista os arquivos.
- **Por quê:** o `ssh-keygen` falhou com `No such file or directory` porque a pasta `.ssh` não existia.

### 6.2 Descobrir os tipos de instância permitidos

```powershell
aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true --query "InstanceTypes[].[InstanceType,VCpuInfo.DefaultVCpus,MemoryInfo.SizeInMiB]" --output table
```

- **Onde:** PowerShell (notebook).
- **O que faz:** lista os tipos de instância elegíveis ao Free Tier, com vCPUs e memória.
- **Por quê:** o `apply` falhou com `The specified instance type is not eligible for Free Tier`: a conta está no **Free plan**.

### 6.3 Aplicar com o tipo permitido

```powershell
terraform plan -var "my_ip=$myip" -var "workstation_type=m7i-flex.large" -out plan.tfplan
terraform apply plan.tfplan
```

- **Onde:** PowerShell (notebook).
- **O que faz:** cria a instância com um tipo elegível.
- **Por quê:** contornar a restrição do Free plan. **Lição:** grave o tipo no `variables.tf`. Num `plan` posterior sem o `-var`, o Terraform tentou voltar ao `t3.large`, parou a instância e recebeu `FreeTierRestrictionError`.

### 6.4 Verificar e religar a instância

```powershell
aws ec2 describe-instances --instance-ids <INSTANCE_ID> --query "Reservations[0].Instances[0].[InstanceType,State.Name]" --output text
aws ec2 start-instances --instance-ids <INSTANCE_ID>
aws ec2 wait instance-running --instance-ids <INSTANCE_ID>
```

- **Onde:** PowerShell (notebook).
- **O que faz:** mostra o tipo e o estado; liga a instância; espera até ela estar rodando.
- **Por quê:** a tentativa de troca de tipo deixou a instância **parada**.

### 6.5 Atualizar os outputs sem mudar nada

```powershell
terraform apply -var "my_ip=$myip" -refresh-only -auto-approve
terraform output
```

- **Onde:** PowerShell (notebook).
- **O que faz:** relê o estado real da AWS e atualiza os outputs, **sem criar nem alterar recursos**.
- **Por quê:** o IP público muda a cada stop/start, e os outputs `workstation_ip` e `ssh_command` precisavam ser atualizados (ou criados, depois de acrescentados ao `outputs.tf`).

---

## 7. Acesso SSH e diagnóstico de conexão

### 7.1 Conectar

```powershell
$ip = terraform output -raw workstation_ip
$ip
ssh -i "$HOME\.ssh\porto-lab" ec2-user@$ip
```

- **Onde:** PowerShell (notebook), na pasta `infra`.
- **O que faz:** pega o IP do output do Terraform e conecta por SSH. Na primeira vez, responda `yes`.
- **Por quê:** o erro `hostname contains invalid characters` aconteceu porque o comando foi rodado com o texto literal `<workstation_ip>`.

### 7.2 Corrigir permissão da chave (se necessário)

```powershell
icacls "$HOME\.ssh\porto-lab" /inheritance:r /grant:r "$($env:USERNAME):R"
```

- **Onde:** PowerShell (notebook).
- **O que faz:** remove permissões herdadas e deixa a chave legível só pelo seu usuário.
- **Por quê:** o SSH recusa chaves privadas com permissões abertas (`UNPROTECTED PRIVATE KEY FILE`).

### 7.3 Diagnosticar `Connection timed out`

```powershell
(Invoke-RestMethod https://checkip.amazonaws.com).Trim()
aws ec2 describe-security-groups --group-ids <SG_WORKSTATION_ID> --query "SecurityGroups[0].IpPermissions[0].IpRanges[0].CidrIp" --output text
aws ec2 describe-instance-status --instance-ids <INSTANCE_ID> --query "InstanceStatuses[0].[InstanceState.Name,InstanceStatus.Status,SystemStatus.Status]" --output text
Test-NetConnection $ip -Port 22
```

- **Onde:** PowerShell (notebook).
- **O que faz:** compara o seu IP atual com o IP liberado no security group, confere o estado da instância e testa se a porta 22 está alcançável.
- **Por quê:** o timeout significa que os pacotes estão sendo descartados. **A causa foi o IP público ter mudado**; a correção foi um novo `$myip` + `plan` + `apply`, que alterou só o security group.

### 7.4 Acesso de emergência sem SSH

- **Onde:** Console AWS → EC2 → Instances → `porto-lab-workstation` → Connect → **Session Manager**.
- **O que faz:** abre um terminal no navegador, sem porta aberta.
- **Por quê:** plano B se a porta 22 estiver bloqueada na sua rede. Funciona porque a role da instância tem a política `AmazonSSMManagedInstanceCore`.

---

## 8. Validação do EC2 por dentro

```bash
cloud-init status --wait
source ~/.bashrc
uv --version
psql --version
valkey-cli --version || redis6-cli --version
aws sts get-caller-identity
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** espera o script de inicialização (`user_data`) terminar, recarrega o PATH, mostra as versões das ferramentas instaladas e a identidade da instância.
- **Por quê:** confirmar que a máquina ficou pronta e que ela se autentica pela **role** (`assumed-role/porto-lab-workstation`), sem nenhuma chave salva.

### 8.1 Testar o Bedrock de dentro da VPC

```bash
aws bedrock-runtime converse --region us-east-2 \
  --model-id us.anthropic.claude-haiku-4-5-20251001-v1:0 \
  --messages '[{"role":"user","content":[{"text":"Responda apenas: ok"}]}]' \
  --query "output.message.content[0].text" --output text
```

- **Onde:** Terminal do EC2 (bash). A `\` no fim da linha continua o comando na linha seguinte.
- **O que faz:** chama o Claude pela role da instância.
- **Por quê:** testar a cadeia EC2 → role → Bedrock. **Falhou** com `Model use case details have not been submitted` (formulário da Anthropic pendente).

```bash
aws bedrock-runtime converse --region us-east-2 \
  --model-id us.amazon.nova-lite-v1:0 \
  --messages '[{"role":"user","content":[{"text":"Responda apenas: ok"}]}]' \
  --query "output.message.content[0].text" --output text
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** o mesmo teste com o Amazon Nova Lite, que não exige formulário.
- **Por quê:** provar que a infraestrutura funciona e que o Claude dependia só do formulário. Funcionou.

---

## 9. Cursor via Remote-SSH e sincronização de código

### 9.1 Preparar a pasta no EC2

```bash
mkdir -p ~/porto-lab/{lab,data,notebooks}
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** cria as três pastas de uma vez (as chaves `{}` expandem para três caminhos).
- **Por quê:** ter onde abrir o projeto no Cursor.

### 9.2 Atalho SSH

```powershell
cursor "$HOME\.ssh\config"
```

Conteúdo salvo no arquivo:

```text
Host porto-lab
    HostName <WORKSTATION_IP>
    User ec2-user
    IdentityFile C:\Users\gugup\.ssh\porto-lab
    ServerAliveInterval 60
```

- **Onde:** PowerShell (notebook) para abrir; Cursor para editar.
- **O que faz:** cria o apelido `porto-lab`, usado pelo Cursor, pelo `ssh` e pelo `scp`.
- **Por quê:** evitar digitar IP e chave em todo comando. **Atualize o `HostName`** sempre que o IP mudar.

### 9.3 Conectar o Cursor

- **Onde:** Cursor.
- **O que faz:** **Ctrl+Shift+X** → extensão **Remote - SSH** (Anysphere); **Ctrl+Shift+P** → *Remote-SSH: Connect to Host* → `porto-lab` → *Linux* → *File → Open Folder* → `/home/ec2-user/porto-lab`.
- **Por quê:** editar e executar o código direto no EC2, que é o único lugar que alcança os bancos.

### 9.4 Copiar arquivos do notebook para o EC2

```powershell
scp -i "$HOME\.ssh\porto-lab" C:\Projects\porto-lab\lab\*.py ec2-user@<WORKSTATION_IP>:~/porto-lab/lab/
```

- **Onde:** PowerShell (notebook).
- **O que faz:** copia os `.py` do Windows para o EC2 por SSH.
- **Por quê:** os arquivos tinham sido criados no Windows, e o `lab/` do EC2 estava vazio.

### 9.5 Script de sincronização

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\sync.ps1
```

- **Onde:** PowerShell (notebook), na raiz do projeto.
- **O que faz:** o primeiro libera a execução de scripts locais (uma vez só). O segundo roda o `sync.ps1`, que cria as pastas no EC2 e copia `lab\*.py` usando o atalho `porto-lab`.
- **Por quê:** manter o código editado no Windows sempre atualizado no EC2.

### 9.6 Conferir o que chegou

```bash
cd ~/porto-lab
ls -la lab/ .env
ls ~/porto-lab ~/porto-lab/lab
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** lista os arquivos e as permissões.
- **Por quê:** confirmar que os `.py`, o `pyproject.toml` e o `.env` estão no EC2.

### 9.7 Projeto Python

```bash
cd ~/porto-lab
uv init --python 3.12 --no-readme
uv add boto3 redis "psycopg[binary]" pgvector opensearch-py langgraph langchain-aws pandas pyarrow duckdb numpy faker
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** cria o projeto com Python 3.12 e instala as bibliotecas num ambiente virtual isolado.
- **Por quê:** na versão AWS, os embeddings e o LLM vêm do Bedrock (`boto3`), então não é preciso instalar o PyTorch (~2 GB).

---

## 10. ElastiCache for Valkey

### 10.1 Criar

```powershell
terraform init -upgrade
$myip = (Invoke-RestMethod https://checkip.amazonaws.com).Trim()
terraform plan -var "my_ip=$myip" -out plan.tfplan
terraform apply plan.tfplan
```

- **Onde:** PowerShell (notebook), na pasta `infra`.
- **O que faz:** cria 4 recursos (senha, subnet group, parameter group e o replication group). Levou **6 min 54 s**.
- **Por quê:** ter o Valkey gerenciado com primário + réplica Multi-AZ, TLS e AUTH.

### 10.2 Levar a senha para o EC2 sem expor na tela

```powershell
terraform output -raw valkey_auth_token | Set-Clipboard
```

- **Onde:** PowerShell (notebook).
- **O que faz:** copia o token para a área de transferência.
- **Por quê:** a senha não aparece na tela nem no histórico do terminal.

### 10.3 Criar o `.env`

```bash
cat > ~/porto-lab/.env << 'EOF'
VALKEY_HOST=<VALKEY_ENDPOINT>
VALKEY_READER=replica.porto-lab-valkey.<id>.use2.cache.amazonaws.com
VALKEY_PASSWORD=COLE_O_TOKEN_AQUI
AWS_REGION=us-east-2
EOF
chmod 600 ~/porto-lab/.env
echo ".env" >> ~/porto-lab/.gitignore
set -a; source ~/porto-lab/.env; set +a
echo 'set -a; source ~/porto-lab/.env; set +a' >> ~/.bashrc
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:**
    - `cat > ... << 'EOF'` escreve tudo até a linha `EOF` no arquivo. As aspas em `'EOF'` impedem o bash de interpretar caracteres especiais.
    - `chmod 600` deixa o arquivo legível só pelo seu usuário.
    - `echo ".env" >> .gitignore` impede que o arquivo vá para o Git.
    - `set -a; source ...; set +a` carrega as variáveis na sessão atual.
    - A última linha faz o carregamento acontecer em todo terminal novo.
- **Por quê:** os scripts Python leem endpoints e senhas das variáveis de ambiente.

### 10.4 Conferir sem expor a senha

```bash
echo "Host: $VALKEY_HOST"
echo "Token com ${#VALKEY_PASSWORD} caracteres"
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** mostra o endpoint e só o **tamanho** do token (`${#VAR}`).
- **Por quê:** validar que o token foi colado inteiro (32 caracteres) sem mostrar o valor.

### 10.5 Testar o Valkey

```bash
alias vk='valkey-cli --tls -h $VALKEY_HOST -p 6379 -a "$VALKEY_PASSWORD" --no-auth-warning'
vk PING
vk INFO replication | grep -E "role|connected_slaves|slave0"
vk INFO memory | grep -E "maxmemory_human|maxmemory_policy|used_memory_human"
vk FT._LIST
valkey-cli --tls -h $VALKEY_READER -p 6379 -a "$VALKEY_PASSWORD" --no-auth-warning INFO replication | grep role
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** cria o atalho `vk` e testa conexão (`PONG`), replicação (`role:master`, `connected_slaves:1`), configuração de memória (`volatile-lfu`), módulo de busca (`FT._LIST`) e o endpoint de leitura (`role:slave`).
- **Por quê:** validar TLS, AUTH, security group e parameter group antes de escrever código.

---

## 11. Teste de failover

### 11.1 Escritor contínuo

```bash
while true; do
  r=$(timeout 2 valkey-cli --tls -h $VALKEY_HOST -p 6379 -a "$VALKEY_PASSWORD" --no-auth-warning INCR failover:counter 2>&1)
  echo "$(date +%T) $r"
  sleep 0.5
done
```

- **Onde:** Terminal do EC2 (bash). Pare com **Ctrl+C**.
- **O que faz:** incrementa um contador a cada meio segundo e mostra o horário de cada resposta. O `timeout 2` evita que uma escrita travada segure o loop.
- **Por quê:** medir **quanto tempo** as escritas ficam indisponíveis e **se há perda** durante o failover.

### 11.2 Provocar e confirmar o failover

```powershell
aws elasticache test-failover --replication-group-id porto-lab-valkey --node-group-id 0001
aws elasticache describe-replication-groups --replication-group-id porto-lab-valkey --query "ReplicationGroups[0].NodeGroups[0].NodeGroupMembers[].[CacheClusterId,PreferredAvailabilityZone,CurrentRole]" --output table
```

- **Onde:** PowerShell (notebook), com o loop rodando no EC2.
- **O que faz:** força a promoção da réplica a primário e depois mostra quem é primário e quem é réplica, em qual zona.
- **Por quê:** transformar "Multi-AZ" em números. **Resultado:** ~30 s sem escrita e nenhuma perda; o primário mudou de `us-east-2a` para `us-east-2b`. A resposta imediata do `test-failover` ainda mostra a situação anterior: o segundo comando é que confirma a troca.

---

## 12. RDS PostgreSQL e OpenSearch

### 12.1 Preparação

```powershell
aws opensearch list-versions --query "Versions[0:5]" --output text
aws iam create-service-linked-role --aws-service-name opensearchservice.amazonaws.com
```

- **Onde:** PowerShell (notebook).
- **O que faz:** lista as versões do OpenSearch disponíveis e cria a role de serviço que o OpenSearch usa para colocar interfaces de rede na VPC.
- **Por quê:** escolher a versão (`OpenSearch_2.19`) e evitar erro na criação do domínio. Se a role já existir, o aviso pode ser ignorado.

### 12.2 Criar

```powershell
terraform fmt
terraform validate
$myip = (Invoke-RestMethod https://checkip.amazonaws.com).Trim()
terraform plan -var "my_ip=$myip" -out plan.tfplan
terraform apply plan.tfplan
```

- **Onde:** PowerShell (notebook), na pasta `infra`.
- **O que faz:** cria 5 recursos (2 senhas, subnet group, RDS e domínio OpenSearch).
- **Por quê:** os dois bancos vetoriais de longo prazo. Por causa do Free plan, usamos **RDS** `db.t4g.micro` no lugar do Aurora.

---

## 13. Credenciais dos bancos no `.env` e correção de senha

### 13.1 Copiar as senhas

```powershell
terraform output -raw pg_password | Set-Clipboard
terraform output -raw opensearch_password | Set-Clipboard
```

- **Onde:** PowerShell (notebook). Uma de cada vez, alternando com o passo seguinte.
- **O que faz:** copia cada senha para a área de transferência.

### 13.2 Gravar no `.env`

```bash
read -s -p "Senha do PostgreSQL: " P; echo "PG_PASSWORD=$P" >> ~/porto-lab/.env; unset P; echo
read -s -p "Senha do OpenSearch: " P; echo "OS_PASSWORD=$P" >> ~/porto-lab/.env; unset P; echo
cat >> ~/porto-lab/.env << 'EOF'
PG_HOST=<RDS_ENDPOINT>
OS_HOST=<OPENSEARCH_ENDPOINT>
EOF
set -a; source ~/porto-lab/.env; set +a
cut -d= -f1 ~/porto-lab/.env
```

- **Onde:** Terminal do EC2 (bash). Cole com Ctrl+V depois do prompt e aperte Enter.
- **O que faz:** `read -s` lê sem mostrar na tela; `>>` acrescenta ao final do arquivo; `unset` apaga a variável temporária; `cut -d= -f1` mostra só os **nomes** das variáveis.
- **Por quê:** gravar as senhas sem que apareçam na tela nem no histórico. O esperado são 8 nomes.

### 13.3 Diagnóstico do `password authentication failed`

```bash
grep -c '^PG_PASSWORD=' ~/porto-lab/.env
echo "Tamanho: ${#PG_PASSWORD}"
grep -E '^(PG_PASSWORD|OS_PASSWORD|VALKEY_PASSWORD)=' ~/porto-lab/.env
```

```powershell
(terraform output -raw pg_password).Length
terraform output -raw pg_password; ""
terraform output -raw opensearch_password; ""
```

- **Onde:** os três primeiros no Terminal do EC2 (bash); os três últimos no PowerShell (notebook).
- **O que faz:** conta quantas linhas da senha existem, mostra o tamanho e os valores gravados no `.env`, e mostra a senha correta segundo o Terraform. O `; ""` só pula uma linha.
- **Por quê:** o psql conectou ao servidor (a rede estava certa) mas a senha falhou. Os comandos mostraram uma linha `OS_PASSWORD=` vazia duplicada e que a sessão não tinha recarregado o `.env`.

### 13.4 Correção

```bash
sed -i '/^OS_PASSWORD=$/d' ~/porto-lab/.env
sed -i '/^PG_PASSWORD=/d' ~/porto-lab/.env
read -p "Senha do PostgreSQL: " P; echo "PG_PASSWORD=$P" >> ~/porto-lab/.env; unset P
set -a; source ~/porto-lab/.env; set +a
echo "PG: ${#PG_PASSWORD} | OS: ${#OS_PASSWORD}"
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** `sed -i '/padrão/d'` apaga do arquivo as linhas que casam com o padrão; depois grava a senha de novo (sem o `-s`, para ver o que foi colado) e recarrega.
- **Por quê:** remover linhas vazias ou duplicadas. O esperado é `PG: 24 | OS: 20`.

> **Nota:** no bash, o `#` só inicia comentário depois de um espaço. Uma senha como `abc#123` é lida inteira.

### 13.5 Testar os bancos

```bash
psql "host=$PG_HOST dbname=lab user=lab password=$PG_PASSWORD sslmode=require" \
  -c "CREATE EXTENSION IF NOT EXISTS vector;" \
  -c "SELECT extversion AS pgvector FROM pg_extension WHERE extname = 'vector';" \
  -c "SHOW server_version;"
curl -s -u "lab:$OS_PASSWORD" "https://$OS_HOST" | jq '.version.number'
curl -s -u "lab:$OS_PASSWORD" "https://$OS_HOST/_cat/plugins?v" | grep -i knn
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** conecta no PostgreSQL com TLS (`sslmode=require`), habilita o pgvector e mostra as versões; consulta a versão do OpenSearch e confirma o plugin k-NN. O `jq` extrai um campo do JSON.
- **Por quê:** validar rede, TLS e credenciais. **Resultado:** pgvector 0.8.1, OpenSearch 2.19.0.

---

## 14. Execução dos scripts do lab

```bash
cd ~/porto-lab
uv run python lab/test_common.py      # conectividade: Valkey, Bedrock, pgvector, OpenSearch
uv run python lab/gen_data.py         # dataset sintético: 20.959 sessões, 189.592 turnos (gerador corrigido, seção 18)
uv run python lab/analyze_volume.py   # volumetria: pico, p95, recorrência, mix de canais
uv run python lab/test_cache.py       # cache técnico: stampede, latência, jitter, rate limit
uv run python lab/test_stm.py         # curto prazo: memória, omnicanal, concorrência, TTL
uv run python lab/load_ltm.py         # longo prazo: extração por LLM em 60 sessões
uv run python lab/test_retrieve.py    # recuperação nos 3 stores + latências
uv run python lab/agent.py            # agente LangGraph completo
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** o `uv run` executa o script dentro do ambiente virtual do projeto, com as bibliotecas instaladas.
- **Por quê:** cada script é um passo do lab (veja o `README.md`).

### 14.1 Ver o erro completo

```bash
uv run python lab/test_retrieve.py
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** roda o script sem filtros.
- **Por quê:** a versão com `2>/dev/null | grep` **escondia** a mensagem de erro (`2>/dev/null` descarta os erros). Sem o filtro, apareceu o `SyntaxError` em `with c = pg()`, corrigido para `c = pg()`.

---

## 15. Consultas de verificação nos bancos

```bash
psql "host=$PG_HOST dbname=lab user=lab password=$PG_PASSWORD sslmode=require" \
  -c "SELECT kind, count(*) FROM memories GROUP BY 1;" \
  -c "SELECT customer_id, kind, round(importance::numeric, 2) AS imp, left(content, 80) AS content FROM memories ORDER BY customer_id LIMIT 15;" \
  -c "SELECT count(*) AS possivel_pii FROM memories WHERE content ~ '\d{3}\.?\d{3}\.?\d{3}-?\d{2}' OR content ~ '[A-Z]{3}-?\d[A-Z0-9]\d{2}';"
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** mostra a distribuição das memórias por tipo, uma amostra de 15 para leitura, e procura CPFs e placas com expressões regulares (`~` é o operador de regex do PostgreSQL).
- **Por quê:** avaliar a **qualidade** da extração. **Resultado:** 0 PII vazada, mas só ~50% das memórias úteis.

---

## 16. Retomar o ambiente no dia seguinte

### 16.1 Reabrir a sessão da AWS e conferir o IP

```powershell
cd C:\Projects\porto-lab\infra
$env:AWS_PROFILE = "lab"
aws sts get-caller-identity
$myip = (Invoke-RestMethod https://checkip.amazonaws.com).Trim()
terraform plan -var "my_ip=$myip"
terraform apply -var "my_ip=$myip"      # só se o plan mostrar mudança no security group
```

- **Onde:** PowerShell (notebook), **dentro da pasta `infra`**.
- **O que faz:** confirma que a sessão do `aws login` ainda vale e atualiza o security group se o seu IP público mudou durante a noite.
- **Por quê:** o IP residencial muda; sem atualizar a regra, o SSH dá `Connection timed out`.
- **Erro encontrado:** `No configuration files` ao rodar `terraform apply` na pasta `porto-lab`. O Terraform só lê os `.tf` da pasta atual. Solução: `cd infra` ou `terraform -chdir=infra apply -var "my_ip=$myip"`.

### 16.2 Recarregar o `.env` no terminal novo

```bash
cd ~/porto-lab
set -a; source .env; set +a
echo "PG_HOST=$PG_HOST"           # não pode sair vazio
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** exporta as variáveis do `.env` para o terminal atual.
- **Por quê:** cada terminal novo começa sem as variáveis. **Erro encontrado:** `could not translate host name "dbname=lab"` no `psql`: com `PG_HOST` vazio, o texto da conexão começa em `dbname=lab`, e o psql tenta usar isso como nome do host. Para não esquecer, deixe a linha `set -a; source ~/porto-lab/.env; set +a` no `~/.bashrc`.

---

## 17. Etapa 12: prompt de extração v2

### 17.1 Métricas de qualidade das memórias (antes e depois)

```bash
psql "host=$PG_HOST dbname=lab user=lab password=$PG_PASSWORD sslmode=require" \
  -c "SELECT count(*) AS total,
             count(*) FILTER (WHERE content ~* 'protocolo|assistente|atendente') AS ruido_bot,
             count(*) FILTER (WHERE content ~* '\m(hoje|ontem|amanhã)\M') AS tempo_relativo,
             round(stddev(importance)::numeric, 2) AS desvio_importancia,
             round(avg(extract(epoch FROM expires_at - created_at) / 86400)) AS ttl_medio_dias
      FROM memories;" \
  -c "SELECT kind, count(*) FROM memories GROUP BY 1;"
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** conta ruído sobre o bot e tempo relativo com regex (`~*` = regex sem diferenciar maiúsculas; `\m` e `\M` = início e fim de palavra), mede o espalhamento da importância e o TTL médio.
- **Por quê:** medir o v1 **antes** de mudar o prompt (linha de base) e medir o v2 depois. Sem linha de base, não dá para provar a melhoria.

### 17.2 Limpar e recarregar com o prompt v2

```bash
uv run python lab/reset_ltm.py
uv run python lab/load_ltm.py | tee data/load_ltm_v2.log
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** apaga as memórias dos três stores (TRUNCATE no PostgreSQL, índice do OpenSearch, chaves `ltm:*` e índice `idx:ltm` do Valkey) e roda a extração de novo. O `tee` mostra a saída na tela **e** grava no arquivo.
- **Por quê:** comparar v1 e v2 sobre as mesmas sessões. O log vai para `results/` antes do destroy. **Resultado:** ruído 31% → 13%, tempo relativo 12% → 4%, +50% de tokens.

---

## 18. Correção do gerador de dados (Zipf)

### 18.1 Descobrir a concentração

```bash
uv run python -c "import duckdb; print(duckdb.sql(\"SELECT customer_id, count(*) n FROM 'data/turns.parquet' GROUP BY 1 ORDER BY 2 DESC LIMIT 5\").fetchall())"
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** lista os 5 clientes com mais turnos.
- **Por quê:** durante a Etapa 13, um cliente tinha 70% das memórias. A consulta mostrou que **um cliente tinha 83% dos turnos**: o `rng.zipf(1.6, N)` não tem limite superior.
- **Erro encontrado:** `'DuckDBPyRelation' object has no attribute 'fetchone'`. Nas versões novas do DuckDB, use `.fetchall()`.

### 18.2 Regenerar tudo com o gerador corrigido

```bash
uv run python lab/gen_data.py          # imprime a validação: maior cliente 15,6%
uv run python lab/analyze_volume.py
uv run python lab/reset_ltm.py
uv run python lab/load_ltm.py | tee data/load_ltm_v2_corrigido.log
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** gera o dataset com Zipf por ranking (o código está na Etapa 6 do `README.md`), refaz a volumetria e a memória de longo prazo.
- **Por quê:** todas as medições seguintes dependem de uma distribuição realista. **Resultado:** 50,4% de clientes recorrentes; deduplicação caiu de 42% para 1%.

---

## 19. Etapa 13: expurgo LGPD e retenção

### 19.1 Rodar o teste

```bash
uv run python lab/test_forget.py | tee data/test_forget.log
tail -n 2 data/forget_audit.jsonl
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** parte 1, apaga o cliente com mais memórias de todos os stores (inclusive confere a réplica) e pseudonimiza o histórico canônico; parte 2, força o vencimento das memórias de outro cliente e roda o `expire_job`. O `tail` mostra as últimas linhas da auditoria.
- **Por quê:** provar o direito ao esquecimento e a retenção. **Resultado:** 46/46/46 → 0; 144 chaves; 96 linhas pseudonimizadas; retenção 6 → 0.

### 19.2 Procurar dados pessoais fora dos stores de memória

```bash
uv run python -c "import duckdb; print(duckdb.sql(\"SELECT count(*) FROM 'data/turns.parquet'\").fetchall())"
uv run python -c "import duckdb; print(duckdb.sql(r\"SELECT count(*) FROM 'data/turns.parquet' WHERE regexp_matches(text, '\d{3}\.\d{3}\.\d{3}-\d{2}')\").fetchall())"
uv run python -c "import duckdb; print(duckdb.sql(r\"SELECT count(*) FROM 'data/turns.parquet' WHERE regexp_matches(text, '[A-Z]{3}-?\d[A-Z0-9]\d{2}')\").fetchall())"
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** conta os turnos e procura CPFs e placas no parquet analítico com regex.
- **Por quê:** o expurgo só apaga o que conhece. **Resultado:** 159.322 turnos, 5.668 CPFs e 5.585 placas continuaram no parquet: é preciso um mapa de dados (LGPD, art. 37).
- **Aviso encontrado:** `SyntaxWarning: invalid escape sequence '\d'`. É inofensivo; o `r` antes das aspas (raw string) evita o aviso.

---

## 20. Etapa 14: benchmark vetorial

### 20.1 Rodar dentro do `tmux`

```bash
tmux new -s bench                 # cria a sessão
tmux attach -t bench              # volta para a sessão existente (depois de reconectar)
tmux kill-session -t bench        # apaga a sessão
tmux ls                           # lista as sessões
```

- **Onde:** Terminal do EC2 (bash). Para sair sem parar o processo: **Ctrl+B** e depois **D**.
- **O que faz:** o `tmux` cria um terminal que continua vivo no EC2 mesmo se o SSH cair.
- **Por quê:** a conexão caiu no meio da primeira carga e o processo morreu junto, deixando os stores pela metade. **Erro encontrado:** `duplicate session: bench` ao rodar `tmux new` de novo; use `attach` ou `kill-session`. Rode os comandos **um bloco por vez**.

### 20.2 Conferir o estado antes de recomeçar

```bash
wc -l lab/bench.py lab/bench_curve.py lab/reset_bench.py
uv run python -c "from common import R; print(R.dbsize(), R.info('memory')['used_memory_human'])"
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** conta as linhas dos scripts e mostra quantas chaves e quanta memória o Valkey usa.
- **Por quê:** o `bench.py` terminou na hora, sem saída nenhuma: o arquivo estava **vazio** no EC2. O `wc -l` mostra isso em um segundo.

### 20.3 Limpar e carregar

```bash
uv run python lab/reset_bench.py
uv run python lab/bench.py | tee data/bench.log           # modo all: carrega os 3 e mede
uv run python lab/bench.py os | tee data/bench_os.log     # só o OpenSearch (após o 429)
uv run python lab/bench.py run | tee data/bench_run.log   # só mede (dados já carregados)
```

- **Onde:** Terminal do EC2 (bash), dentro do `tmux`.
- **O que faz:** o `reset_bench.py` remove o índice e as chaves `bench:*` do Valkey, a tabela `bench` do PostgreSQL e o índice `bench` do OpenSearch. O `bench.py` tem três modos para não recarregar tudo a cada erro.
- **Por quê:** começar sempre do zero evita medir dados pela metade. **Erro encontrado:** `TransportError(429)` no bulk do OpenSearch (backpressure do nó pequeno). Correção no código: lotes de 200, `max_retries=10` com backoff e `refresh_interval -1` durante a carga.

### 20.4 Saúde do índice e memória do grafo no OpenSearch

```bash
curl -s -u "lab:$OS_PASSWORD" "https://$OS_HOST/_cat/indices/bench?v"
curl -s -u "lab:$OS_PASSWORD" "https://$OS_HOST/_plugins/_knn/stats" | jq '.nodes[].graph_memory_usage'
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** o `_cat/indices` mostra a saúde (`green`/`yellow`/`red`), o número de documentos e o tamanho; o `_knn/stats` mostra a RAM usada pelos grafos HNSW (em KB).
- **Por quê:** o índice ficou **yellow** com o padrão de 5 shards e 1 réplica: num domínio de 1 nó, a réplica não tem onde ficar. Correção: `number_of_shards: 1` e `number_of_replicas: 0`.

### 20.5 Curva recall × latência e capacidade

```bash
uv run python lab/bench_curve.py | tee data/bench_curve.log
uv run python lab/capacity.py | tee data/capacity.log
```

- **Onde:** Terminal do EC2 (bash).
- **O que faz:** mede os três stores com `ef` = 10, 40, 100 e 200 (com warm-up) e calcula os 4 cenários do modelo de capacidade.
- **Por quê:** comparar bancos só faz sentido com o **mesmo recall**. **Resultado:** com recall ≥ 0,95, Valkey 2,7 ms, OpenSearch 12,6–28,1 ms, pgvector parou em 0,89.

---

## 21. Salvar os resultados antes do destroy

```powershell
cd C:\Projects\porto-lab
mkdir results -Force
scp "porto-lab:~/porto-lab/data/*.log" results\
scp porto-lab:~/porto-lab/data/forget_audit.jsonl results\
Get-ChildItem results
```

- **Onde:** PowerShell (notebook).
- **O que faz:** copia os logs e a trilha de auditoria do EC2 para a pasta `results` do projeto. As aspas no primeiro `scp` impedem o PowerShell de tentar expandir o `*`.
- **Por quê:** tudo o que está no EC2 é apagado pelo `terraform destroy`. Os logs são a evidência do assessment.

---

## 22. Custo, pausa, rotação de senhas e destruição

### 22.1 Pausar o EC2

```powershell
aws ec2 stop-instances --instance-ids <INSTANCE_ID>
```

- **Onde:** PowerShell (notebook).
- **O que faz:** desliga a instância (o disco é mantido).
- **Por quê:** economizar em pausas. Ao religar, o IP muda: rode `terraform apply -refresh-only` e atualize o `HostName` no `~/.ssh/config`.

### 22.2 Rotacionar senhas expostas

```powershell
terraform apply -replace="random_password.pg" -replace="random_password.os" -replace="random_password.valkey_auth" -var "my_ip=$myip"
```

- **Onde:** PowerShell (notebook), na pasta `infra`.
- **O que faz:** gera senhas novas e atualiza os serviços que as usam.
- **Por quê:** senhas que aparecem num chat, num print ou num log devem ser trocadas. Depois, atualize o `.env` no EC2.

### 22.3 Destruir tudo

Antes, salve os resultados ([seção 21](#21-salvar-os-resultados-antes-do-destroy)).

```powershell
cd C:\Projects\porto-lab\infra
$env:AWS_PROFILE = "lab"
$myip = (Invoke-RestMethod https://checkip.amazonaws.com).Trim()
terraform destroy -var "my_ip=$myip"
```

- **Onde:** PowerShell (notebook).
- **O que faz:** apaga todos os recursos criados pelo Terraform, na ordem certa de dependências.
- **Por quê:** parar a cobrança ao final do lab. Depois, confira: `terraform state list` vazio; no Console AWS (Resource Groups → Tag Editor, us-east-2) nenhum recurso com a tag `Project = porto-lab`; remova o bloco `Host porto-lab` do `~/.ssh/config`.

---

## 23. Tabela rápida de erros e comandos de correção

| Erro | Interface | Comando de correção |
| --- | --- | --- |
| `windows_386` no `terraform -version` | PowerShell | Instalação manual amd64 ([seção 2.3](#23-instalação-manual-em-64-bits-solução-definitiva)) |
| `Unable to locate credentials. ... run "aws login"` | PowerShell | `aws login --profile signin` |
| `explicit deny in a service control policy` | Console / CloudShell | Não criar usuário IAM; usar `aws login` com a sessão federada |
| `The config profile (lab) could not be found` | PowerShell | `Add-Content` do profile `lab` ([seção 3.5](#35-criar-o-profile-ponte-para-o-terraform)) |
| `No valid credential sources found` (Terraform) | PowerShell | `$env:AWS_PROFILE = "lab"` (ou `aws login` se expirou) |
| `Value for undeclared variable "my_ip"` | PowerShell | `Get-ChildItem` + `Select-String` para achar o `variables.tf` |
| Chaves `{}` sublinhadas no `versions.tf` | Cursor | Mover o bloco para dentro de `required_providers`; `terraform fmt` + `terraform validate` |
| `Saving key ... failed: No such file or directory` | PowerShell | `New-Item -ItemType Directory -Force -Path "$HOME\.ssh"` |
| `not eligible for Free Tier` | PowerShell | `aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true` |
| `FreeTierRestrictionError` (troca de tipo) | PowerShell | Gravar o tipo no `variables.tf`; `aws ec2 start-instances` |
| `hostname contains invalid characters` | PowerShell | `$ip = terraform output -raw workstation_ip` |
| `Connection timed out` no SSH | PowerShell | Novo `$myip` + `terraform plan` + `terraform apply` |
| `UNPROTECTED PRIVATE KEY FILE` | PowerShell | `icacls ... /inheritance:r /grant:r` |
| `Model use case details have not been submitted` | EC2 | Formulário da Anthropic no Console; usar `us.amazon.nova-lite-v1:0` |
| `set -a` / `source` não reconhecidos | PowerShell (errado) | Rodar no Terminal do EC2 |
| `password authentication failed for user "lab"` | EC2 | `grep`, `echo ${#PG_PASSWORD}`, `sed -i` e regravar ([seção 13](#13-credenciais-dos-bancos-no-env-e-correção-de-senha)) |
| `SyntaxError: with c = pg()` | EC2 | Trocar por `c = pg()` |
| Comando falha sem mensagem | EC2 | Rodar sem `2>/dev/null` e sem `\| grep` |
| `No configuration files` no `terraform apply` | PowerShell | `cd C:\Projects\porto-lab\infra` ou `terraform -chdir=infra ...` |
| `could not translate host name "dbname=lab"` | EC2 | `set -a; source .env; set +a` ([seção 16.2](#162-recarregar-o-env-no-terminal-novo)) |
| `'DuckDBPyRelation' object has no attribute 'fetchone'` | EC2 | Usar `.fetchall()` |
| `SyntaxWarning: invalid escape sequence '\d'` | EC2 | Inofensivo; usar raw string `r"..."` |
| Um cliente com 83% dos turnos | EC2 | Gerador com Zipf por ranking ([seção 18](#18-correção-do-gerador-de-dados-zipf)) |
| SSH caiu no meio do benchmark | PowerShell + EC2 | Conferir o IP ([seção 16.1](#161-reabrir-a-sessão-da-aws-e-conferir-o-ip)), `reset_bench.py` e rodar no `tmux` |
| `duplicate session: bench` | EC2 | `tmux attach -t bench` ou `tmux kill-session -t bench` |
| Script termina na hora, sem saída | EC2 | `wc -l lab/bench.py`; recriar o arquivo |
| `TransportError(429)` no bulk | EC2 | Código com lotes de 200 + backoff; `uv run python lab/bench.py os` |
| Índice do OpenSearch `yellow` | EC2 | `number_of_shards: 1`, `number_of_replicas: 0` no `load_os()` |
