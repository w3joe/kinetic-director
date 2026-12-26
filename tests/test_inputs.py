import json
import struct
import wave

import pytest

import director
import foley


@pytest.mark.parametrize("value", [None, {}, ["empty"]])
def test_malformed_manifest_nodes(project, value):
    body = json.dumps({"nodes": value}).encode()
    path = project.assets / "broken.glb"
    path.write_bytes(
        struct.pack("<4sIII4s", b"glTF", 2, 20 + len(body), len(body), b"JSON") + body
    )
    with pytest.raises(ValueError, match="node"):
        director.inspect_asset(path.name)


def test_original_score_has_full_stereo_timeline(tmp_path):
    path = tmp_path / "film.wav"
    foley.score(path)
    with wave.open(str(path), "rb") as audio:
        assert audio.getnframes() == 12 * audio.getframerate()
        assert audio.getnchannels() == 2
        assert audio.getsampwidth() == 2
        assert any(audio.readframes(24000))


def test_worker_fails_closed_on_non_qwen4_response(monkeypatch):
    from io import BytesIO

    class WrongWorker:
        def open(self, req, timeout):
            assert req.full_url.startswith("http://127.0.0.1:")
            return BytesIO(b'{"model":"some-other-model"}')

    monkeypatch.setattr(
        director.urllib.request, "build_opener", lambda *args: WrongWorker()
    )
    with pytest.raises(ValueError, match="Qwen4"):
        director.request("create a film", {})
