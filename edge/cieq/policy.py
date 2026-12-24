"""Validated policy adapter for the supplied deterministic mock and NumPy MLPs."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Protocol

from .contracts import ACTION_ORDER, FEATURES, ContractError, validate_action, validate_manifest


class Predictor(Protocol):
    def predict(self, observation: list[float], missing_mask: list[int] | None = None) -> list[int]: ...


class MockPolicy:
    """Edge-local equivalent of the supplied non-deployable 41-feature mock."""

    def predict(self, observation: list[float], missing_mask: list[int] | None = None) -> list[int]:
        if len(observation) != len(FEATURES) or any(not math.isfinite(float(x)) for x in observation):
            raise ContractError("policy input must contain 41 finite values")
        x = [float(v) for v in observation]
        for i, name in enumerate(FEATURES):
            if name not in {"hour_sin", "hour_cos", "day_sin", "day_cos"} and not 0 <= x[i] <= 1:
                raise ContractError(f"normalized feature {name} is out of range")
        if missing_mask is not None:
            if len(missing_mask) != len(FEATURES):
                raise ContractError("missing mask must contain 41 flags")
            x = [0.0 if int(missing_mask[i]) else x[i] for i in range(len(x))]
        index = {name: i for i, name in enumerate(FEATURES)}
        previous = [int(round(x[index[f"previous_{name}"]])) for name in ACTION_ORDER]
        fan = int(x[index["temperature_scaled"]] > x[index["target_temperature_scaled"]] + 0.025) if x[index["valid_temperature"]] >= 0.5 else previous[0]
        light = int(x[index["illuminance_scaled"]] < x[index["target_illuminance_scaled"]] - 0.02) if x[index["valid_illuminance"]] >= 0.5 else previous[1]
        gas_valid = x[index["valid_gas"]] >= 0.5
        windows = int(gas_valid and x[index["gas_index_scaled"]] > x[index["target_gas_max_scaled"]] + 0.10)
        action = [fan, light, windows if gas_valid else previous[2], windows if gas_valid else previous[3]]
        return [int(value) for value in validate_action(action)]


class NumpyMlpPolicy:
    """Small JSON-weight MLP runtime; no downloaded code or pickle is executed."""

    def __init__(self, manifest: dict[str, Any], numpy_module: Any):
        self.np = numpy_module
        self.manifest = manifest
        self.weights = [self.np.asarray(layer, dtype=self.np.float64) for layer in manifest["weights"]]
        self.biases = [self.np.asarray(layer, dtype=self.np.float64) for layer in manifest["biases"]]
        if len(self.weights) == 0 or len(self.weights) != len(self.biases):
            raise ContractError("policy weights and biases must define the same nonempty layer count")
        previous = len(FEATURES)
        for weight, bias in zip(self.weights, self.biases):
            if weight.ndim != 2 or weight.shape[0] != previous or bias.shape != (weight.shape[1],):
                raise ContractError("MLP layer shapes do not chain from the 41-feature input")
            previous = weight.shape[1]
        if previous != 8:
            raise ContractError("final layer must provide 2 logits for each of the four actions")

    def predict(self, observation: list[float], missing_mask: list[int] | None = None) -> list[int]:
        x = self.np.asarray(observation, dtype=self.np.float64)
        if x.shape != (len(FEATURES),) or not self.np.isfinite(x).all():
            raise ContractError("policy input must be 41 finite values")
        if missing_mask is not None:
            mask = self.np.asarray(missing_mask, dtype=self.np.bool_)
            if mask.shape != x.shape:
                raise ContractError("missing mask must match policy input")
            x = self.np.where(mask, 0.0, x)
        activation = self.manifest.get("activation", "tanh")
        for i, (weight, bias) in enumerate(zip(self.weights, self.biases)):
            x = x @ weight + bias
            if i != len(self.weights) - 1:
                if activation == "relu":
                    x = self.np.maximum(x, 0.0)
                elif activation == "tanh":
                    x = self.np.tanh(x)
                elif activation != "identity":
                    raise ContractError("unsupported hidden-layer activation")
        logits = x.reshape((4, 2))
        return [int(row[1] > row[0]) for row in logits]


class PolicyAdapter:
    def __init__(self, manifest: dict[str, Any], predictor: Predictor):
        self.manifest = validate_manifest(manifest)
        self.predictor = predictor

    @classmethod
    def load(cls, manifest_path: str | Path, *, physical_mode: bool = False) -> "PolicyAdapter":
        path = Path(manifest_path)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        validate_manifest(manifest, allow_mock=not physical_mode)
        if manifest.get("deployable") is not True:
            if physical_mode:
                raise ContractError("the mock policy cannot be installed for physical control")
            return cls(manifest, MockPolicy())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if manifest.get("sha256") != digest:
            raise ContractError("policy checksum mismatch")
        try:
            import numpy as np
        except ImportError as exc:
            raise ContractError("NumPy is required for an approved policy") from exc
        return cls(manifest, NumpyMlpPolicy(manifest, np))

    def predict(self, observation: list[float], missing_mask: list[int] | None = None) -> list[int]:
        return [int(value) for value in validate_action(self.predictor.predict(observation, missing_mask))]


def verify_golden_vectors(manifest: dict[str, Any], vectors_path: str | Path) -> list[str]:
    from .feature_vector import build_policy_vector

    vectors = json.loads(Path(vectors_path).read_text(encoding="utf-8"))
    if vectors.get("action_order") != list(ACTION_ORDER):
        raise ContractError("golden vector action order mismatch")
    adapter = PolicyAdapter(manifest, MockPolicy())
    failures: list[str] = []
    for case in vectors.get("vectors", []):
        observation = case["observation"]
        if isinstance(observation, dict):
            context = case.get("context", {})
            target_values = {
                "temperature_c": context.get("temperature_target_c", 24.0),
                "temperature_tolerance_c": context.get("temperature_tolerance_c", 2.0),
                "humidity_pct": context.get("humidity_target_pct", 50.0),
                "humidity_tolerance_pct": context.get("humidity_tolerance_pct", 10.0),
                "illuminance_lux": context.get("light_target_lux", 400.0),
                "illuminance_tolerance_lux": context.get("light_tolerance_lux", 100.0),
                "gas_index_max": context.get("gas_index_limit", 65.0),
                "noise_dbfs_max": context.get("noise_limit_dbfs", -28.0),
            }
            vector = build_policy_vector(
                observation,
                context.get("previous_action", [0, 0, 0, 0]),
                hour=float(context.get("hour_of_day", 0.0)),
                day=float(context.get("day_of_week", 0.0)),
                dwell_steps=context.get("dwell_steps_remaining", [0.0] * 4),
                available=[bool(value) for value in context.get("actuator_available", [1, 1, 1, 1])],
                manual_override_active=context.get("mode", "shadow") == "manual",
                targets=target_values,
            )
        else:
            vector = observation
        actual = adapter.predict(vector)
        expected = validate_action(case["expected_action"])
        if actual != expected:
            failures.append(f"{case.get('name', 'unnamed')}: expected {expected}, got {actual}")
    return failures
