"""Synthetic authentic / tampered image generator (for tests, the demo and the optional ML model).

Authentic images: a random patch of a bundled sample photo (scikit-learn ships two) or a procedural
image, JPEG-compressed once (and, 30% of the time, innocently re-saved at another quality).
Tampered images: the same, then a splice / copy-move / retouch edit, then a final JPEG save, i.e. the
realistic case where the edit was done on a decoded JPEG and re-compressed.
"""
from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

SIZE = 320
KINDS = ("authentic", "splice", "copy_move", "retouch")
_photos_cache: list[np.ndarray] = []


def _photos() -> list[np.ndarray]:
    if not _photos_cache:
        from sklearn.datasets import load_sample_images
        _photos_cache.extend(load_sample_images().images)
    return _photos_cache


def procedural(rng: np.random.Generator, size: int = SIZE) -> np.ndarray:
    img = np.zeros((size, size, 3), np.float32) + 60
    for s, wt in [(3, 70), (6, 40), (12, 25), (24, 14), (48, 8)]:
        img += wt * cv2.resize(rng.random((s, s, 3)).astype(np.float32), (size, size), interpolation=cv2.INTER_CUBIC)
    pil = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(pil)
    for _ in range(int(rng.integers(6, 15))):
        x0, y0 = (int(v) for v in rng.integers(0, size - 40, 2))
        x1, y1 = x0 + int(rng.integers(30, 130)), y0 + int(rng.integers(30, 130))
        col = tuple(int(v) for v in rng.integers(20, 235, 3))
        (d.ellipse if rng.random() < 0.5 else d.rectangle)([x0, y0, x1, y1], fill=col)
    arr = cv2.GaussianBlur(np.asarray(pil, np.float32), (0, 0), 0.8)
    arr += rng.normal(0, rng.uniform(1.5, 5.0), arr.shape)
    return np.clip(arr, 0, 255).astype(np.uint8)


def photo_patch(rng: np.random.Generator, size: int = SIZE) -> np.ndarray:
    ph = _photos()[int(rng.integers(0, len(_photos())))]
    y = int(rng.integers(0, ph.shape[0] - size))
    x = int(rng.integers(0, ph.shape[1] - size))
    p = ph[y:y + size, x:x + size].copy()
    return p[:, ::-1].copy() if rng.random() < 0.5 else p


def base_image(rng: np.random.Generator, size: int = SIZE, source: str | None = None) -> np.ndarray:
    """source: "photo", "proc" or None (random mix)."""
    use_photo = (rng.random() < 0.5) if source is None else source == "photo"
    return photo_patch(rng, size) if use_photo else procedural(rng, size)


def jpeg_bytes(arr: np.ndarray, q: int) -> bytes:
    b = io.BytesIO()
    Image.fromarray(arr).save(b, "JPEG", quality=int(q))
    return b.getvalue()


def jpeg_roundtrip(arr: np.ndarray, q: int) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(jpeg_bytes(arr, q))).convert("RGB"))


def _soft_mask(rng, h, w, feather: bool) -> np.ndarray:
    m = np.ones((h, w), np.float32)
    if feather:
        m = cv2.GaussianBlur(np.pad(m, 6), (0, 0), 3)[6:-6, 6:-6]
    return m[..., None]


def splice(rng, base: np.ndarray) -> np.ndarray:
    donor = jpeg_roundtrip(base_image(rng, base.shape[0]), int(rng.integers(60, 96)))
    s = int(rng.integers(70, 150))
    sh, sw = s, int(s * rng.uniform(0.7, 1.4))
    sy, sx = (int(rng.integers(0, donor.shape[i] - d)) for i, d in enumerate((sh, sw)))
    patch = donor[sy:sy + sh, sx:sx + sw].astype(np.float32)
    patch = patch * rng.uniform(0.9, 1.1) + rng.uniform(-8, 8)
    y = int(rng.integers(0, base.shape[0] - sh))
    x = int(rng.integers(0, base.shape[1] - sw))
    m = _soft_mask(rng, sh, sw, rng.random() < 0.6)
    out = base.astype(np.float32)
    out[y:y + sh, x:x + sw] = out[y:y + sh, x:x + sw] * (1 - m) + patch * m
    return np.clip(out, 0, 255).astype(np.uint8)


def copy_move(rng, base: np.ndarray) -> np.ndarray:
    H, W = base.shape[:2]
    for _ in range(200):
        s = int(rng.integers(64, 112))
        sy, sx = int(rng.integers(0, H - s)), int(rng.integers(0, W - s))
        dy, dx = int(rng.integers(0, H - s)), int(rng.integers(0, W - s))
        if abs(dy - sy) >= s + 8 or abs(dx - sx) >= s + 8:
            break
    else:
        dy, dx = (sy + s + 8) % (H - s), sx
    out = base.copy()
    patch = base[sy:sy + s, sx:sx + s].astype(np.float32)
    if rng.random() < 0.5:
        patch = cv2.GaussianBlur(patch, (0, 0), 0.6)
    out[dy:dy + s, dx:dx + s] = np.clip(patch, 0, 255).astype(np.uint8)
    return out


