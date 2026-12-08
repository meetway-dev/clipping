from pathlib import Path

import pytest
from PIL import Image

from core import image_studio as ims
from core.image_studio import ImageStudio, ImageStudioError, fit_size, realvis_graph, upscale_graph, zimage_graph


class FakeClient:
    def __init__(self, fail=()):
        self.fail = set(fail)
        self.runs = []
        self.freed = 0

    def alive(self, timeout=2.0):
        return True

    def upload(self, data, name):
        return name

    def run(self, graph, timeout=600.0, cancelled=None):
        kind = "zimage" if "UNETLoader" in {n["class_type"] for n in graph.values()} else \
            "realvis" if any(n["class_type"] == "CheckpointLoaderSimple" for n in graph.values()) else "upscale"
        self.runs.append((kind, graph))
        if kind in self.fail:
            raise ImageStudioError(f"{kind} broke")
        if kind == "upscale":
            scale = next(n for n in graph.values() if n["class_type"] == "ImageScale")["inputs"]
            return Image.new("RGB", (scale["width"], scale["height"]), "blue")
        latent = next(n for n in graph.values() if n["class_type"] in ("EmptySD3LatentImage", "ImageScale"))["inputs"]
        return Image.new("RGB", (latent["width"], latent["height"]), "red")

    def free(self):
        self.freed += 1


def make_install(root: Path, models=("zimage", "realvis", "upscaler")):
    (root / "venv" / "Scripts").mkdir(parents=True)
    (root / "venv" / "Scripts" / "python.exe").write_bytes(b"")
    (root / "main.py").write_text("")
    for m in models:
        for folder, name in ims.MODEL_FILES[m]:
            (root / "models" / folder).mkdir(parents=True, exist_ok=True)
            (root / "models" / folder / name).write_bytes(b"x")


def test_fit_size_keeps_aspect_and_multiples():
    assert fit_size(1080, 1920, 1280 * 720, 16) == (720, 1280)
    assert fit_size(1920, 1080, 1280 * 720, 16) == (1280, 720)
    w, h = fit_size(1080, 1080, 1280 * 720, 16)
    assert w == h and w % 16 == 0
    w, h = fit_size(1920, 1080, 768 * 432, 8)
    assert (w, h) == (768, 432)


def test_graphs_use_expected_nodes():
    z = zimage_graph("a cat", 720, 1280, 5)
    assert z["8"]["inputs"]["steps"] == 8 and z["8"]["inputs"]["cfg"] == 1.0 and z["7"]["inputs"]["width"] == 720
    r = realvis_graph("a cat", 1280, 720, 5)
    assert r["5"]["inputs"]["width"] % 8 == 0 and r["11"]["inputs"]["width"] == 1280 and r["13"]["inputs"]["denoise"] == 0.35
    u = upscale_graph("in.png", 1080, 1920)
    assert u["4"]["inputs"]["height"] == 1920 and u["1"]["inputs"]["image"] == "in.png"


def test_models_detected_from_disk(tmp_path):
    make_install(tmp_path, models=("zimage", "upscaler"))
    studio = ImageStudio(tmp_path, FakeClient())
    assert studio.installed() and studio.models() == ["zimage", "upscaler"]
    assert ImageStudio(tmp_path / "missing", FakeClient()).status()["installed"] is False


def test_generate_chains_zimage_then_upscaler_to_exact_size(tmp_path):
    make_install(tmp_path)
    client = FakeClient()
    img, model = ImageStudio(tmp_path, client).generate("background", "a lab", (1080, 1920), seed=1)
    assert model == "zimage" and img.size == (1080, 1920)
    assert [k for k, _ in client.runs] == ["zimage", "upscale"]


def test_generate_falls_back_to_realistic_vision(tmp_path):
    make_install(tmp_path)
    client = FakeClient(fail={"zimage"})
    img, model = ImageStudio(tmp_path, client).generate("question", "a koala", (1024, 1024), seed=1)
    assert model == "realvis" and img.size == (1024, 1024)


def test_generate_errors_when_nothing_works(tmp_path):
    make_install(tmp_path, models=("zimage",))
    with pytest.raises(ImageStudioError, match="zimage broke"):
        ImageStudio(tmp_path, FakeClient(fail={"zimage"})).generate("hero", "x", (1280, 720))
    with pytest.raises(ImageStudioError, match="No image model"):
        ImageStudio(tmp_path / "none", FakeClient()).generate("hero", "x", (1280, 720))


def test_enhance_photo_upscales_small_frames_only(tmp_path):
    make_install(tmp_path, models=("upscaler",))
    client = FakeClient()
    studio = ImageStudio(tmp_path, client)
    small = tmp_path / "small.jpg"
    Image.new("RGB", (608, 1080), "white").save(small)
    assert studio.enhance_photo(small, 1920) is True
    assert Image.open(small).size == (1080, 1920)
    big = tmp_path / "big.jpg"
    Image.new("RGB", (1080, 1920), "white").save(big)
    assert studio.enhance_photo(big, 1920) is False
    assert ImageStudio(tmp_path / "none", FakeClient()).enhance_photo(small, 4000) is False
