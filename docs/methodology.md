# CIEQ-AI methodology

## System flow

```mermaid
flowchart TD
  S["BME280 · BH1750 · MQ-135 · INMP441 · PIR"] --> P["Raspberry Pi 3 B+"]
  P --> M["Local Random Forest + fallback policy"]
  M --> A["Relays · LED strips · fan · buzzers"]
  P -->|"HTTPS telemetry / command polling"| N["Next.js API on Vercel"]
  N --> D["MongoDB: readings + command history"]
  F["Flutter dashboard app"] -->|"5-second polling / Firebase-auth controls"| N
  F --> C["Local cache for offline viewing"]
```

1. **Sense locally.** Raspberry Pi 3 Model B+ reads BME280 temperature / relative humidity, BH1750 illuminance, ADS1115 voltage for the MQ-135 module, PIR motion, and an INMP441 audio stream.
2. **Calibrate and validate.** Convert raw counts to volts using the ADS1115 range, calibrate the MQ-135 for the target gas, and calibrate microphone measurements against an A-weighted reference meter. Reject stale, out-of-range, or missing samples.
3. **Classify locally.** The Pi loads `pi-agent/model.json`, a compact Random Forest that uses temperature, humidity, light, calibrated sound, MQ-135 ADC value, and occupancy. The same export is used by the Vercel prediction route. The bundled model was trained on simulated scenarios only. Keep the local rule policy available if the model or network fails.
4. **Show the result locally.** The Pi writes the classification and sensor values to the I²C OLED. The Flutter app displays the same classification from telemetry.
5. **Control locally.** PIR motion extends an occupied state for a configurable empty-room grace period (default 5 minutes). Occupancy and environmental thresholds drive the fan/light relays on the Pi. The cloud is for monitoring and requested setpoints; local policy should keep working if internet access is lost.
6. **Upload readings.** Every 10 seconds the Pi posts one timestamped record to the Next.js API. The API checks `X-Device-Key`, validates ranges, and stores the record in MongoDB.
7. **Display and retain.** The Flutter app polls the API every 5 seconds, shows live values and charts, and caches the latest readings so they remain visible offline. Historical samples remain in MongoDB.
8. **Send controls.** The Flutter app signs in anonymously with Firebase Authentication. The Next.js API verifies the Firebase ID token and queues a command; the Pi polls for pending commands and applies them. Do not expose the device key in Flutter.
9. **Evaluate.** Keep train/validation/test data disjoint by room or session. Report all seven metrics, class-wise confusion matrix, ROC-AUC, learning curves, metric curves, and dataset class counts.

## Model

The classifier is a Random Forest containing \(B\) CART trees. At each node it samples a subset of features and tests candidate thresholds. For class proportions \(p_k\), the Gini impurity is

\[
G(S)=1-\sum_{k=1}^{K}p_k^2.
\]

For a candidate split into \(S_L\) and \(S_R\), the impurity reduction is

\[
\Delta G=G(S)-\frac{|S_L|}{|S|}G(S_L)-\frac{|S_R|}{|S|}G(S_R).
\]

The forest averages the leaf class probabilities:

\[
\hat p(y=k\mid x)=\frac{1}{B}\sum_{b=1}^{B}\hat p_b(y=k\mid x),
\qquad \hat y=\arg\max_k\hat p(y=k\mid x).
\]

The normalized impurity-based importance of feature \(j\) is

\[
I_j=\frac{\sum_{t=1}^{B}\sum_{s\in t:j(s)=j} n_s\,\Delta G_s}{\sum_{q=1}^{d}\sum_{t=1}^{B}\sum_{s\in t:j(s)=q} n_s\,\Delta G_s},
\]

where \(n_s\) is the number of training samples reaching split node \(s\), and \(j(s)\) is the feature used at that node.

The model input vector is \(x=[T,RH,L,N,G,O]\), where \(T\) is temperature (°C), \(RH\) is relative humidity (%), \(L\) is illuminance (lux), \(N\) is calibrated sound level, \(G\) is the calibrated MQ-135/ADC feature, and \(O\in\{0,1\}\) is the PIR-based occupied flag. A PIR is a motion/occupancy proxy; it does not reliably count people.

