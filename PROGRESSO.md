# PROGRESSO — Portal Frieren v2

Atualizado: 2026-12-08 (sessão 1). Leia isto primeiro; os detalhes da produção e dos saves estão em `investigation_portal_v2.md`.

## Estado

| Etapa | Situação |
|---|---|
| Investigação (código, Nyx, saves) | ✅ `investigation_portal_v2.md` |
| Migração 1: cópia `/home/aya/Portal_Frieren_legacy` | ✅ 1,6G, banco via `sqlite3 .backup` (integridade ok), `media/` idêntico |
| Migração 2: branch `legacy` | ✅ `legacy` = `059e97b` (o que roda em produção); `main` recebeu a v2. Sobras locais do antigo na Atena (banco de dev, media, .env, docs da revisão) em `/home/will/Projetos/Claude/Portal_legacy_local` |
| Migração 3: v2 instalada em `/home/aya/Portal_v2` | ✅ porta **8070**, serviço de usuário `portal-v2` (o antigo continua na 8000, intocado) |
| Migração 4: troca para a 8000 | ⏸ só quando o Willian pedir |
| **Fase 1: Arquivos + Downloads** | ✅ entregue, **aguardando teste manual no celular** |
| Fase 2: Jogos + saves | ⏳ não iniciada; depende das decisões abaixo |
| Fase 3: conversor (cortar, extrair áudio, converter imagem) e extras | ⏳ |

Acesso: http://192.168.0.223:8070 (no primeiro acesso, criar o perfil — use **will**, que é o nome que a migração dos saves vai procurar).

## O que a fase 1 tem

**Arquivos** (`/mnt/sdd1/Portal`, criada nesta sessão):
- Navegação por subpastas, upload com progresso (vários arquivos), nova pasta, renomear, mover, copiar, zip, extrair zip, baixar.
- Lixeira (`.portal/lixeira`, mesma partição): apagar e sobrescrever mandam para lá; restaurar (com confirmação se já existir), apagar de vez, esvaziar.
- Conflito de nome nunca sobrescreve sem confirmação (409 → diálogo → item atual vai para a lixeira).
- Segurança: bloqueia caminho absoluto, `..`, barra invertida, links simbólicos que saem da pasta (inclusive em upload/listagem/zip) e a pasta interna `.portal`. Unzip recusa membros com `..`, caminho absoluto ou link simbólico e confere espaço livre.
- Player de vídeo/áudio em tela cheia que lembra a posição por perfil (salva a cada 5s, ao pausar, ao sair da aba e ao fechar; volta ao zero nos últimos 10s). A posição acompanha renomear/mover. Visualizador de imagem.

**Downloads**:
- Vários links de uma vez (extrai os links de qualquer texto colado), vídeo ou áudio mp3, resolução máxima, legendas pt/en, playlist inteira, escolha da subpasta (com criação de pasta).
- Erro real do yt-dlp guardado e mostrado (linhas `ERROR:`). Cancelar mata o grupo de processos na hora e apaga os temporários.
- Caminho final via `--print after_move:filepath` (funciona também para arquivo "já baixado"). Abre o arquivo direto do histórico.
- Limite de resolução vale também no formato reserva (`bv*[height<=?H]+ba/b[height<=?H]`).
- Atualizar yt-dlp pela interface (`pip install -U yt-dlp[default]` no venv) e status de versão, runtime JS e scripts EJS.
- Recusa novo download com menos de 5 GB livres (`min_free_gb`). **O disco `/mnt/sdd1` está com 18 GB livres.**
- Compartilhar do celular: `GET/POST /api/share` (texto, JSON, formulário ou query). As instruções para Android (HTTP Shortcuts) e iPhone (Atalhos) estão na aba **Mais**.

**Verificações feitas**: 17 testes pytest; yt-dlp real contra um vídeo servido localmente (progresso, caminho, "já baixado"); UI num Chrome headless em tamanho de celular (perfil, navegação, player retomando aos 30s, menu de ações, fila com sucesso e erro, abrir pelo histórico); download real do YouTube na Nyx (deno resolveu o desafio JS; ≤360p respeitado; mp4 H.264/AAC). Os dados de teste foram apagados da Nyx.

## Decisões tomadas nesta sessão (dá para mudar)
- Porta **8070** (livre na Nyx; era a porta do deploy Windows antigo).
- Serviço **de usuário** (`~/.config/systemd/user/portal-v2.service`): `aya` tem linger ativo e o sudo pede senha. Na troca para a 8000, será preciso parar o `frieren.service` e o `frieren-huey.service` com sudo.
- Vídeo: entre os formatos permitidos pela resolução, prefere **H.264/AAC** (`-S res,vcodec:h264,acodec:m4a`), para tocar em qualquer celular. Acima de 1080p o YouTube só tem VP9/AV1, e aí ele usa esses formatos.
- Resolução padrão no formulário: 1080p (fica guardada no navegador junto com tipo e pasta).
- Downloads novos vão para `Downloads/` dentro da pasta dos Arquivos. Os antigos em `/home/aya/downloads` (1,3G) não foram mexidos.
- Sem ORM e sem `python-multipart`: o upload manda o arquivo cru no corpo do PUT (sem cópia extra).
- EmulatorJS: manter **4.2.3** (ainda é a estável; só existe 4.3.0-pre), hospedado localmente.

## Pendências / decisões do Willian
1. **SRAM (saves internos)** — ver §3 da investigação. Todos os jogos gravavam no mesmo `game.srm` no IndexedDB de cada navegador. Escolher:
   - **A**: uma página HTML estática na pasta `frontend/dist` do portal antigo, que lê o IndexedDB e envia para a v2 (funciona no celular; é uma mudança mínima na pasta do antigo);
   - **B**: um script colado no console do navegador (sem tocar no antigo; não serve para celular).
   E dizer **em quais aparelhos/navegadores** jogou e qual foi o último jogo salvo em cada um.
2. Teste manual da fase 1 no celular (critério de aceite).
3. Perfis: não há "apagar perfil" na v1 (de propósito, para não perder saves). Avisar se quiser.

## Próxima sessão (fase 2: Jogos e saves)
1. Baixar o `4.2.3.7z` oficial e instalar só os cores usados (snes9x, genesis_plus_gx/segaMD, gambatte, mgba, fceumm) em `data/emulatorjs/` (fora do git), servido pela v2.
2. Biblioteca: varrer `/mnt/sdd1/Roms` (sem apagar nada se a pasta estiver vazia ou desmontada), capas por nome em `/mnt/sdd1/Covers`, busca, plataforma, favoritos e recentes por perfil.
3. Emulador numa página própria em tela cheia, com controles na tela; `EJS_gameName` = id estável da ROM; SRAM e save states no servidor por perfil.
4. Migrar os 53 save states (`media/savestates/<rom_id>/slot_N` do legado → perfil "will", ROM casada pelo caminho) e **testar o carregamento de alguns no 4.2.3 local**.
5. Exportação da SRAM conforme a decisão do item 1.
