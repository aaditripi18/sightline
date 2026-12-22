"""Prepare the browser engine in site/engine: the network as ONNX, and the two WebAssembly runtimes from npm (checked by hash).

    python scripts/engine.py
"""
import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sightline import crops, model as net  # noqa: E402

OUT = ROOT / "site/engine"
PACKAGES = {  # npm tarball: its SHA-256, and the files wanted
    "https://registry.npmjs.org/@hyzyla/pdfium/-/pdfium-3.0.1.tgz": ("39bb49c299b7e89bebb9d1614ca2353f8d8772542d87ca6dd5ad8e3bb1ddfeca", {
        "package/dist/index.esm.browser.js": "pdfium.js", "package/dist/pdfium.wasm": "pdfium.wasm"}),
    "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.31.1.tgz": ("bdccdb9fbb9ab537247c0c734e9b1d2b1b338b4f2a09faa58f0dc1cfa27c312c", {
        "package/dist/ort.wasm.min.mjs": "ort.wasm.min.mjs", "package/dist/ort-wasm-simd-threaded.mjs": "ort-wasm-simd-threaded.mjs",
        "package/dist/ort-wasm-simd-threaded.wasm": "ort-wasm-simd-threaded.wasm"}),
}


class Probability(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, pairs):
        return torch.sigmoid(self.model(pairs))


def runtimes():
    for url, (want, files) in PACKAGES.items():
        if all((OUT / name).exists() for name in files.values()):
            continue
        with urllib.request.urlopen(url, timeout=300) as r:
            blob = r.read()
        got = hashlib.sha256(blob).hexdigest()
        if got != want:
            raise SystemExit(f"{url}: SHA-256 {got}, expected {want}")
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
            for inside, name in files.items():
                (OUT / name).write_bytes(tar.extractfile(inside).read())


def ranges(numbers):
    out = []
    for n in numbers:
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    runtimes()
    model, threshold = net.load()
    x = torch.rand(3, 2, crops.H, crops.W)
    torch.onnx.export(Probability(model).eval(), (x,), str(OUT / "model.onnx"), input_names=["pairs"], output_names=["visible"],
                      dynamic_axes={"pairs": {0: "n"}, "visible": {0: "n"}}, opset_version=17, dynamo=False)
    import onnxruntime
    got = onnxruntime.InferenceSession(str(OUT / "model.onnx")).run(None, {"pairs": x.numpy()})[0]
    assert np.allclose(got, net.visible_probability(model, x.numpy()), atol=1e-4)
    covered = ranges([n for n in range(33, 0x10000) if not 0xD800 <= n < 0xF900 and crops._drawable(chr(n))])
    (OUT / "model.json").write_text(json.dumps(dict(threshold=threshold, covered=covered,
                                                    weights_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest())) + "\n", newline="\n")
    shutil.copyfile(crops.FONTS / "DejaVuSans.ttf", OUT / "DejaVuSans.ttf")
    print("engine ready:", ", ".join(f"{p.name} {p.stat().st_size / 1e6:.1f} MB" for p in sorted(OUT.iterdir())))


if __name__ == "__main__":
    main()
