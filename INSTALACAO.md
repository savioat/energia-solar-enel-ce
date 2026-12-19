# Guia Passo a Passo de Instalação e Uso (Windows, macOS e Linux)

Este guia explica como instalar, validar e executar o projeto **Energia Solar — Enel CE** em qualquer computador.

---

## 1. Pré-requisitos

Instale **uma** das duas opções abaixo no computador de destino:

1. **Python 3.11, 3.12 ou 3.13** (recomendado: **Python 3.12**):
   - Windows / macOS: baixe em https://www.python.org/downloads/
   - **Importante no Windows:** na primeira tela do instalador do Python, marque a caixa **"Add python.exe to PATH"**.
   - Linux (Ubuntu/Debian/Pop!_OS):
     ```bash
     sudo apt update && sudo apt install -y python3 python3-venv python3-pip
     ```
2. **Opcional (mais rápido):** gerenciador **`uv`** (https://docs.astral.sh/uv/getting-started/installation/).
   - Se o `uv` estiver instalado, os scripts de setup usam o `uv` automaticamente.
   - Se o `uv` não estiver instalado, os scripts criam um ambiente virtual padrão `.venv` com `python -m venv` e `pip`.

### Espaço em disco e rede
- **Espaço livre recomendado:** ~3 a 4 GB (ambiente Python + PyTorch + modelos de IA do Docling).
- **Internet:** necessária apenas na primeira instalação (para baixar bibliotecas e modelos do Docling). Depois disso, o sistema roda **100% offline**.

---

## 2. Passo a passo por Sistema Operacional

### A. Windows (10 ou 11)

1. Descompacte o arquivo `energia-solar-enel-ce.zip` em uma pasta sem acentos (ex.: `C:\energia-solar-enel-ce`).
2. Abra a pasta e dê dois cliques em **`setup.bat`**.
   - O script cria o ambiente virtual `.venv`, instala todas as bibliotecas, cria as pastas em `data\` e executa o diagnóstico `enel-doctor`.
   - Aguarde a mensagem final: **`Ambiente validado e pronto para uso!`**.
3. *(Opcional)* Para baixar os modelos de IA do Docling antecipadamente, abra o PowerShell na pasta do projeto e execute:
   ```powershell
   .\setup.ps1 -DownloadModels
   ```
4. Para abrir o sistema no dia a dia, dê dois cliques em **`iniciar.bat`**.
   - O navegador abre automaticamente em `http://127.0.0.1:8000/dashboard` (ou na próxima porta livre, se a `8000` estiver ocupada).

### B. Linux (Ubuntu, Debian, Pop!_OS, Fedora, Arch)

1. Descompacte o arquivo `.zip` em uma pasta de sua preferência:
   ```bash
   unzip energia-solar-enel-ce.zip -d ~/energia-solar-enel-ce
   cd ~/energia-solar-enel-ce
   ```
2. Garanta permissão de execução nos scripts e rode o setup:
   ```bash
   chmod +x setup.sh iniciar.sh
   ./setup.sh
   ```
   *(Para já baixar os modelos do Docling durante o setup, use `./setup.sh --download-models`.)*
3. Inicie o painel web:
   ```bash
   ./iniciar.sh
   ```

### C. macOS (Apple Silicon M1/M2/M3/M4 ou Intel)

1. Descompacte o arquivo `.zip` (dois cliques no Finder ou via `unzip`).
2. Abra o app **Terminal**, navegue até a pasta extraída e execute:
   ```bash
   chmod +x setup.sh iniciar.sh
   ./setup.sh
   ```
3. Para iniciar o dashboard:
   ```bash
   ./iniciar.sh
   ```

---

## 3. Verificando a instalação (`enel-doctor` e testes)

A qualquer momento, você pode checar se bibliotecas, permissões de pasta, modelos e porta web estão saudáveis:

- **Linux / macOS:**
  ```bash
  .venv/bin/python -m enel_ce_solar.doctor
  .venv/bin/pytest
  ```
- **Windows (PowerShell ou CMD):**
  ```powershell
  .\.venv\Scripts\python.exe -m enel_ce_solar.doctor
  .\.venv\Scripts\pytest.exe
  ```

O diagnóstico `enel-doctor` verifica:
1. Compatibilidade da versão do Python (`3.11` a `3.13`).
2. Importação e versão de todas as dependências (`docling`, `fastapi`, `uvicorn`, `pandas`, `pyarrow`, `pydantic`, `pypdfium2`, `python-multipart`).
3. Acelerador de hardware (GPU CUDA compatível ou fallback automático seguro para CPU).
4. Criação e permissão de escrita em todas as pastas de `data/`.
5. Presença do cache local de modelos do Docling.
6. Disponibilidade de porta HTTP local.

---

## 4. Como carregar suas faturas da Enel CE

1. Com o servidor aberto, acesse **`http://127.0.0.1:8000/`** (aba **Upload e Logs**).
2. Se os PDFs tiverem senha (padrão da Enel CE: os 5 primeiros dígitos do CPF/CNPJ), digite a senha no campo **Senha dos PDFs**.
   - **Opcional:** copie `.env.example` para `.env` e preencha `ENEL_PDF_PASSWORDS=12345` para não precisar digitar a senha a cada execução.
3. Escolha uma das formas de envio:
   - **Arrastar/selecionar PDFs** e clicar em **Enviar PDFs**, ou
   - **Informar o caminho de uma pasta local** (ex.: `C:\Users\Joao\Downloads\faturas` no Windows ou `~/Downloads/faturas` no Linux/macOS) e clicar em **Verificar e organizar pasta**.
4. Acompanhe o progresso nos logs em tempo real. Ao terminar, clique em **Dashboard** no menu superior.

---

## 5. Como levar seus dados já processados para outro computador

O arquivo `.zip` exportado contém o projeto limpo (sem suas faturas pessoais por segurança).

Se quiser migrar as faturas já processadas para outro computador:
1. Instale o projeto no computador novo seguindo a **Seção 2**.
2. Copie a pasta `data/` do computador antigo para a pasta raiz do computador novo (substituindo a pasta `data/` vazia).
3. Inicie o painel (`iniciar.bat` ou `./iniciar.sh`): todas as faturas, gráficos, créditos e PDFs clicáveis aparecem imediatamente, sem precisar reprocessar no Docling.

---

## 6. Solução de problemas comuns

| Problema | Causa provável | Como resolver |
| :--- | :--- | :--- |
| `Python 3.11/3.12/3.13 não encontrado` | Python ausente ou não adicionado ao PATH (ou versão 3.14+). | Instale Python **3.12** e, no Windows, marque **"Add python.exe to PATH"**. Feche e abra o terminal. |
| Erro de política de scripts no PowerShell | `ExecutionPolicy` restrita no Windows. | Use **`setup.bat`** (que já passa `-ExecutionPolicy Bypass`) em vez de chamar `.ps1` diretamente. |
| Porta `8000` ocupada | Outro serviço local usa a porta `8000`. | O `enel-web` escolhe automaticamente a próxima porta livre (`8001`, `8002`...) e exibe a URL correta no terminal. |
| `the document is encrypted and requires a password` | Fatura da Enel CE protegida por senha. | Informe os primeiros dígitos do CPF/CNPJ no campo **Senha dos PDFs** (ou em `.env`). |
| GPU NVIDIA antiga gera aviso de CUDA (`sm_61` etc.) | Build moderno do PyTorch exige GPUs mais novas. | Nenhuma ação necessária: o sistema detecta automaticamente e usa CPU com segurança. |
| Primeira leitura demora mais (~30–60s) | Download único dos modelos do Docling. | Execute `enel-doctor --download-models` uma vez. Nas execuções seguintes, o cache em `data/intermediate/` torna o reprocessamento quase instantâneo. |
