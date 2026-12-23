import io
import json

import numpy as np
import pytest
from PIL import Image

from fmc import analyzer, model, signals as S, synth


def test_noisy_or_combination():
    a = S.SignalResult("a", "A", 1.0, 0.5, "")
    b = S.SignalResult("b", "B", 0.5, 0.4, "")
    n = S.SignalResult("n", "N", None, 0.9, "")       # not applicable: ignored
    assert analyzer.combine([a, b, n]) == pytest.approx(100 * (1 - 0.5 * 0.8))
    assert analyzer.combine([]) == 0


def test_clone_is_detected(demo):
    rep = analyzer.analyze_image(demo / "edited_clone.jpg", use_model=False)
    cm = next(s for s in rep.signals if s.name == "copy_move")
    assert cm.score >= 0.6, cm.detail
    assert rep.score >= 55
    assert rep.heatmap is not None and rep.heatmap.shape[2] == 3


def test_untouched_photo_has_no_clone(demo):
    rep = analyzer.analyze_image(demo / "reference" / "original.jpg", use_model=False)
    cm = next(s for s in rep.signals if s.name == "copy_move")
    assert cm.score == 0


def test_metadata_names_editor(demo):
    rep = analyzer.analyze_image(demo / "tagged_photoshop.jpg", use_model=False)
    md = next(s for s in rep.signals if s.name == "metadata")
    assert md.score >= 0.5 and "photoshop" in md.detail.lower()


def test_reference_match_flags_edited_copy(demo):
    ref = demo / "reference"
    edited = analyzer.analyze_image(demo / "edited_object_removed.jpg", reference=ref, use_model=False)
    r = next(s for s in edited.signals if s.name == "reference")
    assert r.score >= 0.8 and "original.jpg" in r.detail
    same = analyzer.analyze_image(ref / "original.jpg", reference=ref, use_model=False)
    r = next(s for s in same.signals if s.name == "reference")
    assert r.score <= 0.2 and "identical" in r.detail.lower()
    unrelated = analyzer.analyze_image(demo / "authentic_untouched.jpg", reference=ref, use_model=False)
    r = next(s for s in unrelated.signals if s.name == "reference")
    assert r.score == 0


def test_phash_survives_resize_and_recompression(demo):
    im = Image.open(demo / "reference" / "original.jpg").convert("RGB")
    small = im.resize((im.width // 2, im.height // 2))
    buf = io.BytesIO(); small.save(buf, "JPEG", quality=60); buf.seek(0)
    assert S.hamming(S.phash(im), S.phash(Image.open(buf).convert("RGB"))) <= 8


def test_png_skips_jpeg_signal(demo):
    buf = io.BytesIO()
    Image.open(demo / "authentic_untouched.jpg").save(buf, "PNG")
    rep = analyzer.analyze_image(buf.getvalue(), use_model=False)
    jp = next(s for s in rep.signals if s.name == "jpeg")
    assert jp.score is None and any("PNG" in n for n in rep.notes)


def test_bytes_and_path_give_same_result(demo):
    p = demo / "edited_clone.jpg"
    a = analyzer.analyze_image(p, use_model=False).score
    b = analyzer.analyze_image(p.read_bytes(), use_model=False).score
    assert a == pytest.approx(b)


def test_corrupt_input_raises():
    with pytest.raises(analyzer.AnalysisError):
        analyzer.analyze_image(b"this is not an image")
    with pytest.raises(analyzer.AnalysisError):
        analyzer.analyze("/no/such/file.jpg")


def test_model_loads_and_keeps_its_trained_answers(demo):
    # expected values come from the original scikit-learn model
    m = json.loads(model.MODEL_PATH.read_text())
    assert model.model_probability(m, [1, 5, .1, 0, 0, .1, .2]) == pytest.approx(0.333275, abs=1e-5)
    assert model.model_probability(m, [1, 5, .1, 1, 7, .1, .2]) == pytest.approx(0.965185, abs=1e-5)
    assert analyzer.analyze_image(demo / "edited_clone.jpg").model_probability is not None


def test_verdict_bands():
    assert "No strong" in analyzer.verdict_for(10)
    assert "Some" in analyzer.verdict_for(45)
    assert "Strong" in analyzer.verdict_for(80)


def test_synthetic_samples_tampered_score_higher_on_average():
    rng = np.random.default_rng(123)
    auth = [analyzer.analyze_image(synth.make_sample(rng, "authentic")[0], use_model=False).score for _ in range(25)]
    tam = [analyzer.analyze_image(synth.make_sample(rng, k)[0], use_model=False).score
           for k in ("splice", "copy_move", "retouch") for _ in range(9)]
    assert np.mean(tam) > np.mean(auth)       # weak, honest check: the signals point the right way on average


def test_video_frames(tmp_path):
    cv2 = pytest.importorskip("cv2")
    path = tmp_path / "clip.mp4"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 120))
    if not w.isOpened():
        pytest.skip("no mp4 encoder available")
    rng = np.random.default_rng(0)
    base = rng.integers(0, 255, (120, 160, 3), dtype=np.uint8)
    for i in range(30):
        w.write(np.roll(base, i * 2, axis=1))
    w.release()
    rep = analyzer.analyze(path)
    assert rep.kind == "video" and rep.frames and 0 <= rep.score <= 100


def test_model_features_shape(demo):
    rep = analyzer.analyze_image(demo / "edited_clone.jpg", use_model=False)
    assert len(model.features(rep.signals)) == 7
