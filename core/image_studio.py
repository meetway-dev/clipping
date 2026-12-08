import io
import logging
import math
import random
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests
from PIL import Image

from core.config import COMFYUI_DIR, COMFYUI_URL, TEMP_DIR

logger = logging.getLogger(__name__)

ZIMAGE_UNET = "z_image_turbo_nvfp4.safetensors"
ZIMAGE_CLIP = "qwen_3_4b_fp4_mixed.safetensors"
ZIMAGE_VAE = "ae.safetensors"
REALVIS_CKPT = "Realistic_Vision_V6.0_NV_B1_fp16.safetensors"
REALVIS_VAE = "vae-ft-mse-840000-ema-pruned.safetensors"
UPSCALER = "RealESRGAN_x4plus.pth"

MODEL_FILES = {
    "zimage": [("diffusion_models", ZIMAGE_UNET), ("text_encoders", ZIMAGE_CLIP), ("vae", ZIMAGE_VAE)],
    "realvis": [("checkpoints", REALVIS_CKPT), ("vae", REALVIS_VAE)],
    "upscaler": [("upscale_models", UPSCALER)],
}

TASK_CHAINS = {
    "background": ["zimage", "realvis"],
    "question": ["zimage", "realvis"],
    "hero": ["zimage", "realvis"],
}

NO_TEXT = "There is no text, no letters, no logos and no watermarks anywhere in the image."
REALVIS_NEG = ("(deformed iris, deformed pupils, semi-realistic, cgi, 3d, render, sketch, cartoon, drawing, anime:1.3), "
               "text, watermark, logo, signature, letters, words, caption, cropped, worst quality, low quality, jpeg artifacts, "
               "ugly, duplicate, mutilated, extra fingers, mutated hands, poorly drawn hands, poorly drawn face, mutation, "
               "deformed, blurry, bad anatomy, bad proportions, extra limbs, cloned face, disfigured, fused fingers, too many fingers, long neck")


class ImageStudioError(RuntimeError):
    """ComfyUI is unavailable or a generation failed."""


def fit_size(w: int, h: int, area: int, mult: int) -> Tuple[int, int]:
    ratio = max(0.25, min(4.0, w / max(1, h)))
    gh = math.sqrt(area / ratio)
    gw = gh * ratio
    return max(256, int(round(gw / mult)) * mult), max(256, int(round(gh / mult)) * mult)


def zimage_graph(prompt: str, w: int, h: int, seed: int) -> Dict[str, Any]:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": ZIMAGE_UNET, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": ZIMAGE_CLIP, "type": "lumina2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": ZIMAGE_VAE}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 8, "cfg": 1.0, "sampler_name": "res_multistep",
                                                  "scheduler": "simple", "denoise": 1.0, "model": ["4", 0], "positive": ["5", 0],
                                                  "negative": ["6", 0], "latent_image": ["7", 0]}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "hookline/zimage"}},
    }


def realvis_graph(prompt: str, w: int, h: int, seed: int) -> Dict[str, Any]:
    dw, dh = fit_size(w, h, 768 * 432, 8)

    def sampler(denoise, latent, steps):
        return {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": 5.0, "sampler_name": "dpmpp_2m",
                                                    "scheduler": "karras", "denoise": denoise, "model": ["1", 0],
                                                    "positive": ["3", 0], "negative": ["4", 0], "latent_image": latent}}
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": REALVIS_CKPT}},
        "2": {"class_type": "VAELoader", "inputs": {"vae_name": REALVIS_VAE}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "RAW photo, " + prompt, "clip": ["1", 1]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": REALVIS_NEG, "clip": ["1", 1]}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": dw, "height": dh, "batch_size": 1}},
        "6": sampler(1.0, ["5", 0], 28),
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["2", 0]}},
        "9": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}},
        "10": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["9", 0], "image": ["7", 0]}},
        "11": {"class_type": "ImageScale", "inputs": {"image": ["10", 0], "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"}},
        "12": {"class_type": "VAEEncode", "inputs": {"pixels": ["11", 0], "vae": ["2", 0]}},
        "13": sampler(0.35, ["12", 0], 20),
        "14": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["2", 0]}},
        "15": {"class_type": "SaveImage", "inputs": {"images": ["14", 0], "filename_prefix": "hookline/realvis"}},
    }


