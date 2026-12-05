"""Combine signals into one transparent manipulation-likelihood score.

Scoring rule (noisy-OR, fully visible in every report):

    contribution_i = weight_i * score_i          (score_i in 0..1, weight_i fixed in signals.py)
    final score    = 100 * (1 - prod(1 - contribution_i))

So independent weak signals add up, one strong signal can dominate, and a signal that is "not
applicable" simply does not take part. This is a heuristic, NOT proof of manipulation.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import signals as S

VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".mpg", ".mpeg"}
DISCLAIMER = ("Heuristic indicator only, not proof. Innocent edits (cropping, recompression, social-media "
              "upload) can raise the score and skilled forgeries can evade it.")


class AnalysisError(Exception):
    pass


@dataclass
class Report:
    kind: str
    score: float
    verdict: str
    signals: list[S.SignalResult]
    heatmap: np.ndarray | None = None     # RGB uint8 overlay
    model_probability: float | None = None
    notes: list[str] = field(default_factory=list)
    frames: list[dict] = field(default_factory=list)
    preview: np.ndarray | None = None     # RGB uint8 of the analysed image (for side-by-side display)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "score": round(self.score, 1),
            "verdict": self.verdict,
            "disclaimer": DISCLAIMER,
            "model_probability": None if self.model_probability is None else round(self.model_probability, 3),
            "signals": [{
                "name": s.name, "label": s.label, "applicable": s.score is not None,
                "score": None if s.score is None else round(s.score, 3), "weight": s.weight,
                "contribution": round(s.contribution, 3), "detail": s.detail,
            } for s in self.signals],
            "frames": self.frames,
            "notes": self.notes,
        }

    def heatmap_png(self) -> bytes | None:
        if self.heatmap is None:
            return None
        ok, buf = cv2.imencode(".png", cv2.cvtColor(self.heatmap, cv2.COLOR_RGB2BGR))
        return buf.tobytes() if ok else None


def combine(sigs: list[S.SignalResult]) -> float:
    keep = 1.0
    for s in sigs:
        keep *= 1.0 - s.contribution
    return 100.0 * (1.0 - keep)


def verdict_for(score: float) -> str:
    if score < 35:
        return "No strong signs of manipulation found"
    if score < 60:
        return "Some suspicious signals - treat with caution"
    return "Strong signs of possible manipulation"


def build_heatmap(img: Image.Image, sigs: list[S.SignalResult]) -> np.ndarray | None:
    w, h = img.size
    acc = np.zeros((h, w), np.float32)
    for s in sigs:
        if s.heat is None or s.score is None or s.score < 0.15:
            continue
        m = cv2.resize(s.heat.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        acc = np.maximum(acc, m * min(1.0, 0.4 + s.score))
    base = np.asarray(img.convert("RGB"), np.uint8)
    if acc.max() < 0.05:
        return base
    acc = cv2.GaussianBlur(acc, (0, 0), 3)
    colour = cv2.cvtColor(cv2.applyColorMap((np.clip(acc, 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_JET),
                          cv2.COLOR_BGR2RGB)
    a = (np.clip(acc, 0, 1) * 0.65)[..., None]
    return (base * (1 - a) + colour * a).astype(np.uint8)


def _model_prob(sigs):
    try:
        from . import model
        return model.predict_proba(sigs)
    except Exception:
        return None


def analyze_image(source, reference: str | Path | S.ReferenceIndex | None = None,
                  use_model: bool = True) -> Report:
    try:
        li = S.load_image(source)
    except Exception as e:
        raise AnalysisError(f"Could not read image: {e}") from e
    index = reference if isinstance(reference, S.ReferenceIndex) or reference is None else S.ReferenceIndex(reference)
    img = li.analysis()
    sigs = [S.signal_copy_move(img), S.signal_ela(li, img), S.signal_noise(img), S.signal_jpeg(li),
            S.signal_metadata(li), S.signal_reference(img, index)]
    score = combine(sigs)
    notes = []
    if max(li.size) > S.ANALYSIS_MAX_SIDE:
        notes.append(f"Large image ({li.size[0]}x{li.size[1]}) was downscaled to {img.size[0]}x{img.size[1]} "
                     f"for pixel analysis; small edits may be missed.")
    if max(img.size) > S.COPY_MOVE_MAX_SIDE:
        notes.append(f"Copy-move search ran on a downscaled copy (longest side {S.COPY_MOVE_MAX_SIDE}px); "
                     f"it is less sensitive on large images.")
    if not li.is_jpeg:
        notes.append(f"{li.fmt} file: JPEG-specific signals skipped; ELA is less meaningful on lossless input.")
    return Report("image", score, verdict_for(score), sigs, build_heatmap(img, sigs),
                  _model_prob(sigs) if use_model else None, notes,
                  preview=np.asarray(img, np.uint8))


# --------------------------------------------------------------------------
# video
# --------------------------------------------------------------------------
def _container_tags(path: Path) -> dict:
    if not shutil.which("ffprobe"):
        return {}
    try:
        out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
                             capture_output=True, text=True, timeout=30).stdout
        tags = json.loads(out).get("format", {}).get("tags", {}) or {}
        return {k: v for k, v in tags.items() if k.lower() in ("encoder", "software", "handler_name", "comment",
                                                                  "com.apple.quicktime.software")}
    except Exception:
        return {}


def _sample_frames(path: Path, n: int) -> list[Image.Image]:
    frames: list[Image.Image] = []
    cap = cv2.VideoCapture(str(path))
    if cap.isOpened():
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        idxs = sorted(set(np.linspace(0, max(total - 1, 0), n).astype(int))) if total > 0 else []
        for i in idxs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, bgr = cap.read()
            if ok:
                frames.append(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))
        cap.release()
        if frames:
            return frames
    if shutil.which("ffmpeg"):  # fallback: one frame every ~2 seconds
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(path), "-vf", "fps=1/2", "-frames:v", str(n),
                            f"{td}/f%03d.png"], timeout=120)
            for p in sorted(Path(td).glob("f*.png")):
                with Image.open(p) as im:
                    frames.append(im.convert("RGB"))
    return frames


def analyze_video(path: str | Path, reference=None, n_frames: int = 8) -> Report:
    path = Path(path)
    frames = _sample_frames(path, n_frames)
    if not frames:
        raise AnalysisError("Could not read any frames from the video.")
    index = reference if isinstance(reference, S.ReferenceIndex) or reference is None else S.ReferenceIndex(reference)
    per, worst = [], None
    for i, fr in enumerate(frames):
        li = S.LoadedImage(fr, "VIDEO", b"", {}, {}, None, fr.size)
        img = li.analysis()
        sigs = [S.signal_copy_move(img), S.signal_noise(img), S.signal_reference(img, index)]
        sc = combine(sigs)
        per.append({"frame": i, "score": round(sc, 1)})
        if worst is None or sc > worst[0]:
            worst = (sc, img, sigs, i)
    scores = [p["score"] for p in per]
    frame_score = 0.6 * max(scores) + 0.4 * float(np.mean(scores))
    meta = S.signal_metadata(S.LoadedImage(frames[0], "VIDEO", b"", {}, {}, None, frames[0].size),
                             _container_tags(path))
    meta.detail = "Container tags: " + meta.detail
    keep = (1 - frame_score / 100) * (1 - meta.contribution)
    score = 100 * (1 - keep)
    sc, img, sigs, wi = worst
    notes = [f"Sampled {len(frames)} frames; showing the heat map of the most suspicious one (frame #{wi}).",
             "ELA and JPEG signals are not used on video frames. Video analysis is much less reliable than "
             "image analysis: codec artefacts look like manipulation."]
    return Report("video", score, verdict_for(score), sigs + [meta], build_heatmap(img, sigs), None, notes, per,
                  preview=np.asarray(img, np.uint8))


def analyze(path: str | Path, reference=None, use_model: bool = True, n_frames: int = 8) -> Report:
    p = Path(path)
    if not p.is_file():
        raise AnalysisError(f"File not found: {p}")
    if p.suffix.lower() in VIDEO_EXT:
        return analyze_video(p, reference, n_frames)
    return analyze_image(p, reference, use_model)
