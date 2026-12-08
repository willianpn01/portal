# Portal v2 — Investigação (código atual, Nyx e saves)

Data: 2026-12-08. Tudo abaixo foi verificado em modo só leitura, exceto os passos 1 e 2 da migração (ver §6).
Base complementar: `investigation_portal_revisao.md` (revisão de 2026-11-12 do código Django), fora do repositório desde a separação das sobras do antigo: `/home/will/Projetos/Claude/Portal_legacy_local/investigation_portal_revisao.md` (Atena).

## 1. Nyx — produção antes da v2 (2026-12-08)
Retrato de antes da troca; o estado atual está em `PROGRESSO.md` e no §10.

| Item | Valor verificado |
|---|---|
| Código em produção | `/home/aya/Portal` @ `059e97b` (= `origin/main` = branch `legacy`). Não rastreados: `backend/db.sqlite3.bak-capas`, `backend/package*.json` |
| Serviços | **Dois** serviços de sistema: `frieren.service` (gunicorn `portal.wsgi:application`, `0.0.0.0:8000`, 3 workers) e **`frieren-huey.service`** (`manage.py run_huey`). Ambos `User=aya`, `WorkingDirectory=/home/aya/Portal/backend`, `EnvironmentFile=/etc/environment.d/willian.conf` (sem permissão de leitura para `aya`, conteúdo não inspecionado) |
| venv | `/home/aya/Portal/.venv` (Python 3.14.4). Também existe `backend/venv` sem uso pelos serviços |
| sudo | Exige senha (não dá para automatizar). **Linger=yes** para `aya` e já há ~25 serviços de usuário (`~/.config/systemd/user`) → v2 pode rodar como serviço de usuário sem sudo |
| Portas em uso | 22, 111, 2049, 3306(lo), 5050, 8000, 8001, 8010, 8011(lo), 8050, 8080, 8090, 8091, 8100, 8120, 8200, 8500, 8765, 9090, 32400… → **8070 livre** (proposta para a v2) |
| Disco `/mnt/sdd1` | 932G, **99% usado, 18G livres**. Downloads grandes podem lotar o disco → a v2 recusa novos downloads abaixo de um mínimo configurável |
| `/mnt/sdd1/Portal` | **Não existe.** Será criada na instalação da v2 |
| `/mnt/sdd1/Roms` / `Covers` | 1,7G / 572M |
| ffmpeg | `/usr/bin/ffmpeg` 8.0.1 |
| Node | não instalado na Nyx → o build do frontend é feito na Atena e copiado |

### yt-dlp na Nyx
- `/home/aya/Portal/.venv/bin/yt-dlp` **2026.08.19** (pip), já avisa "older than 90 days".
- Runtime JavaScript: **deno 2.9.6** em `/usr/local/bin/deno`; `yt-dlp -v` mostra `JS runtimes: deno-2.9.6` e `JS Challenge Providers: deno`. Ou seja, o requisito do YouTube está atendido, desde que `/usr/local/bin` esteja no `PATH` do serviço (está no PATH padrão do systemd).
- Downloads atuais vão para `/home/aya/downloads` (1,3G), não para a pasta dos Arquivos.

## 2. Banco de produção (lido com `mode=ro`)

- Usuários: `admin` (id 1), `will` (id 2). Ambos staff.
- ROMs: 1202 (snes 228, megadrive 973, gb 1; nes/gbc/gba 0). Favoritos: 0. Jogadas (play_count>0): 40.
- Cores: snes→`snes9x`, megadrive→`segaMD`, gb/gbc→`gambatte`, gba→`mgba`, nes→`nes`.
- Downloads: 7 registros (5 done, 2 error com a mensagem genérica "yt-dlp saiu com código 1" — o erro real nunca foi guardado).

