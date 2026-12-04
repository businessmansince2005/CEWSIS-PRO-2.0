# Model & Latency Evaluation (CEWSIS-PRO-2.0)

Head-to-head comparison of 1D-CNN, LSTM, and Autoencoder models across clean (20 dB) and degraded (0 dB) SNR conditions. Metrics computed on a purged, non-overlapping held-out test set.

| Model | SNR (dB) | AUPRC | Macro F1 | False Alarm Rate | Model Size (MB) | P95 Inference (ms) |
|-------|----------|-------|----------|------------------|-----------------|--------------------|
| 1D-CNN | 18 | 0.0751 | 0.0152 | 0.0909 | 1.149 | 0.133 |
| LSTM | 18 | 0.0898 | 0.0152 | 0.0909 | 0.767 | 2.102 |
| Autoencoder | 18 | 0.9046 | 0.9524 | 1.0 | 0.771 | 2.097 |
| 1D-CNN | 0 | 0.0876 | 0.0152 | 0.0909 | 1.149 | 0.136 |
| LSTM | 0 | 0.0901 | 0.0152 | 0.0909 | 0.767 | 1.967 |
| Autoencoder | 0 | 0.9071 | 0.9524 | 1.0 | 0.771 | 2.078 |

*P95 latency measured per-sample on CPU (torch.no_grad). AUPRC = Average Precision (one-vs-rest, macro). False Alarm Rate = FP / (FP + TN), macro-averaged.*