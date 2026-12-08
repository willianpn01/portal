# Portal Frieren v2

Portal de uso interno na LAN: **Arquivos** (com conversor de imagem), **Downloads (yt-dlp)** e **Jogos (EmulatorJS 4.2.3 local)**.
Um único processo (FastAPI + SQLite) que também serve o build do frontend (React + Vite).
O projeto antigo (Django) está na branch `legacy`.

## Desenvolvimento

```bash
# backend (porta 8070 em desenvolvimento, pelo config.example.toml)
cd app && uv sync
cp ../config.example.toml ../config.toml   # ajuste os caminhos
PORTAL_CONFIG=../config.toml PYTHONPATH=. uv run python -m portal.main
uv run pytest -q

# frontend (Vite com proxy de /api para :8070)
cd web && npm install && npm run dev
```

## Produção (Nyx)

- Endereço: **http://192.168.0.223:8000** (desde 2026-12-08; o portal antigo está parado, não apagado)
- Pasta: `/home/aya/Portal_v2` (app, web/dist, `.venv`, `config.toml`, `data/`)
- Serviço de usuário: `systemctl --user {status,restart} portal-v2` · logs: `journalctl --user -u portal-v2`
- Publicar a partir da Atena: `./deploy/deploy.sh` (faz o build do frontend, envia, atualiza o venv e reinicia)
- Porta 8000 ↔ portal antigo: `~/Portal_v2/trocar_porta.sh status | trocar | voltar` (na Nyx, como `aya`)
- Documentos: `PROGRESSO.md` (estado), `investigation_portal_v2.md` (achados), `ESPEC_FASE4_DASHBOARD.md` (próxima fase)

## Organização

```
app/portal/   config.py · db.py (sqlite3 + migrações) · safepath.py · files.py · downloads.py · games.py · imagetools.py · profiles.py · main.py
app/portal/static/  play.js · play.css (página do emulador)
app/tests/    pytest (inclui um yt-dlp falso para a fila)
web/src/      App.jsx · api.js · pages/ · components/ (ImageTool.jsx = editor de imagem)
deploy/       portal-v2.service · deploy.sh · install_emulatorjs.sh · trocar_porta.sh
```
