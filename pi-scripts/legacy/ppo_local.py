import json
import numpy as np
from pathlib import Path

class LocalPPO:
    """Original v1.0 PPO actor; prediction only, not a physical controller."""
    def __init__(self, model_path):
        model = json.loads(Path(model_path).read_text())
        if model["format"] != "cieq-local-torch-state-v1" or model["algorithm"] != "ppo":
            raise ValueError("Expected original PPO state")
        self.observation_order = model["observation_order"]
        self.action_order = model["action_order"]
        if len(self.observation_order) != 41 or self.action_order != ["fan", "light", "window1", "window2"]:
            raise ValueError("Contract mismatch")
        self.layers = []
        state = model["export_state_dict"]
        for idx, shape in [(0, (64, 41)), (2, (64, 64)), (4, (8, 64))]:
            w = np.asarray(state[f"{idx}.weight"], dtype=np.float64)
            b = np.asarray(state[f"{idx}.bias"], dtype=np.float64)
            if w.shape != shape or b.shape != (shape[0],) or not np.isfinite(w).all() or not np.isfinite(b).all():
                raise ValueError("Invalid layer")
            self.layers.append((w, b))
        self.model_version = "ppo_seed42"

    def logits(self, observation):
        x = np.asarray(observation, dtype=np.float64)
        if x.shape != (41,) or not np.isfinite(x).all():
            raise ValueError("Expected 41 finite features")
        for i, (w, b) in enumerate(self.layers):
            x = w @ x + b
            if i < 2:
                x = np.tanh(x)
        return x.reshape(4, 2)

    def predict(self, observation):
        return np.argmax(self.logits(observation), axis=1).tolist()
