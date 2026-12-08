# Fase 4 — Início (dashboard), Clima, Notícias e Rádio

Especificação, 2026-12-08. **Status: implementada e publicada na Nyx em 2026-12-08 (4a→4d de uma vez); aprovada pelo Willian no celular no mesmo dia.** Decisões na §11; o que mudou em relação a este texto está na §13.
Origem: o pedido inicial da reescrita deixou para depois da v1 “Dashboard, Clima, Notícias, Rádio”. As fases 1–3 estão aprovadas e a v2 está em produção na porta 8000.

As decisões que dependem do Willian estão na **§11**. O resto segue as regras do `CLAUDE.md`: mesmo processo, SQLite, sem dependência nova sem perguntar, celular primeiro, nada é apagado.

## 1. Objetivo
Uma tela **Início** que responda, num olhar pelo celular:
- o que está acontecendo agora: hora, clima, downloads em andamento, rádio tocando;
- de onde continuar: vídeo pela metade, último jogo;
- se a Nyx está bem: disco, memória, CPU.

Ela também é a porta de entrada para três páginas novas: **Clima**, **Notícias** e **Rádio**.

## 2. O que o portal antigo tinha (branch `legacy`, banco lido só leitura)
| Parte | Como era | Problemas / o que muda |
|---|---|---|
| Dashboard | Relógio, Sistema (CPU, RAM, disco, uptime via `psutil`), Clima, Notícias, rádio tocando, acesso rápido, 6 ROMs mais novas | O disco medido era o do sistema (`/`), não o `/mnt/sdd1`, que é o que lota (hoje 99%, 18 GB livres) |
| Clima | OpenWeather One Call 3.0 com chave (em `config/executables.json`), cidade **Três Corações, BR**, cache de 60 min, previsão de 4 dias, ícones do site da OpenWeather | One Call 3.0 exige plano com cartão. Ícones carregados de fora |
| Notícias | `feedparser`, 4 feeds (Hacker News, TechCrunch, G1 Geral, BBC Brasil), cache de 30 min, mas buscado **durante a requisição** (a página travava enquanto baixava os feeds) | Atualização passa a ser em segundo plano |
| Rádio | Busca e mais votadas no radio-browser.info (um servidor fixo, `de1`), favoritas por usuário (0 cadastradas), aviso de “clique” à API | Servidor fixo cai; o player parava ao trocar de página |

## 3. Navegação
- Nova aba **Início** como primeira da barra inferior: **Início · Arquivos · Downloads · Jogos · Mais** (5 itens, ainda cabe com alvos ≥ 44 px).
- `/` abre o Início (hoje redireciona para Arquivos).
- Páginas novas: `/clima`, `/noticias`, `/radio`. Abertas pelos cartões do Início e listadas na aba **Mais**.
- **Mini-player da rádio** fixo acima da barra inferior, em todas as páginas do React. A rádio continua tocando ao trocar de aba. Ao entrar no emulador (`/play/<id>`, página separada), a rádio para, de propósito: o jogo tem som.

## 4. Início (dashboard)
Cartões numa coluna no celular; em tela larga, duas ou três colunas. Cada cartão carrega e falha sozinho: se o clima cair, o resto aparece normalmente, com “sem dados agora” e o horário da última atualização boa.

| Ordem | Cartão | Conteúdo | Fonte |
|---|---|---|---|
| 1 | **Agora** | Saudação com o nome do perfil, dia da semana, data, hora; resumo do clima (ícone, temperatura, máx./mín.) | relógio do navegador; `/api/weather` |
| 2 | **Continuar** | Até 3 vídeos/áudios com posição salva (barra de progresso; toque abre o player na posição) e os 3 últimos jogos do perfil (capa; toque abre o jogo) | `/api/files/recent-media` (já existe, ainda sem uso na interface); `/api/games` (`last_played`) |
| 3 | **Downloads** | Ativo com progresso ao vivo; senão, os 3 últimos (ok/erro); botão “Colar link” que já envia para a fila | `/api/downloads` (já existe) |
| 4 | **Rádio** | Tocando agora (play/pausa) ou as favoritas em atalhos | `/api/radio/favorites` |
| 5 | **Notícias** | 5 manchetes mais recentes de todos os feeds (título, fonte, “há 2 h”); “Ver todas” | `/api/news?limit=5` |
| 6 | **Nyx** | Disco de **Arquivos** (`/mnt/sdd1`) em destaque, com alerta em ≥ 90% (amarelo) e ≥ 95% (vermelho), e o tamanho da **Lixeira** com link para ela (é o espaço que dá para liberar na hora); disco do sistema; RAM; CPU; carga; uptime. Aviso se o yt-dlp tiver mais de 60 dias | `/api/system` |

