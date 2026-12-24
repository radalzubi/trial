"""Optional independent Transformers / Torch comparison against stored CPU logits."""
from __future__ import annotations
from pathlib import Path
import json
from qwen import MODEL, REVISION, PROMPT, VOCAB_SHA256, PIN, _check


def verify(folder):
    import torch
    import transformers
    from safetensors import safe_open
    from tokenizers import Tokenizer
    from transformers.models.qwen3.configuration_qwen3 import Qwen3Config
    from transformers.models.qwen3.modeling_qwen3 import (
        Qwen3DecoderLayer, Qwen3RotaryEmbedding, Qwen3RMSNorm)

    torch.set_num_threads(4)
    torch.set_grad_enabled(False)
    for name, pin in [("tokenizer.json", VOCAB_SHA256), ("model.safetensors", PIN)]:
        with (folder/name).open("rb") as f:
            _check(f, pin)
    data = json.loads(Path(__file__).with_name("qwen-public.json").read_text())
    encoder = Tokenizer.from_file(str(folder/"tokenizer.json"))
    ids = [torch.tensor(encoder.encode(PROMPT.format(*e["input"])).ids) for e in data["lines"]]
    tokens = torch.nn.utils.rnn.pad_sequence(ids, batch_first=True)
    config = Qwen3Config(hidden_size=4096, intermediate_size=12288, num_attention_heads=32,
                         num_key_value_heads=8, num_hidden_layers=36, head_dim=128,
                         rms_norm_eps=1e-6, rope_parameters={"rope_type": "default", "rope_theta": 1e6})
    config._attn_implementation = "eager"
    with safe_open(folder/"model.safetensors", framework="pt", device="cpu") as f:
        def unpack(key, rows=slice(None)):
            raw = f.get_tensor(key+".weight").view(torch.int32)[rows]
            codes = ((raw.unsqueeze(-1) >> torch.arange(0, 32, 4, dtype=torch.int32)) & 15)
            scales = f.get_tensor(key+".scales")[rows].float()
            bias = f.get_tensor(key+".biases")[rows].float()
            return (codes.view(*scales.shape, 64)*scales[..., None]+bias[..., None]).flatten(-2)

        state = unpack("model.embed_tokens", tokens)
        length = state.size(1)
        causal = torch.full((length, length), -torch.inf).triu_(diagonal=1)[None, None]
        pos = torch.arange(length).unsqueeze(0)
        position = Qwen3RotaryEmbedding(config)(state, pos)
        for i in range(36):
            with torch.device("meta"):
                layer = Qwen3DecoderLayer(config, i)
            weights = {}
            for name in layer.state_dict():
                key = f"model.layers.{i}."+name
                weights[name] = (f.get_tensor(key).float() if "norm" in name
                                 else unpack(key.removesuffix(".weight")))
            layer.load_state_dict(weights, assign=True)
            state = layer.eval()(state, attention_mask=causal,
                                 position_ids=pos, position_embeddings=position)
            del layer, weights
        norm = Qwen3RMSNorm(4096, eps=1e-6)
        norm.weight.data = f.get_tensor("model.norm.weight").float()
        last = norm(state[range(len(ids)), [len(x)-1 for x in ids]])
        measured = last @ unpack("lm_head", [7422, 6282]).T
        reference = torch.tensor([x["logits_clear_hold"] for x in data["lines"]])
        result = {"transformers": transformers.__version__, "torch": torch.__version__,
                  "max_abs_logit_delta": float((measured-reference).abs().max()),
                  "label_agreements": int((measured.argmax(-1)==reference.argmax(-1)).sum()),
                  "n": len(ids), "logits_clear_hold": measured.tolist()}
        print(json.dumps(result, indent=2))
        if result["max_abs_logit_delta"] > .05 or result["label_agreements"] != len(ids):
            raise RuntimeError("Independent Qwen comparison failed")


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model", type=Path, default=Path.home()/"Developer/models"/MODEL/REVISION)
    verify(cli.parse_args().model)
