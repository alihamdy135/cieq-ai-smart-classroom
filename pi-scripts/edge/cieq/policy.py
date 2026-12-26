"""Validated policy adapter for the supplied deterministic mock and NumPy MLPs."""
from __future__ import annotations

import hashlib
import gzip
import json
import math
from pathlib import Path
import time
from typing import Any, Protocol

from .contracts import ACTION_ORDER, FEATURES, ContractError, decode_dqn_action, validate_action, validate_manifest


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
        self.output_encoding = manifest.get("output_encoding", "four_binary_logits")
        expected_outputs = {"four_binary_logits": 8, "dqn_q_values_lsb_fan": 16}.get(self.output_encoding)
        if expected_outputs is None or previous != expected_outputs:
            raise ContractError("final layer shape does not match the declared action decoder")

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
        if self.output_encoding == "dqn_q_values_lsb_fan":
            return decode_dqn_action(int(self.np.argmax(x)))
        logits = x.reshape((4, 2))
        return [int(row[1] > row[0]) for row in logits]


class RLCandidatePolicy:
    """Loads Agent A's JSON checkpoint for shadow inference only.

    The supplied release is explicitly non-deployable because its simulator
    safety gate failed. This class preserves the v1 input and four-action
    decoder and never grants physical-control approval.
    """

    def __init__(self, model: dict[str, Any], numpy_module: Any):
        self.model = model
        self.np = numpy_module
        self.manifest = model
        self.model_version = str(model["model_version"])
        self.last_logits: list[float] = []
        self.last_latency_ms: float | None = None
        self.layers: list[tuple[Any, Any, str]] = []
        previous = len(FEATURES)
        expected = 16 if model.get("algorithm") == "dqn" else 8
        for index, layer in enumerate(model.get("layers", [])):
            weight = numpy_module.asarray(layer["weight"], dtype=numpy_module.float64)
            bias = numpy_module.asarray(layer["bias"], dtype=numpy_module.float64)
            if weight.ndim != 2 or weight.shape[1] != previous or bias.shape != (weight.shape[0],):
                raise ContractError("RL checkpoint layer dimensions do not match the frozen feature vector")
            activation = layer.get("activation")
            if index < len(model["layers"]) - 1 and activation not in {"tanh", "relu", "linear"}:
                raise ContractError("RL checkpoint has an unsupported hidden activation")
            self.layers.append((weight, bias, activation))
            previous = weight.shape[0]
        if not self.layers or previous != expected:
            raise ContractError("RL checkpoint output size does not match its declared four-action decoder")
        if model.get("algorithm") not in {"ppo", "a2c", "dqn"}:
            raise ContractError("unsupported Agent A policy algorithm")

    @classmethod
    def load_shadow(cls, model_path: str | Path, manifest_path: str | Path) -> "RLCandidatePolicy":
        path = Path(model_path).resolve()
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        model = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("artifact_file") != path.name:
            raise ContractError("RL manifest artifact name mismatch")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != str(manifest.get("artifact_sha256", "")).lower():
            raise ContractError("RL candidate checksum mismatch")
        if model.get("schema_version") != "1.0" or model.get("deployable") is not False:
            raise ContractError("this loader only accepts the supplied explicitly non-deployable RL candidate")
        if model.get("observation_order") != list(FEATURES) or model.get("action_order") != list(ACTION_ORDER):
            raise ContractError("RL candidate feature/action order does not match the frozen contract")
        if model.get("model_version") != manifest.get("model_version"):
            raise ContractError("RL model version and manifest disagree")
        try:
            import numpy as np
        except ImportError as exc:
            raise ContractError("NumPy is required for the RL shadow candidate") from exc
        return cls(model, np)

    def predict(self, observation: list[float], missing_mask: list[int] | None = None) -> list[int]:
        x = self.np.asarray(observation, dtype=self.np.float64)
        if x.shape != (len(FEATURES),) or not self.np.isfinite(x).all():
            raise ContractError("RL input must contain exactly 41 finite normalized values")
        if missing_mask is not None:
            mask = self.np.asarray(missing_mask, dtype=self.np.bool_)
            if mask.shape != x.shape:
                raise ContractError("RL missing mask must contain 41 flags")
            x = self.np.where(mask, 0.0, x)
        started = time.perf_counter()
        for index, (weight, bias, activation) in enumerate(self.layers):
            x = weight @ x + bias
            if index == len(self.layers) - 1:
                continue
            if activation == "tanh":
                x = self.np.tanh(x)
            elif activation == "relu":
                x = self.np.maximum(x, 0.0)
        self.last_latency_ms = (time.perf_counter() - started) * 1000.0
        self.last_logits = [float(value) for value in x.tolist()]
        if self.model.get("algorithm") == "dqn":
            action_index = int(self.np.argmax(x))
            return decode_dqn_action(action_index)
        logits = x.reshape((4, 2))
        return [int(row[1] > row[0]) for row in logits]


