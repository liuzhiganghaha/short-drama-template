"""本地中文句向量。只有显式安装才访问模型站点。"""

import hashlib
from pathlib import Path
import sys
import subprocess

HOME = Path.home() / ".cache/director-arsenal/zh-v1"
MODEL = "Xenova/bge-small-zh-v1.5"
FILES = {
    "bge.onnx": (
        "onnx/model_quantized.onnx",
        "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
    ),
}


def valid(p, digest):
    return p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == digest


def install():
    HOME.mkdir(parents=True, exist_ok=True)
    for name, (remote, h) in FILES.items():
        dest = HOME / name
        if not valid(dest, h):
            tmp = dest.with_suffix(".part")
            subprocess.run(
                [
                    "curl",
                    "-fLsS",
                    "--retry",
                    "2",
                    "--max-time",
                    "180",
                    f"https://huggingface.co/{MODEL}/resolve/main/{remote}?download=true",
                    "-o",
                    str(tmp),
                ],
                check=True,
            )
            if not valid(tmp, h):
                raise ValueError("模型摘要不同，未启用")
            tmp.replace(dest)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--target",
            str(HOME / "libs"),
            "onnxruntime==1.19.2",
            "tokenizers==0.20.3",
            "numpy<2",
        ],
        check=True,
    )


class Encoder:
    def __init__(self):
        if not all(valid(HOME / k, h) for k, (_, h) in FILES.items()):
            raise ValueError("未安装或模型摘要不符")
        sys.path.insert(0, str(HOME / "libs"))
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.np = np
        self.token = Tokenizer.from_file(str(HOME / "tokenizer.json"))
        self.token.enable_truncation(max_length=128, stride=16)
        self.token.enable_padding()
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(HOME / "bge.onnx"), opt, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts):
        batches = self.token.encode_batch(texts)
        return self._infer(batches)

    def query_windows(self, text):
        first = self.token.encode(text)
        windows = [first, *first.overflowing]
        # 各窗独立评分，后半场的短事件不会被全场均值稀释。
        return self.np.concatenate([self._infer(windows[i : i + 8]) for i in range(0, len(windows), 8)])

    def _infer(self, batch):
        np = self.np
        fields = {"input_ids": "ids", "attention_mask": "attention_mask", "token_type_ids": "type_ids"}
        arrays = {
            f.name: np.asarray([getattr(t, fields[f.name]) for t in batch], dtype=np.int64)
            for f in self.session.get_inputs()
        }
        v = self.session.run(None, arrays)[0][:, 0]
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-8)


if __name__ == "__main__":
    install()
    print("向量模型已就绪", Encoder().encode(["视线落在指环上"]).shape)
