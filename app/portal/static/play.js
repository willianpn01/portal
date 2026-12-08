// Página do emulador: EmulatorJS 4.2.3 local + saves no servidor (por perfil e ROM).
(function () {
  'use strict'
  var G = window.PORTAL_GAME
  var profile = null
  try { profile = JSON.parse(localStorage.getItem('portal.profile')) } catch (e) {}
  if (!profile) { location.replace('/'); return }

  var API = '/api/games/' + G.id
  var H = { 'X-Profile': String(profile.id) }
  var SRAM_EVERY_MS = 15000

  // ── utilidades ──────────────────────────────────────────────────────────
  function el(tag, attrs, children) {
    var e = document.createElement(tag)
    for (var k in attrs || {}) {
      if (k === 'onclick') e.onclick = attrs[k]
      else if (k === 'text') e.textContent = attrs[k]
      else e.setAttribute(k, attrs[k])
    }
    ;(children || []).forEach(function (c) { if (c) e.appendChild(c) })
    return e
  }
  var toastTimer
  function toast(msg, isError) {
    var t = document.getElementById('pt-toast') || document.body.appendChild(el('div', { id: 'pt-toast' }))
    t.textContent = msg
    t.className = 'show' + (isError ? ' error' : '')
    clearTimeout(toastTimer)
    toastTimer = setTimeout(function () { t.className = '' }, isError ? 6000 : 2500)
  }
  function hash(bytes) { // FNV-1a: só para saber se a SRAM mudou
    var h = 0x811c9dc5
    for (var i = 0; i < bytes.length; i++) { h ^= bytes[i]; h = Math.imul(h, 0x01000193) }
    return (h >>> 0) + ':' + bytes.length
  }
  function emu() { return window.EJS_emulator }
  function gm() { return emu() && emu().gameManager }

  // ── SRAM ────────────────────────────────────────────────────────────────
  // Já começa a buscar enquanto o EmulatorJS carrega.
  var serverSram = fetch(API + '/sram', { headers: H }).then(function (r) {
    if (r.status === 204) return null
    if (!r.ok) throw new Error('HTTP ' + r.status)
    return r.arrayBuffer().then(function (b) { return new Uint8Array(b) })
  })
  var lastSramHash = null
  var sramReady = false
  var uploading = false

  function uploadSram(bytes, keepalive) {
    if (!bytes || !bytes.length) return
    var h = hash(bytes)
    if (h === lastSramHash || uploading) return
    uploading = true
    return fetch(API + '/sram', { method: 'PUT', headers: H, body: bytes, keepalive: !!keepalive && bytes.length < 60000 })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status)
        lastSramHash = h
      })
      .catch(function (e) { toast('Não consegui salvar o save no servidor (' + e.message + '). Vou tentar de novo.', true) })
      .then(function () { uploading = false })
  }

  // Pede ao core para gravar a SRAM no arquivo; o EmulatorJS emite "saveSaveFiles" com os bytes.
  function flushSram(keepalive) {
    if (!sramReady || !gm()) return
    try {
      pendingKeepalive = !!keepalive
      gm().saveSaveFiles()
    } catch (e) { /* jogo sem SRAM */ }
  }
  var pendingKeepalive = false

  function writeFsFile(path, bytes) {
    var FS = gm().FS
    var parts = path.split('/'), cur = ''
    for (var i = 0; i < parts.length - 1; i++) {
      if (!parts[i]) continue
      cur += '/' + parts[i]
      if (!FS.analyzePath(cur).exists) FS.mkdir(cur)
    }
    if (FS.analyzePath(path).exists) FS.unlink(path)
    FS.writeFile(path, bytes)
  }

  function onStart() {
    fetch(API + '/played', { method: 'POST', headers: H }).catch(function () {})
    serverSram.then(function (bytes) {
      var path = gm().getSaveFilePath()
      if (bytes && bytes.length) {
        // Servidor é a fonte: grava no FS do emulador, recarrega e reinicia o jogo.
        writeFsFile(path, bytes)
        gm().loadSaveFiles()
        gm().restart()
        lastSramHash = hash(bytes)
      } else {
        // Sem SRAM no servidor: se este navegador tiver uma cópia deste perfil/ROM
        // (upload que falhou antes), ela sobe.
        var local = null
        try { local = gm().getSaveFile(false) } catch (e) {}
        if (local && local.length) uploadSram(local)
      }
      sramReady = true
      setInterval(function () { flushSram(false) }, SRAM_EVERY_MS)
    }).catch(function (e) {
      toast('Não consegui buscar o save no servidor (' + e.message + '). Os saves desta sessão não serão enviados.', true)
    })
  }

  document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'hidden') flushSram(true) })
  window.addEventListener('pagehide', function () { flushSram(true) })

  // ── save states ─────────────────────────────────────────────────────────
  var sheet = null
  function closeSheet() { if (sheet) { sheet.remove(); sheet = null } }
  function openSheet(title, body) {
    closeSheet()
    sheet = el('div', { class: 'pt-backdrop', onclick: function (e) { if (e.target === sheet) closeSheet() } }, [
      el('div', { class: 'pt-sheet' }, [
        el('div', { class: 'pt-sheet-head' }, [
          el('span', { text: title }),
          el('button', { class: 'pt-x', text: '✕', 'aria-label': 'Fechar', onclick: closeSheet }),
        ]),
        body,
      ]),
    ])
    document.body.appendChild(sheet)
  }

  function listStates() {
    return fetch(API + '/states', { headers: H }).then(function (r) { return r.json() })
  }
  function slotLabel(st) {
    return st ? new Date(st.updated_at.replace(' ', 'T') + 'Z').toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : 'vazio'
  }
  function shotUrl(st) {
    return API + '/states/' + st.slot + '/screenshot?profile=' + profile.id + '&t=' + encodeURIComponent(st.updated_at)
  }
  function slotGrid(states, onPick, onlyFilled) {
    var bySlot = {}
    states.forEach(function (s) { bySlot[s.slot] = s })
    var grid = el('div', { class: 'pt-slots' })
    for (var i = 1; i <= 9; i++) (function (slot) {
      var st = bySlot[slot]
      if (onlyFilled && !st) return
      grid.appendChild(el('button', { class: 'pt-slot' + (st ? '' : ' empty'), onclick: function () { onPick(slot, st) } }, [
        st && st.has_screenshot ? el('img', { src: shotUrl(st), alt: '' }) : el('div', { class: 'pt-noshot', text: st ? '💾' : '+' }),
        el('span', { text: slot + ' · ' + slotLabel(st) }),
      ]))
    })(i)
    if (onlyFilled && !states.length) grid.appendChild(el('p', { class: 'pt-muted', text: 'Nenhum estado salvo para este jogo.' }))
    return grid
  }

  function captureNow() {
    var state = gm().getState()
    return emu().takeScreenshot('canvas', 'png', 1)
      .then(function (r) { return { state: state, shot: r && r.blob } })
      .catch(function () { return { state: state, shot: null } })
  }

  function saveStateFlow(captured) {
    var cap = captured ? Promise.resolve(captured) : captureNow()
    Promise.all([cap, listStates()]).then(function (res) {
      var data = res[0], states = res[1]
      openSheet('Salvar estado em…', slotGrid(states, function (slot, existing) {
        if (existing && !confirm('Substituir o estado do slot ' + slot + '?')) return
        closeSheet()
        toast('Salvando…')
        fetch(API + '/states/' + slot, { method: 'PUT', headers: H, body: data.state })
          .then(function (r) { if (!r.ok) return r.json().then(function (j) { throw new Error(j.detail || r.status) }) })
          .then(function () {
            if (data.shot) return fetch(API + '/states/' + slot + '/screenshot', { method: 'PUT', headers: H, body: data.shot })
          })
          .then(function () { toast('Estado salvo no slot ' + slot) })
          .catch(function (e) { toast('Falha ao salvar o estado: ' + e.message, true) })
      }, false))
    }).catch(function (e) { toast('Falha ao capturar o estado: ' + e.message, true) })
  }

  function loadStateFlow() {
    listStates().then(function (states) {
      openSheet('Carregar estado', slotGrid(states, function (slot) {
        closeSheet()
        toast('Carregando…')
        fetch(API + '/states/' + slot + '?profile=' + profile.id)
          .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.arrayBuffer() })
          .then(function (buf) {
            gm().loadState(new Uint8Array(buf))
            toast('Estado ' + slot + ' carregado')
          })
          .catch(function (e) { toast('Falha ao carregar o estado: ' + e.message, true) })
      }, true))
    }).catch(function (e) { toast(e.message, true) })
  }

  // ── menu do Portal (botão flutuante) ────────────────────────────────────
  function exitGame() {
    flushSram(true)
    setTimeout(function () { location.href = '/jogos' }, 400)
  }
  function portalMenu() {
    var started = emu() && emu().started
    openSheet(G.title, el('div', { class: 'pt-menu' }, [
      started ? el('button', { text: '💾  Salvar estado', onclick: function () { saveStateFlow() } }) : null,
      started ? el('button', { text: '📂  Carregar estado', onclick: loadStateFlow }) : null,
      el('button', { text: '⛶  Tela cheia', onclick: function () {
        closeSheet()
        var d = document.documentElement
        if (document.fullscreenElement) document.exitFullscreen()
        else if (d.requestFullscreen) d.requestFullscreen().catch(function () { toast('Tela cheia não suportada aqui (no iPhone, adicione à tela de início).', true) })
      } }),
      el('button', { text: '⟵  Sair do jogo', onclick: exitGame }),
    ]))
  }
  document.body.appendChild(el('button', { id: 'pt-menu-btn', 'aria-label': 'Menu do Portal (salvar, carregar, sair)', text: '◂ Portal', onclick: portalMenu }))

  if (G.missing) toast('Arquivo desta ROM não foi encontrado no disco.', true)

  // ── configuração do EmulatorJS ──────────────────────────────────────────
  window.EJS_player = '#game'
  window.EJS_pathtodata = '/emulatorjs/'
  window.EJS_core = G.core
  window.EJS_gameID = G.id
  window.EJS_gameName = G.title
  // Nome do arquivo dentro do emulador = p<perfil>-r<rom>.<ext>: a SRAM local fica separada
  // por perfil e por jogo (no portal antigo todos os jogos usavam "game.srm").
  window.EJS_gameUrl = API + '/rom/p' + profile.id + '-r' + G.id + G.ext
  window.EJS_language = 'pt-BR'
  window.EJS_startOnLoaded = false   // o toque em "Jogar" libera o áudio no celular
  window.EJS_threads = false
  window.EJS_color = '#4a7a4a'
  window.EJS_backgroundColor = '#000'
  window.EJS_Buttons = {
    saveSavFiles: false, loadSavFiles: false, quickSave: false, quickLoad: false,
    cacheManager: false, netplay: false, screenRecord: false, exitEmulation: false,
  }
  window.EJS_ready = function () {
    // SRAM: cada saveSaveFiles() emite os bytes do arquivo de save.
    emu().on('saveSaveFiles', function (bytes) {
      var ka = pendingKeepalive
      pendingKeepalive = false
      if (sramReady) uploadSram(bytes, ka)
    })
  }
  window.EJS_onGameStart = onStart
  // Botões nativos de state do EmulatorJS abrem os slots do servidor.
  window.EJS_onSaveState = function (data) { saveStateFlow(null) }
  window.EJS_onLoadState = function () { loadStateFlow() }

  var s = document.createElement('script')
  s.src = '/emulatorjs/loader.js'
  document.body.appendChild(s)
})()
