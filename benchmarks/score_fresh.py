"""Score what each tool wrote for the documents of a round (`fresh_draw.py`).

    PYTHONPATH=.. python score_fresh.py <results-dir> <round-dir>

Structure track: the scorer of the PDF benchmark suite (`evals/`), against the references written from the tags the
tools were not given: reading order (NID), tables (TEDS), headings (MHS) and their mean. Words track: of the words
`pdftotext` reads in a document, the share a tool's text holds, each word as often as the page has it; words a tool
adds (the text of a picture it read) cost nothing. A document a tool gave no text for is scored as an empty text: a
refusal costs what it loses.

A round is a sample, so every mean comes with the interval that 2,000 resamplings of its documents give (95%), and
every tool with its difference to OpenDocKit on the same documents. Writes <results-dir>/fresh-scores.json.
"""

import json
from pathlib import Path
import random
import sys

from evals.metrics import _words_of
from evals.run import run


RESAMPLINGS = 2000
METRICS = ("overall", "nid", "teds", "mhs")


def interval(values: list[float], seed: str) -> dict[str, float | int | None]:
    """The mean of the values and the 95% interval of the mean over resamplings of them."""
    if not values:
        return {"mean": None, "low": None, "high": None, "documents": 0}
    generator = random.Random(seed)
    count = len(values)
    means = sorted(sum(generator.choices(values, k=count)) / count for _ in range(RESAMPLINGS))
    return {"mean": sum(values) / count, "low": means[int(RESAMPLINGS * 0.025)], "high": means[int(RESAMPLINGS * 0.975) - 1], "documents": count}


def summary(per_tool: dict[str, dict[str, dict[str, float | None]]], metrics: tuple[str, ...], seed: str) -> dict:
    out: dict = {}
    ours = per_tool.get("opendockit", {})
    for tool, documents in per_tool.items():
        out[tool] = {"means": {}, "against_opendockit": {}, "documents": documents}
        for metric in metrics:
            scored = {name: scores[metric] for name, scores in documents.items() if scores.get(metric) is not None}
            out[tool]["means"][metric] = interval(list(scored.values()), f"{seed}/{metric}")
            if tool != "opendockit":
                both = [value - ours[name][metric] for name, value in scored.items() if ours.get(name, {}).get(metric) is not None]
                out[tool]["against_opendockit"][metric] = interval(both, f"{seed}/{metric}/difference")
    return out


def main() -> None:
    results, drawn = Path(sys.argv[1]), Path(sys.argv[2])
    record = json.loads((drawn / "round.json").read_text(encoding="utf-8"))
    seed = record["seed"]
    structure: dict = {}
    for folder in sorted(path for path in (results / "fresh-structure").iterdir() if path.is_dir()):
        structure[folder.name] = run(drawn / "structure" / "reference", None, folder, None)["documents"]
    kept: dict = {}
    for folder in sorted(path for path in (results / "fresh-words").iterdir() if path.is_dir()):
        kept[folder.name] = {}
        for reference in sorted((drawn / "words" / "reference").glob("*.md")):
            written = folder / reference.name
            text = written.read_text(encoding="utf-8", errors="replace") if written.exists() else ""
            wanted, found = _words_of(reference.read_text(encoding="utf-8")), _words_of(text)
            kept[folder.name][reference.stem] = {"words": sum((wanted & found).values()) / sum(wanted.values()) if wanted else None}
    scores = {"round": {key: value for key, value in record.items() if key in ("seed", "beacon", "pool", "pool_sizes")},
              "structure": summary(structure, METRICS, seed), "words": summary(kept, ("words",), seed)}
    for track in ("structure", "words"):
        for tool, card in scores[track].items():
            print(f"{track:10}{tool:13}", {metric: round(value["mean"], 4) for metric, value in card["means"].items() if value["mean"] is not None},
                  flush=True)
    (results / "fresh-scores.json").write_text(json.dumps(scores, indent=1))


if __name__ == "__main__":
    main()
