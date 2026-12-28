# CIEQ-AI Full-Control RL Report

## Completed work

The 41-feature preprocessing and four-action contract are versioned as v1.1.0. Seed 42 training completed for DQN, A2C, and PPO. The simulator and deployment export include fan, LED Strip, both servos, sensor validity, actuator readiness/faults, teacher occupancy override, manual override, and dwell handling.

## Training

| Algorithm | Requested transitions | Actual transitions | Training seconds |
| --- | ---: | ---: | ---: |
| DQN | 200000 | 200000 | 45.5 |
| A2C | 200000 | 200000 | 69.9 |
| PPO | 200000 | 200704 | 89.0 |

The simulator generates synthetic transitions online. These are not real classroom measurements. Validation scenarios use separate nominal and stress seed sets; held-out test seeds were not used for model selection.

## Safety gate

The existing gate was not changed: validation nominal violation rate at most 0.10, validation stress violation rate at most 0.20, and nominal safety interventions at most 96.

| Model | Nominal violation | Stress violation | Nominal interventions | Gate |
| --- | ---: | ---: | ---: | --- |
| dqn_seed42 | 0.442 | 0.304 | 458.7 | FAIL |
| a2c_seed42 | 0.422 | 0.273 | 514.8 | FAIL |
| ppo_seed42 | 0.433 | 0.321 | 308.0 | FAIL |

No model passed the unchanged gate: no selection made. The provisional best-validation comfort candidate is ppo_seed42; it is included for shadow inference only and is not approved for automatic physical control.

## Four-action and observation behavior

Action order is [fan, light, window1, window2]. DQN has 16 joint Q outputs using index = fan + 2*light + 4*window1 + 8*window2. A2C/PPO have eight logits in four [off,on] pairs, with ties resolving to off. Fan and light are not permanently masked; readiness/fault masks are dynamic.

Version 1.1 corrects the v1.0 mask defect: valid_pressure is feature 25 and valid_humidity is feature 26. Humidity remains imputed to 50 with validity zero and is removed from comfort/reward. A missing second microphone channel remains null/invalid. The MQ-135 equation maps 0.250–0.600 V to a 0–100 relative API index; it is not ppm and is divided by 100 exactly once for the policy input.

The shared environmental arbiter turns the LED Strip and requests natural light when occupied and dark, turns the strip off in excessive light, requests fan/windows for heat or poor relative air, honors vacancy/teacher overrides, and leaves noise notifications outside the action space. The controlled probes show those final arbitrated commands. They also show that learned raw actions remain weak: the exported PPO candidate proposed all-off in the isolated probes, so probe behavior must not be attributed to PPO learning. Fan and LED on-fractions are nonzero in the integrated nominal/stress evaluations because arbitration contributes actions; this is not sufficient evidence for physical deployment.

## Export parity and runtime

Golden expected logits/actions were generated from the original PyTorch checkpoint before export. The NumPy runtime was checked against 1,000 observations. See parity_report.json. Host-only latency is recorded in runtime_benchmark.json. A Raspberry Pi 3 Model B+ benchmark was not performed in this workspace; no host timing is presented as a Pi timing.

## Deployment status and limitations

The included artifact is usable for NumPy shadow inference. GPIO output remains disabled, automatic control is not approved, and the candidate failed the validation gate. Outdoor conditions are hidden from the policy. MQ-135 is only a relative index. The servos report angle requests, not verified physical window positions. Relay GPIO commands cannot confirm fan operation or LED illumination.