Atualização: “Agora” a cada minuto; Downloads a cada 2 s, só enquanto houver download ativo; Nyx a cada 10 s, só com a página visível; o resto ao abrir e ao puxar para atualizar.

## 5. Sistema (`GET /api/system`)
- Sem `psutil` (dependência nova): lê `/proc/stat` (CPU por diferença entre duas leituras guardadas no processo), `/proc/meminfo` (`MemAvailable`), `/proc/uptime`, `os.getloadavg()` e `shutil.disk_usage()` para `files_root`, a pasta de ROMs e `/`.
- O tamanho da lixeira é calculado em segundo plano e guardado por 10 min (percorrer a pasta a cada pedido seria caro).
- A versão do yt-dlp vem do `ytdlp_info()` que já existe; a idade é calculada pela data no número da versão, sem rede.
- Na Nyx: 24 núcleos, 30 GB de RAM, `/` com 97 GB livres, `/mnt/sdd1` com 18 GB livres.

## 6. Clima (`GET /api/weather`, página `/clima`)
- **Fornecedor (decisão §11.1)**. Recomendação: **Open-Meteo**: sem chave e sem cadastro, uso não comercial gratuito, previsão de até 16 dias, fuso `America/Sao_Paulo`. Alternativa: manter a OpenWeather com a chave do antigo, que fica no `config.toml` (fora do git) e exige o plano One Call 3.0.
- Local no `config.toml`: `[weather] name = "Três Corações"`, `lat`, `lon`. As coordenadas são buscadas uma vez na instalação e conferidas pelo Willian, em vez de geocodificar a cada pedido.
- O servidor busca no máximo a cada 30 min (cache no SQLite). Se a busca falhar, entrega o último dado bom com “atualizado às HH:MM”. Nunca derruba a página.
- Página: agora (temperatura, sensação, umidade, vento, chance de chuva, nascer/pôr do sol), próximas 24 h por hora (rolagem horizontal) e 7 dias.
- Ícones **locais** (emoji ou SVG próprios, mapeados dos códigos WMO). O celular não carrega nada de fora.

## 7. Notícias (`/api/news`, página `/noticias`)
- RSS e Atom lidos com `xml.etree` da stdlib, sem `feedparser`. Proteções:
  - recusar documentos com `<!DOCTYPE`/`<!ENTITY`;
  - limite de 2 MB por feed e timeout de 10 s;
  - título e resumo viram **texto puro** (sem HTML na página).
- Feeds no SQLite, gerenciados na própria página (adicionar por URL com teste na hora, ativar/desativar, reordenar, remover). Começa com os 4 do antigo (decisão §11.3).
- Atualização **em segundo plano** no próprio processo, a cada 30 min, e pelo botão 🔄 (uma por vez, como a varredura de jogos). A página só lê o banco.
- Guarda as últimas 50 notícias por feed, sem repetir link. Itens com mais de 30 dias saem do banco (é cache, não é dado do usuário).
- Página: abas **Todas** + uma por feed; cartão com título, fonte, data relativa, resumo de 2 linhas e imagem do próprio feed (decisão §11.4). Toque abre o site original numa aba nova.

