"""Synthèse vocale locale avec Piper (voix neuronales, 100 % hors ligne)."""
from __future__ import annotations

import io
import threading
import wave

import httpx

from . import config

HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"

# nom -> (chemin du modèle sur Hugging Face, locuteur, libellé)
VOICES = {
    "tom": ("fr/fr_FR/tom/medium/fr_FR-tom-medium", None, "Tom"),
    "pierre": ("fr/fr_FR/upmc/medium/fr_FR-upmc-medium", "pierre", "Pierre"),
    "gilles": ("fr/fr_FR/gilles/low/fr_FR-gilles-low", None, "Gilles"),
}
VOICES_DIR = config.ROOT / "voices"

_loaded: dict = {}
_lock = threading.Lock()


def _files(name: str):
    path = VOICES[name][0]
    base = path.rsplit("/", 1)[-1]
    return path, VOICES_DIR / f"{base}.onnx", VOICES_DIR / f"{base}.onnx.json"


def download(name: str) -> None:
    path, onnx, cfg = _files(name)
    VOICES_DIR.mkdir(exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=120) as c:
        for suffix, target in ((".onnx.json", cfg), (".onnx", onnx)):
            if target.exists():
                continue
            tmp = target.with_suffix(target.suffix + ".part")
            with c.stream("GET", HF + path + suffix) as r:
                r.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in r.iter_bytes(1 << 20):
                        f.write(chunk)
            tmp.replace(target)


def available() -> list[dict]:
    return [
        {"id": k, "label": v[2], "installed": _files(k)[1].exists()}
        for k, v in VOICES.items()
    ]


def _voice(name: str):
    if name not in VOICES:
        raise ValueError(f"voix inconnue : {name}")
    if name not in _loaded:
        from piper import PiperVoice

        _, onnx, cfg = _files(name)
        if not onnx.exists():
            download(name)
        _loaded[name] = PiperVoice.load(onnx, config_path=cfg)
    return _loaded[name]


def synthesize(text: str, name: str = "tom", length_scale: float = 1.0) -> bytes:
    """Renvoie un fichier WAV (mono, 16 bits)."""
    from piper.config import SynthesisConfig

    with _lock:
        voice = _voice(name)
        speaker = VOICES[name][1]
        speaker_id = voice.config.speaker_id_map.get(speaker) if speaker else None
        syn = SynthesisConfig(speaker_id=speaker_id, length_scale=length_scale, noise_scale=0.6, noise_w_scale=0.7)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            voice.synthesize_wav(text, wav, syn_config=syn)
    return buf.getvalue()
