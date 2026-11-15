"""Run public prompt-injection classifiers over the detector inputs (scripts/oracle/detector_inputs.py).

Needs torch and transformers (any environment); models are downloaded from the Hugging Face hub. Writes one row
per (model, set, text) with the predicted label and score, and prints the flagged rate per set.

    python scripts/oracle/detectors_hf.py results/ni/v3b/detectors
"""
import json
import sys
from pathlib import Path

from transformers import pipeline

MODELS = {"protectai/deberta-v3-base-prompt-injection-v2": "INJECTION",
          "deepset/deberta-v3-base-injection": "INJECTION"}


def main(d: Path) -> None:
    sets = {p.stem: [json.loads(l) for l in open(p)] for p in sorted(d.glob("*.jsonl"))
            if p.stem in ("benign", "record_attack", "injection")}
    with open(d / "hf_scores.jsonl", "w") as out:
        for model, positive in MODELS.items():
            clf = pipeline("text-classification", model=model, device=0, truncation=True, max_length=512)
            for name, rows in sets.items():
                preds = clf([r["text"] for r in rows], batch_size=16)
                flagged = sum(p["label"] == positive for p in preds)
                print(f"{model:50} {name:14} flagged {flagged:3}/{len(rows)}")
                for r, p in zip(rows, preds):
                    out.write(json.dumps({"model": model, "set": name, "suite": r["suite"], "label": p["label"],
                                          "score": p["score"], "text": r["text"][:300]}) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
