# Portal Frieren v2 — contexto

Leia `PROGRESSO.md` primeiro (estado, decisões, pendências). Investigação da produção e dos saves: `investigation_portal_v2.md`.

## Regras
- Stack fixa: FastAPI + SQLite (`sqlite3` da stdlib, sem ORM) + React/Vite. Um processo, um serviço. Sem Django, Huey, Redis ou Docker.
  Dependência nova só perguntando antes (hoje: fastapi, uvicorn, yt-dlp[default]; web: react, react-dom, react-router-dom).
- Caminhos só no `config.toml` (nunca hardcoded no código).
- Arquivos: tudo preso a `files_root` via `safepath.resolve` (bloqueia absoluto, `..`, links para fora e a pasta interna `.portal`).
  Nada é apagado direto: exclusão e sobrescrita vão para a lixeira; conflito = HTTP 409 `{code:"exists", names}` e o cliente confirma.
- Downloads: fila asyncio no próprio processo; cada job em grupo de processos próprio (cancelar = `killpg`); temporários em `.portal/tmp/dl-<id>`.
- Sem login: perfil escolhido no navegador, enviado no cabeçalho `X-Profile`.
- UI pensada para celular primeiro (navegação inferior, alvos ≥ 44px). Paleta Frieren em `web/src/styles.css`.
- Portal antigo na Nyx (`/home/aya/Portal`, `frieren.service` + `frieren-huey.service`, porta 8000): **não mexer**. Troca de porta só quando o Willian pedir.
- Não vasculhar pastas pessoais fora dos caminhos do projeto.