def upscale_graph(image_name: str, w: int, h: int) -> Dict[str, Any]:
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {"class_type": "ImageScale", "inputs": {"image": ["3", 0], "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"}},
        "5": {"class_type": "SaveImage", "inputs": {"images": ["4", 0], "filename_prefix": "hookline/upscaled"}},
    }


class ComfyClient:
    def __init__(self, base_url: str = COMFYUI_URL):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def alive(self, timeout: float = 2.0) -> bool:
        try:
            return self.session.get(f"{self.base_url}/system_stats", timeout=timeout).ok
        except requests.RequestException:
            return False

    def upload(self, data: bytes, name: str) -> str:
        try:
            r = self.session.post(f"{self.base_url}/upload/image", files={"image": (name, data, "image/png")},
                                  data={"overwrite": "true"}, timeout=60)
            r.raise_for_status()
            return r.json()["name"]
        except (requests.RequestException, KeyError, ValueError) as exc:
            raise ImageStudioError(f"Upload to ComfyUI failed: {exc}") from exc

    def run(self, graph: Dict[str, Any], timeout: float = 600.0, cancelled: Optional[Callable[[], bool]] = None) -> Image.Image:
        try:
            r = self.session.post(f"{self.base_url}/prompt", json={"prompt": graph, "client_id": uuid.uuid4().hex}, timeout=30)
            if r.status_code != 200:
                raise ImageStudioError(f"ComfyUI rejected the workflow: {r.text[:300]}")
            pid = r.json()["prompt_id"]
            end = time.time() + timeout
            while time.time() < end:
                if cancelled and cancelled():
                    self.session.post(f"{self.base_url}/interrupt", timeout=10)
                    raise ImageStudioError("Cancelled")
                h = self.session.get(f"{self.base_url}/history/{pid}", timeout=30).json()
                if pid in h:
                    entry = h[pid]
                    status = entry.get("status", {})
                    if status.get("status_str") != "success":
                        msgs = [m for m in status.get("messages", []) if m and m[0] == "execution_error"]
                        detail = (msgs[0][1].get("exception_message") if msgs else "") or "execution failed"
                        raise ImageStudioError(f"ComfyUI: {str(detail).strip()[:300]}")
                    images = [img for out in entry.get("outputs", {}).values() for img in out.get("images", [])]
                    if not images:
                        raise ImageStudioError("ComfyUI produced no image")
                    img = images[-1]
                    v = self.session.get(f"{self.base_url}/view", params={"filename": img["filename"], "subfolder": img.get("subfolder", ""),
                                                                           "type": img.get("type", "output")}, timeout=60)
                    v.raise_for_status()
                    return Image.open(io.BytesIO(v.content)).convert("RGB")
                time.sleep(0.5)
            raise ImageStudioError("ComfyUI timed out")
        except ImageStudioError:
            raise
        except (requests.RequestException, KeyError, ValueError, OSError) as exc:
            raise ImageStudioError(f"ComfyUI request failed: {exc}") from exc

    def free(self) -> None:
        try:
            self.session.post(f"{self.base_url}/free", json={"unload_models": True, "free_memory": True}, timeout=15)
        except requests.RequestException:
            pass


