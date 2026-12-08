# PROGRESSO — Portal Frieren v2

Atualizado: 2026-12-08 (sessão 1: fases 1, 2 e 3, troca para a 8000; sessão 2: fase 4, aprovada no celular). Leia isto primeiro; os detalhes da produção e dos saves estão em `investigation_portal_v2.md`.

## Estado

| Etapa | Situação |
|---|---|
| Investigação (código, Nyx, saves) | ✅ `investigation_portal_v2.md` |
| Migração 1: cópia `/home/aya/Portal_Frieren_legacy` | ✅ 1,6G, banco via `sqlite3 .backup` (integridade ok), `media/` idêntico |
| Migração 2: branch `legacy` | ✅ `legacy` = `059e97b` (o que roda em produção); `main` recebeu a v2. Sobras locais do antigo na Atena (banco de dev, media, .env, docs da revisão) em `/home/will/Projetos/Claude/Portal_legacy_local` |
| Migração 3: v2 instalada em `/home/aya/Portal_v2` | ✅ serviço de usuário `portal-v2`; rodou na 8070 lado a lado com o antigo até a troca |
| Migração 4: troca para a 8000 | ✅ feita pelo Willian com `trocar_porta.sh` em 2026-12-08; conferido: v2 (python) na 8000, frieren e frieren-huey parados e fora do boot, 8070 livre. Reinício da Nyx (2026-12-08 15:58) confirmou: v2 sobe sozinha na 8000 |
| **Fase 1: Arquivos + Downloads** | ✅ aprovada pelo Willian no celular (2026-12-08) |
| **Fase 2: Jogos + saves** | ✅ aprovada pelo Willian no celular (2026-12-08) |
| **Fase 3: converter imagem** | ✅ aprovada pelo Willian no celular (2026-12-08) |
| **Fase 4: Início, Clima, Notícias, Rádio + visual novo** | ✅ aprovada pelo Willian no celular (2026-12-08) |

Acesso: **http://192.168.0.223:8000** (abre no Início). Perfis sem senha, criados no primeiro acesso. Testes: 65 pytest (`cd app && uv run pytest -q`).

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
- Porta **8070** durante o desenvolvimento lado a lado (livre na Nyx). Desde 2026-12-08 a v2 está na **8000** (ver “Troca para a porta 8000”); o `config.example.toml` continua com 8070 para desenvolvimento.
- Serviço **de usuário** (`~/.config/systemd/user/portal-v2.service`): `aya` tem linger ativo e o sudo pede senha. O `frieren.service` e o `frieren-huey.service` (de sistema) foram parados e desabilitados pelo Willian na troca.
- Vídeo: entre os formatos permitidos pela resolução, prefere **H.264/AAC** (`-S res,vcodec:h264,acodec:m4a`), para tocar em qualquer celular. Acima de 1080p o YouTube só tem VP9/AV1, e aí ele usa esses formatos.
- Resolução padrão no formulário: 1080p (fica guardada no navegador junto com tipo e pasta).
- Downloads novos vão para `Downloads/` dentro da pasta dos Arquivos. Os antigos em `/home/aya/downloads` (1,3G) não foram mexidos.
- Sem ORM e sem `python-multipart`: o upload manda o arquivo cru no corpo do PUT (sem cópia extra).
- EmulatorJS: manter **4.2.3** (ainda é a estável; só existe 4.3.0-pre), hospedado localmente.

## Decisões do Willian (2026-12-08, início da fase 2)
- **Saves antigos não serão migrados**: nem os 53 save states nem a SRAM do IndexedDB. Nada do legado é apagado (`/home/aya/Portal`, `/home/aya/Portal_Frieren_legacy`, `Portal_legacy_local`).
- **Saves novos** (states e SRAM) ficam no servidor, por perfil e por ROM.
- **YouTube: nenhuma requisição real** daqui em diante (houve antibot). Testes de download só com respostas simuladas; o Willian testa o YouTube depois.

## Próximo passo
Fases 1–4 aprovadas. Não há fase 5 especificada; ideias que ficaram fora estão na §12 da `ESPEC_FASE4_DASHBOARD.md`.

