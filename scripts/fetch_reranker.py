"""Fetch only pinned ARM64 cross-encoder artifacts into a local, ignored cache."""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / "data" / "reranker"
REV = "1427fd652930e4ba29e8149678df786c240d8825"
BASE = (
    f"https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/resolve/{REV}"
)
ARTIFACTS = {
    "onnx/model_qint8_arm64.onnx": "1825907d6c1a9001ff78124780bbde20a614a8c3df3b63409cf3c72c6fe5c8b4",
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch():
    ROOT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as tmp:
        for remote, expected in ARTIFACTS.items():
            dest = ROOT / Path(remote).name
            if not dest.exists() or digest(dest) != expected:
                part = Path(tmp) / dest.name
                with (
                    urlopen(f"{BASE}/{remote}", timeout=90) as source,
                    part.open("wb") as out,
                ):
                    while chunk := source.read(1024 * 1024):
                        out.write(chunk)
                if digest(part) != expected:
                    raise ValueError(f"Digest mismatch for {remote}")
                part.replace(dest)
            print("Verified", dest.name)


if __name__ == "__main__":
    fetch()