## 8. Rádio (`/api/radio`, página `/radio`)
- Catálogo: **radio-browser.info**.
  - **Servidor:** a lista de servidores vem do DNS `all.api.radio-browser.info`; se um falhar, tenta o próximo.
  - **Pesquisa:** busca por nome, gênero (tag) e país (padrão BR) e “mais ouvidas no Brasil”.
  - **Filtros:** esconde estações com `lastcheckok = 0`.
  - **Cache:** respostas guardadas por 10 min.
- **Favoritas por perfil** no SQLite. Os dados da estação (nome, URL do stream, ícone, codec, bitrate) são copiados na hora de favoritar, então a favorita continua tocando mesmo se a API cair.
- O stream toca **direto do celular**, sem passar pelo servidor. O portal é HTTP, então não há bloqueio de conteúdo misto. Estações só HLS (`.m3u8`) são marcadas e testadas: o suporte varia por navegador.
- **Player:**
  - Um `<audio>` único no `App`.
  - **Media Session** para controle na tela de bloqueio e no fone.
  - Volume guardado no navegador.
  - Se o stream cair, avisa “a estação parou” e tenta reconectar 3 vezes.
- O aviso de “clique” à API (que o antigo fazia) fica **desligado**: é só estatística deles e seria mais um pedido externo.

## 9. Dados e configuração
- **Migração 3 do banco:**
  - `weather_cache`
  - `news_feed` (url única, label, ativo, ordem, último erro, última atualização)
  - `news_item` (feed, link único por feed, título, resumo, imagem, publicado)
  - `radio_favorite` (perfil, uuid, nome, url, ícone, codec, bitrate, ordem)
- Nada é apagado de dados do usuário. Remover um feed pede confirmação (é configuração, não arquivo).
- **`config.toml`:**
  - `[weather] name/lat/lon` (+ `provider`/`api_key` só se a §11.1 for OpenWeather);
  - `[news] refresh_minutes = 30`;
  - `[radio] country = "BR"`.
  - Tudo com padrões, para a v2 subir igual sem essas seções.
- **Requisições externas** (primeira vez que o servidor da v2 sai para a internet fora do yt-dlp):
  - feitas com `urllib` da stdlib (o `httpx` é só dependência de teste);
  - `User-Agent` genérico (`PortalFrieren/2`), sem nome ou e-mail;
  - sempre em thread, com timeout, sem travar a fila de downloads.

## 10. Entrega, testes e aceite
**Ordem, com o portal publicável a cada passo:**
- **4a.** Início com Agora (só hora), Continuar, Downloads e Nyx. Sem rede externa.
- **4b.** Clima.
- **4c.** Notícias.
- **4d.** Rádio e mini-player.

**Testes automáticos:**
- **Nenhuma requisição real** nos testes. Clima, feeds e radio-browser são simulados com respostas gravadas no repositório, incluindo:
  - feed quebrado;
  - feed com `<!ENTITY>`;
  - timeout;
  - API fora do ar, mostrando o último dado bom.
- O `/proc` é simulado num diretório de teste.
- A regra do YouTube continua: nada de YouTube real.

**Validação na Nyx:** um pedido real a cada serviço novo (Open-Meteo, 4 feeds, radio-browser) para conferir o formato. Depois, só o ritmo normal do cache.

**Teste de interface:** Chrome headless num Pixel emulado (cartões, falha de um cartão sem afetar os outros, mini-player entre abas, gerenciar feeds e favoritas).

**Critério de aceite: teste do Willian no celular.**
1. Abrir o portal cai no Início, que carrega em menos de 1 s com cache quente.
2. Continuar um vídeo pelo cartão.
3. Ver clima e notícias atualizados.
4. Tocar uma rádio, trocar de aba e bloquear a tela, e a rádio segue tocando.
5. Pausar pela tela de bloqueio.

## 11. Decisões do Willian (2026-12-08)
1. **Clima**: Open-Meteo, sem chave. ✅
2. **Local**: Três Corações, Cambuquira e Campanha (MG), com troca na página Clima (a cidade escolhida fica no navegador). ✅
3. **Feeds iniciais**: os 4 do antigo (Hacker News, TechCrunch, G1, BBC Brasil). ✅
4. **Imagens das notícias**: mostrar. ✅
5. **Rádio Rubi**: não incluir. ✅
6. **Início como página inicial**: `/` abre o Início. ✅
7. **Cartões**: cada perfil pode esconder e reordenar. ✅
8. **Entrega**: tudo de uma vez. ✅