### Save states
- **53 save states, todos do usuário `will` (id 2)**, 17 ROMs (SNES e Mega Drive). Nenhum do `admin`.
- Layout real no disco: **`media/savestates/<rom_id>/slot_N/{state.bin,screenshot.png}`** — *sem* o nível `<user>`. O commit `059e97b` passou a gravar em `<user_id>/<rom>/…` apenas para saves novos; nenhum save foi gravado depois do deploy, então todos continuam no layout antigo. O caminho absoluto fica em `rom_library_savestate.state_path`.
- **Não serão migrados** (decisão de 2026-12-08). Registro de como seria:
- Mapeamento para a v2: `state_path` → arquivo; `rom.file_path` (caminho absoluto da ROM em `/mnt/sdd1/Roms/...`) → ROM na v2 (casamento pelo caminho relativo à pasta de ROMs); `user_id 2` → perfil "will".
- Formato do estado: bytes de `EJS_emulator.gameManager.getState()` do EmulatorJS 4.2.3 (via CDN). A v2 usa a mesma versão (§4), então os estados não precisam de conversão. Teste de carregamento real fica no checklist da fase Jogos.

## 3. Saves internos (SRAM) — achado importante

Código atual (`RetroPlayerPage.jsx`): a ROM é baixada para um `Blob` e passada como `EJS_gameUrl = blob:...`; **`EJS_gameName` não é definido**. Lendo o fonte do EmulatorJS 4.2.3 (`data/src/emulator.js` e `GameManager.js`, tag `v4.2.3`):

1. `getBaseFileName(true)`: com URL `blob:` e sem `gameName`, devolve `"game"` → a ROM é gravada no FS virtual como `/game`.
2. RetroArch usa `savefile_directory = "/data/saves"` e o nome do conteúdo → **a SRAM de qualquer jogo vai para `/data/saves/game.srm`**.
3. `/data/saves` é montado com **IDBFS** (`autoPersist: true`): fica no IndexedDB do navegador, banco **`/data/saves`**, store `FILE_DATA`, chave `/data/saves/game.srm`.
4. `saveInBrowserSupported()` retorna `false` nesse cenário, mas isso só afeta os *states* do menu do EJS, não a SRAM.

Consequências:
- **Todos os jogos compartilham um único arquivo de SRAM por navegador e por origem** (`http://192.168.0.223:8000`). Ao abrir outro jogo com SRAM, o core lê o `game.srm` do jogo anterior; ao salvar, sobrescreve. Saves internos de jogos diferentes já se destruíram mutuamente; em cada navegador sobrevive no máximo o do último jogo que gravou SRAM.
- Os dados estão presos à origem: a v2 em outra porta **não consegue ler** esse IndexedDB.
- Não há como saber pelo arquivo de qual jogo ele é (o tamanho ajuda: SNES 2/8/32 KB, Mega Drive 8/16/64 KB etc.), então quem exporta precisa dizer qual foi o último jogo salvo.

**Decisão do Willian (2026-12-08): a SRAM antiga não será exportada e os save states antigos não serão migrados.** Nada do legado é apagado. As propostas abaixo ficam só como registro.

Propostas de exportação (descartadas):
- **A. Página de exportação na origem antiga**: um HTML estático colocado em `frontend/dist/` da produção (não altera código Django, mas é uma mudança na pasta do antigo) que lê `/data/saves` do IndexedDB, mostra tamanho/data e envia para a v2 (`POST http://192.168.0.223:8070/api/sram/import`, com CORS liberado só para a origem antiga) ou baixa o `.srm`.
- **B. Trecho para o console/favorito** (sem tocar no antigo): o usuário abre `http://192.168.0.223:8000`, cola o script no console (ou usa um favorito), escolhe a ROM e o arquivo é enviado. Inviável no celular.
- Precisa ser feito **em cada navegador/aparelho** onde se jogou.

