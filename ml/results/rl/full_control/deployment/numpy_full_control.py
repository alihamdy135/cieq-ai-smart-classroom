"""Lightweight NumPy runtime for CIEQ-AI four-actuator policies."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np


class NumpyPolicy:
    def __init__(self, manifest_path: str | Path):
        self.manifest_path = Path(manifest_path)
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        artifact = (self.manifest_path.parent / self.manifest["artifact_file"]).resolve()
        if self.manifest_path.parent.resolve() not in artifact.parents:
            raise ValueError("artifact must remain beside manifest")
        raw = artifact.read_bytes()
        if hashlib.sha256(raw).hexdigest() != self.manifest["artifact_sha256"]:
            raise ValueError("policy artifact checksum mismatch")
        payload = json.loads(raw)
        self.weights = [np.asarray(w, dtype=np.float64) for w in payload["weights"]]
        self.biases = [np.asarray(b, dtype=np.float64) for b in payload["biases"]]
        self.encoding = self.manifest["output_encoding"]
        self.activation = self.manifest["activation"]
        if len(self.weights) != len(self.biases) or not self.weights:
            raise ValueError("invalid policy layer count")
        width = 41
        for weight, bias in zip(self.weights, self.biases):
            if weight.ndim != 2 or weight.shape[0] != width or bias.shape != (weight.shape[1],):
                raise ValueError("invalid policy layer shape")
            width = weight.shape[1]
        expected = 16 if self.encoding == "dqn_q_values_lsb_fan" else 8
        if width != expected:
            raise ValueError("model output shape does not match decoder")

    def raw_logits(self, observation: list[float]) -> np.ndarray:
        x = np.asarray(observation, dtype=np.float64)
        if x.shape != (41,) or not np.isfinite(x).all():
            raise ValueError("observation must contain 41 finite values")
        for i, (weight, bias) in enumerate(zip(self.weights, self.biases)):
            x = x @ weight + bias
            if i < len(self.weights) - 1:
                if self.activation == "tanh":
                    x = np.tanh(x)
                elif self.activation == "relu":
                    x = np.maximum(x, 0.0)
                else:
                    raise ValueError("unsupported activation")
        return x

    def predict(self, observation: list[float]) -> list[int]:
        output = self.raw_logits(observation)
        if self.encoding == "dqn_q_values_lsb_fan":
            index = int(np.argmax(output))
            return [(index >> bit) & 1 for bit in range(4)]
        # Binary logit pairs [off, on]; strict > means a tie resolves to off.
        return [int(float(output[i + 1]) > float(output[i])) for i in range(0, 8, 2)]
