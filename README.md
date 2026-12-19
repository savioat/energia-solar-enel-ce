# Energia Solar — Enel Ceará (Docling + Dashboard)

Sistema multiplataforma (**Windows, macOS e Linux**) que extrai faturas em PDF da **Enel CE** (energia solar / Geração Distribuída) com **Docling**, grava tabelas normalizadas em **Parquet** e **CSV** e disponibiliza um **dashboard web interativo**.

## Principais recursos

- **Extração com Docling e suporte a senha:** lê PDFs nativos ou protegidos (primeiros dígitos do CPF/CNPJ) sem gravar senhas em disco nem nos logs.
- **Organização automática sem duplicatas:** deduplica por conteúdo (SHA-256) e por competência (`uc + referencia`), organizando os PDFs em `data/processed/<uc>/<ano>/<mes>/enel_<uc>_<yyyymm>.pdf`.
- **Padronização de endereços:** consolida exatamente 1 endereço canônico por UC a cada carga.
- **Dashboard interativo (`/dashboard`):**
  - KPIs de economia solar, valor pago, consumo, compensação GD e custo efetivo por kWh.
  - Gráficos escaláveis em ordem cronológica contínua (`YYYY-MM`) com cores distintas por UC.
  - Gráfico de linhas comparando cada UC ao longo do período.
  - Análise exclusiva de **Créditos Disponíveis e Saldos por Unidade** (autonomia em meses, valor estimado em reais, risco de expiração e diagnósticos automáticos).
  - **Tabelão de Consumo** (matriz Ano × Mês + série contínua), tendências, comparativo anual (YoY) e projeção do próximo mês.
  - Rateio **UC Geradora × Beneficiárias**, tabela completa de **Descrição do Faturamento**, abertura do **PDF original ao clicar no ano/mês**, impressão em PDF e tabela de **Faturas ausentes para carregar**.

## Instalação rápida

Consulte o guia detalhado em [INSTALACAO.md](INSTALACAO.md). Resumo por sistema operacional:

### Windows (10 / 11)
1. Extraia o arquivo `.zip` em uma pasta local (ex.: `C:\energia-solar-enel-ce`).
2. Dê dois cliques em `setup.bat` (ou execute `.\setup.ps1` no PowerShell).
3. Para abrir o sistema, dê dois cliques em `iniciar.bat`.

### Linux e macOS
1. Extraia o `.zip` e abra o terminal na pasta do projeto.
2. Execute a configuração inicial:
   ```bash
   chmod +x setup.sh iniciar.sh
   ./setup.sh
   ```
3. Inicie a interface web:
   ```bash
   ./iniciar.sh
   ```

> **Dica:** Para pré-baixar os modelos de IA do Docling durante a instalação (evitando espera no primeiro PDF), execute `./setup.sh --download-models` (Linux/macOS) ou `.\setup.ps1 -DownloadModels` (Windows).

## Comandos disponíveis

Após rodar o setup, você pode usar os comandos pelo ambiente virtual (`.venv`) ou via `uv run`:

| Comando | Finalidade |
| :--- | :--- |
| `enel-doctor` | Valida versão do Python, bibliotecas instaladas, GPU/CPU, permissões de pasta, modelos Docling e porta livre. |
| `enel-web` | Inicia o servidor web (`/dashboard` e `/`). Use `--open-browser` para abrir o navegador automaticamente. |
| `enel-extract` | Executa a extração em lote via linha de comando (`data/input` ou `--source-dir`). |
| `pytest` | Executa a suíte completa de testes automatizados. |

## Estrutura de pastas

O `enel-doctor` e os scripts de setup criam e validam automaticamente toda a árvore abaixo:

```text
energia-solar-enel-ce/
├── setup.sh / iniciar.sh          # Instalação e inicialização (Linux / macOS)
├── setup.bat / setup.ps1 / iniciar.bat  # Instalação e inicialização (Windows)
├── INSTALACAO.md                  # Passo a passo completo multiplataforma
├── .env.example                   # Exemplo opcional de configuração local
├── pyproject.toml / requirements.txt
├── data/
│   ├── input/                     # PDFs novos enviados pela web ou colocados manualmente
│   ├── processed/                 # Faturas organizadas: <uc>/<ano>/<mes>/enel_<uc>_<yyyymm>.pdf
│   ├── duplicates/                # Duplicatas detectadas e separadas automaticamente
│   ├── intermediate/              # Cache JSON/Markdown do Docling (reaproveitado por hash)
│   └── output/
│       ├── parquet/               # 8 tabelas tipadas em Apache Parquet
│       ├── csv/                   # 8 tabelas equivalentes em CSV (UTF-8)
│       ├── runs/                  # Histórico e logs das execuções web
│       └── schema_manifest.json   # Manifesto de schema e contagens
├── src/enel_ce_solar/             # Código-fonte do extrator, parser e interface web
└── tests/                         # Testes automatizados (pytest)
```

## Tabelas geradas (`data/output/parquet` e `data/output/csv`)

| Tabela | Descrição |
| :--- | :--- |
| `faturas` | 1 linha por fatura (`uc + referencia`) com valores, consumo, energia injetada/compensada, saldo GD e endereço canônico. |
| `itens_fatura` | Itens completos da tabela *Descrição do Faturamento* categorizados. |
| `leituras` | Registradores do medidor (leitura anterior, atual, constante e kWh). |
| `creditos_gd` | Resumo SCEE de energia injetada, compensada, saldo anterior, saldo atual e créditos a expirar. |
| `historico_consumo` | Histórico de consumo mensal impresso nas faturas. |
| `tributos` | Base, alíquota e valor de ICMS, PIS e COFINS. |
| `tabelas_brutas` | Todas as células extraídas pelo Docling para auditoria. |
| `log_processamento` | Histórico de status, tempo e erros por PDF processado. |

## Licença

Distribuído sob a **Licença MIT** ([LICENSE](LICENSE)). Uso, cópia, modificação e redistribuição gratuitos, mantido o aviso de copyright e isenção de garantia.