## Pendências
1. Perfis: não há "apagar perfil" na v1 (de propósito, para não perder saves). Avisar se quiser.
2. Catálogo de rádios: o radio-browser tem um servidor só (`de1`) e deu HTTP 503 na validação; no teste do Willian no celular respondeu (nenhum erro no log). Se cair de novo, as favoritas continuam tocando; ver `journalctl --user -u portal-v2 | grep rádio`.
3. Backup do banco de antes da fase 4: `~/Portal_v2/data/portal.sqlite3.antes-fase4` (fase aceita: pode ser apagado quando o Willian quiser).
4. **Endereço com nome em vez de IP:porta** (ideia do Willian, 2026-12-08, **em aberto: ele vai pensar**). Nada foi mexido.
   - Roteador: TP-Link **Archer AX53 v1**, firmware 1.11.0 (2026-01-05), em 192.168.0.1. Lendo os arquivos públicos da interface (sem login): **não tem DNS local** (cadastro nome → IP). Só DNS da internet e DoT/DoH. Normalmente esse modelo deixa escolher o DNS que o DHCP entrega e reservar IP, mas isso não foi conferido neste firmware.
   - O DNS troca só o IP; para tirar o `:8000` é preciso a porta 80 (livre na Nyx). Jeito sugerido: redirecionar 80 → 8000 no firewall (sudo, script com volta, como o `trocar_porta.sh`).
   - Nome: **não usar `.casa`** (é domínio real na internet, sugerido por engano). Usar `portal.lan` ou `portal.home.arpa`.
   - Opção A, `http://portal.lan`: `dnsmasq` na Nyx (pacote novo, sudo) respondendo `portal.lan` e repassando o resto, e o roteador entregando a Nyx como DNS no DHCP. Cuidado: com a Nyx desligada a casa fica sem DNS; com DNS secundário, `portal.lan` falha de vez em quando.
   - Opção B, `http://portal.local`: mDNS pelo Avahi (já instalado na Nyx, desligado). Não depende do roteador nem derruba a internet da casa; funciona no iPhone, Windows e Mac, no Android só nas versões novas do Chrome.

## O que a fase 4 tem (Início, Clima, Notícias, Rádio)
Decisões do Willian e o que foi feito: `ESPEC_FASE4_DASHBOARD.md` §11 e §13. Achados da Nyx: `investigation_portal_v2.md` §11.

- **Visual novo no portal todo** (a partir do `mock-portal/`, que ficou fora do git): paleta verde-musgo, títulos em Georgia, ícones SVG próprios (`web/src/components/Icon.jsx`), barra lateral no desktop, Frieren ao fundo (`web/src/assets/frieren.webp`, 110 KB). Navegação inferior: **Início · Arquivos · Downloads · Jogos · Mais**; Clima, Notícias, Rádio e Lixeira ficam em Mais (e na barra lateral).
- **Início** (`/`): destaque com saudação, hora, clima e manchetes; atalhos; Continuar (vídeos com miniatura + jogos recentes); Downloads com “Colar link”; Rádio; Nyx (disco de Arquivos com alerta ≥ 90%/≥ 95%, lixeira, RAM, CPU, carga, uptime, yt-dlp velho). Cada perfil esconde e reordena os cartões (“Personalizar o Início”).
- **Clima** (`/clima`): Open-Meteo sem chave, Três Corações / Cambuquira / Campanha (lista no `config.toml` em `[[weather.cities]]`, padrão no código).
- **Notícias** (`/noticias`): RSS/Atom só com a stdlib, 4 feeds do antigo, atualização em segundo plano a cada 30 min, imagens, diálogo com “Abrir no site”, gerenciar feeds.
- **Rádio** (`/radio`): radio-browser, favoritas por perfil, mini-player que continua entre abas, controle na tela de bloqueio (Media Session), reconexão automática.
- **Rede**: tudo que sai para a internet passa por `app/portal/net.py` (urllib, `User-Agent: PortalFrieren/2`, timeout e limite de tamanho). Nos testes, `conftest.py` bloqueia `net.fetch` por padrão.
- **Teste de interface sem internet**: `PORTAL_CONFIG=<config> uv run python -m tests.offline_server` sobe o portal com as respostas gravadas de `app/tests/fixtures` (com `OFFLINE_SLOW_WEATHER=1`, o clima “cai”). No Chrome de teste, bloquear o DNS externo (`--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1, EXCLUDE 192.168.0.223"`), porque as imagens das notícias e os streams vêm de fora.

**Verificações**: 65 pytest (clima com cache, API fora mostrando o último dado bom, formato inesperado; feeds RSS/Atom/RDF, feed quebrado, `<!ENTITY>`, timeout, > 2 MB, limpeza de 30 dias, laço em segundo plano; rádio com troca de servidor, API fora, filtros, favoritas por perfil; `/proc` simulado; layout por perfil; miniatura de vídeo). Chrome headless num celular emulado, com toques reais (CDP) e nenhum acesso externo: rádio tocando, troca de 2 abas e continua tocando, Media Session preenchida, pausa pelo mini-player; estação fora do ar → reconecta 3× e avisa; favoritar; Continuar abre o vídeo no ponto salvo e pausa a rádio; Colar link entra na fila; personalizar (esconder Rádio, subir Nyx) persiste após recarregar; diálogo da notícia com link; feed inválido mostra o erro; clima e `/api/system` falhando não derrubam os outros cartões. Na Nyx (perfil inexistente 999): Início completo em 0,32 s.

