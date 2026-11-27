"""Reconnaissance vocale locale avec faster-whisper (GPU si possible, sinon CPU).

La voix ne quitte jamais la machine.
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import numpy as np

from . import config

_model = None
_info = {"device": None, "model": None, "error": None}
_lock = threading.Lock()


def _add_cuda_dlls() -> None:
    """Rend les DLL CUDA installées par pip (nvidia-cublas/cudnn) visibles sous Windows."""
    if sys.platform != "win32":
        return
    try:
        import nvidia  # type: ignore
    except ImportError:
        return
    for base in getattr(nvidia, "__path__", []):
        for bin_dir in Path(base).glob("*/bin"):
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def _load():
    global _model
    if _model is not None:
        return _model
    from faster_whisper import WhisperModel

    _add_cuda_dlls()
    wanted = config.WHISPER_MODEL
    attempts = []
    if config.WHISPER_DEVICE in ("auto", "cuda"):
        # int8_float16 : ~2x moins de mémoire GPU que float16, qualité quasi identique
        # (la carte est partagée avec le modèle local d'Ollama et les jeux)
        attempts.append(("cuda", "int8_float16", "large-v3-turbo" if wanted == "auto" else wanted))
    if config.WHISPER_DEVICE in ("auto", "cpu"):
        attempts.append(("cpu", "int8", "small" if wanted == "auto" else wanted))

    last = None
    for device, compute, name in attempts:
        try:
            m = WhisperModel(name, device=device, compute_type=compute)
            # petit essai pour vérifier que les DLL CUDA se chargent vraiment
            list(m.transcribe(np.zeros(16000, dtype=np.float32), language="fr")[0])
            _model = m
            _info.update(device=device, model=name, error=None)
            print(f"[stt] Whisper {name} sur {device}")
            return _model
        except Exception as e:  # GPU indisponible -> on tente le CPU
            last = e
            print(f"[stt] échec {name}/{device} : {e}")
    _info["error"] = str(last)
    raise RuntimeError(f"Whisper indisponible : {last}")


def warmup() -> None:
    threading.Thread(target=lambda: _safe_load(), daemon=True).start()


def _safe_load():
    try:
        with _lock:
            _load()
    except Exception:
        pass


def info() -> dict:
    return dict(_info, ready=_model is not None)


def transcribe(pcm16: bytes, sample_rate: int = 16000) -> str:
    audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    if sample_rate != 16000 and len(audio):
        # rééchantillonnage linéaire simple vers 16 kHz
        n = int(len(audio) * 16000 / sample_rate)
        audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
    if len(audio) < 16000 * 0.3:
        return ""
    with _lock:
        model = _load()
        segments, _ = model.transcribe(
            audio,
            language="fr",
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt="Jarvis, assistant vocal. Conversation en français.",
        )
        text = " ".join(s.text.strip() for s in segments).strip()
    # hallucinations classiques de Whisper sur du silence
    if text.lower().strip(" .!") in {"", "sous-titres réalisés par la communauté d'amara.org", "merci", "merci d'avoir regardé"}:
        return ""
    return text
