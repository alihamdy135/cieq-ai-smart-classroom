# CIEQ-AI Smart Classroom — Full Project Documentation

**Project:** Offline-capable classroom environmental monitoring, classification, and adaptive control  
**Client:** Flutter application (mobile and web/PWA build)  
**API:** Next.js App Router on Vercel  
**Database:** MongoDB Atlas  
**Edge device:** Raspberry Pi 3 Model B+  
**Model:** Compact Random Forest classifier for Good / Moderate / Poor scenario labels

> **Deployment status (1 December 2026):** Source code is public on GitHub and the Next.js backend is deployed at [https://cieq-ai-backend.vercel.app](https://cieq-ai-backend.vercel.app). The Flutter web build succeeded, but Firebase Hosting has not received its first deploy because the active Cloud Shell account lacks access to the Firebase project. Do not treat a guessed `*.web.app` address as a live frontend until the deploy finishes. MongoDB telemetry also requires a MongoDB URI and device key to be set in Vercel.

## 1. Project links and source

- GitHub source: [alihamdy135/cieq-ai-smart-classroom](https://github.com/alihamdy135/cieq-ai-smart-classroom)
- Vercel API base: [https://cieq-ai-backend.vercel.app/api](https://cieq-ai-backend.vercel.app/api)
- Vercel API health route: [https://cieq-ai-backend.vercel.app/api/health](https://cieq-ai-backend.vercel.app/api/health) (requires the deployment to allow public access; project SSO protection may show a sign-in page)
- Firebase project: `cieq-ai-smart-classroom`
- Intended Firebase Hosting site: `cieq-ai-smart-classroom`; publish URL must be confirmed after `firebase deploy` succeeds.

Other project references: [README](../README.md), [methodology](methodology.md), [deployment checklist](deployment.md), [model results](../ml/results/training_results.md), and [dataset notes](../ml/data/README.md).

## 2. Purpose and requirements

CIEQ-AI monitors classroom temperature, relative humidity, illuminance, noise, air-quality sensor output, and motion/occupancy. It displays readings and a three-class environment estimate, keeps historical measurements, and runs basic control locally so a loss of internet does not stop the classroom policy. The Flutter app shows live readings, history, model analytics, and queued control settings.

The physical prototype uses a Raspberry Pi 3 Model B+, microSD card, ADS1115 ADC, BME280, BH1750, MQ-135 module, PIR, INMP441 microphone, I²C OLED, four-channel relay, warm/cool LED strips, 12 V fan, and four buzzers. The current software handles the hardware interface described below, but it does not make uncalibrated sensor modules equivalent to certified environmental instruments.

## 3. Architecture and data flow

```mermaid
flowchart TD
  S["Sensors: BME280, BH1750, ADS1115/MQ-135, INMP441, PIR"] --> P["Raspberry Pi agent: read, classify, control, OLED"]
  P --> L["Local loads: relay, fan, LEDs, buzzers"]
  P --> A["Next.js API on Vercel"]
  A --> D["MongoDB: telemetry and command history"]
  F["Flutter app: dashboard, charts, history, controls"] --> A
```

1. Sensors are sampled on the Pi. The agent applies occupancy grace logic, runs the bundled Random Forest, updates the OLED, and applies local fallback control rules.
2. Every 10 seconds by default, the Pi posts a timestamped telemetry record to `POST /api/telemetry` using the device key.
3. The API validates the record and writes it to MongoDB. The app polls latest/history about every 5 seconds and caches readings locally for offline viewing.
4. An authenticated app user queues a control document. The Pi polls for pending commands, applies the settings, and posts an acknowledgement.
5. When the network is unavailable, local classification and automatic rules continue. Cloud history and cloud control delivery wait until connectivity returns.

The dashboard is near-real-time polling, not a WebSocket stream. With the default sampling intervals, a sensor update can take up to roughly 10 seconds to reach MongoDB and the next app refresh to appear.

## 4. Application design and screens

The interface adapts the supplied dark mobile banking reference into an environmental-monitoring application. Its main palette is:

| Use | Color |
|---|---|
| App background | `#10151C` |
| Card/surface | `#191F28` |
| Coral primary/accent | `#FF777A` (button gradient also uses `#EF555D`) |
| Amber / Moderate | `#F6BC74` |
| Blue / secondary | `#91A6FF` |
| Mint / good status | `#70D3BC` |
| Chart grid | `#303741` |

The Flutter app contains four sections:

- **Classroom overview:** latest temperature, humidity, light, sound, MQ-135 ADC reading, occupancy and classification, sensor trend plots, and a sensor-to-action relationship graph.
- **Reading history:** timestamped readings and actuator states, loaded from the API or local cache. Placeholder readings are marked as sample/demo data until Pi telemetry exists.
- **Model analytics:** seven evaluation metrics, dataset counts, feature summary, class confusion matrix, one-vs-rest ROC curves, learning curve and metric curves.
- **Device controls:** fan and two LED targets plus buzzer mute. Commands are authenticated and queued; relay hardware currently realizes these requested percentages as binary states.

### Offline behavior

- The app stores the latest reading and a limited history snapshot with `shared_preferences`.
- It can display cached readings when the API is unreachable.
- The Raspberry Pi control policy runs locally and is independent of Firebase, Vercel, and MongoDB availability.
- The app may queue a pending control command locally and retry when the API and Firebase sign-in are available. A queued cloud command is not confirmation that a physical relay changed state.

## 5. Sensor inputs, units, and calibration

| Field / sensor | Input represented | Unit/status | Calibration requirement |
|---|---|---|---|
| `temperatureC` / BME280 | Air temperature | °C | Compare with a suitable reference; avoid heat sources and direct airflow |
| `humidityPct` / BME280 | Relative humidity | %RH | Compare with a suitable reference and record sensor location |
| `illuminanceLux` / BH1750 | Ambient illuminance | lux | Check placement, orientation, and sensor saturation |
| `noiseDbA` / INMP441 | Current code estimates level from digital audio RMS | Marked dB* until validated | A-weighting and calibration against a reference sound-level meter are required before calling it dBA |
| `mq135AdcRaw` / MQ-135 + ADS1115 | Raw ADC counts from the gas-sensor circuit | ADC counts, not ppm | Warm-up, load-resistor/circuit documentation, and target-gas calibration are required |
| `occupied` / PIR | Recent movement-derived occupied state | Boolean proxy | PIR detects motion; it does not count people and can miss stationary occupants |

The code currently reads the BME280/BH1750/ADS1115 over I²C. Common addresses used by the agent are BME280 `0x76`, BH1750 `0x23`, ADS1115 `0x48`, and OLED `0x3C`; verify the actual modules with `i2cdetect -y 1`. The MQ-135 is connected through ADS1115 channel P0 by default. Verify that the ADC input is electrically within the ADS1115 supply rails.

### Hardware constraints

- A four-channel relay switches loads on and off. It cannot provide smooth fan speed or LED brightness control. Use appropriately rated PWM/MOSFET drivers and suitable power electronics for dimming/speed control.
- Never power the 12 V fan or LED strip from Raspberry Pi GPIO. Use separate rated supplies and safe isolation. Confirm relay active-low/active-high behavior before connecting a load.
- The materials list includes one INMP441 microphone, while directional noise localization needs multiple synchronized microphones (one at each corner), calibrated timing, and a validated localization algorithm. The current single-microphone implementation cannot identify which corner caused noise; it activates all buzzers for a high-noise warning.
- Keep the Pi agent's output pins and relay polarity disabled or disconnected until wiring is checked against the actual board.

## 6. Backend and MongoDB

The backend is a Next.js App Router API in `backend/`, configured for Vercel Node.js runtime. MongoDB connectivity is created lazily and reused within a serverless process. Collections used by the routes:

### `telemetry` documents

A telemetry record includes `roomId`, `deviceId`, `recordedAt`, `receivedAt`, `temperatureC`, `humidityPct`, `illuminanceLux`, `noiseDbA`, `mq135AdcRaw`, `occupied`, and optional `movementDetected`, `qualityLabel`, `qualityConfidence`, `qualityProbabilities`, `modelVersion`, `fanOn`, `warmLedOn`, `coolLedOn`, `buzzersActive`, and `buzzerCorner`.

The API defaults room/device identifiers when absent, validates sensor value ranges, and stores event time separately from server receive time. A recommended MongoDB index for production history is `{ roomId: 1, recordedAt: -1 }`; add retention policy/TTL only after deciding how long research data should be kept.

### `commands` documents

Commands store `roomId`, `fanPercent`, `warmLedPercent`, `coolLedPercent`, `muteBuzzers`, `createdAt`, `requestedBy`, and `status`. Status progresses from `pending` to `delivered` to `applied` or `failed`; delivery and acknowledgement timestamps and an optional device note are retained.

### API endpoints

| Method and path | Purpose | Access |
|---|---|---|
| `GET /api/health` | Ping API and MongoDB; returns `200` when connected, `503` on failure | No device key; Vercel SSO protection may still guard the whole deployment |
| `POST /api/telemetry` | Validate and insert one sensor reading | `X-Device-Key` required |
| `GET /api/telemetry?roomId=...&limit=...&from=...&to=...` | Read history in ascending time order; limit is clamped to 1–500 | Public route at app level; deployment protection can gate it |
| `GET /api/telemetry/latest?roomId=...` | Read newest reading for a room | Public route at app level; deployment protection can gate it |
| `POST /api/predict` | Classify one validated sensor vector with bundled model | Public route at app level; model explicitly warns it is simulation-trained |
| `GET /api/analytics` | Return bundled metric/model artifacts | Public route at app level; deployment protection can gate it |
| `POST /api/control` | Store authenticated setpoints as a pending command | Firebase ID token required in `Authorization: Bearer …` |
| `GET /api/device/commands?roomId=...` | Atomically take the oldest pending command and mark it delivered | `X-Device-Key` required |
| `POST /api/device/commands/ack` | Set command status to applied/failed | `X-Device-Key` required |

The API validates with Zod. The device key is compared in constant time and must exist in Vercel and on the Pi. It must never be placed in the Flutter bundle or public repository. Control commands require a Firebase ID token; the backend verifies the JWT signature using Google's public Firebase signing certificates and checks the expected project, issuer, expiry, issue time, and auth time. No Firebase service-account private key is needed by this verifier.

### MongoDB setup

1. Create a MongoDB Atlas cluster/database and database user with least-privilege access.
2. Allow Vercel's runtime to connect using the Atlas network configuration supported by the account. For a temporary prototype, document the chosen network rule and tighten it before deployment to sensitive data.
3. Add `MONGODB_URI`, `MONGODB_DB=cieq_ai`, and a long random `DEVICE_API_KEY` to Vercel project environment variables. Keep actual values outside source control.
4. Redeploy the backend and check `/api/health`. A healthy `200` requires successful database ping.
5. Start the Pi agent with the same device key. Send a sample authorized reading and confirm it appears in the telemetry collection/history endpoint.

## 7. Machine-learning methodology

### Task and labels

The current classifier is a three-class supervised classification demonstration. Input features, in fixed model order, are

\[
\mathbf{x}=[T, RH, L, N, G, O]
\]

where $T$ is temperature, $RH$ relative humidity, $L$ illuminance, $N$ the sound feature, $G$ the MQ-135 ADC count feature, and $O\in\{0,1\}$ the movement-derived occupancy state. The target $y\in\{\text{Good},\text{Moderate},\text{Poor}\}$ is generated from simulated scenario distributions in the current demo. It is not a ground-truth comfort label, medical assessment, or measured room grade.

### Current development dataset and split

`ml/train.py` generates 6,000 rows from seeded Gaussian scenario distributions. Initial class selection probabilities are 48% Good, 32% Moderate, and 20% Poor, with 6% label perturbation to simulate uncertain boundaries. Feature values are clamped to engineering ranges. The fixed random seed is 42.

The saved CSV `ml/data/cieq_synthetic_scenarios.csv` contains `sample_id`, six feature columns, `quality_label`, and `split`. Stratified partition counts are:

| Split | Rows | Fraction |
|---|---:|---:|
| Train | 4,198 | 70% |
| Validation | 900 | 15% |
| Test | 902 | 15% |
| Total | 6,000 | 100% |

The train split fits trees; the validation split selects tree count/depth/leaf size; the test split is evaluated only after selection. Because the current rows are synthetic and independently generated, this random stratified split is appropriate only for demonstrating code flow. Real sensor data must be split by room, date/session, or another deployment-relevant group to avoid near-duplicate time samples leaking between train and test.

### Model algorithm

The exported model is a dependency-free Python implementation of a Random Forest of CART-style classification trees. For each tree it bootstraps the training rows. At a node it considers a random subset of features and candidate threshold splits; its implementation evaluates a set of quantile-derived cut points. The split criterion is weighted Gini impurity. Tree growth stops at configured depth, minimum leaf count, or a pure node. Each leaf stores class counts with Laplace smoothing. Tree class probabilities are averaged; the class with the largest average probability is emitted.

The validation candidate set is `(21 trees, depth 8, min leaf 14)`, `(31, 10, 8)`, and `(41, 12, 6)`. Candidate selection uses validation macro-F1. The current selected model is 31 trees, max depth 10, minimum leaf size 8, seed 42. The same compact JSON model is copied to the Pi agent and Next.js backend; metrics JSON is copied to backend and Flutter assets. Re-run the training script to regenerate and synchronize these artifacts.

### Training command

From the repository root:

```bash
python3 ml/train.py
```

This script uses Python's standard library. It overwrites the simulation CSV, model JSON, metrics JSON/CSV, training report, descriptive summaries, and chart SVGs. For a real-data training run, first replace/adapt the generator and label definitions, implement group-aware splitting and explicit missing/outlier handling, then train and evaluate on the new dataset. Do not mix public benchmark labels with synthetic labels without documenting the mapping and data provenance.

### Current held-out results

| Metric | Test score |
|---|---:|
| Accuracy | 0.9069 (90.7%) |
| Macro precision | 0.9028 |
| Macro recall | 0.8889 |
| Macro F1 | 0.8949 |
| Macro specificity | 0.9505 |
| Multiclass Matthews correlation coefficient | 0.8514 |
| Macro one-vs-rest ROC-AUC | 0.9369 |

Test confusion matrix (rows are true labels, columns predicted; class order Good, Moderate, Poor):

| True / predicted | Good | Moderate | Poor |
|---|---:|---:|---:|
| Good | 407 | 16 | 7 |
| Moderate | 18 | 263 | 9 |
| Poor | 13 | 21 | 148 |

These values exceed the requested 85% threshold **only on the simulated held-out test split**. They do not demonstrate at least 85% accuracy on classroom measurements. A real performance claim requires calibrated measured readings, defensible labels, a room/session-held-out test set, and reporting of uncertainty and class-wise errors.

### Available results and figures

All machine-generated artifacts are under `ml/results/`:

| Artifact | What it shows |
|---|---|
| `metrics.csv`, `metrics.json` | Validation/test summary, ROC coordinates, learning curve values, metric curves, confusion matrix, feature importance |
| `class_summary.csv` | Count and feature means per generated label |
| `descriptive_statistics.csv` | Count, mean, standard deviation, min, median, max by feature |
| `plots/dataset_class_distribution.svg` | Counts of Good / Moderate / Poor samples |
| `plots/feature_correlation.svg` | Pairwise feature association overview |
| `plots/feature_importance.svg` | Normalized tree impurity feature importance |
| `plots/learning_curve.svg` | Train/validation accuracy by fraction of training rows |
| `plots/metric_curves.svg` | Seven validation metrics by training-set size |
| `plots/roc_curve.svg` | One-vs-rest ROC curves on held-out test data |
| `plots/confusion_matrix.svg` | Held-out class confusion counts |

The dataset has 2,861 Good, 1,927 Moderate, and 1,212 Poor rows. Current feature importance is led by `mq135_adc_raw` (~0.389) and `noise_dba` (~0.350), followed by temperature (~0.102), illuminance (~0.093), humidity (~0.065), and occupancy (~0.002). This reflects the synthetic label-generation rules, not validated real-world causal importance.

A public benchmark candidate is the KU Leuven classroom occupant-satisfaction dataset, DOI [10.48804/CZQNUU](https://doi.org/10.48804/CZQNUU), licensed CC BY 4.0 according to the project dataset notes. It includes classroom environmental readings and occupant assessments, but does not provide this project's raw MQ-135 ADC and PIR fields. Its CO₂ measurement is not interchangeable with MQ-135 raw counts. The public dataset has not been downloaded or included in the current training results. The project notes list the official candidate file endpoint: `https://rdr.kuleuven.be/api/access/datafile/263483`.

## 8. Mathematical definitions

### Gini impurity and split selection

For a node $S$ with $K$ classes and class proportion $p_k$, the Gini impurity is

$$
G(S)=1-\sum_{k=1}^{K}p_k^2.
$$

For split children $S_L,S_R$, choose a candidate split that maximizes impurity reduction (equivalently minimizes weighted child impurity):

$$
\Delta G=G(S)-\frac{|S_L|}{|S|}G(S_L)-\frac{|S_R|}{|S|}G(S_R).
$$

The implementation adds the split's sample-weighted impurity reduction to the selected feature's importance. Importance values are normalized to sum to one; they are a model diagnostic, not causal effects.

### Forest vote and predicted class

Let $B$ be the tree count, and $\hat{p}_b(k\mid\mathbf{x})$ be the Laplace-smoothed class proportion at tree $b$'s reached leaf. Then

$$
\hat{p}(k\mid\mathbf{x})=\frac{1}{B}\sum_{b=1}^{B}\hat{p}_b(k\mid\mathbf{x}),
\qquad
\hat{y}=\arg\max_{k\in\{1,\ldots,K\}}\hat{p}(k\mid\mathbf{x}).
$$

At each leaf with class counts $n_k$, the code uses

$$
\hat{p}_b(k\mid\mathbf{x})=\frac{n_k+1}{\sum_j n_j+K}.
$$

### ADS1115 count conversion

For signed ADC count $C$ and selected full-scale voltage $V_{FS}$,

$$
V_{ADC}=C\,\frac{V_{FS}}{32768}.
$$

At the ±4.096 V gain range, one signed count is 125 µV. This gain setting does **not** permit input voltage above the ADC supply rails; input safety is set by actual device electrical limits and wiring.

For a basic MQ-series sensing circuit with supply $V_C$, measured output $V_{out}$, and load resistance $R_L$, one common resistance estimate is

$$
R_s=R_L\left(\frac{V_C}{V_{out}}-1\right).
$$

Concentration estimation then requires sensor-specific calibration, environmental compensation, and a known target gas. The app's mq135AdcRaw field is a raw ADC feature and must not be labeled ppm or CO₂.

### Sound feature

The Pi code computes digital RMS amplitude $x_{RMS}$ from 16-bit audio samples and reports

$$
L_{dBFS}=20\log_{10}\left(\frac{x_{RMS}}{32768}\right).
$$

The current code adds a configurable offset and clamps the value for the telemetry field. This is only an estimate. It is not calibrated dBA without microphone response correction, A-weighting, and comparison with a reference sound-level meter.

### Occupancy and local control rules

Movement sets a monotonic timer. If movement occurred within grace period $\tau=300\,s$, the room is considered occupied:

$$
O_t=\mathbb{1}[t-t_{last\ movement}<\tau].
$$

Current basic fallback rules are:

$$
FanOn=O_t\land(T\ge26^\circ C),
$$
$$
WarmLEDOn=O_t\land(L<300\,lux),\qquad CoolLEDOn=O_t\land(L<180\,lux).
$$

When occupied, the current single-microphone high-noise alert condition is $N\ge65$ on the configured field. The code activates all four buzzers because it has no directional location estimate. A delivered cloud setting is quantized on if its percentage is at least 50 and off otherwise; there is no continuous PWM on the listed relay hardware.

### Confusion-matrix metrics

For each class $k$, use one-vs-rest counts: $TP_k$, $FP_k$, $TN_k$, $FN_k$. Let $K=3$, $N$ be the number of evaluated samples, and $C_{ij}$ the number with true class $i$ and predicted class $j$.

**1. Accuracy**

$$
Accuracy=\frac{\sum_{k=1}^{K}C_{kk}}{N}.
$$

**2. Precision per class and macro precision**

$$
Precision_k=\frac{TP_k}{TP_k+FP_k},\qquad MacroPrecision=\frac{1}{K}\sum_{k=1}^{K}Precision_k.
$$

**3. Recall / sensitivity per class and macro recall**

$$
Recall_k=\frac{TP_k}{TP_k+FN_k},\qquad MacroRecall=\frac{1}{K}\sum_{k=1}^{K}Recall_k.
$$

**4. F1 per class and macro F1**

$$
F1_k=\frac{2\,Precision_k\,Recall_k}{Precision_k+Recall_k},\qquad MacroF1=\frac{1}{K}\sum_{k=1}^{K}F1_k.
$$

**5. Specificity per class and macro specificity**

$$
Specificity_k=\frac{TN_k}{TN_k+FP_k},\qquad MacroSpecificity=\frac{1}{K}\sum_{k=1}^{K}Specificity_k.
$$

**6. Multiclass Matthews correlation coefficient (MCC)**

Let $c=\sum_kC_{kk}$, $s=N$, $p_k=\sum_iC_{ik}$ be predicted count for class $k$, and $t_k=\sum_jC_{kj}$ be true count for class $k$. Then

$$
MCC=\frac{cs-\sum_k p_k t_k}{\sqrt{(s^2-\sum_kp_k^2)(s^2-\sum_kt_k^2)}}.
$$

MCC ranges from -1 (total disagreement) through 0 (no correlation) to +1 (perfect predictions), when the denominator is defined.

**7. ROC curve and macro ROC-AUC**

At threshold $q$, treat class $k$ as positive and compute

$$
TPR_k(q)=\frac{TP_k(q)}{TP_k(q)+FN_k(q)},\qquad
FPR_k(q)=\frac{FP_k(q)}{FP_k(q)+TN_k(q)}.
$$

The ROC curve plots $TPR_k$ against $FPR_k$ as the probability threshold changes. The area and macro average are

$$
AUC_k=\int_0^1 TPR_k(FPR)\,dFPR,\qquad MacroAUC=\frac{1}{K}\sum_{k=1}^{K}AUC_k.
$$

The implementation approximates this area with trapezoids over a finite threshold grid. Metric functions guard against zero denominators; for a real-data report, document the chosen zero-division convention and include class-wise scores and sample counts.

## 9. Raspberry Pi installation and operation

### Prepare the Pi

1. Install Raspberry Pi OS and enable I²C. Enable/configure I²S/audio capture if using the INMP441 with the chosen kernel/device overlay.
2. Install Python and system packages for I²C, ALSA capture, GPIO, Pillow, and Adafruit drivers. The exact board/OS configuration must match the installed sensor breakout boards.
3. Copy `pi-agent/` to the Pi, create a virtual environment, and install `pi-agent/requirements.txt`.
4. Create a root-readable service environment file (example path `/etc/cieq-ai.env`) with `CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api`, `DEVICE_API_KEY`, room/device IDs, actual bus addresses, GPIO pins, relay polarity, sample interval, and calibration values. Do not commit or share this file.
5. Configure the hardware with all relay outputs disconnected from high-voltage/high-current loads. Verify each sensor, validate readings, then test each output with a safe low-voltage indicator before connecting rated loads.
6. Install/adapt `pi-agent/cieq-agent.service.example`, enable the systemd unit, and inspect logs with `journalctl -u cieq-agent -f`.

The agent samples every 10 seconds by default and uses a 5-minute empty-room grace period. Set those values only after testing sensor update behavior and safe occupancy policy. The local model file is `pi-agent/model.json`.

## 10. Deployment instructions and live-status notes

### Flutter web build / Firebase Hosting

The Flutter web build command used for release is:

```bash
cd app/mobile
flutter pub get
flutter build web --release \\
  --dart-define=CIEQ_API_BASE_URL=https://cieq-ai-backend.vercel.app/api
cd ../..
firebase deploy --only hosting --project cieq-ai-smart-classroom
```

`firebase.json` serves `app/mobile/build/web` and rewrites routes to `index.html`. The GitHub Actions workflow currently builds the web bundle and uploads it as an artifact; it does not deploy Hosting. The project owner account must authorize `firebase deploy` in Firebase CLI/Cloud Shell. No private service-account key is required for a manual CLI deployment. After a successful deploy, read the actual Firebase CLI output and Firebase Console Hosting page to confirm the public URL and update README/`APP_ORIGIN` accordingly.

### Vercel backend

The Vercel project `cieq-ai-backend` is connected to the public GitHub repository with `backend/` as its root directory. Production backend URL is `https://cieq-ai-backend.vercel.app`. Required runtime values include `MONGODB_URI`, `MONGODB_DB`, `DEVICE_API_KEY`, `FIREBASE_PROJECT_ID`, and `APP_ORIGIN`. The latter values can differ by deployment setup; verify each in the Vercel project's Production environment before claiming end-to-end connectivity. Vercel SSO protection is currently enabled for Vercel URLs, so public Firebase clients may be redirected to authentication until an appropriate public custom-domain/access configuration is made. Do not weaken access policy without reviewing the project's intended audience.

### GitHub

Repository: [https://github.com/alihamdy135/cieq-ai-smart-classroom](https://github.com/alihamdy135/cieq-ai-smart-classroom). The source is public. Never add `.env.local`, MongoDB connection strings, device API keys, or service-account keys. Rotate any credential accidentally committed or exposed.

## 11. Data governance and validation plan

Before using this prototype with real classes:

1. Obtain the required school/institution approvals and tell participants what is collected. Minimize or avoid recording raw audio; the current intent is to derive a sound-level feature locally.
2. Record calibration date, sensor serial/module, location, room ID, firmware/software version, units, and missing/stale-sample flags with each measurement campaign.
3. Establish label criteria before training. Define Good / Moderate / Poor using referenced indoor-environment thresholds and/or an approved occupant-comfort protocol. Do not invent labels from the same model's output.
4. Collect repeated rooms and days, and split by room/session/date into train, validation, and locked test partitions. Do not split adjacent rows randomly when they come from the same temporal run.
5. Tune only on train/validation. Use the test set once for the final locked evaluation. Report the seven metrics above, per-class precision/recall/F1, confusion matrix, ROC-AUC, class counts, confidence intervals where possible, and calibration/limitations.
6. Compare against simple rule-based and majority-class baselines. Keep a model version and data/schema version; deploy the model to the Pi/API only after reviewing failure cases and control safety.
7. Monitor sensor drift and class distribution. Provide a safe fallback and a clear way to disable cloud control commands.

## 12. Known limitations and next steps

- The current 90.7% accuracy belongs to generated scenario data and is not real classroom performance.
- The listed app charts and API artifacts visualize existing simulated results; they do not constitute an external validation study.
- Public benchmark data is only a candidate source and was not downloaded/used in these results. Its feature/label definitions differ from the CIEQ-AI hardware schema.
- MQ-135 raw ADC is not ppm or CO₂; INMP441 RMS dBFS is not calibrated dBA; PIR movement is not person count.
- Four-corner sound-source localization requires additional synchronized microphones and a validated method. The current implementation only issues an all-corner warning.
- Relay-only actuation is binary, despite UI percentage controls. Smooth dimming and speed control require appropriate drivers.
- The Firebase Hosting deployment URL is not yet confirmed because the current CLI account does not have the project's required access. MongoDB telemetry is not live until the Atlas URI and device key are configured and verified in Vercel.

Recommended order: finish Firebase CLI deployment under an authorized project account; enable public/client access according to policy; configure MongoDB and secret values; connect and calibrate sensors; validate Pi telemetry; then collect real labelled room/session data and retrain.
# Current implementation note

This document contains earlier project design and prototype details. It is not a current deployment record, and its legacy `/api/telemetry`, `/api/predict`, and `/api/control` route descriptions are no longer implemented. Use the current state and limits in [docs/system/SYSTEM_IMPLEMENTATION.md](system/SYSTEM_IMPLEMENTATION.md), [docs/system/API.md](system/API.md), and [docs/system/INTEGRATION_REPORT.md](system/INTEGRATION_REPORT.md) for implementation decisions.