class PolicyAdapter:
    def __init__(self, manifest: dict[str, Any], predictor: Predictor):
        self.manifest = validate_manifest(manifest)
        self.predictor = predictor
        scaler = self.manifest.get("scaler")
        if scaler is None:
            if self.manifest.get("deployable") is True:
                raise ContractError("deployable policy manifest must include its normalization scaler")
            scaler = {}
        if not isinstance(scaler, dict):
            raise ContractError("policy scaler must be an object")
        self.means = self._scaler_values(scaler, "means", 0.0)
        self.stds = self._scaler_values(scaler, "stds", 1.0)
        self.clip_min = self._scaler_values(scaler, "clip_min", -math.inf)
        self.clip_max = self._scaler_values(scaler, "clip_max", math.inf)
        if any(value <= 0 for value in self.stds):
            raise ContractError("policy scaler standard deviations must be positive")
        if any(low > high for low, high in zip(self.clip_min, self.clip_max)):
            raise ContractError("policy scaler clip bounds are invalid")

    @staticmethod
    def _scaler_values(scaler: dict[str, Any], key: str, default: float) -> list[float]:
        values = scaler.get(key, [default] * len(FEATURES))
        if not isinstance(values, list) or len(values) != len(FEATURES):
            raise ContractError(f"policy scaler {key} must contain exactly 41 values")
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in values):
            # Infinite default clip bounds are represented internally, not in JSON.
            if key not in scaler:
                return [default] * len(FEATURES)
            raise ContractError(f"policy scaler {key} must contain finite numbers")
        return [float(value) for value in values]

    @classmethod
    def load(cls, manifest_path: str | Path, *, physical_mode: bool = False) -> "PolicyAdapter":
        path = Path(manifest_path)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        validate_manifest(manifest, allow_mock=not physical_mode)
        if physical_mode and (
            manifest.get("physical_control_approved") is not True
            or manifest.get("safety_gate_passed") is not True
            or manifest.get("automatic_outputs_enabled") is not True
        ):
            raise ContractError("physical policy loading requires explicit commissioning approval and a passed safety gate")
        if manifest.get("deployable") is not True:
            if physical_mode:
                raise ContractError("the mock policy cannot be installed for physical control")
            adapter = cls(manifest, MockPolicy())
            golden_name = manifest.get("golden_vectors_file")
            if not isinstance(golden_name, str) or not golden_name:
                raise ContractError("policy manifest must reference golden inference vectors")
            golden_path = (path.parent / golden_name).resolve()
            if path.parent.resolve() not in golden_path.parents or not golden_path.is_file():
                raise ContractError("policy golden vectors must be a file beside the manifest")
            failures = verify_golden_vectors(manifest, golden_path, adapter=adapter)
            if failures:
                raise ContractError(f"policy golden inference mismatch: {failures[0]}")
            return adapter
        if manifest.get("runtime") != "numpy_mlp_json":
            raise ContractError("this edge build only supports the numpy_mlp_json policy runtime")
        artifact_file = manifest.get("artifact_file")
        if not isinstance(artifact_file, str) or not artifact_file:
            raise ContractError("deployable manifest must reference a JSON artifact file")
        artifact_path = (path.parent / artifact_file).resolve()
        if path.parent.resolve() not in artifact_path.parents or not artifact_path.is_file():
            raise ContractError("policy artifact must be a file beside the manifest")
        digest = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        expected_digest = manifest.get("artifact_sha256", manifest.get("sha256"))
        if not isinstance(expected_digest, str) or expected_digest.lower() != digest:
            raise ContractError("policy artifact checksum mismatch")
        artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
        if not isinstance(artifact, dict) or "weights" not in artifact or "biases" not in artifact:
            raise ContractError("JSON policy artifact must contain weights and biases")
        try:
            import numpy as np
        except ImportError as exc:
            raise ContractError("NumPy is required for an approved policy") from exc
        adapter = cls(manifest, NumpyMlpPolicy({**manifest, **artifact}, np))
        golden_name = manifest.get("golden_vectors_file")
        if not isinstance(golden_name, str) or not golden_name:
            raise ContractError("deployable policy manifest must reference golden inference vectors")
        golden_path = (path.parent / golden_name).resolve()
        if path.parent.resolve() not in golden_path.parents or not golden_path.is_file():
            raise ContractError("policy golden vectors must be a file beside the manifest")
        failures = verify_golden_vectors(manifest, golden_path, adapter=adapter)
        if failures:
            raise ContractError(f"policy golden inference mismatch: {failures[0]}")
        return adapter

    def predict(self, observation: list[float], missing_mask: list[int] | None = None) -> list[int]:
        if len(observation) != len(FEATURES) or any(not math.isfinite(float(value)) for value in observation):
            raise ContractError("policy input must contain exactly 41 finite values")
        normalized = [
            max(low, min(high, (float(value) - mean) / std))
            for value, mean, std, low, high in zip(observation, self.means, self.stds, self.clip_min, self.clip_max)
        ]
        return [int(value) for value in validate_action(self.predictor.predict(normalized, missing_mask))]


