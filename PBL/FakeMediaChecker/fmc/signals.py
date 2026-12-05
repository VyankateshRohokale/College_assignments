"""Individual forensic signals.

Every signal returns a ``SignalResult`` with a score in 0..1 (``None`` = not
applicable), a human-readable explanation, and optionally a heat map.

These are *heuristics*. None of them proves an image was manipulated, and each
has well-known innocent causes (listed in the README).
"""
from __future__ import annotations

import io
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops

from . import online_hook

ANALYSIS_MAX_SIDE = 1024  # pixel signals run on an image no larger than this
COPY_MOVE_MAX_SIDE = 640  # larger images are scaled down for this one signal (scaling breaks exact duplicates)


@dataclass
class SignalResult:
    name: str
    label: str
    score: float | None
    weight: float
    detail: str
    heat: np.ndarray | None = None  # float32 map in 0..1, shape (H, W) of the analysed image
    raw: dict = field(default_factory=dict)

    @property
    def contribution(self) -> float:
        return 0.0 if self.score is None else self.weight * self.score


def _sentence(text: str) -> str:
    """Upper-case the first letter only and end with a full stop."""
    text = text[:1].upper() + text[1:]
    return text if text.endswith(".") else text + "."


def _clip01(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def _block_mean(a: np.ndarray, b: int) -> np.ndarray:
    h, w = (a.shape[0] // b) * b, (a.shape[1] // b) * b
    return a[:h, :w].reshape(h // b, b, w // b, b).mean(axis=(1, 3))


def _upsample(m: np.ndarray, shape: tuple[int, int], b: int) -> np.ndarray:
    big = np.kron(m, np.ones((b, b), dtype=np.float32))
    out = np.zeros(shape, dtype=np.float32)
    h, w = min(shape[0], big.shape[0]), min(shape[1], big.shape[1])
    out[:h, :w] = big[:h, :w]
    return out


def _norm(m: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return np.clip((m - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)


# --------------------------------------------------------------------------
# Image container
# --------------------------------------------------------------------------
@dataclass
class LoadedImage:
    pil: Image.Image            # RGB, full resolution
    fmt: str                    # "JPEG", "PNG", ...
    raw_head: bytes             # first bytes of the file (for XMP sniffing)
    info: dict
    exif: dict
    quant: dict | None
    size: tuple[int, int]

    @property
    def is_jpeg(self) -> bool:
        return self.fmt == "JPEG"

    def analysis(self) -> Image.Image:
        """RGB image scaled down so its longest side <= ANALYSIS_MAX_SIDE."""
        w, h = self.pil.size
        s = max(w, h)
        if s <= ANALYSIS_MAX_SIDE:
            return self.pil
        k = ANALYSIS_MAX_SIDE / s
        return self.pil.resize((max(8, round(w * k)), max(8, round(h * k))), Image.LANCZOS)


def load_image(source) -> LoadedImage:
    """``source`` is a path or raw bytes."""
    data = Path(source).read_bytes() if not isinstance(source, (bytes, bytearray)) else bytes(source)
    im = Image.open(io.BytesIO(data))
    fmt = im.format or "UNKNOWN"
    info = dict(im.info)
    try:
        ex = im.getexif()
        exif = {int(k): v for k, v in ex.items()}
        try:
            exif.update({int(k): v for k, v in ex.get_ifd(0x8769).items()})
        except Exception:
            pass
    except Exception:
        exif = {}
    quant = getattr(im, "quantization", None) if fmt == "JPEG" else None
    pil = im.convert("RGB")
    return LoadedImage(pil, fmt, data[:262144], info, exif, quant, pil.size)


def _gray(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L"), dtype=np.float32)


# --------------------------------------------------------------------------
# 1. Error Level Analysis
# --------------------------------------------------------------------------
_STD_LUM = np.array([
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99], dtype=np.float32)


def _scaled_table(q: int) -> np.ndarray:
    s = 5000 / q if q < 50 else 200 - 2 * q
    return np.clip(np.floor((_STD_LUM * s + 50) / 100), 1, 255)


def estimate_jpeg_quality(quant: dict | None) -> int | None:
    if not quant or 0 not in quant:
        return None
    t = np.sort(np.array(list(quant[0]), dtype=np.float32))
    if t.size != 64:
        return None
    best = min(range(1, 101), key=lambda q: float(np.abs(np.sort(_scaled_table(q)) - t).sum()))
    return best


def signal_ela(li: LoadedImage, img: Image.Image, applicable: bool = True) -> SignalResult:
    name, label, weight = "ela", "Error Level Analysis", 0.3
    if not applicable:
        return SignalResult(name, label, None, weight, "Not used for video frames (codec noise makes it unreliable).")
    est = estimate_jpeg_quality(li.quant) if li.is_jpeg else None
    resave_q = 90 if est is None else int(max(30, min(90, est - 10)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=resave_q)
    buf.seek(0)
    re = Image.open(buf).convert("RGB")
    diff = np.asarray(ImageChops.difference(img, re), dtype=np.float32).max(axis=2)
    blocks = _block_mean(diff, 16)
    med = float(np.median(blocks))
    p99 = float(np.percentile(blocks, 99))
    ratio = p99 / (med + 0.5)
    score = _clip01((ratio - 3.0) / 8.0) * _clip01(p99 / 5.0)
    heat = _upsample(_norm(blocks, med, max(p99, med + 1)), diff.shape, 16)
    detail = (f"Re-saved at JPEG quality {resave_q}; the most-changed blocks differ {ratio:.1f}x more than typical "
              f"(p99 error {p99:.1f}). Regions that react very differently to re-compression may have a "
              f"different editing history.")
    if li.is_jpeg and est is not None and est <= 70:
        detail += f" (File quality ~{est}: ELA is less informative at low quality.)"
        score *= 0.6
    return SignalResult(name, label, score, weight, detail, heat, {"ratio": ratio, "p99": p99, "resave_q": resave_q})


# --------------------------------------------------------------------------
# 2. Metadata
# --------------------------------------------------------------------------
_EDITORS = re.compile(
    r"photoshop|gimp|lightroom|snapseed|canva|paint\.net|pixelmator|affinity|picsart|facetune|fotor|photopea|"
    r"illustrator|capture one|luminar|darktable|polarr|vsco|meitu|beauty ?plus", re.I)
_AI_TOOLS = re.compile(
    r"stable ?diffusion|midjourney|dall[-· ]?e|firefly|comfyui|automatic1111|novelai|invokeai|sdxl|imagen|"
    r"generative fill|nano banana", re.I)
_EXIF_SOFTWARE, _EXIF_DATETIME, _EXIF_MAKE, _EXIF_MODEL = 305, 306, 271, 272
_EXIF_DT_ORIG, _EXIF_DT_DIGI = 36867, 36868


def _parse_dt(v) -> float | None:
    from datetime import datetime
    try:
        return datetime.strptime(str(v).strip()[:19], "%Y:%m:%d %H:%M:%S").timestamp()
    except Exception:
        return None


def signal_metadata(li: LoadedImage, container_tags: dict | None = None) -> SignalResult:
    name, label, weight = "metadata", "Metadata / EXIF anomalies", 0.45
    score, notes = 0.0, []
    ex = li.exif
    software = str(ex.get(_EXIF_SOFTWARE, "") or "")
    text_blobs = [software] + [str(v) for k, v in li.info.items() if isinstance(v, (str, bytes)) and k != "icc_profile"
                               and len(str(v)) < 4000]
    xmp = re.findall(rb"CreatorTool(?:>|=\")([^<\"]{1,80})", li.raw_head)
    text_blobs += [x.decode("latin-1") for x in xmp]
    if container_tags:
        text_blobs += [str(v) for v in container_tags.values()]
    blob = " | ".join(text_blobs)

    if _AI_TOOLS.search(blob) or any(k in li.info for k in ("parameters", "prompt", "workflow")):
        score += 0.8
        notes.append("metadata names an AI image generator (or contains generation parameters)")
    elif _EDITORS.search(blob):
        m = _EDITORS.search(blob)
        score += 0.55
        notes.append(f"processed with editing software ('{m.group(0)}')")
    if b"photoshop:" in li.raw_head and not _EDITORS.search(blob):
        score += 0.3
        notes.append("Photoshop-style XMP block present")

    t_mod, t_orig = _parse_dt(ex.get(_EXIF_DATETIME)), _parse_dt(ex.get(_EXIF_DT_ORIG))
    if t_mod and t_orig and abs(t_mod - t_orig) > 60:
        score += 0.25
        notes.append("file modification time differs from capture time (edited/re-saved after capture)")
    if li.is_jpeg and not ex and not xmp:
        score += 0.08
        notes.append("JPEG carries no EXIF at all (common after social-media upload, but also after editing)")
    elif ex and not (ex.get(_EXIF_MAKE) or ex.get(_EXIF_MODEL)) and li.is_jpeg:
        score += 0.1
        notes.append("EXIF present but camera make/model missing")
    if not notes:
        notes.append("no editing-software tags or timestamp contradictions found")
    return SignalResult(name, label, _clip01(score), weight, _sentence("; ".join(notes)),
                        None, {"software": software, "has_exif": bool(ex)})


# --------------------------------------------------------------------------
# 3. Noise residual inconsistency
# --------------------------------------------------------------------------
def signal_noise(img: Image.Image) -> SignalResult:
    name, label, weight = "noise", "Noise-level inconsistency", 0.2
    g = _gray(img)
    h2, w2 = (g.shape[0] // 2) * 2, (g.shape[1] // 2) * 2
    g = g[:h2, :w2]
    a, b, c, d = g[0::2, 0::2], g[0::2, 1::2], g[1::2, 0::2], g[1::2, 1::2]
    hh = np.abs((a - b - c + d) / 2.0)          # Haar diagonal sub-band
    B = 16                                      # block size in sub-band pixels (=32 image px)
    bh, bw = hh.shape[0] // B, hh.shape[1] // B
    if bh < 4 or bw < 4:
        return SignalResult(name, label, None, weight, "Image too small for noise analysis.")
    hh = hh[:bh * B, :bw * B].reshape(bh, B, bw, B).transpose(0, 2, 1, 3).reshape(bh, bw, -1)
    sigma = np.median(hh, axis=2) / 0.6745
    ls = np.log(sigma + 0.5)
    med = np.median(ls)
    mad = 1.4826 * np.median(np.abs(ls - med)) + 0.08
    z = (ls - med) / mad
    out = (np.abs(z) > 2.5).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(out, connectivity=8)
    largest = int(stats[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0
    frac = largest / out.size
    score = _clip01((frac - 0.03) / 0.30)
    heat = _upsample(_norm(np.abs(z), 1.5, 5.0), (h2, w2), 32)
    if heat.shape != _gray(img).shape:
        full = np.zeros(_gray(img).shape, np.float32)
        full[:heat.shape[0], :heat.shape[1]] = heat[:full.shape[0], :full.shape[1]]
        heat = full
    detail = (f"Estimated per-block sensor noise; the largest region whose noise level is an outlier covers "
              f"{frac * 100:.1f}% of the image. Spliced content often brings its own noise level.")
    return SignalResult(name, label, score, weight, detail, heat, {"largest_frac": frac})


# --------------------------------------------------------------------------
# 4. Copy-move detection (block hashing on DCT features)
# --------------------------------------------------------------------------
def signal_copy_move(img: Image.Image) -> SignalResult:
    name, label, weight = "copy_move", "Copy-move (cloned regions)", 0.9
    w0, h0 = img.size
    k = min(1.0, COPY_MOVE_MAX_SIDE / max(w0, h0))
    g = _gray(img if k == 1 else img.resize((round(w0 * k), round(h0 * k)), Image.LANCZOS))
    g = cv2.GaussianBlur(g, (0, 0), 0.8)
    H, W = g.shape
    BS, STRIDE = 16, 2
    if H < BS * 3 or W < BS * 3:
        return SignalResult(name, label, None, weight, "Image too small for copy-move analysis.")
    pts, feats = [], []
    for y in range(0, H - BS + 1, STRIDE):
        for x in range(0, W - BS + 1, STRIDE):
            blk = g[y:y + BS, x:x + BS]
            if blk.std() < 3.0:
                continue
            pts.append((x, y))
            feats.append(cv2.dct(blk)[:4, :4].ravel())
    if len(pts) < 20:
        return SignalResult(name, label, 0.0, weight, "Too little texture for copy-move analysis.", None, {"matches": 0})
    from sklearn.neighbors import KDTree
    P, F = np.asarray(pts, np.int32), np.asarray(feats, np.float32)
    # radius search: overlapping stride-4 blocks crowd any fixed-k neighbour list, so take every block
    # whose features are within tolerance and filter by spatial distance afterwards
    nbrs = KDTree(F).query_radius(F, r=14.0)
    ii_l, jj_l = [], []
    for i, nb in enumerate(nbrs):
        if len(nb) > 400:  # generic/flat texture matches everything: uninformative
            continue
        nb = nb[nb > i]
        ii_l.append(np.full(len(nb), i))
        jj_l.append(nb)
    if not ii_l:
        return SignalResult(name, label, 0.0, weight, "No duplicated blocks found.", None, {"matches": 0})
    ii, jj = np.concatenate(ii_l), np.concatenate(jj_l)
    off = P[jj] - P[ii]
    flip = (off[:, 1] < 0) | ((off[:, 1] == 0) & (off[:, 0] < 0))
    off[flip] *= -1
    far = (off ** 2).sum(axis=1) >= 28 * 28
    ii, jj, off = ii[far], jj[far], off[far]
    if len(off) == 0:
        return SignalResult(name, label, 0.0, weight, "No duplicated blocks found.", None, {"matches": 0})
    keys, counts = np.unique(off, axis=0, return_counts=True)
    cmap = {(int(k[0]), int(k[1])): int(c) for k, c in zip(keys, counts)}
    best_off = max(cmap, key=lambda o: sum(cmap.get((o[0] + a, o[1] + b), 0) for a in (-STRIDE, 0, STRIDE)
                                           for b in (-STRIDE, 0, STRIDE)))
    sel = (np.abs(off[:, 0] - best_off[0]) <= STRIDE) & (np.abs(off[:, 1] - best_off[1]) <= STRIDE)
    heat = np.zeros((H, W), np.float32)
    best_cnt = 0
    for i, j in zip(ii[sel], jj[sel]):
        (px, py), (qx, qy) = P[i], P[j]
        if np.abs(g[py:py + BS, px:px + BS] - g[qy:qy + BS, qx:qx + BS]).mean() > 6.0:
            continue
        best_cnt += 1
        heat[py:py + BS, px:px + BS] = 1
        heat[qy:qy + BS, qx:qx + BS] = 1
    # a real clone is a compact 2-D region; straight edges / textures give thin lines -> reject those
    compact = False
    if best_cnt:
        n, _, st, _ = cv2.connectedComponentsWithStats((heat > 0).astype(np.uint8), connectivity=8)
        compact = any(st[i, cv2.CC_STAT_WIDTH] >= 28 and st[i, cv2.CC_STAT_HEIGHT] >= 28 and
                      st[i, cv2.CC_STAT_AREA] >= 0.5 * st[i, cv2.CC_STAT_WIDTH] * st[i, cv2.CC_STAT_HEIGHT]
                      for i in range(1, n))
    score = _clip01((best_cnt - 150) / 450.0) * (1.0 if compact else 0.25)
    if k != 1:
        heat = cv2.resize(heat, (w0, h0), interpolation=cv2.INTER_NEAREST)
    detail = (f"{best_cnt} overlapping near-identical 16px blocks share the same displacement "
              f"({round(best_off[0] / k)}, {round(best_off[1] / k)}) px, which suggests a region was cloned."
              if best_cnt >= 150 and compact else
              f"Only {best_cnt} duplicated blocks share a displacement; not enough to suggest cloning.")
    return SignalResult(name, label, score, weight, detail, heat,
                        {"matches": int(best_cnt), "offset": [int(best_off[0]), int(best_off[1])]})


# --------------------------------------------------------------------------
# 5. JPEG grid / double-compression hint
# --------------------------------------------------------------------------
def _blockiness(gray: np.ndarray, axis: int) -> np.ndarray:
    """Mean abs neighbour difference grouped by (index mod 8): length-8 vector."""
    d = np.abs(np.diff(gray, axis=axis))
    prof = d.mean(axis=1 - axis)               # profile along the axis
    n = (len(prof) // 8) * 8
    return prof[:n].reshape(-1, 8).mean(axis=0)  # index o -> diff between pixel o and o+1 (mod 8)


def signal_jpeg(li: LoadedImage) -> SignalResult:
    name, label, weight = "jpeg", "JPEG grid / double compression", 0.3
    if not li.is_jpeg:
        return SignalResult(name, label, None, weight, "Not a JPEG file; JPEG-grid analysis not applicable.")
    full = _gray(li.pil)
    full = full[: (full.shape[0] // 8) * 8, : (full.shape[1] // 8) * 8]
    if full.shape[0] < 128 or full.shape[1] < 128:
        return SignalResult(name, label, None, weight, "Image too small for JPEG analysis.")
    # --- (a) region-wise 8x8 grid alignment
    R = 64
    offs = []
    heat_cells = np.zeros((full.shape[0] // R, full.shape[1] // R), np.float32)
    for yi in range(full.shape[0] // R):
        row = []
        for xi in range(full.shape[1] // R):
            reg = full[yi * R:(yi + 1) * R, xi * R:(xi + 1) * R]
            bx, by = _blockiness(reg, 1), _blockiness(reg, 0)
            prof = bx + by
            strength = (prof.max() - np.median(prof)) / (np.median(prof) + 1e-3)
            row.append(int(prof.argmax()) if strength > 0.35 else None)
        offs.append(row)
    flat = [o for r in offs for o in r if o is not None]
    off_frac, major = 0.0, None
    if len(flat) >= 12:
        major = Counter(flat).most_common(1)[0][0]
        off_frac = sum(o != major for o in flat) / len(flat)
        for yi, r in enumerate(offs):
            for xi, o in enumerate(r):
                if o is not None and o != major:
                    heat_cells[yi, xi] = 1
    grid_score = _clip01((off_frac - 0.08) / 0.22)
    # --- (b) double-quantisation periodicity in DCT histograms
    alt = _double_quant_periodicity(full, li.quant)
    dq_score = _clip01((alt - 0.5) / 1.2) if alt is not None else 0.0
    score = max(grid_score, 0.6 * dq_score)
    heat = np.kron(heat_cells, np.ones((R, R), np.float32))
    full_heat = np.zeros(_gray(li.pil).shape, np.float32)
    full_heat[:heat.shape[0], :heat.shape[1]] = heat[:full_heat.shape[0], :full_heat.shape[1]]
    parts = []
    if len(flat) >= 12:
        parts.append(f"{off_frac * 100:.0f}% of 64px regions have an 8x8 JPEG grid that is out of step with the majority")
    else:
        parts.append("too little texture to test grid alignment")
    if alt is not None:
        parts.append(f"DCT-histogram periodicity {alt:.2f}" + (" (typical of double compression)" if dq_score > 0.3 else ""))
    detail = _sentence("; ".join(parts)) + " Double compression is common for innocent re-saves; it is only a hint."
    return SignalResult(name, label, score, weight, detail, full_heat,
                        {"offgrid_frac": off_frac, "periodicity": alt if alt is not None else 0.0})


def _double_quant_periodicity(gray: np.ndarray, quant: dict | None) -> float | None:
    if not quant or 0 not in quant or len(quant[0]) != 64:
        return None
    q = np.array(list(quant[0]), dtype=np.float32).reshape(8, 8)
    H, W = gray.shape
    blocks = (gray[:H, :W] - 128).reshape(H // 8, 8, W // 8, 8).transpose(0, 2, 1, 3).reshape(-1, 8, 8)
    if len(blocks) < 1500:
        return None
    coefs = np.stack([cv2.dct(b) for b in blocks[:20000]])
    vals = []
    for (u, v) in [(0, 1), (1, 0), (1, 1), (0, 2), (2, 0)]:
        k = np.round(coefs[:, u, v] / q[u, v]).astype(int)
        h = np.bincount(np.clip(k + 14, 0, 28), minlength=29).astype(np.float64)
        dev = []
        for idx in list(range(14 + 2, 14 + 11)) + list(range(14 - 10, 14 - 1)):
            nb = (h[idx - 1] + h[idx + 1]) / 2
            if h[idx] + nb >= 40:
                dev.append(abs(np.log((h[idx] + 1) / (nb + 1))))
        if len(dev) >= 6:
            vals.append(float(np.mean(dev)))
    return float(np.mean(vals)) if vals else None


# --------------------------------------------------------------------------
# 6. Offline perceptual-hash "reverse search" against a local folder
# --------------------------------------------------------------------------
def phash(img: Image.Image) -> int:
    g = np.asarray(img.convert("L").resize((32, 32), Image.LANCZOS), dtype=np.float32)
    low = cv2.dct(g)[:8, :8].ravel()
    bits = low > np.median(low[1:])
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


_IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


class ReferenceIndex:
    """Perceptual hashes of every image in a local folder of known/original images."""

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.items: list[tuple[Path, int]] = []
        if not self.folder.is_dir():
            raise ValueError(f"reference folder not found: {self.folder}")
        for p in sorted(self.folder.rglob("*")):
            if p.suffix.lower() in _IMG_EXT and p.is_file():
                try:
                    with Image.open(p) as im:
                        self.items.append((p, phash(im.convert("RGB"))))
                except Exception:
                    continue

    def nearest(self, h: int) -> tuple[Path, int] | None:
        if not self.items:
            return None
        return min(((p, hamming(h, ph)) for p, ph in self.items), key=lambda t: t[1])


def signal_reference(img: Image.Image, index: ReferenceIndex | None) -> SignalResult:
    name, label, weight = "reference", "Match against local reference images", 0.8
    if index is None:
        return SignalResult(name, label, None, weight, "No reference folder given (use --reference DIR).")
    if not index.items:
        return SignalResult(name, label, None, weight, "Reference folder contains no readable images.")
    h = phash(img)
    online_hook.maybe_lookup(h)  # no-op unless explicitly enabled by the user
    near = index.nearest(h)
    p, dist = near
    if dist > 10:
        return SignalResult(name, label, 0.0, weight,
                            f"No similar image among {len(index.items)} references (closest distance {dist}/64).",
                            None, {"distance": dist})
    ref = Image.open(p).convert("L").resize((128, 128), Image.LANCZOS)
    cur = img.convert("L").resize((128, 128), Image.LANCZOS)
    diff = np.abs(np.asarray(cur, np.float32) - np.asarray(ref, np.float32))
    diff = cv2.GaussianBlur(diff, (0, 0), 2.0)
    mask = diff > 35
    changed = float(mask.mean())
    heat = cv2.resize(_norm(diff, 15, 80), img.size, interpolation=cv2.INTER_LINEAR)
    if changed < 0.01:
        return SignalResult(name, label, 0.15, weight,
                            f"Visually identical to reference '{p.name}' (distance {dist}). Not edited, but "
                            f"this is a re-used image: check its original context/date.", heat,
                            {"distance": dist, "ref": p.name, "changed": changed})
    score = 0.85 if 0.01 <= changed <= 0.5 else 0.5
    return SignalResult(name, label, score, weight,
                        f"Near-duplicate of reference '{p.name}' (distance {dist}) but {changed * 100:.1f}% of its "
                        f"area differs: likely an edited version of a known image.", heat,
                        {"distance": dist, "ref": p.name, "changed": changed})
