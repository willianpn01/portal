# Portal Frieren v2 — contexto

Leia `PROGRESSO.md` primeiro (estado, decisões, pendências). Investigação da produção e dos saves: `investigation_portal_v2.md`. Fase 4 (Início, Clima, Notícias, Rádio): `ESPEC_FASE4_DASHBOARD.md`.

## Regras
- Stack fixa: FastAPI + SQLite (`sqlite3` da stdlib, sem ORM) + React/Vite. Um processo, um serviço. Sem Django, Huey, Redis ou Docker.
  Dependência nova só perguntando antes (hoje: fastapi, uvicorn, yt-dlp[default]; web: react, react-dom, react-router-dom).
- Caminhos só no `config.toml` (nunca hardcoded no código).
- Arquivos: tudo preso a `files_root` via `safepath.resolve` (bloqueia absoluto, `..`, links para fora e a pasta interna `.portal`).
  Nada é apagado direto: exclusão e sobrescrita vão para a lixeira; conflito = HTTP 409 `{code:"exists", names}` e o cliente confirma.
- Downloads: fila asyncio no próprio processo; cada job em grupo de processos próprio (cancelar = `killpg`); temporários em `.portal/tmp/dl-<id>`.
- Jogos: varredura nunca apaga ROM (marca `missing`); saves em `data/saves/<perfil>/<rom>/`; emulador em `/play/<id>` (HTML + `app/portal/static/play.js`, fora do React) com EmulatorJS 4.2.3 local em `data/emulatorjs/4.2.3` (fora do git; `deploy/install_emulatorjs.sh`). Não trocar a versão sem testar states e SRAM.
- Converter imagem (`imagetools.py`): sempre arquivo novo (409 com `suggestion`, nunca sobrescreve), ffmpeg com orientação EXIF aplicada e metadados removidos. Medidas via `showinfo`, não `ffprobe`.
- **Testes de download: nunca fazer requisição real ao YouTube** (decisão do Willian; houve antibot). Usar o yt-dlp falso dos testes.
- Clima, notícias e rádio: toda saída para a internet passa por `portal/net.py` (stdlib, sem feedparser/psutil). **Nenhuma requisição real nos testes** (o `conftest` bloqueia; respostas gravadas em `app/tests/fixtures`; interface com `tests.offline_server`). Na Nyx, só o ritmo normal do cache.
- Saves do portal antigo não são migrados; nada do legado é apagado.
- Sem login: perfil escolhido no navegador, enviado no cabeçalho `X-Profile`.
- UI pensada para celular primeiro (navegação inferior, alvos ≥ 44px; barra lateral no desktop). Visual do mock escolhido pelo Willian em 2026-12-08 (paleta verde-musgo, ícones SVG em `components/Icon.jsx`, sem emoji na interface) em `web/src/styles.css`.
- v2 em produção na Nyx na porta **8000** desde 2026-12-08. Portal antigo (`/home/aya/Portal`, `frieren.service` + `frieren-huey.service`, parados e desabilitados): **não apagar nem editar**; voltar a ele: `~/Portal_v2/trocar_porta.sh voltar`.
- Não vasculhar pastas pessoais fora dos caminhos do projeto.
