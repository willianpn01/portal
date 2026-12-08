#!/usr/bin/env bash
# Instala o EmulatorJS 4.2.3 (versão fixa, release oficial do GitHub) só com o necessário.
# Uso: deploy/install_emulatorjs.sh <pasta-destino>   (ex.: data/emulatorjs/4.2.3)
# Precisa de: curl, sha256sum, 7z. Na Nyx o deploy.sh envia a pasta pronta da Atena.
set -euo pipefail
VERSION=4.2.3
SHA256=07d451bc06fa3ad04ab30d9b94eb63ac34ad0babee52d60357b002bde8f3850b
URL="https://github.com/EmulatorJS/EmulatorJS/releases/download/v$VERSION/$VERSION.7z"
CORES=(snes9x genesis_plus_gx gambatte mgba fceumm)   # snes, segaMD, gb/gbc, gba, nes
DEST=${1:?informe a pasta de destino}

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
archive="${EJS_ARCHIVE:-$work/$VERSION.7z}"
[ -f "$archive" ] || curl -fL --retry 3 -o "$archive" "$URL"
echo "$SHA256  $archive" | sha256sum -c -

files=(data/loader.js data/emulator.min.js data/emulator.min.css data/version.json
       'data/compression/*' 'data/localization/*' data/cores/cores.json)
for c in "${CORES[@]}"; do
  files+=("data/cores/$c-wasm.data" "data/cores/$c-legacy-wasm.data" "data/cores/reports/$c.json")
done
7z x -y -bso0 -bsp0 -o"$work/x" "$archive" "${files[@]}" LICENSE
rm -rf "$DEST.new"; mkdir -p "$(dirname "$DEST")"
mv "$work/x/data" "$DEST.new"; cp "$work/x/LICENSE" "$DEST.new/LICENSE"
rm -rf "$DEST"; mv "$DEST.new" "$DEST"
echo "EmulatorJS $VERSION instalado em $DEST ($(du -sh "$DEST" | cut -f1))"