Na v2 (como ficou implementado, §8): o nome do arquivo no emulador vem do fim da URL da ROM, que termina em `p<perfil>-r<rom>.<ext>` (o `EJS_gameName` é só o título exibido); a SRAM é guardada no servidor por perfil e por ROM (enviada a cada 15 s, ao trocar de aba e ao sair; gravada em `/data/saves/<core>/p<perfil>-r<rom>.srm` antes de o jogo começar).

## 4. EmulatorJS
- Estável mais recente: **4.2.3** (jul/2025; `cdn.emulatorjs.org/stable/data/version.json` → `4.2.3`). Só existe `4.3.0-pre` (mai/2026), que avisa que cores e leitura de states mudaram.
- Decisão: **manter 4.2.3**, hospedado localmente. Asset oficial: `4.2.3.7z` (~290 MB com todos os cores); a v2 instala só `loader.js`, `emulator.min.*`, `compression/`, `localization/` e os cores das plataformas usadas (snes9x, genesis_plus_gx, gambatte, mgba, fceumm), versões wasm e legacy.

## 5. Ideias do código atual que valem ser mantidas / bugs a não repetir
- Manter: capa local por nome da ROM sem extensão; proteção do `revalidate` (não apagar biblioteca com disco desmontado); save states por usuário; leitura progressiva da ROM.
- Downloads (bugs a evitar): erro real descartado ("saiu com código 1"); `has already been downloaded` não é parseado → `file_path` vazio; formato reserva `best[ext=mp4]/best` ignora o limite de altura; cancelamento só checado a cada linha de saída (processo pode ficar sem output por muito tempo); `--no-playlist` fixo.
- Save state por `postMessage` com `Array.from` (8× memória) e `targetOrigin '*'` → na v2 o emulador roda numa página própria do mesmo servidor e envia o `Uint8Array` direto por `fetch`.

## 6. Passos de migração executados
1. `/home/aya/Portal` copiado para `/home/aya/Portal_Frieren_legacy` (1,6G) com `cp -a`; o banco foi substituído por um `sqlite3 .backup` consistente (integrity ok, 53 states, 1202 ROMs). `media/` idêntico (`diff -rq`).
2. Branch `legacy` criada no GitHub apontando para `059e97b` (o mesmo commit em produção).

## 7. Fase 2 — ROMs e capas na Nyx (2026-12-08)
- `/mnt/sdd1/Roms`: SNES na raiz (169 `.smc`, 59 `.sfc`, 3 `.fig`, 1 `.swc`), Mega Drive em `Sega/` (963 `.bin`, 9 `.md`, 1 `.gen`), 1 `.gb`. Sem links simbólicos.
- `/mnt/sdd1/Covers/<plataforma>/<nome da ROM sem extensão>.png` (`snes`, `megadrive`, `gb`): 1188 PNG, mediana 520 KB, máx. 2,6 MB → a v2 gera miniaturas WebP com ffmpeg (sem dependência nova).
- Regra de testes: **nenhuma requisição real ao YouTube** (decisão de 2026-12-08); só respostas simuladas.

## 8. EmulatorJS 4.2.3 — detalhes usados na v2 (fonte `data/src/emulator.js` e `GameManager.js`)
- Release oficial `4.2.3.7z`, SHA-256 `07d451bc06fa3ad04ab30d9b94eb63ac34ad0babee52d60357b002bde8f3850b`. Só `loader.js`, `emulator.min.*`, `compression/`, `localization/` e os cores usados são instalados (12 MB).
- Eventos: `ready`, `start`, `saveState`, `loadState`, `saveSave`, `loadSave`, `saveSaveFiles`, `exit`. Se houver handler para `saveState`/`loadState`, o comportamento padrão (baixar arquivo / gravar no navegador) é pulado.
- **Bug**: `takeScreenshot()` devolve `{blob, format}`, mas o botão de state desestrutura `{screenshot}` → o evento `saveState` chega com `screenshot` indefinido. A v2 chama `takeScreenshot` ela mesma.
- `gameManager.saveSaveFiles()` grava a SRAM no FS e emite `saveSaveFiles` com os bytes. Carregar SRAM: gravar o arquivo em `getSaveFilePath()` e chamar `loadSaveFiles()` (a v2 também chama `restart()`). Caminho real: `/data/saves/<core>/<nome-do-arquivo>.srm` (ex.: `Snes9x/p1-r1.srm`).
- O nome do arquivo vem do fim da URL da ROM (`getBaseFileName`), por isso a URL termina em `p<perfil>-r<rom>.<ext>`.
- O carregamento faz `HEAD` na URL da ROM (compara `content-length` com o cache `EmulatorJS-roms` do IndexedDB) → a rota aceita HEAD.
- `checkForUpdates()` (pedido a `cdn.emulatorjs.org`) só roda em `localhost`/`127.0.0.1` ou com debug.
- Controles na tela aparecem sozinhos quando o aparelho tem toque (`EJS_emulator.touch`).