Problemas achados e corrigidos nos testes: miniatura de vídeo curto saía vazia (ffmpeg grava 8 bytes com `-ss` além do fim); link quebrando linha no aviso do cartão Rádio; “Arquivos e ROMs e Sistema”; grade de jogos vazia aparecendo como faixa; diálogo de notícia centralizado; resumo “Comments” do Hacker News; G1 ocupando todas as manchetes do Início; 1º `/api/system` após reiniciar em 1,3 s; aviso de subprocesso nos testes ao desligar o app.

## Troca para a porta 8000
Pedida e **feita** em 2026-12-08 (v2 em `http://192.168.0.223:8000`). O sudo da Nyx pede senha, então a parte do sistema é o Willian quem roda.

**Jeito recomendado: script** `~/Portal_v2/trocar_porta.sh` (versionado em `deploy/trocar_porta.sh`, enviado pelo `deploy.sh`). Rodar como `aya`, sem `sudo` na frente; ele pede a senha uma vez:
```bash
~/Portal_v2/trocar_porta.sh status   # só mostra a situação
~/Portal_v2/trocar_porta.sh trocar   # confere tudo antes, desliga o antigo, v2 na 8000
~/Portal_v2/trocar_porta.sh voltar   # v2 para a 8070, antigo de volta na 8000
```
Confere antes de mexer (v2 rodando e habilitada no boot, linger) e, se a v2 não responder na 8000 depois da troca, mostra o log e volta ao antigo sozinho. Rodar de novo não estraga nada. Testado na Atena com comandos simulados: troca, troca repetida, volta e v2 falhando na 8000.

Os mesmos passos, à mão (na Nyx, como `aya`):
```bash
sudo systemctl disable --now frieren.service frieren-huey.service   # para e não sobe mais no boot
sed -i 's/^port = 8070$/port = 8000/' ~/Portal_v2/config.toml
systemctl --user restart portal-v2
```
Conferir: `ss -tlnp | grep :8000` mostra `python` (não `gunicorn`); `http://192.168.0.223:8000` abre a v2.

**Boot**: `portal-v2` é serviço de usuário habilitado (`default.target`) e a `aya` tem *linger*, então sobe sem login. O disco `/mnt/sdd1` é montado com `nofail` e o serviço de usuário não espera por ele: a v2 espera até 120 s pela pasta de Arquivos e, se não aparecer, sai com erro (código 3) sem criar nada no disco do sistema; o systemd tenta de novo a cada 10 s, sem limite (`StartLimitIntervalSec=0`).

**Voltar ao antigo** (nada do antigo foi apagado: `/home/aya/Portal`, cópia `/home/aya/Portal_Frieren_legacy`, branch `legacy`):
```bash
sed -i 's/^port = 8000$/port = 8070/' ~/Portal_v2/config.toml
systemctl --user restart portal-v2                                   # v2 volta para a 8070 (libera a 8000)
sudo systemctl enable --now frieren.service frieren-huey.service
```
O que foi feito na v2 (arquivos em `/mnt/sdd1/Portal`, saves e perfis em `~/Portal_v2/data`) continua lá; o antigo não enxerga isso.

## O que a fase 2 tem (Jogos)

**Biblioteca** (`/api/games`, aba Jogos):
- Varre `/mnt/sdd1/Roms` na subida do serviço e pelo botão 🔄. Plataforma pela extensão: SNES `.smc .sfc .fig .swc`; Mega Drive `.md .gen .smd .bin`; NES `.nes`; GB `.gb`; GBC `.gbc`; GBA `.gba`. Na Nyx: **1206 jogos** (232 SNES, 973 MD, 1 GB), 1189 com capa.
- **Nunca apaga ROM**: a que sumiu fica marcada como ausente (os saves continuam); com a pasta ausente ou sem nenhuma ROM (disco desmontado), a varredura não muda nada.
- Capas de `/mnt/sdd1/Covers/<plataforma>/<nome>.png` → miniaturas WebP de 320px geradas com ffmpeg (sob demanda e em segundo plano com prioridade baixa, depois da varredura) em `data/thumbs/`.
- Busca (ignora acento), filtro por plataforma, Todos / Favoritos / Recentes (por perfil), rolagem infinita.

**Emulador** (`/play/<id>`, página própria fora do React: `app/portal/static/play.js`):
- EmulatorJS **4.2.3** local em `data/emulatorjs/4.2.3` (12 MB: só os cores snes9x, genesis_plus_gx, gambatte, mgba, fceumm, variantes wasm e legacy). Instalado por `deploy/install_emulatorjs.sh` a partir do release oficial com SHA-256 fixo; o `deploy.sh` envia a pasta. Nenhum pedido à internet (o 4.2.3 só consulta versão quando roda em localhost).
- Tela cheia, controles na tela do próprio EmulatorJS (aparecem em aparelho de toque), interface em pt-BR, botão “◂ Portal” com Salvar estado / Carregar estado / Tela cheia / Sair.
- Os botões nativos de state do EmulatorJS abrem os mesmos slots do servidor.

