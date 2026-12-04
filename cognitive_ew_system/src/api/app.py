"""FastAPI backend for CEWSIS web classification showcase."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_preprocessing.create_spectrograms import batch_iq_to_spectrograms
from src.data_preprocessing.load_data import (
    create_synthetic_dataset,
    load_dataset,
    partition_dataset,
)
from src.models.cnn_classifier import CNNClassifier

STATIC_DIR = Path(__file__).resolve().parent / "static"
CHECKPOINT_DIR = ROOT / "checkpoints"
SYNTHETIC_DIR = ROOT / "data" / "synthetic"

app = FastAPI(title="CEWSIS Web Classification API")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
_model: CNNClassifier | None = None
_modulations: list[str] = []
_model_loaded = False

# Production telemetry (Prometheus-compatible)
_request_count = 0
_request_latencies: list[float] = []
_anomaly_trigger_count = 0
_max_latency_samples = 1000


@app.middleware("http")
async def telemetry_middleware(request: Request, call_next):
    global _request_count, _request_latencies
    start = time.perf_counter()
    _request_count += 1
    response = await call_next(request)
    latency = time.perf_counter() - start
    _request_latencies.append(latency)
    if len(_request_latencies) > _max_latency_samples:
        _request_latencies = _request_latencies[-_max_latency_samples:]
    response.headers["X-Process-Time-ms"] = f"{latency * 1000:.3f}"
    return response


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    """Prometheus-compatible metrics endpoint."""
    latencies = sorted(_request_latencies)
    p95_idx = int(len(latencies) * 0.95) if latencies else 0
    p95_latency_ms = latencies[p95_idx] * 1000 if latencies else 0.0
    anomaly_rate = (
        _anomaly_trigger_count / _request_count if _request_count > 0 else 0.0
    )

    lines = [
        "# HELP cewsis_requests_total Total number of API requests",
        "# TYPE cewsis_requests_total counter",
        f"cewsis_requests_total {_request_count}",
        "",
        "# HELP cewsis_inference_latency_ms Inference latency in milliseconds",
        "# TYPE cewsis_inference_latency_ms gauge",
        f"cewsis_inference_latency_ms {{quantile=\"0.5\"}} {latencies[len(latencies)//2] * 1000 if latencies else 0.0:.3f}",
        f"cewsis_inference_latency_ms {{quantile=\"0.95\"}} {p95_latency_ms:.3f}",
        f"cewsis_inference_latency_ms {{quantile=\"0.99\"}} {latencies[int(len(latencies) * 0.99)] * 1000 if latencies else 0.0:.3f}",
        "",
        "# HELP cewsis_anomaly_trigger_rate Anomaly trigger rate (anomalies / total requests)",
        "# TYPE cewsis_anomaly_trigger_rate gauge",
        f"cewsis_anomaly_trigger_rate {anomaly_rate:.6f}",
        "",
        "# HELP cewsis_model_loaded Whether the model is loaded",
        "# TYPE cewsis_model_loaded gauge",
        f"cewsis_model_loaded {1 if _model_loaded else 0}",
        "",
    ]
    return PlainTextResponse("\n".join(lines), media_type="text/plain")


def _increment_anomaly() -> None:
    global _anomaly_trigger_count
    _anomaly_trigger_count += 1


class PredictRequest(BaseModel):
    filepath: str


def _ensure_demo_data() -> list[dict]:
    SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)
    if not list(SYNTHETIC_DIR.glob("*.pkl")):
        create_synthetic_dataset(str(SYNTHETIC_DIR), num_samples=50, seed=42)
    return load_dataset(str(SYNTHETIC_DIR))


def _load_model(num_classes: int) -> CNNClassifier:
    global _model, _model_loaded

    model = CNNClassifier(in_channels=1, num_classes=num_classes, dropout_rate=0.5)
    model = model.to(_device)
    _model_loaded = False

    if CHECKPOINT_DIR.exists():
        model_files = list(CHECKPOINT_DIR.glob("*.pth"))
        if model_files:
            latest = max(model_files, key=lambda p: p.stat().st_mtime)
            try:
                model.load_state_dict(torch.load(latest, map_location=_device))
                _model_loaded = True
            except Exception:
                pass

    model.eval()
    _model = model
    return model


def _prepare_model() -> tuple[CNNClassifier, dict[int, str], dict[str, int]]:
    global _modulations

    dataset = _ensure_demo_data()
    _modulations = sorted({sample["modulation"] for sample in dataset})
    mod_to_label = {mod: idx for idx, mod in enumerate(_modulations)}
    label_to_mod = {idx: mod for mod, idx in mod_to_label.items()}
    model = _load_model(len(_modulations))
    return model, label_to_mod, mod_to_label


@app.on_event("startup")
def startup() -> None:
    _prepare_model()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
@app.get("/api/health")
def health():
    if _model is None:
        _prepare_model()
    return {
        "status": "ok",
        "device": str(_device),
        "num_classes": len(_modulations),
        "model_loaded": _model_loaded,
        "modulations": _modulations,
    }


@app.post("/predict")
def predict(req: PredictRequest):
    return {
        "filepath": req.filepath,
        "prediction": None,
        "note": "Use POST /api/classify-demo for the live showcase.",
    }


@app.post("/api/classify-demo")
def classify_demo():
    model, label_to_mod, mod_to_label = _prepare_model()
    dataset = _ensure_demo_data()
    _, _, test_set = partition_dataset(dataset, train_ratio=0.6, val_ratio=0.2, seed=42)
    demo_samples = test_set[:5]

    specs = batch_iq_to_spectrograms(demo_samples, n_fft=256)
    spec_min, spec_max = specs.min(), specs.max()
    specs_norm = (specs - spec_min) / (spec_max - spec_min + 1e-8)
    specs_norm = specs_norm[:, np.newaxis, :, :]

    tensor = torch.FloatTensor(specs_norm).to(_device)
    with torch.no_grad():
        outputs = model(tensor)
        probabilities = F.softmax(outputs, dim=1)
        predicted = torch.argmax(outputs, dim=1)
        confidence = torch.max(probabilities, dim=1)[0]

    predicted_np = predicted.cpu().numpy()
    confidence_np = confidence.cpu().numpy()
    probabilities_np = probabilities.cpu().numpy()

    results = []
    correct = 0
    for i, sample in enumerate(demo_samples):
        true_label = mod_to_label[sample["modulation"]]
        pred_label = int(predicted_np[i])
        match = pred_label == true_label
        if match:
            correct += 1
        results.append(
            {
                "true_modulation": sample["modulation"],
                "predicted_modulation": label_to_mod[pred_label],
                "confidence": float(confidence_np[i]),
                "snr_db": float(sample["snr"]),
                "match": match,
            }
        )

    top_probs = []
    sorted_idx = np.argsort(probabilities_np[0])[::-1][:5]
    for idx in sorted_idx:
        top_probs.append(
            {
                "modulation": label_to_mod[int(idx)],
                "probability": float(probabilities_np[0][idx]),
            }
        )

    total = len(demo_samples)
    accuracy = (correct / total) * 100 if total else 0.0
    message = (
        "Trained model inference complete."
        if _model_loaded
        else "Architecture demo complete (untrained weights — run training for higher accuracy)."
    )

    return {
        "message": message,
        "model_loaded": _model_loaded,
        "device": str(_device),
        "accuracy_percent": accuracy,
        "correct": correct,
        "total": total,
        "results": results,
        "top_probabilities": top_probs,
    }
