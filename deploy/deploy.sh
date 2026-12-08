#!/usr/bin/env bash
# Publica a v2 na Nyx a partir da Atena: build do frontend aqui (a Nyx não tem Node),
# envia app + dist, atualiza o venv e reinicia o serviço de usuário.
set -euo pipefail
HOST=${HOST:-aya@192.168.0.223}
DEST=${DEST:-Portal_v2}
cd "$(dirname "$0")/.."

(cd web && npm ci --silent && npm run build)
ssh "$HOST" "mkdir -p $DEST/app $DEST/web/dist $DEST/data ~/.config/systemd/user"
rsync -a --delete --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude tests app/ "$HOST:$DEST/app/"
rsync -a --delete web/dist/ "$HOST:$DEST/web/dist/"
rsync -a deploy/portal-v2.service "$HOST:.config/systemd/user/portal-v2.service"
ssh "$HOST" bash -s <<REMOTE
set -euo pipefail
cd ~/$DEST
test -f config.toml || { echo "Falta ~/$DEST/config.toml (veja config.example.toml)"; exit 1; }
test -d .venv || ~/.local/bin/uv venv -q --python python3 .venv
~/.local/bin/uv pip install -q --python .venv/bin/python -r app/pyproject.toml pip
systemctl --user daemon-reload
systemctl --user enable -q portal-v2
systemctl --user restart portal-v2
sleep 2
systemctl --user is-active portal-v2
REMOTE
