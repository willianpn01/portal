#!/usr/bin/env bash
# Troca do portal na porta 8000 (Nyx). Rodar como aya, SEM sudo na frente:
#
#   ~/Portal_v2/trocar_porta.sh status    # só mostra quem está na 8000 (não muda nada)
#   ~/Portal_v2/trocar_porta.sh trocar    # antigo sai, v2 entra na 8000
#   ~/Portal_v2/trocar_porta.sh voltar    # v2 volta para a 8070, antigo volta na 8000
#
# A senha do sudo é pedida uma vez, no começo. Nada é apagado.
# Se a v2 não responder na 8000 depois da troca, o script volta ao antigo sozinho.
set -euo pipefail

CONFIG="${PORTAL_CONFIG_FILE:-$HOME/Portal_v2/config.toml}"
ANTIGOS=(frieren.service frieren-huey.service)
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

ok()    { printf '  \033[32m✔\033[0m %s\n' "$*"; }
info()  { printf '\n\033[1m▸ %s\033[0m\n' "$*"; }
falha() { printf '\n\033[31m✘ %s\033[0m\n' "$*" >&2; exit 1; }

quem_8000() {  # imprime o programa que escuta na 8000 (vazio = porta livre)
  ss -tlnpH 'sport = :8000' 2>/dev/null | grep -o 'users:(("[^"]*"' | head -1 | cut -d'"' -f2 || true
}
porta_livre() { [ -z "$(ss -tlnH 'sport = :8000' 2>/dev/null)" ]; }
porta_config() { sed -n 's/^port = \([0-9]*\)$/\1/p' "$CONFIG"; }

espera() {  # espera <segundos> <descrição> <comando...>
  local n=$1 desc=$2; shift 2
  for _ in $(seq "$n"); do "$@" && return 0; sleep 1; done
  return 1
}
v2_responde() { curl -fsS -o /dev/null --max-time 3 "http://127.0.0.1:$1/api/profiles"; }
antigo_responde() { [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://127.0.0.1:8000/)" != 000 ]; }

mudar_porta() {  # mudar_porta <de> <para>
  local atual; atual=$(porta_config)
  if [ "$atual" = "$2" ]; then ok "config.toml já está com port = $2"; return; fi
  [ "$atual" = "$1" ] || falha "config.toml com porta inesperada ($atual). Não mexi em nada."
  sed -i "s/^port = $1\$/port = $2/" "$CONFIG"
  [ "$(porta_config)" = "$2" ] || falha "Não consegui mudar a porta no config.toml."
  ok "config.toml: port = $2"
}

reiniciar_v2() {
  systemctl --user restart portal-v2
  if espera 40 "v2" v2_responde "$1"; then ok "v2 respondendo na $1"; else return 1; fi
}

status() {
  info "Situação"
  echo "  Na porta 8000:    $(quem_8000 || true)  (gunicorn = antigo, python = v2)"
  echo "  config da v2:     port = $(porta_config)"
  echo "  portal-v2:        $(systemctl --user is-active portal-v2 || true), boot: $(systemctl --user is-enabled portal-v2 || true)"
  for s in "${ANTIGOS[@]}"; do
    echo "  $s: $(systemctl is-active "$s" || true), boot: $(systemctl is-enabled "$s" || true)"
  done
}

voltar() {
  info "Voltando ao portal antigo"
  sudo -v || falha "sudo recusado. Nada foi mudado."
  mudar_porta 8000 8070
  reiniciar_v2 8070 || echo "  (aviso: a v2 não respondeu na 8070; o antigo volta mesmo assim)"
  espera 15 "8000 livre" porta_livre || falha "A porta 8000 continua ocupada por: $(quem_8000)"
  sudo systemctl enable --now "${ANTIGOS[@]}"
  ok "frieren e frieren-huey ligados e habilitados no boot"
  if espera 30 "antigo" antigo_responde; then ok "antigo respondendo na 8000"
  else falha "O antigo não respondeu na 8000. Veja: sudo journalctl -u frieren -n 30"; fi
  status
  echo; echo "Pronto: o portal antigo está de volta em http://192.168.0.223:8000"
}

trocar() {
  [ -f "$CONFIG" ] || falha "Não achei $CONFIG"
  if [ "$(porta_config)" = 8000 ] && [ "$(quem_8000)" = python ] && v2_responde 8000; then
    status; echo; echo "A troca já estava feita. Nada mudou."; return
  fi
  info "Conferindo antes de mexer"
  [ "$(systemctl --user is-active portal-v2)" = active ] || falha "portal-v2 não está rodando. Nada foi mudado."
  v2_responde "$(porta_config)" || falha "A v2 não responde na porta $(porta_config). Nada foi mudado."
  ok "v2 rodando na $(porta_config)"
  [ "$(systemctl --user is-enabled portal-v2)" = enabled ] || falha "portal-v2 não está habilitado no boot. Nada foi mudado."
  ok "portal-v2 habilitado no boot"
  [ "$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null)" = yes ] \
    || falha "Linger desligado para $(id -un): a v2 não subiria no boot. Nada foi mudado."
  ok "linger ligado (serviços de usuário sobem sem login)"

  info "Senha do sudo (para desligar o antigo)"
  sudo -v || falha "sudo recusado. Nada foi mudado."

  info "Desligando o portal antigo"
  sudo systemctl disable --now "${ANTIGOS[@]}"
  ok "frieren e frieren-huey parados e fora do boot"
  espera 15 "8000 livre" porta_livre || { echo "  A 8000 continua ocupada por: $(quem_8000)"; voltar; exit 1; }
  ok "porta 8000 livre"

  info "Passando a v2 para a 8000"
  mudar_porta 8070 8000
  if ! reiniciar_v2 8000; then
    echo; echo "  A v2 não respondeu na 8000. Últimas linhas do log:"
    journalctl --user -u portal-v2 -n 15 --no-pager -o cat | sed 's/^/    /'
    voltar; exit 1
  fi
  [ "$(quem_8000)" = python ] || { echo "  Quem está na 8000 não é a v2: $(quem_8000)"; voltar; exit 1; }
  status
  echo; echo "Pronto: a v2 está em http://192.168.0.223:8000"
  echo "Para voltar ao antigo: ~/Portal_v2/trocar_porta.sh voltar"
}

[ "$(id -u)" -ne 0 ] || falha "Rode sem sudo na frente (como aya). O script pede a senha quando precisar."
case "${1:-}" in
  status) status ;;
  trocar) trocar ;;
  voltar) voltar ;;
  *) echo "Uso: $0 status | trocar | voltar"; exit 2 ;;
esac