## 9. ffmpeg para imagens (fase 3, 2026-12-08)
- Atena: ffmpeg 6.1.1; Nyx: 8.0.1. Ambos têm os encoders `mjpeg`, `png`, `libwebp`, `libaom-av1` (+ `libsvtav1`, `librav1e`) e decodificam jpg/png/webp/gif/bmp/tiff/av1. **Sem demuxer HEIF** → HEIC de iPhone não é lido.
- **Orientação EXIF**: os dois aplicam a rotação EXIF automaticamente (teste: JPEG 400×200 com `Orientation=6` sai 200×400, metade vermelha em cima), também com `-filter_complex`. O `ffprobe` mostra a medida crua (400×200, sem side data de rotação) → a v2 mede pelo `showinfo` do próprio ffmpeg, que bate com o que o navegador mostra (`image-orientation: from-image`).
- `-map_metadata -1` remove EXIF/GPS; como os pixels já saem girados, não sobra Orientation para girar de novo.
- JPG/AVIF 4:2:0 exigem medidas pares; JPG sem alfa precisa de fundo (a v2 usa branco).
- Em teste automatizado, o Chrome descarta um toque que chega ~100 ms depois de outro gesto de toque (artefato do teste, não da tela).

## 10. Troca para a porta 8000 (2026-12-08)
- Antigo: `frieren.service` (gunicorn `--bind 0.0.0.0:8000 --workers 3`, `User=aya`) e `frieren-huey.service`, ambos de sistema, `enabled` + `active`, `WantedBy=multi-user.target`. Desabilitar exige sudo (pede senha) → comandos ficam com o Willian (`PROGRESSO.md`, “Troca para a porta 8000”).
- Rota de compartilhar no antigo: nenhuma em `urls.py` do branch `legacy` → não há atalho antigo do celular para manter.
- v2 no boot: `Linger=yes` para `aya`; `portal-v2` habilitado em `default.target` do usuário (mesmo esquema de `estudio`/`radio-rubi-site`, que sobem ~12 s após o boot).
- Risco achado: `/mnt/sdd1` é ntfs-3g com `nofail` (`/etc/fstab`) e serviços de usuário não podem depender de `mnt-sdd1.mount`. A v2 fazia `files_root.mkdir(parents=True)` na subida → se o disco atrasasse, criaria `/mnt/sdd1/Portal` no disco do sistema e rodaria sem o disco real. Corrigido: espera 120 s pela pasta, senão falha (uvicorn sai com 3) e o systemd tenta de novo a cada 10 s sem limite. Teste: `test_nao_cria_pasta_de_arquivos_sem_disco`.
- Resultado (2026-12-08): troca feita pelo Willian com `trocar_porta.sh trocar`. Conferido: `ss` mostra `python` na 8000, `config.toml` com `port = 8000`, `frieren`/`frieren-huey` `inactive`+`disabled`, 8070 sem nada; `/`, `/arquivos`, `/jogos`, APIs de perfis/arquivos/jogos/downloads, EmulatorJS e `play.js` respondem 200 na 8000; varredura de jogos na subida: 1206 ROMs, 0 faltando.
- Reinício da Nyx (boot 2026-12-08 15:58): `/mnt/sdd1` montado aos 9,1 s, `portal-v2` iniciado aos 12,3 s, Uvicorn na 8000 aos 14,9 s, varredura (1206 ROMs, 0 faltando) aos 15,9 s; disco já estava lá, sem espera nem reinício. `frieren`/`frieren-huey` continuaram parados.