Proposta de interface: mock em `mock-portal/` (fora do git). Decisões tomadas sobre ele, perguntadas antes de implementar:
- Visual do mock **no portal todo** (paleta verde-musgo, títulos serifados, ícones SVG, barra lateral no desktop, Frieren ao fundo convertida para WebP de 110 KB em vez do PNG de 2,2 MB).
- Início **mesclado**: faixa de destaque do mock com saudação, data, hora, clima e manchetes; clima também no topo; cartão Nyx no Início (com alerta de disco), escondível como os outros.
- **Miniatura de vídeo** no Continuar, gerada com ffmpeg.
- Toque numa notícia abre um **diálogo com resumo e “Abrir no site”**.

## 12. Fora desta fase
- Resumo de notícias com IA, alertas e notificações push, PWA/instalação, gravação de rádio.
- Legendas com Whisper (continua só ideia).
- Cortar vídeo e extrair áudio (ficaram fora da fase 3).
- Apagar perfil.

## 13. O que foi feito (2026-12-08)
- **4a Início** ✅ cartões: Destaque (saudação, data, hora, clima, 5 manchetes com no máximo 2 por fonte), Atalhos (Arquivos, Colar link, Jogos), Continuar (até 3 vídeos/áudios com miniatura e progresso + 3 últimos jogos com capa), Downloads (ao vivo a cada 2 s só com download ativo; “Colar link” manda para a fila com as opções da aba Downloads), Rádio, Nyx (a cada 10 s com a página visível). Cada cartão falha sozinho. “Personalizar o Início”: esconder/mostrar, subir/descer, padrão (por perfil, no servidor: `GET/PUT/DELETE /api/home/layout`).
- **Sistema** ✅ `GET /api/system` como no §5, com uma diferença: o tamanho da **lixeira vem do banco** (cada item já grava o tamanho ao ir para a lixeira), sem percorrer a pasta. Discos no mesmo dispositivo aparecem juntos (“Arquivos e ROMs”).
- **4b Clima** ✅ `GET /api/weather?city=`, `GET /api/weather/cities`; cache 30 min no SQLite; com cache vencido entrega o antigo na hora e atualiza em segundo plano; depois de uma falha espera 5 min para tentar de novo. Página com agora, 24 h e 7 dias; ícones SVG próprios (códigos WMO).
- **4c Notícias** ✅ `xml.etree`, recusa DOCTYPE/ENTITY, 2 MB, 10 s, texto puro; atualização em segundo plano a cada 30 min e pelo botão (uma por vez); 50 por feed, 30 dias. Página com abas, cartões com imagem, diálogo, gerenciar feeds (adicionar testando na hora, ativar/desativar, reordenar, remover com confirmação).
- **4d Rádio** ✅ radio-browser com servidores pelo DNS, cache 10 min, esconde `lastcheckok=0`, busca por nome/gênero (país BR) e mais ouvidas; favoritas por perfil com os dados copiados; `<audio>` único, mini-player em todas as abas, Media Session, volume guardado, reconexão 3× (2/4/6 s), aviso para HLS sem suporte; vídeo do portal pausa a rádio; o emulador (página separada) para a rádio.
- **Extras do mock**: barra lateral no desktop, barra do topo com local, clima e perfil (troca de perfil por ali), miniatura de vídeo `GET /api/files/thumb`, jogos recentes `GET /api/games/recent`.
- Não feito: “puxar para atualizar” (o portal bloqueia o overscroll do navegador desde a fase 1); o Início atualiza ao abrir, ao voltar para a aba e nos intervalos acima.
- Testes: 65 pytest (27 novos, rede bloqueada por padrão no `conftest`), roteiro de interface no Chrome headless num celular emulado e validação mínima na Nyx (ver `investigation_portal_v2.md` §11).