For ADS1115 signed counts \(C\) and full-scale range \(V_{FS}\),

\[
V_{ADC}=C\frac{V_{FS}}{32768}.
\]

At the ±4.096 V range, one count is 125 µV. The analog input pin must remain within the ADC supply range. For an MQ-135 voltage divider with load resistance \(R_L\), a basic sensor resistance estimate is

\[
R_s=R_L\left(\frac{V_C}{V_{out}}-1\right),
\]

but estimating gas concentration requires target-gas calibration; raw ADC counts are not ppm. The Pi audio capture currently starts with RMS dBFS. A calibrated dBA estimate requires A-weighting and a reference meter, so the app marks sound values with an asterisk until calibration is complete.

## Evaluation equations

For each class \(k\), treat it as one-vs-rest and compute \(TP_k, FP_k, TN_k, FN_k\). Macro averages give each class equal weight.

\[
\text{Accuracy}=\frac{\sum_k C_{kk}}{N}
\]

\[
\text{Precision}_{macro}=\frac1K\sum_k\frac{TP_k}{TP_k+FP_k},\qquad
\text{Recall}_{macro}=\frac1K\sum_k\frac{TP_k}{TP_k+FN_k}
\]

\[
F1_{macro}=\frac1K\sum_k\frac{2P_kR_k}{P_k+R_k},\qquad
\text{Specificity}_{macro}=\frac1K\sum_k\frac{TN_k}{TN_k+FP_k}
\]

For the multiclass Matthews correlation coefficient, \(C\) is the number of correct predictions, \(S=N\), \(P_k\) is the predicted count for class \(k\), and \(T_k\) is the true count:

\[
MCC=\frac{CS-\sum_kP_kT_k}{\sqrt{(S^2-\sum_kP_k^2)(S^2-\sum_kT_k^2)}}.
\]

The seventh metric is macro ROC-AUC, the mean of the three one-vs-rest areas under the ROC curve:

\[
AUC_k=\int_0^1 TPR_k(FPR)\,dFPR,\qquad AUC_{macro}=\frac1K\sum_{k=1}^{K}AUC_k.
\]

The ROC curve plots \(TPR=TP/(TP+FN)\) against \(FPR=FP/(FP+TN)\) over thresholds.

## Current development split and result

The bundled simulation has 6,000 generated samples, stratified into 4,198 train, 900 validation, and 902 test samples. Hyperparameters were selected on validation data; the test set was held out. Test accuracy is 90.7% for this simulation. This is only a software-pipeline demonstration, not validated model performance on real classrooms.

## Hardware limitations to resolve

- An MQ-135 needs warm-up and target-gas calibration. ADS1115 counts alone are not a gas concentration.
- INMP441 is a digital I²S microphone. One microphone detects level but does not localize a sound source; direction requires synchronized sensors at the four corners and a validated localization method.
- The four-channel relay switches loads on/off. Continuous fan speed and LED dimming need suitably rated MOSFET/PWM drivers and separate power supplies.
- A relay board, LED strip, and 12 V fan must not be powered from Raspberry Pi GPIO. Use isolation, common-reference wiring where appropriate, and rated external supplies.
- The materials list names one INMP441; the requirement for four-corner noise localization implies four microphones or a different direction-finding setup.
- The Pi agent sounds all four buzzers on a calibrated high-noise event when it has only one microphone. It cannot identify a direction until suitable synchronized corner microphones and localization are installed.

# Current implementation note

This methodology describes an earlier prototype and its static classifier/command path. It does not describe the current v1 API, edge safety gate, or deployment state. For current behavior and verified limits, see [docs/system/SYSTEM_IMPLEMENTATION.md](system/SYSTEM_IMPLEMENTATION.md) and [docs/system/INTEGRATION_REPORT.md](system/INTEGRATION_REPORT.md).