## 11. Fase 4 — Início, clima, notícias e rádio (2026-12-08)
Validação mínima na Nyx (§10 da especificação): um pedido real por serviço, feito pelo próprio serviço depois do deploy.
- **Open-Meteo** (`/v1/forecast`, sem chave): respondeu em ~0,7 s; formato conferiu com o normalizador (`current` com `time` em 15 min, `hourly` 24 h a partir da hora cheia, `daily` 7 dias, `sunrise`/`sunset` em hora local com `timezone=America/Sao_Paulo`). Três Corações às 17:15: 26,1 °C, “Quase limpo”, máx. 27,2, mín. 17,0, chuva 61%.
- **Feeds** (stdlib, sem feedparser), todos lidos sem erro:

  | Feed | Itens | Com imagem | Observação |
  |---|---|---|---|
  | G1 (`/rss/g1/`) | 50 | 47 | imagem vem como `<img>` dentro da `description`; publica ~50 notícias por hora |
  | BBC Brasil | 30 | 30 | `media:thumbnail` (240 px) |
  | Hacker News | 30 | 0 | `description` é só o link “Comments” → a v2 descarta esse resumo |
  | TechCrunch | 20 | 0 | sem imagem no feed |

  Todas as datas foram lidas (nenhum item caiu na hora da busca). Como o G1 sozinho ocupa as 5 manchetes mais novas, o Início pede `mix=2` (no máximo 2 por fonte).
- **radio-browser.info**: o DNS `all.api.radio-browser.info` devolveu **só um servidor** (IPv4 91.98.4.78 e um IPv6, ambos com nome reverso `de1`; `de2` aponta para o mesmo IP; `fi1`/`nl1`/`at1` não existem mais). Esse servidor respondeu **HTTP 503** ao único pedido de validação. Não é defeito da v2: não há outro servidor para onde trocar. O erro não fica em cache, então a página Rádio tenta de novo quando é aberta; as favoritas tocam sem o catálogo. Formato da API **ainda não conferido com resposta real** (os testes usam o formato da documentação).
- **Tempo do Início na Nyx** (cache quente, Chrome num celular emulado na LAN): clima + notícias + Nyx prontos em **0,32 s**. `/api/weather` e `/api/news` ~6 ms. O 1º `/api/system` depois de reiniciar levava 1,3 s (processo do yt-dlp para ler a versão); agora a versão é lida em segundo plano na subida (0,29 s, sendo 0,2 s a 1ª medição de CPU), depois 7 ms.
- **Sistema**: 24 núcleos, 30 GB de RAM; `/mnt/sdd1` (Arquivos e ROMs, mesmo disco) com **96,3% usado, 35 GB livres → alerta vermelho** no cartão Nyx; disco do sistema 67,6%.
- **Banco**: backup antes da migração 3 em `~/Portal_v2/data/portal.sqlite3.antes-fase4` (`integrity_check` ok, `user_version` 2, 1 perfil).
- Achados de teste: o ffmpeg com `-ss` além do fim do vídeo sai com código 0 e grava um WebP de 8 bytes (só cabeçalho) → a miniatura confere `WEBPVP8` no conteúdo. No Chrome, `--host-resolver-rules="MAP * ~NOTFOUND"` bloqueia também IP literal (o da Nyx precisa de `EXCLUDE`). `pkill -f` com o nome do módulo no mesmo comando mata o próprio shell → parar o servidor de teste pelo PID da porta.
