#!/usr/bin/env python3
"""QLoRA fine-tune script for RattleBolt Layer 2 Verifier on RTX 3060 12 GB.

Default base model: Qwen/Qwen2.5-Coder-0.5B-Instruct (also supports Qwen/Qwen3-0.6B).
Trains on `verifier/data/train.jsonl` (1,800 domain-disjoint traces), validates on
`verifier/data/val.jsonl` (200 traces), merges LoRA weights into FP16/BF16 HF format,
and writes training metrics to `<output-dir>/train_summary.json`.

IMPORTANT on po-master: Respect the single-GPU-job rule. Pause qwen4-gsq-mtp.service
before launching GPU training and restart it after export/eval.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Train RattleBolt Layer 2 verifier via QLoRA.")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-Coder-0.5B-Instruct")
    parser.add_argument("--train-file", type=Path, default=Path("verifier/data/train.jsonl"))
    parser.add_argument("--val-file", type=Path, default=Path("verifier/data/val.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("/mnt/ai/rattlebolt-verifier/run-v0.1"))
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--grad-accum", type=int, default=4)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--max-seq-len", type=int, default=1536)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--seed", type=int, default=20261222)
    args = parser.parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        Trainer,
        TrainingArguments,
    )

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU not available; aborting training.")

    t0 = time.time()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    adapter_dir = args.output_dir / "adapter"
    merged_dir = args.output_dir / "merged_hf"

    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    def encode_row(row: dict) -> dict:
        msgs = row["messages"]
        prompt_text = tokenizer.apply_chat_template(
            msgs[:2], tokenize=False, add_generation_prompt=True
        )
        full_text = tokenizer.apply_chat_template(
            msgs, tokenize=False, add_generation_prompt=False
        )
        prompt_ids = tokenizer(prompt_text, add_special_tokens=False)["input_ids"]
        full_ids = tokenizer(
            full_text,
            add_special_tokens=False,
            truncation=True,
            max_length=args.max_seq_len,
        )["input_ids"]
        # Mask system+user prompt tokens with -100 so loss is computed strictly on assistant JSON verdict.
        mask_len = min(len(prompt_ids), len(full_ids))
        labels = [-100] * mask_len + full_ids[mask_len:]
        return {
            "input_ids": full_ids,
            "attention_mask": [1] * len(full_ids),
            "labels": labels,
        }

    train_rows = [encode_row(r) for r in load_jsonl(args.train_file)]
    val_rows = [encode_row(r) for r in load_jsonl(args.val_file)]
    train_ds = Dataset.from_list(train_rows)
    val_ds = Dataset.from_list(val_rows)

    use_bf16 = torch.cuda.is_bf16_supported()
    compute_dtype = torch.bfloat16 if use_bf16 else torch.float16

    bnb_cfg = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=compute_dtype,
    )
    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        quantization_config=bnb_cfg,
        device_map="auto",
        trust_remote_code=False,
    )
    model = prepare_model_for_kbit_training(model)
    lora_cfg = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    def collate_fn(features: list[dict]) -> dict[str, torch.Tensor]:
        max_len = max(len(f["input_ids"]) for f in features)
        pad_id = tokenizer.pad_token_id
        input_ids, attn_mask, labels = [], [], []
        for f in features:
            pad_n = max_len - len(f["input_ids"])
            input_ids.append(f["input_ids"] + [pad_id] * pad_n)
            attn_mask.append(f["attention_mask"] + [0] * pad_n)
            labels.append(f["labels"] + [-100] * pad_n)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn_mask, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }

    train_args = TrainingArguments(
        output_dir=str(args.output_dir / "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_steps=15,
        weight_decay=0.01,
        logging_steps=20,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        bf16=use_bf16,
        fp16=not use_bf16,
        seed=args.seed,
        report_to="none",
    )

    trainer = Trainer(
        model=model,
        args=train_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        data_collator=collate_fn,
    )
    train_result = trainer.train()
    eval_metrics = trainer.evaluate()

    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    # Merge adapter cleanly into full-precision FP16 weights for GGUF conversion
    del model, trainer
    torch.cuda.empty_cache()

    # Pure-PyTorch LoRA merge avoids peft/torchao dispatcher mismatches across versions.
    from safetensors.torch import load_file
    cfg = json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))
    scaling = float(cfg["lora_alpha"]) / float(cfg["r"])
    lora_sd = load_file(str(adapter_dir / "adapter_model.safetensors"))
    base = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        dtype=torch.float16,
        device_map="cpu",
        trust_remote_code=False,
    )
    pairs: dict[str, dict[str, torch.Tensor]] = {}
    for k, v in lora_sd.items():
        norm = k.removeprefix("base_model.model.")
        if ".lora_A." in norm:
            pairs.setdefault(norm.split(".lora_A.")[0], {})["A"] = v
        elif ".lora_B." in norm:
            pairs.setdefault(norm.split(".lora_B.")[0], {})["B"] = v
    sd = base.state_dict()
    with torch.no_grad():
        for prefix, ab in pairs.items():
            w_key = f"{prefix}.weight"
            delta = (ab["B"].to(torch.float32) @ ab["A"].to(torch.float32)) * scaling
            sd[w_key].copy_((sd[w_key].to(torch.float32) + delta).to(sd[w_key].dtype))
    base.save_pretrained(str(merged_dir), safe_serialization=True)
    tokenizer.save_pretrained(str(merged_dir))

    summary = {
        "base_model": args.base_model,
        "train_examples": len(train_rows),
        "val_examples": len(val_rows),
        "epochs": args.epochs,
        "elapsed_seconds": round(time.time() - t0, 1),
        "train_loss": float(train_result.training_loss),
        "eval_metrics": {k: float(v) for k, v in eval_metrics.items() if isinstance(v, (int, float))},
        "adapter_dir": str(adapter_dir),
        "merged_dir": str(merged_dir),
    }
    (args.output_dir / "train_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
