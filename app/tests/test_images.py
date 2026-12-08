import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg ausente")


def ff(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)


def size_of(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return tuple(int(x) for x in out.split(","))


def pixel(p, x, y):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-vf", f"format=rgb24,crop=2:2:{x}:{y}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return tuple(raw[:3])


@pytest.fixture
def photo(client):
    """400x200: metade esquerda vermelha, direita azul."""
    client.root.mkdir(parents=True, exist_ok=True)
    p = client.root / "foto.jpg"
    ff("-filter_complex", "color=red:s=200x200[a];color=blue:s=200x200[b];[a][b]hstack", "-frames:v", "1", str(p))
    return p


def test_info_and_formats(client, photo):
    r = client.get("/api/files/image/info", params={"path": "foto.jpg"}).json()
    assert (r["width"], r["height"]) == (400, 200)
    assert {"jpg", "png", "webp"} <= set(r["formats"])


def test_convert_crop_resize_keeps_original(client, photo):
    before = photo.read_bytes()
    body = {"path": "foto.jpg", "format": "png", "crop": {"x": 200, "y": 0, "w": 200, "h": 200}, "width": 50, "name": "azul"}
    r = client.post("/api/files/image/convert", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "azul.png" and (r.json()["width"], r.json()["height"]) == (50, 50)
    out = client.root / "azul.png"
    assert size_of(out) == (50, 50)
    rgb = pixel(out, 25, 25)
    assert rgb[2] > 200 and rgb[0] < 50  # só a parte azul
    assert photo.read_bytes() == before


def test_conflict_never_overwrites(client, photo):
    body = {"path": "foto.jpg", "format": "jpg", "name": "foto.jpg"}
    r = client.post("/api/files/image/convert", json=body)
    assert r.status_code == 409
    assert r.json()["detail"]["suggestion"] == "foto (2).jpg"
    body["name"] = r.json()["detail"]["suggestion"]
    assert client.post("/api/files/image/convert", json=body).status_code == 201
    assert client.post("/api/files/image/convert", json=body).json()["detail"]["suggestion"] == "foto (3).jpg"


@pytest.mark.parametrize("fmt", ["jpg", "png", "webp", "avif"])
def test_all_formats(client, photo, fmt):
    from portal.imagetools import available_formats
    if fmt not in available_formats(client.settings.ffmpeg):
        pytest.skip(f"ffmpeg sem encoder para {fmt}")
    r = client.post("/api/files/image/convert", json={"path": "foto.jpg", "format": fmt, "width": 101, "name": "saida", "quality": 70})
    assert r.status_code == 201, r.text
    w, h = r.json()["width"], r.json()["height"]
    assert size_of(client.root / f"saida.{fmt}") == (w, h)
    if fmt in ("jpg", "avif"):
        assert w % 2 == 0 and h % 2 == 0


def test_png_alpha_to_jpg_gets_white_background(client):
    client.root.mkdir(parents=True, exist_ok=True)
    ff("-f", "lavfi", "-i", "color=black@0.0:s=64x64,format=rgba", "-frames:v", "1", str(client.root / "transp.png"))
    r = client.post("/api/files/image/convert", json={"path": "transp.png", "format": "jpg", "name": "t"})
    assert r.status_code == 201, r.text
    assert min(pixel(client.root / "t.jpg", 30, 30)) > 240


@pytest.mark.skipif(not shutil.which("exiftool"), reason="exiftool ausente")
def test_exif_orientation_and_metadata_stripped(client, photo):
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-Orientation#=6", "-GPSLatitude=10",
                    "-GPSLatitudeRef=S", str(photo)], check=True)
    info = client.get("/api/files/image/info", params={"path": "foto.jpg"}).json()
    assert (info["width"], info["height"]) == (200, 400)  # em pé, como o navegador mostra
    # recorte da metade de cima (vermelha, depois de girar)
    r = client.post("/api/files/image/convert", json={"path": "foto.jpg", "format": "jpg",
                                                        "crop": {"x": 0, "y": 0, "w": 200, "h": 200}, "name": "topo"})
    assert r.status_code == 201, r.text
    out = client.root / "topo.jpg"
    assert pixel(out, 100, 100)[0] > 200
    meta = subprocess.run(["exiftool", "-s", "-GPSLatitude", "-Orientation", str(out)], capture_output=True, text=True).stdout
    assert "GPS" not in meta and "Rotate" not in meta


def test_validation(client, photo):
    post = lambda **kw: client.post("/api/files/image/convert", json={"path": "foto.jpg", "format": "png", "name": "x", **kw})
    assert post(crop={"x": 300, "y": 0, "w": 200, "h": 10}).status_code == 400
    assert post(format="bmp").status_code == 400
    assert post(width=20000).status_code == 422
    assert post(name="../fora").status_code == 400
    assert client.post("/api/files/image/convert", json={"path": "../x.jpg", "format": "png", "name": "x"}).status_code == 400
    (client.root / "a.heic").write_bytes(b"x")
    assert client.get("/api/files/image/info", params={"path": "a.heic"}).status_code == 415
    (client.root / "quebrada.png").write_bytes(b"nao e imagem")
    assert client.get("/api/files/image/info", params={"path": "quebrada.png"}).status_code == 422
    assert [i["name"] for i in client.get("/api/files/list").json()["items"] if "partial" in i["name"]] == []