**Saves no servidor, por perfil e por ROM** (`data/saves/<perfil>/<rom>/`):
- States: slots 1–9 com screenshot. Regravar pede confirmação; apagar guarda a versão anterior como `.deleted`.
- SRAM: ao iniciar, a SRAM do servidor é gravada no FS do emulador, recarregada e o jogo reinicia. A cada 15 s, ao trocar de aba e ao sair, o core grava a SRAM e ela sobe se mudou. A versão anterior fica em `sram.srm.bak`.
- O arquivo dentro do emulador chama `p<perfil>-r<rom>.<ext>` → a cópia local no navegador também fica separada por perfil e jogo (o bug do `game.srm` único não se repete). Se o servidor não tiver SRAM e o navegador tiver uma cópia desse perfil/jogo (upload que falhou), ela sobe.

**Verificações**: 27 testes pytest. Chrome headless com o EmulatorJS de verdade (2 ROMs copiadas temporariamente e apagadas depois): a SRAM do servidor chegou ao core byte a byte; a SRAM alterada no core subiu ao servidor; state salvo com screenshot e carregado; botão nativo abre os slots; controles na tela num Pixel emulado (Mega Drive); na Nyx, jogo iniciado pelo IP da LAN sem nenhum pedido externo (perfil inexistente, nada foi gravado).

**Achados no EmulatorJS 4.2.3** (documentados em `investigation_portal_v2.md` §8): o evento `saveState` chega sem screenshot (bug do 4.2.3) e o emulador faz `HEAD` na URL da ROM para reaproveitar o cache do navegador.

## O que a fase 3 tem (converter imagem)
Escopo pedido pelo Willian: **só converter imagem** como ação nos Arquivos (formato, redimensionar, recortar), sempre num arquivo novo. Cortar vídeo e extrair áudio ficaram de fora.

- Onde: menu ⋯ de uma imagem → “Converter / recortar imagem”, ou botão “🎨 Editar” no visualizador.
- Entrada: jpg, jpeg, png, webp, gif (1º quadro), bmp, tif/tiff, avif. HEIC e SVG não (o ffmpeg da Nyx não lê).
- Tela cheia com a imagem em cima e três abas embaixo:
  - **Recortar**: retângulo arrastável com cantos grandes (área de toque 44px, fora da imagem para não ficar cortada), grade de terços; proporções Livre, Original, 1:1, 4:3, 3:4, 16:9, 9:16; “sem recorte”.
  - **Tamanho**: Original, 75/50/25%, lado maior 3840…640px (só os menores que a imagem), largura/altura com cadeado de proporção.
  - **Formato**: JPG, PNG, WebP, AVIF (só os que o ffmpeg do servidor gera), com explicação curta e qualidade.
  - Rodapé com o resumo (`3000×4000 → 800×800 · WebP 85%`) e “Salvar cópia” → nome (padrão `<nome>-editada`) e pasta (padrão: a do original).
- **Nunca sobrescreve**: se o nome existir, oferece `nome (2)`, `(3)`…; o original não é tocado. Depois de salvar, a cópia abre no visualizador.
- Backend `app/portal/imagetools.py` com ffmpeg (sem dependência nova): `GET /api/files/image/info`, `POST /api/files/image/convert`. Aplica a orientação EXIF de fotos de celular, **não copia metadados (EXIF/GPS)**, PNG transparente → JPG com fundo branco, medidas pares em JPG/AVIF, arquivo temporário oculto e renomeado só no fim.
- Tempos na Nyx (foto 4000×3000): JPG 0,8 s · PNG 0,9 s · WebP 1,2 s · AVIF 4,2 s (1,2 s reduzindo para 1920px).

**Verificações**: 37 testes pytest (recorte e tamanho corretos, 4 formatos, conflito com sugestão, original intacto, foto com EXIF “girar 90°” recortada na orientação certa, GPS removido, PNG transparente → fundo branco, nomes e caminhos inválidos recusados). Chrome headless num Pixel 7 emulado: foto girada aparece em pé; arrasto do canto com mouse e com toque real (CDP); 1:1, 800px, WebP, salvar, abrir a cópia, conflito oferecendo “(2)”.

Problemas achados e corrigidos nos testes: cantos do recorte cortados pela borda da imagem (só ¼ da área de toque funcionava); título das folhas invisível dentro do editor escuro; sugestão de nome “foto (2) (2)”; nome com `../` aceito em silêncio.