def verify_golden_vectors(
    manifest: dict[str, Any], vectors_path: str | Path, *, adapter: PolicyAdapter | None = None
) -> list[str]:
    from .feature_vector import build_policy_vector

    vector_path = Path(vectors_path)
    if vector_path.suffix == ".gz":
        with gzip.open(vector_path, "rt", encoding="utf-8") as stream:
            vectors = json.load(stream)
    else:
        vectors = json.loads(vector_path.read_text(encoding="utf-8"))
    if vectors.get("action_order") != list(ACTION_ORDER):
        raise ContractError("golden vector action order mismatch")
    adapter = adapter or PolicyAdapter(manifest, MockPolicy())
    failures: list[str] = []
    for case in vectors.get("vectors", []):
        observation = case.get("raw_observation", case.get("observation"))
        expected_vector = case.get("observation")
        if isinstance(observation, dict):
            context = case.get("context", {})
            target_values = context.get("targets")
            if not isinstance(target_values, dict):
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
                manual_override_active=context.get("manual_override_active", context.get("mode", "shadow") == "manual"),
                targets=target_values,
                teacher_occupancy_override=context.get("teacher_occupancy_override"),
            )
            if isinstance(expected_vector, list) and len(expected_vector) == len(vector):
                max_error = max(abs(float(left) - float(right)) for left, right in zip(vector, expected_vector))
                if max_error > 1e-9:
                    failures.append(f"{case.get('index', case.get('name', 'unnamed'))}: feature vector error {max_error}")
        else:
            vector = observation
        actual = adapter.predict(vector)
        expected = validate_action(case["expected_action"])
        if actual != expected:
            failures.append(f"{case.get('name', 'unnamed')}: expected {expected}, got {actual}")
    return failures
