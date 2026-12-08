"""Converter imagem (formato, tamanho, recorte) com ffmpeg, sempre num arquivo novo.

- O ffmpeg aplica a orientação EXIF (fotos de celular) antes dos filtros; as
  medidas e o recorte usam a imagem já "em pé", igual ao que o navegador mostra.
- Metadados (EXIF, GPS) não são copiados para o arquivo novo.
- Nunca sobrescreve: se o nome existir, responde 409 com uma sugestão livre.
- Animações (GIF/WebP animado): só o primeiro quadro.
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import uuid
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import deps
from .config import Settings
from .db import Database
from .files import Ctx, child, entry
from .safepath import PathError, valid_name

router = APIRouter(prefix="/api/files/image", tags=["imagens"])

# Entrada: o que o ffmpeg decodifica aqui (HEIC/SVG não).
INPUT_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif"}
OUTPUTS = {
    # formato: (extensão, encoder necessário, aceita qualidade)
    "jpg": (".jpg", "mjpeg", True),
    "png": (".png", "png", False),
    "webp": (".webp", "libwebp", True),
    "avif": (".avif", "libaom-av1", True),
}
MAX_SIDE = 16384
TIMEOUT = 180


@functools.lru_cache
def available_formats(ffmpeg: str) -> tuple[str, ...]:
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ()
    names = {line.split()[1] for line in out.splitlines() if len(line.split()) > 1 and line.startswith(" ")}
    return tuple(f for f, (_, enc, _) in OUTPUTS.items() if enc in names)


SIZE_RE = re.compile(r" s:(\d+)x(\d+) ")


def measure(ffmpeg: str, src: Path) -> tuple[int, int]:
    """Largura/altura depois da orientação EXIF (o ffprobe mostra a medida crua)."""
    r = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostdin", "-i", str(src), "-frames:v", "1", "-vf", "showinfo", "-f", "null", "-"],
        capture_output=True, text=True, timeout=60,
    )
    m = SIZE_RE.search(r.stderr)
    if not m:
        last = [l for l in r.stderr.splitlines() if l.strip()][-1:] or ["formato não reconhecido"]
        raise HTTPException(422, f"Não consegui ler a imagem: {last[0][-300:]}")
    return int(m.group(1)), int(m.group(2))


def image_src(c: Ctx, path: str) -> Path:
    src = c.path(path)
    if not src.is_file():
        raise HTTPException(400, "Não é um arquivo.")
    if src.suffix.lower() not in INPUT_EXTS:
        raise HTTPException(415, f"Formato de entrada não suportado ({src.suffix or 'sem extensão'}).")
    return src


@router.get("/info")
def info(path: str, c: Ctx = Depends()):
    src = image_src(c, path)
    w, h = measure(c.s.ffmpeg, src)
    return {"width": w, "height": h, "size": src.stat().st_size, "ext": src.suffix.lower().lstrip("."),
            "formats": list(available_formats(c.s.ffmpeg))}


class Crop(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1)
    h: int = Field(ge=1)


class ConvertIn(BaseModel):
    path: str
    format: str
    quality: int = Field(85, ge=1, le=100)
    crop: Crop | None = None
    width: int | None = Field(None, ge=1, le=MAX_SIDE)
    height: int | None = Field(None, ge=1, le=MAX_SIDE)
    dest: str | None = None   # pasta; padrão = a do original
    name: str                 # nome do arquivo novo (a extensão é ajustada ao formato)


def with_ext(name: str, ext: str) -> str:
    p = PurePosixPath(name.strip())
    stem = p.stem if p.suffix.lower() in {e for e, _, _ in OUTPUTS.values()} | INPUT_EXTS else p.name
    return f"{stem}{ext}"


NUMBERED = re.compile(r"^(.*) \((\d+)\)$")


def free_name(d: Path, name: str) -> str:
    stem, ext = PurePosixPath(name).stem, PurePosixPath(name).suffix
    m = NUMBERED.match(stem)
    if m:  # "foto (2)" → tenta "foto (3)", não "foto (2) (2)"
        stem = m.group(1)
    for i in range(2, 1000):
        cand = f"{stem} ({i}){ext}"
        if not (d / cand).exists():
            return cand
    return f"{stem}-{uuid.uuid4().hex[:6]}{ext}"


def build_cmd(ffmpeg: str, src: Path, out: Path, fmt: str, quality: int,
              crop: Crop | None, size: tuple[int, int], src_size: tuple[int, int]) -> list[str]:
    chain = []
    if crop:
        chain.append(f"crop={crop.w}:{crop.h}:{crop.x}:{crop.y}")
    base_w, base_h = (crop.w, crop.h) if crop else src_size
    if size != (base_w, base_h):
        chain.append(f"scale={size[0]}:{size[1]}:flags=lanczos")
    q = quality
    if fmt == "jpg":
        # JPG não tem transparência: fundo branco em vez de preto.
        chain.append("format=rgba,split[fg][b];[b]drawbox=c=white:t=fill[bg];[bg][fg]overlay=format=auto,format=yuvj420p")
        enc = ["-c:v", "mjpeg", "-q:v", str(round(2 + (100 - q) * 29 / 99))]
    elif fmt == "png":
        enc = ["-c:v", "png"]
    elif fmt == "webp":
        enc = ["-c:v", "libwebp", "-quality", str(q), "-compression_level", "4"]
    else:  # avif
        enc = ["-c:v", "libaom-av1", "-still-picture", "1", "-crf", str(round(63 - q * 0.55)),
               "-cpu-used", "6", "-pix_fmt", "yuv420p", "-f", "avif"]
    if fmt != "avif":
        enc += ["-update", "1"]  # um arquivo só (não é sequência de imagens)
    graph = ",".join(chain) if chain else "null"
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src),
            "-filter_complex", f"[0:v]{graph}", "-frames:v", "1", "-map_metadata", "-1", *enc, str(out)]


def even(n: int) -> int:
    return max(2, n - n % 2)


@router.post("/convert", status_code=201)
def convert(body: ConvertIn, c: Ctx = Depends()):
    src = image_src(c, body.path)
    try:
        valid_name(body.name)
    except PathError as e:
        raise HTTPException(400, str(e))
    fmt = body.format.lower()
    if fmt not in OUTPUTS:
        raise HTTPException(400, "Formato de saída inválido.")
    if fmt not in available_formats(c.s.ffmpeg):
        raise HTTPException(400, f"O ffmpeg deste servidor não gera {fmt.upper()}.")
    ext = OUTPUTS[fmt][0]
    sw, sh = measure(c.s.ffmpeg, src)

    crop = body.crop
    if crop:
        if crop.x + crop.w > sw or crop.y + crop.h > sh:
            raise HTTPException(400, f"Recorte fora da imagem ({sw}×{sh}).")
        if (crop.x, crop.y, crop.w, crop.h) == (0, 0, sw, sh):
            crop = None
    bw, bh = (crop.w, crop.h) if crop else (sw, sh)
    w, h = body.width, body.height
    if w and not h:
        h = max(1, round(bh * w / bw))
    elif h and not w:
        w = max(1, round(bw * h / bh))
    w, h = (w or bw), (h or bh)
    if max(w, h) > MAX_SIDE:
        raise HTTPException(400, f"Tamanho máximo: {MAX_SIDE}px de lado.")
    if fmt in ("jpg", "avif"):  # 4:2:0 exige medidas pares
        w, h = even(w), even(h)

    dest = c.dir(body.dest if body.dest is not None else c.rel(src.parent))
    target = child(c, dest, with_ext(body.name, ext))
    if target.exists() or target.is_symlink():
        raise HTTPException(409, {"code": "exists", "message": "Já existe um arquivo com esse nome.",
                                  "names": [target.name], "suggestion": free_name(dest, target.name)})

    tmp = dest / f".{uuid.uuid4().hex}.partial{ext}"
    try:
        r = subprocess.run(build_cmd(c.s.ffmpeg, src, tmp, fmt, body.quality, crop, (w, h), (sw, sh)),
                           capture_output=True, text=True, timeout=TIMEOUT)
        if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
            raise HTTPException(500, f"ffmpeg falhou: {(r.stderr or 'sem mensagem').strip()[-800:]}")
        if target.exists():  # criado por outra pessoa enquanto convertia
            raise HTTPException(409, {"code": "exists", "message": "Já existe um arquivo com esse nome.",
                                      "names": [target.name], "suggestion": free_name(dest, target.name)})
        os.rename(tmp, target)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "A conversão demorou demais.")
    finally:
        tmp.unlink(missing_ok=True)
    out = entry(c.root, target)
    out.update({"width": w, "height": h})
    return out
