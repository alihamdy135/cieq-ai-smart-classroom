# Reinforcement learning models

The primary release is [full_control/](full_control/), the full four-actuator PPO seed-42 export (contract v1.1.0) from the integration branch commit e6bfaed30f07cbd29d80e3eb30f7fca7c670afee. It includes trained weights, manifest, 41-feature observation and normalization specifications, four-action decoder, golden vectors, parity checks, model card and simulation evaluation.

Action order: `[fan, light, window1, window2]`. Fan and light are not permanently masked; actual hardware availability and safety constraints govern execution.

**Shadow inference only.** The model did not pass the existing simulation safety gate. A successful export parity check is not approval for automatic physical control. See the model card and full-control report. The original v1.0 PPO previously benchmarked on the physical Pi is a different checkpoint from this v1.1.0 export; do not mix their preprocessing or golden vectors.

```bash
cd models/full_control
python parity_test.py
```

See [../pi-scripts/README.md](../pi-scripts/README.md) for the edge runtime and local diagnostic archive procedure.
