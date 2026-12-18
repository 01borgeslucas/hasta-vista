#!/usr/bin/env bash
# Prepara uma máquina Linux no Brasil (Ubuntu 22.04/24.04) como "runner brasil" do GitHub Actions.
# É ela que coleta as fontes que recusam acesso de fora do país: Caixa, Exe-PJe dos TRTs,
# Terracap e outras. Roda uma vez só; depois a máquina fica esperando os trabalhos do GitHub.
#
# Uso (na máquina, como usuário com sudo):
#   bash runner-brasil.sh https://github.com/SEU_USUARIO/hasta-vista TOKEN_DO_RUNNER
#
# O TOKEN sai em: repositório > Settings > Actions > Runners > New self-hosted runner (Linux),
# na linha "./config.sh --url ... --token XXXXX". Ele vale por 1 hora.
set -euo pipefail
REPO_URL="${1:?informe a URL do repositório}"
TOKEN="${2:?informe o token do runner}"
VERSAO="${RUNNER_VERSION:-2.321.0}"
ARQ="$(uname -m | sed 's/x86_64/x64/;s/aarch64/arm64/')"

sudo apt-get update -y
sudo apt-get install -y python3 python3-pip python3-venv git curl tar libicu-dev
# dependências do Chromium usado pelo Playwright (sites feitos em JavaScript)
python3 -m pip install --user --break-system-packages playwright 2>/dev/null || python3 -m pip install --user playwright
python3 -m playwright install-deps chromium || sudo "$(command -v python3)" -m playwright install-deps chromium

mkdir -p "$HOME/actions-runner" && cd "$HOME/actions-runner"
curl -fsSL -o runner.tar.gz "https://github.com/actions/runner/releases/download/v${VERSAO}/actions-runner-linux-${ARQ}-${VERSAO}.tar.gz"
tar xzf runner.tar.gz && rm runner.tar.gz
./config.sh --unattended --url "$REPO_URL" --token "$TOKEN" --name "brasil-$(hostname)" --labels brasil --replace
sudo ./svc.sh install && sudo ./svc.sh start
echo
echo "Pronto: o runner 'brasil' está ligado. No GitHub, crie a variável TEM_RUNNER_BRASIL = true"
echo "(repositório > Settings > Secrets and variables > Actions > Variables)."