class ImageStudio:
    _instance: Optional["ImageStudio"] = None
    _instance_lock = threading.Lock()

    def __init__(self, comfy_dir: Path = COMFYUI_DIR, client: Optional[ComfyClient] = None):
        self.comfy_dir = Path(comfy_dir)
        self.client = client or ComfyClient()
        self.gpu_lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self.last_error = ""

    @classmethod
    def get(cls) -> "ImageStudio":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    @property
    def python(self) -> Path:
        return self.comfy_dir / "venv" / "Scripts" / "python.exe"

    def installed(self) -> bool:
        return (self.comfy_dir / "main.py").is_file() and self.python.is_file()

    def models(self) -> List[str]:
        root = self.comfy_dir / "models"
        return [k for k, files in MODEL_FILES.items() if all((root / d / f).is_file() for d, f in files)]

    def status(self) -> Dict[str, Any]:
        running = self.client.alive()
        return {"installed": self.installed(), "running": running, "models": self.models(),
                "busy": self.gpu_lock.locked(), "error": "" if running else self.last_error}

    def ensure_running(self, wait: float = 120.0) -> bool:
        if self.client.alive():
            return True
        if not self.installed():
            self.last_error = f"ComfyUI not found at {self.comfy_dir}"
            return False
        with self._start_lock:
            if self.client.alive():
                return True
            if self._proc is None or self._proc.poll() is not None:
                log = open(TEMP_DIR / "comfyui.log", "ab")
                try:
                    self._proc = subprocess.Popen(
                        [str(self.python), "main.py", "--listen", "127.0.0.1", "--port", COMFYUI_URL.rsplit(":", 1)[-1].strip("/"),
                         "--cache-ram", "4", "--preview-method", "none"],
                        cwd=str(self.comfy_dir), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                except OSError as exc:
                    self.last_error = f"Could not start ComfyUI: {exc}"
                    return False
                finally:
                    log.close()
            end = time.time() + wait
            while time.time() < end:
                if self.client.alive():
                    self.last_error = ""
                    return True
                if self._proc.poll() is not None:
                    self.last_error = f"ComfyUI exited (code {self._proc.returncode}); see {TEMP_DIR / 'comfyui.log'}"
                    return False
                time.sleep(1.0)
            self.last_error = "ComfyUI is still starting"
            return self.client.alive()

    def start_background(self) -> None:
        if self.installed():
            threading.Thread(target=self.ensure_running, daemon=True).start()

    def stop(self) -> None:
        proc, self._proc = self._proc, None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()

    def free(self) -> None:
        self.client.free()

    def _refine(self, img: Image.Image, w: int, h: int, cancelled=None) -> Image.Image:
        if (img.width, img.height) == (w, h):
            return img
        if img.width >= w and img.height >= h or "upscaler" not in self.models():
            return _cover(img, w, h)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        name = self.client.upload(buf.getvalue(), f"hookline_{uuid.uuid4().hex}.png")
        return self.client.run(upscale_graph(name, w, h), cancelled=cancelled)

    def generate(self, task: str, prompt: str, size: Tuple[int, int], seed: Optional[int] = None,
                 cancelled: Optional[Callable[[], bool]] = None) -> Tuple[Image.Image, str]:
        w, h = size
        available = self.models()
        chain = [m for m in TASK_CHAINS.get(task, TASK_CHAINS["background"]) if m in available]
        if not chain:
            raise ImageStudioError("No image model is installed")
        if not self.ensure_running():
            raise ImageStudioError(self.last_error or "ComfyUI is not running")
        seed = seed if seed is not None else random.randint(1, 2**31 - 1)
        text = f"{prompt.strip()} {NO_TEXT}"
        errors = []
        with self.gpu_lock:
            for model in chain:
                try:
                    if model == "zimage":
                        gw, gh = fit_size(w, h, 1280 * 720, 16)
                        img = self.client.run(zimage_graph(text, gw, gh, seed), cancelled=cancelled)
                    else:
                        gw, gh = fit_size(w, h, 1280 * 720, 8)
                        img = self.client.run(realvis_graph(prompt, gw, gh, seed), cancelled=cancelled)
                    return self._refine(img, w, h, cancelled), model
                except ImageStudioError as exc:
                    if str(exc) == "Cancelled":
                        raise
                    logger.warning("Image model %s failed for %s: %s", model, task, exc)
                    errors.append(f"{model}: {exc}")
        raise ImageStudioError("; ".join(errors))

    def enhance_photo(self, path: Path, long_side: int = 1920) -> bool:
        path = Path(path)
        try:
            with Image.open(path) as src:
                img = src.convert("RGB")
        except OSError:
            return False
        if max(img.size) >= long_side or "upscaler" not in self.models() or not self.client.alive():
            return False
        k = long_side / max(img.size)
        w, h = int(img.width * k) // 2 * 2, int(img.height * k) // 2 * 2
        try:
            with self.gpu_lock:
                out = self._refine(img, w, h)
            out.save(path, quality=95)
            return True
        except (ImageStudioError, OSError) as exc:
            logger.warning("Frame enhancement skipped: %s", exc)
            return False


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    k = max(w / img.width, h / img.height)
    r = img.resize((max(w, round(img.width * k)), max(h, round(img.height * k))), Image.LANCZOS)
    x, y = (r.width - w) // 2, (r.height - h) // 2
    return r.crop((x, y, x + w, y + h))
