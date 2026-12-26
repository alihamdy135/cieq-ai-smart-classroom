# Model card: PPO seed 42 shadow candidate

- Contract: v1.1.0, 41 observation features, action order ['fan', 'light', 'window1', 'window2'].
- Architecture: 41 → 64 → 64 → 8, Tanh hidden layers.
- Training: seed 42, gamma 0.99, synthetic simulator only.
- Selection: no model passed the existing safety gate.
- Physical automatic control: not approved; shadow only; GPIO disabled.
- Limits: no real classroom measurements, relative gas index only, outdoor data hidden, no servo position feedback.
