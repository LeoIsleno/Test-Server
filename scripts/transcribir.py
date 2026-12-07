"""Transcripción local con faster-whisper.

Uso: python scripts/transcribir.py <audio> [carpeta_salida]
Genera transcripcion.txt y transcripcion.srt y reporta progreso en stdout.
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel


def cargar_audio(path: Path) -> np.ndarray:
    """Decodifica con ffmpeg a 16 kHz mono float32 (evita depender de PyAV)."""
    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
         "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def hay_gpu() -> bool:
    if not shutil.which("nvidia-smi"):
        return False
    return subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0


def ts_srt(s: float) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{sec:02},{ms:03}"


def ts_txt(s: float) -> str:
    s = int(s)
    return f"{s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02}"


def main() -> None:
    audio = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(".")
    out.mkdir(parents=True, exist_ok=True)

    if hay_gpu():
        modelo, device, ctype = "large-v3", "cuda", "float16"
    else:
        modelo, device, ctype = "medium", "cpu", "int8"
    print(f"Modelo {modelo} en {device}/{ctype}", flush=True)

    model = WhisperModel(modelo, device=device, compute_type=ctype)
    segments, info = model.transcribe(
        cargar_audio(audio),
        language="es",
        vad_filter=True,
        beam_size=5,
        condition_on_previous_text=False,
    )
    total = info.duration
    print(f"Duración del audio: {ts_txt(total)}", flush=True)

    t0 = time.time()
    ultimo_pct = -5
    with open(out / "transcripcion.txt", "w", encoding="utf-8") as ftxt, \
         open(out / "transcripcion.srt", "w", encoding="utf-8") as fsrt:
        for i, seg in enumerate(segments, 1):
            texto = seg.text.strip()
            ftxt.write(f"[{ts_txt(seg.start)}] {texto}\n")
            fsrt.write(f"{i}\n{ts_srt(seg.start)} --> {ts_srt(seg.end)}\n{texto}\n\n")
            ftxt.flush(); fsrt.flush()
            pct = int(seg.end / total * 100)
            if pct >= ultimo_pct + 5:
                ultimo_pct = pct
                trans = time.time() - t0
                eta = trans / max(seg.end, 1) * (total - seg.end)
                print(f"{pct:3d}%  ({ts_txt(seg.end)}/{ts_txt(total)})  "
                      f"transcurrido {trans/60:.1f} min, faltan ~{eta/60:.0f} min",
                      flush=True)
    print(f"LISTO en {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