def retouch(rng, base: np.ndarray) -> np.ndarray:
    H, W = base.shape[:2]
    s = int(rng.integers(60, 130))
    y, x = int(rng.integers(0, H - s)), int(rng.integers(0, W - s))
    out = base.copy()
    if rng.random() < 0.5:
        out[y:y + s, x:x + s] = cv2.GaussianBlur(base[y:y + s, x:x + s], (0, 0), float(rng.uniform(3, 7)))
    else:
        mask = np.zeros((H, W), np.uint8)
        mask[y:y + s, x:x + s] = 255
        out = cv2.inpaint(out, mask, 5, cv2.INPAINT_TELEA)
    return out


_TAMPER = {"splice": splice, "copy_move": copy_move, "retouch": retouch}


def make_sample(rng: np.random.Generator, kind: str | None = None, size: int = SIZE,
                source: str | None = None) -> tuple[bytes, int, str]:
    """Return (jpeg_bytes, label, kind); label 1 = tampered."""
    kind = kind or KINDS[int(rng.integers(0, len(KINDS)))]
    raw = base_image(rng, size, source)
    if kind == "authentic":
        if rng.random() < 0.3:  # innocent re-save: compressed twice, not edited
            raw = jpeg_roundtrip(raw, int(rng.integers(70, 96)))
        return jpeg_bytes(raw, int(rng.integers(70, 96))), 0, kind
    base = jpeg_roundtrip(raw, int(rng.integers(70, 96)))  # "camera" JPEG that gets edited
    return jpeg_bytes(_TAMPER[kind](rng, base), int(rng.integers(70, 96))), 1, kind


def write_samples(folder: str | Path, per_kind: int = 3, seed: int = 7) -> list[tuple[Path, int, str]]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    out = []
    for kind in KINDS:
        for i in range(per_kind):
            data, label, _ = make_sample(rng, kind)
            p = folder / f"{kind}_{i + 1}.jpg"
            p.write_bytes(data)
            out.append((p, label, kind))
    return out


def write_demo_set(folder: str | Path) -> list[tuple[str, str]]:
    """Deterministic showcase set (real sample photos, edits made on purpose). Returns (file, expectation).

    Files land in ``folder``; the unedited original goes to ``folder/reference`` so the offline
    reference-matching signal can be shown too.
    """
    folder = Path(folder)
    (folder / "reference").mkdir(parents=True, exist_ok=True)
    china, flower = _photos()
    base = china[10:394, 40:552].copy()                      # 384 x 512 crop of photo 1
    other = flower[20:404, 60:572].copy()
    rng = np.random.default_rng(3)

    def save(arr, name, q=92, exif=None):
        im = Image.fromarray(arr)
        kw = {"quality": q}
        if exif is not None:
            kw["exif"] = exif
        im.save(folder / name, "JPEG", **kw)

    save(base, "reference/original.jpg")
    save(other, "authentic_untouched.jpg")
    cloned = base.copy()
    gray = cv2.cvtColor(base, cv2.COLOR_RGB2GRAY).astype(np.float32)
    best = max(((float(gray[y:y + 88, x:x + 96].std()), y, x) for y in range(0, 200, 8) for x in range(0, 200, 8)))
    _, sy, sx = best                                          # most textured spot in the upper-left area
    cloned[290:290 + 88, 380:380 + 96] = base[sy:sy + 88, sx:sx + 96]   # clone it to the lower-right
    save(cloned, "edited_clone.jpg")
    spliced = base.astype(np.float32)
    m = _soft_mask(rng, 110, 130, True)
    spliced[200:310, 250:380] = spliced[200:310, 250:380] * (1 - m) + other[40:150, 40:170].astype(np.float32) * m
    save(jpeg_roundtrip(np.clip(spliced, 0, 255).astype(np.uint8), 80), "edited_splice.jpg", 90)
    mask = np.zeros(base.shape[:2], np.uint8)
    mask[120:230, 160:290] = 255
    save(cv2.inpaint(base, mask, 5, cv2.INPAINT_TELEA), "edited_object_removed.jpg")
    ex = Image.Exif()
    ex[305] = "Adobe Photoshop 25.1 (Macintosh)"
    ex[306] = "2026:03:02 10:15:00"
    save(other, "tagged_photoshop.jpg", 92, ex)
    return [("authentic_untouched.jpg", "low score: untouched photo"),
            ("edited_clone.jpg", "high: a patch was cloned (copy-move)"),
            ("edited_splice.jpg", "often MISSED: patch pasted from another photo, then recompressed (shows the limits)"),
            ("edited_object_removed.jpg", "raised: matches the reference but a region was inpainted"),
            ("tagged_photoshop.jpg", "raised: metadata names Photoshop")]
