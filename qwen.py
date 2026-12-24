"""Optional CPU-only, two-token-choice classifier for one pinned local Qwen3 model.

Never parses a user-specified model architecture or executes model code. Checkpoint
bytes are pinned, prompts contain integers only and the only output is a pair of
logits per line. Dependencies are needed solely for offline measurement.
"""
from __future__ import annotations

from hashlib import sha256
import json
import mmap
from pathlib import Path
import time

from agents import Line

MODEL = "mlx-community/Qwen3-8B-4bit"
REVISION = "545dc4251c05440727734bcd94334791f6ab0192"
PIN = "f2d29621aab300336ad645567ff38c42aac755513006ef4e8a579cf7ef5256d8"
VOCAB_SHA256 = "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"
PROMPT = ("<|im_start|>user\nCheck one invoice. Answer clear only if the billed quantity "
          "does not exceed the order AND does not exceed received minus returned. "
          "Otherwise answer hold. Use one word.\nOrdered {0}, billed {1}, "
          "received {2}, returned {3}.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")


def _check(f, pin):
    digest = sha256()
    for block in iter(lambda: f.read(1024 * 1024), b""):
        digest.update(block)
    if digest.hexdigest() != pin:
        raise ValueError("Wrong local checkpoint version")
    f.seek(0)


def _forward(np, data, ids, lengths, choices):
    """Groupwise affine int4 weights, bf16 scale and bias, fp32 accumulation."""
    size = int.from_bytes(data[:8], "little")
    meta = json.loads(data[8:8+size])
    batch, length = ids.shape

    def tensor(key, rows=slice(None)):
        info = meta[key]
        kind = info["dtype"]
        dtype = {"BF16": "<u2", "U32": "<u4"}[kind]
        x = np.ndarray(info["shape"], dtype=dtype, buffer=data,
                       offset=8+size+info["data_offsets"][0])[rows]
        if kind == "BF16":
            return (x.astype(np.uint32) << 16).view(np.float32)
        return x

    def weight(key, rows=slice(None)):
        packed = tensor(key+".weight", rows)
        scales = tensor(key+".scales", rows)[..., None]
        biases = tensor(key+".biases", rows)[..., None]
        # Eight nibbles per u32 in increasing significance, 64 values per group.
        q = np.empty((*packed.shape, 8), dtype=np.float32)
        for shift in range(8):
            q[..., shift] = (packed >> (4 * shift)) & 15
        q = q.reshape(*packed.shape[:-1], -1, 64)
        q *= scales
        q += biases
        return q.reshape(*packed.shape[:-1], -1)

    def rms(x, key):
        return x * (1 / np.sqrt(np.mean(x*x, axis=-1, keepdims=True) + 1e-6)) * tensor(key+".weight")

    # Right padding cannot affect earlier outputs under the causal mask.
    positions = np.arange(length, dtype=np.float32)
    angles = positions[:, None] * (1e6 ** (-np.arange(64, dtype=np.float32) / 64))
    cos, sin = np.cos(angles), np.sin(angles)
    mask = np.triu(np.full((length, length), -np.inf, dtype=np.float32), 1)

    def rotary(x):
        left, right = np.split(x, 2, axis=-1)
        return np.concatenate((left*cos - right*sin, right*cos + left*sin), axis=-1)

    def project(x, key):
        return (x.reshape(-1, x.shape[-1]) @ weight(key).T).reshape(batch, length, -1)

    x = weight("model.embed_tokens", ids)
    for index in range(36):
        prefix = f"model.layers.{index}."
        att = prefix+"self_attn."
        h = rms(x, prefix+"input_layernorm")

        def heads(label):
            y = project(h, att+label+"_proj").reshape(batch, length, -1, 128)
            return y.transpose(0, 2, 1, 3)

        q = rotary(rms(heads("q"), att+"q_norm"))
        k = rotary(rms(heads("k"), att+"k_norm"))
        v = heads("v")
        logits = (q.reshape(batch, 8, 4, length, 128) @ k[:, :, None].swapaxes(-1, -2)) / 128**0.5
        logits += mask
        p = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
        p /= np.sum(p, axis=-1, keepdims=True)
        out = (p @ v[:, :, None]).reshape(batch, 32, length, 128).transpose(0, 2, 1, 3)
        x += project(out.reshape(batch, length, -1), att+"o_proj")
        h = rms(x, prefix+"post_attention_layernorm")
        gate = project(h, prefix+"mlp.gate_proj")
        gate /= 1 + np.exp(np.clip(-gate, -80, 80))
        x += project(gate * project(h, prefix+"mlp.up_proj"), prefix+"mlp.down_proj")
    last = rms(x[np.arange(batch), lengths-1], "model.norm")
    scores = last @ weight("lm_head", choices).T
    if not np.all(np.isfinite(scores)):
        raise ValueError("Non-finite model output")
    return scores


def infer(folder: Path, lines: list[Line]):
    import numpy as np
    import tokenizers

    if not 1 <= len(lines) <= 32 or any(None in x.fields() for x in lines):
        raise ValueError("Expected 1–32 complete synthetic lines")
    start = time.perf_counter()
    with (folder/"tokenizer.json").open("rb") as f:
        _check(f, VOCAB_SHA256)
        encoder = tokenizers.Tokenizer.from_str(f.read().decode("utf8"))
    choices = [encoder.encode(word).ids for word in ("clear", "hold")]
    if choices != [[7422], [6282]]:
        raise ValueError("Unexpected vocabulary")
    prompts = [encoder.encode(PROMPT.format(*line.fields())).ids for line in lines]
    lengths = np.array(list(map(len, prompts)))
    ids = np.zeros((len(lines), max(lengths)), dtype=np.int64)
    for i, row in enumerate(prompts):
        ids[i, :len(row)] = row
    with (folder/"model.safetensors").open("rb") as f:
        _check(f, PIN)
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            scores = _forward(np, data, ids, lengths, np.array([7422, 6282]))
    return {"model": MODEL, "revision": REVISION, "sha256": PIN,
            "prompt_sha256": sha256(PROMPT.encode()).hexdigest(),
            "backend": "NumPy CPU / fp32 / two allowed next tokens",
            "numpy": np.__version__, "tokenizers": tokenizers.__version__,
            "elapsed_s": round(time.perf_counter()-start, 3),
            "lines": [{"input": list(line.fields()), "logits_clear_hold": list(map(float, pair)),
                       "decision": "clear" if pair[0] > pair[1] else "hold"}
                      for line, pair in zip(lines, scores)]}


if __name__ == "__main__":
    import argparse
    from fixtures import load
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model", type=Path, default=Path.home()/"Developer/models"/MODEL/REVISION)
    cli.add_argument("--suite", choices=["public", "holdout"], default="public")
    args = cli.parse_args()
    lines = [c.line for c in load(args.suite)[0]]
    print(json.dumps(infer(args.model, lines), indent=2))
