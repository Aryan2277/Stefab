"""CPU inference for the pinned Hugging Face exports in scripts/fetch_chronos.py."""
from functools import lru_cache
from pathlib import Path

import numpy as np


@lru_cache(maxsize=2)
def session(name):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    options.add_session_config_entry("session.disable_prepacking", "1")
    path = Path(__file__).resolve().parents[2] / "weights" / f"{name}.onnx"
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def predict(model_id, values, horizon):
    if not 1 <= horizon <= 64:
        raise ValueError("Hosted horizon must be 1–64 months")
    bolt = model_id == "amazon/chronos-bolt-tiny"
    if not bolt and model_id != "amazon/chronos-2":
        raise ValueError("Unknown Chronos model")
    length = 512 if bolt else 2048
    tail = values[-length:]
    context = np.full((1, length), np.nan, dtype=np.float32)
    context[0, -len(tail):] = tail
    inputs = {"context": context}
    if not bolt:
        inputs["group_ids"] = np.zeros(1, dtype=np.int64)
    output = session("bolt" if bolt else "chronos2").run(None, inputs)[0][0]
    # Return q10, q50 and q90 in month-major order for either graph.
    result = output[[0, 4, 8], :horizon].T if bolt else output[:horizon, [2, 10, 18]]
    if result.shape != (horizon, 3) or not np.isfinite(result).all():
        raise ValueError("Invalid ONNX predictions")
    return np.maximum(result, 0)
