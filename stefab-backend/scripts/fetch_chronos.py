"""Fetch pinned public Hugging Face exports at image build time."""
import hashlib
from pathlib import Path
from urllib.request import urlopen

ARTIFACTS = {
    "bolt": (
        "TSFM-ai/chronos-bolt-tiny-onnx-browser/resolve/0feaee0c7c2919f78e63a843136d1f21aa984eff/model.onnx",
        "5e257134adfec08f7e26fb8771fd91e6a14c184c57b5353d0bfed3400aa23a23",
    ),
    "chronos2": (
        "sktime/chronos2-onnx-int8/resolve/181457aad06ff127381195c62e58b73a397b42ea/chronos2-ctx2048-h64-int8.onnx",
        "498b95c8902984ff4876dbd12f457163607a0ee1b1241024cefdce7104dd26c8",
    ),
}

if __name__ == "__main__":
    target = Path("weights")
    target.mkdir(exist_ok=True)
    for name, (source, checksum) in ARTIFACTS.items():
        digest = hashlib.sha256()
        path = target / (name + ".onnx")
        with urlopen("https://huggingface.co/" + source, timeout=120) as response, path.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != checksum:
            raise ValueError(f"Unexpected checksum for {name}")
        print("Verified", name, flush=True)
