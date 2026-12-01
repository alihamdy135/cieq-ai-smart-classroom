# CIEQ-AI model training results

**Data status:** synthetic scenarios generated for application and pipeline development. These are not observed classroom readings and the class labels are not student survey outcomes.

- Rows: 6000
- Split: 4198 train / 900 validation / 902 test (stratified 70/15/15)
- Algorithm: Random Forest of CART classification trees (31 trees, depth 10, leaf size 8; seed 42)
- Hyperparameters selected using the validation split; test split was held out.
- Features: temperature, relative humidity, illuminance, noise, MQ-135 ADC raw reading, PIR occupancy

## Held-out test results

| Metric | Score |
|---|---:|
| Accuracy | 0.907 |
| Macro Precision | 0.903 |
| Macro Recall | 0.889 |
| Macro F1 | 0.895 |
| Macro Specificity | 0.951 |
| Matthews Correlation | 0.851 |
| Macro Roc Auc | 0.937 |

## Limits

The model learns from simulated scenario classes. Its held-out accuracy is a software-pipeline check only; it is not evidence of real-world accuracy or health/comfort classification quality. Retrain with synchronized sensor readings and labelled classroom feedback, then evaluate on a classroom/session-held-out test set before presenting a validated score.

## Real classroom benchmark candidate

Carton, Q., Kolarik, J., & Breesch, H. (2025). *Data on occupant satisfaction with the indoor environmental quality in classrooms*. KU Leuven Research Data Repository, doi:10.48804/CZQNUU. CC BY 4.0. This published data includes classroom measurements and occupant satisfaction assessments. The raw file could not be downloaded in this environment, so it was not used in the results above.
