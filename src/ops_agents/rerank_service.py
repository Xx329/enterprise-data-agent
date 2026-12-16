"""Optional loopback-only CPU cross-encoder for prefiltered policy candidates."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import numpy as np
from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)
]


class Pairs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: Text
    texts: list[Text] = Field(min_length=1, max_length=8)
    raw_scores: bool = False


def load_model(folder):
    from onnxruntime import InferenceSession, SessionOptions
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    options = SessionOptions()
    options.intra_op_num_threads = 2
    model = InferenceSession(
        str(folder / "model_qint8_arm64.onnx"),
        options,
        providers=["CPUExecutionProvider"],
    )
    return tokenizer, model


@asynccontextmanager
async def lifespan(app):
    app.state.encoder = load_model(Path(os.environ["RERANK_DIR"]))
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.post("/rerank")
def rerank(body: Pairs, request: Request):
    tokenizer, model = request.app.state.encoder
    pairs = tokenizer.encode_batch([(body.query, text) for text in body.texts])
    attrs = {
        "input_ids": "ids",
        "attention_mask": "attention_mask",
        "token_type_ids": "type_ids",
    }
    inputs = {
        entry.name: np.asarray(
            [getattr(pair, attrs[entry.name]) for pair in pairs], dtype=np.int64
        )
        for entry in model.get_inputs()
    }
    logits = model.run(None, inputs)[0].reshape(-1)
    if len(logits) != len(pairs) or not np.isfinite(logits).all():
        raise ValueError("invalid cross-encoder logits")
    scores = logits if body.raw_scores else 1 / (1 + np.exp(-np.clip(logits, -80, 80)))
    return [{"index": i, "score": float(value)} for i, value in enumerate(scores)]
