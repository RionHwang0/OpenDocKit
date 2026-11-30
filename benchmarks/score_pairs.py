"""Score what each tool wrote for Korean documents that were published as HWPX and as PDF.

    PYTHONPATH=.. python score_pairs.py <results-dir> <folder of the HWPX files>

Nobody wrote a reference Markdown for these documents, so two things are measured that need none.

Words: an HWPX states its text in its own XML. Each word read from there (`evals/recall.py::source_units`) is looked for
in what a tool wrote for the PDF of the same document. This is the same count for every tool.

Agreement: a tool that reads both formats is given its own reading of the HWPX as the reference for its reading of the
PDF, and the structure scores of the PDF benchmark say how alike the two are. Every pairing of the tools is scored,
because the reference is a reading too: a tool agrees best with itself, and the numbers must be read with that in mind.

Writes <results-dir>/pairs-scores.json.
"""

import json
from pathlib import Path
import sys

from evals.recall import compare_text, source_units
from evals.run import run


def main() -> None:
    results, originals = Path(sys.argv[1]), Path(sys.argv[2])
    sources = {}
    for path in sorted(originals.glob("*.hwpx")):
        try:
            sources[path.stem] = source_units(path)
        except Exception:  # noqa: BLE001 - a document whose own text cannot be read is no reference for anyone
            continue
    scores: dict[str, dict] = {"documents": len(sources), "words": {}, "agreement": {}}
    for report in sorted((results / "pairs-pdf").glob("*.json")):
        tool = report.stem
        replies = json.loads(report.read_text())["results"]
        entry = {"read": 0, "words": 0, "missing": 0, "joined": 0,
                 "total_seconds": round(sum(reply.get("seconds", 0.0) for reply in replies.values()), 1)}
        for name, units in sources.items():
            output = results / "pairs-pdf" / tool / f"{name}.md"
            if replies.get(name, {}).get("outcome") != "ok" or not output.exists():
                continue
            counted = compare_text(units, output.read_text(encoding="utf-8", errors="replace"))
            entry["read"] += 1
            entry["words"] += counted["words"]
            entry["missing"] += len(counted["missing"])
            entry["joined"] += len(counted["joined"])
        scores["words"][tool] = entry
        print(f"words     {tool:13}", entry, flush=True)
    readers = sorted(path.stem for path in (results / "pairs-hwpx").glob("*.json")
                     if any(reply["outcome"] == "ok" for reply in json.loads(path.read_text())["results"].values()))
    for reference in readers:
        for tool in readers:
            card = run(results / "pairs-hwpx" / reference, None, results / "pairs-pdf" / tool, None)
            scores["agreement"][f"{tool}/{reference}"] = card["means"]
            print(f"agreement {tool:11} PDF against the HWPX as {reference:11} reads it",
                  {metric: value["mean"] for metric, value in card["means"].items()}, flush=True)
    (results / "pairs-scores.json").write_text(json.dumps(scores, indent=1))


if __name__ == "__main__":
    main()
