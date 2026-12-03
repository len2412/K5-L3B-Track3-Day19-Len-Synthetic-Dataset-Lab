"""Generate the Lab 19 dataset with Ollama, or audit saved responses offline."""

import argparse
from collections import Counter
from collections.abc import Iterator
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from invoice_lab import InvoiceTask, LAYOUTS, reset


OLLAMA_URL = "http://127.0.0.1:11434"
MAX_TOKENS = 256
SPLITS = {"PASS": "accepted.jsonl", "FAIL": "rejected.jsonl"}


def ollama(route: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(OLLAMA_URL + route, data, {"Content-Type": "application/json"})
    opener = build_opener(ProxyHandler({}))
    with opener.open(request, timeout=180) as response:
        return json.load(response)


def record(task: InvoiceTask, attempt: int, model_seed: int, response: str) -> dict:
    verdict = task.step(response)
    return {
        "task_seed": task.seed,
        "attempt": attempt,
        "model_seed": model_seed,
        "utility": task.utility,
        "layout": task.layout,
        "invoice": task.invoice,
        "response": response,
        "verdict": verdict.status,
        "reason": verdict.reason,
    }


def trials(settings: dict) -> Iterator[tuple[InvoiceTask, int, int]]:
    start = settings["start_seed"]
    attempts = settings["attempts_per_task"]
    for seed in range(start, start + settings["tasks"]):
        task = reset(seed)
        for attempt in range(1, attempts + 1):
            yield task, attempt, seed * attempts + attempt


def summarize(settings: dict, records: list[dict]) -> dict:
    counts = Counter(row["verdict"] for row in records)
    groups = Counter((row["layout"], row["verdict"]) for row in records)
    return {
        "settings": settings,
        "generated": len(records),
        "passed": counts["PASS"],
        "failed": counts["FAIL"],
        "kept": counts["PASS"],
        "pass_rate": counts["PASS"] / len(records),
        "by_layout": {
            layout: {"passed": groups[layout, "PASS"], "failed": groups[layout, "FAIL"]}
            for layout in LAYOUTS
        },
    }


def write_dataset(directory: Path, records: list[dict], summary: dict) -> None:
    # Publish the directory only after all three files have been written.
    with TemporaryDirectory(dir=directory.parent) as staging:
        dataset = Path(staging) / "dataset"
        dataset.mkdir()
        for status, filename in SPLITS.items():
            with (dataset / filename).open("w", encoding="utf-8", newline="\n") as stream:
                for row in records:
                    if row["verdict"] == status:
                        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        (dataset / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        dataset.rename(directory)


def generate(args: argparse.Namespace) -> dict:
    if args.out.exists():
        raise ValueError(f"Choose a new output directory. Already exists: {args.out}")
    if args.tasks < 1 or args.attempts < 1 or args.start_seed < 0:
        raise ValueError("Tasks and attempts must be positive, and start seed must be nonnegative")
    if not 0 <= args.temperature <= 2:
        raise ValueError("Temperature must be between 0 and 2")

    models = ollama("/api/tags")["models"]
    model = next((item for item in models if item["name"] == args.model), None)
    if model is None:
        raise ValueError(f"Model {args.model!r} is unavailable. Install it with ollama pull {args.model}")
    settings = {
        "model": model["name"],
        "model_digest": model["digest"],
        "ollama_version": ollama("/api/version")["version"],
        "start_seed": args.start_seed,
        "tasks": args.tasks,
        "attempts_per_task": args.attempts,
        "temperature": args.temperature,
        "max_tokens": MAX_TOKENS,
        "response_format": "json",
    }

    records = []
    for task, attempt, model_seed in trials(settings):
        output = ollama("/api/generate", {
            "model": settings["model"],
            "prompt": task.prompt,
            "stream": False,
            "format": settings["response_format"],
            "options": {
                "seed": model_seed,
                "temperature": settings["temperature"],
                "num_predict": settings["max_tokens"],
            },
        })
        row = record(task, attempt, model_seed, output["response"])
        records.append(row)
        print(f"seed={task.seed} attempt={attempt} {row['verdict']}: {row['reason']}", file=sys.stderr)

    summary = summarize(settings, records)
    write_dataset(args.out, records, summary)
    return summary


def audit(directory: Path) -> dict:
    saved = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    settings = saved["settings"]
    expected = {(task.seed, attempt): (task, model_seed) for task, attempt, model_seed in trials(settings)}
    records = []
    for status, filename in SPLITS.items():
        with (directory / filename).open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                row = json.loads(line)
                key = row["task_seed"], row["attempt"]
                trial = expected.pop(key, None)
                if trial is None:
                    raise ValueError(f"Unexpected or repeated attempt {key} in {filename}:{line_number}")
                task, model_seed = trial
                checked = record(task, key[1], model_seed, row["response"])
                if row != checked or checked["verdict"] != status:
                    raise ValueError(f"Regraded record differs in {filename}:{line_number}")
                records.append(checked)
    if expected:
        raise ValueError(f"Dataset is missing {len(expected)} attempts")

    actual = summarize(settings, records)
    if actual != saved:
        raise ValueError("Recomputed statistics differ from summary.json")
    return actual


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generation = commands.add_parser("generate", help="run Ollama and save a new dataset")
    generation.add_argument("--out", type=Path, required=True)
    generation.add_argument("--model", default="gemma3:4b-it-qat")
    generation.add_argument("--tasks", type=int, default=12)
    generation.add_argument("--attempts", type=int, default=2)
    generation.add_argument("--start-seed", type=int, default=0)
    generation.add_argument("--temperature", type=float, default=0.4)
    inspection = commands.add_parser("audit", help="regrade saved responses without Ollama")
    inspection.add_argument("directory", type=Path)
    args = parser.parse_args()

    try:
        summary = generate(args) if args.command == "generate" else audit(args.directory)
    except URLError as error:
        parser.exit(1, f"Ollama request failed at {OLLAMA_URL}: {error}. Is Ollama running?\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Lab run failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
