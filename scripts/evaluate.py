import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.extraction.extractor import extract_invoice
from backend.app.processing.pipeline import process_document


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate invoice extraction against labeled JSON sidecars.")
    parser.add_argument("--data-dir", default="data/labeled")
    parser.add_argument("--output", default="data/evaluation-report.json")
    args = parser.parse_args()
    source_dir = Path(args.data_dir)
    files = [path for path in source_dir.iterdir() if path.suffix.lower() in {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"}] if source_dir.exists() else []
    labeled_files = [path for path in files if path.with_suffix(path.suffix + ".json").exists()]
    metrics: dict[str, object] = {
        "document_count": len(files),
        "labeled_document_count": len(labeled_files),
        "processed": 0,
        "failed": 0,
        "elapsed_seconds": 0.0,
        "field_accuracy": {},
    }
    correct: dict[str, int] = {}
    compared: dict[str, int] = {}
    durations: list[float] = []
    for path in labeled_files:
        label_path = path.with_suffix(path.suffix + ".json")
        started = time.perf_counter()
        try:
            content = process_document(path, path.name)
            invoice = extract_invoice(content.text)
            prediction = invoice.model_dump(mode="json")
            expected = json.loads(label_path.read_text(encoding="utf-8"))
            for name, target in expected.items():
                if name not in prediction:
                    continue
                actual = prediction[name].get("value") if isinstance(prediction[name], dict) else prediction[name]
                compared[name] = compared.get(name, 0) + 1
                correct[name] = correct.get(name, 0) + int(_normalize(actual) == _normalize(target))
            metrics["processed"] = int(metrics["processed"]) + 1
        except Exception as exc:
            metrics["failed"] = int(metrics["failed"]) + 1
            print(f"Failed {path.name}: {exc}")
        durations.append(time.perf_counter() - started)
    total_time = sum(durations)
    metrics["elapsed_seconds"] = round(total_time, 3)
    metrics["mean_processing_seconds"] = round(total_time / len(durations), 3) if durations else 0.0
    metrics["success_rate"] = round(int(metrics["processed"]) / len(labeled_files), 4) if labeled_files else 0.0
    metrics["failure_rate"] = round(int(metrics["failed"]) / len(labeled_files), 4) if labeled_files else 0.0
    metrics["field_accuracy"] = {name: {"correct": correct[name], "total": total, "accuracy": round(correct[name] / total, 4)} for name, total in compared.items()}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


def _normalize(value: object) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().casefold().split())


if __name__ == "__main__":
    main()