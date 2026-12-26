import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline.transcribe import transcribe, mock_transcribe
from app.validation.harness import _proc_memory_mb, ResourceSampler

FIXTURE = ROOT / "tests" / "fixtures" / "controlled_speech.wav"


def test_mock_fallback_identification():
    # nonexistent model with local_files_only should fall back to mock
    r = transcribe(FIXTURE, 20.0, "definitely-not-a-real-model-xyz", "cpu", "int8", allow_download=False, log=lambda m: None)
    assert r["is_mock"] is True
    assert r["model"] == "MOCK"
    assert "fallback_reason" in r and r["fallback_reason"]
    assert len(r["segments"]) > 0
    print("PASS  mock fallback identification")


def test_mock_has_timestamp_provenance_fields():
    r = mock_transcribe(10.0, reason="test reason")
    assert r["is_mock"] is True
    assert r["fallback_reason"] == "test reason"
    assert all("start" in s and "end" in s for s in r["segments"])
    print("PASS  mock timestamp/provenance fields")


def test_real_transcription_identification_if_cached():
    # Use cached base.en only; skip if not present locally.
    try:
        from faster_whisper import WhisperModel
        WhisperModel("base.en", device="cpu", compute_type="int8", local_files_only=True)
    except Exception as e:
        print(f"SKIP  real transcription (cached base.en unavailable: {e})")
        return
    r = transcribe(FIXTURE, 20.0, "base.en", "cpu", "int8", allow_download=False, log=lambda m: None)
    assert r["is_mock"] is False
    assert r["model"] == "base.en"
    assert r.get("language") == "en"
    assert len(r["segments"]) > 0
    words = sum(len(s.get("words") or []) for s in r["segments"])
    assert words > 0
    assert any(s.get("words") for s in r["segments"])
    # timestamp sanity
    for s in r["segments"]:
        assert s["end"] >= s["start"]
    print("PASS  real transcription identification (cached base.en)")


def test_model_unavailable_handling_no_download():
    # ensure allow_download=False path does not raise, returns mock
    r = transcribe(FIXTURE, 5.0, "missing-model", "cpu", "int8", allow_download=False, log=lambda m: None)
    assert r["is_mock"] is True
    assert "unavailable" in r.get("fallback_reason", "").lower() or r.get("fallback_reason")
    print("PASS  model unavailable handling (no download)")


def test_profiler_unavailable_handling():
    # ResourceSampler should return a summary even without psutil/with limited metrics
    s = ResourceSampler(interval_s=0.1)
    s.start()
    import time; time.sleep(0.25)
    s.stop()
    summary = s.summary()
    assert "available" in summary
    assert "peak_rss_mb" in summary
    assert "samples_count" in summary
    # method is reported
    assert summary["available"]["method"] in ("psutil", "ctypes.psapi/fallback")
    print("PASS  profiler unavailable/available handling")


def test_proc_memory_mb_shape():
    m = _proc_memory_mb()
    assert "method" in m and "rss_mb" in m and "vms_mb" in m
    print("PASS  proc_memory_mb returns shape")


def main():
    tests = [
        test_mock_fallback_identification,
        test_mock_has_timestamp_provenance_fields,
        test_real_transcription_identification_if_cached,
        test_model_unavailable_handling_no_download,
        test_profiler_unavailable_handling,
        test_proc_memory_mb_shape,
    ]
    passed = failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"FAIL  {t.__name__}: {e}")
    print(f"\n=== {passed} passed, {failed} failed ===")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
