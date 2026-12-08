#!/usr/bin/env python3
"""yt-dlp falso para os testes da fila. O comportamento vem da URL:

  http://fake.test/ok/<nome>     cria <home>/<nome> e imprime progresso + [FILE]
  http://fake.test/fail          sai com erro real no stderr
  http://fake.test/slow          dorme (para testar cancelamento)
"""
import sys
import time
from pathlib import Path

args = sys.argv[1:]
if args == ["-v", "--ignore-config"]:
    print("[debug] yt-dlp version stable@2099.01.01 from yt-dlp/yt-dlp [abc] (pip)", file=sys.stderr)
    print("[debug] Optional libraries: certifi-1, yt_dlp_ejs-0.9.0", file=sys.stderr)
    print("[debug] JS runtimes: deno-9.9", file=sys.stderr)
    print("ERROR: You must provide at least one URL.", file=sys.stderr)
    sys.exit(2)

paths = {}
for i, a in enumerate(args):
    if a == "--paths":
        k, v = args[i + 1].split(":", 1)
        paths[k] = Path(v)
url = args[-1]
Path(paths["temp"], "x.part").write_text("parcial")

if url.startswith("http://fake.test/ok/"):
    name = url.removeprefix("http://fake.test/ok/")
    print("[TITLE] Título de teste", flush=True)
    for done in (10, 50, 100):
        print(f"[PROG] {done}|100|NA|2048|3|NA|NA", flush=True)
    out = paths["home"] / name
    out.write_text("conteúdo")
    print(f"[FILE] {out}", flush=True)
    sys.exit(0)
if url == "http://fake.test/fail":
    print("WARNING: aviso qualquer", file=sys.stderr)
    print("ERROR: [youtube] abc: Video unavailable. This video is private", file=sys.stderr)
    sys.exit(1)
if url == "http://fake.test/slow":
    print("[PROG] 1|100|NA|NA|NA|NA|NA", flush=True)
    time.sleep(60)
    sys.exit(0)
print("ERROR: url desconhecida", file=sys.stderr)
sys.exit(2)
