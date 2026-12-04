"""Score what each tool wrote for the documents of a round (`fresh_draw.py`).

    PYTHONPATH=.. python score_fresh.py <results-dir> <round-dir>

Structure track: the scorer of the PDF benchmark suite (`evals/`), against the references written from the tags the
tools were not given: reading order (NID), tables (TEDS), headings (MHS) and their mean. Words track: of the words
`pdftotext` reads in a document, the share a tool's text holds, each word as often as the page has it; words a tool
adds (the text of a picture it read) cost nothing.

Marks a tool adds that are no text of the document - a picture written as `![](images/0.jpg)`, a comment such as
`<!-- image -->` or `<!-- Page 3 -->` - are taken out of every tool's text alike before it is scored.

A document a tool gave no text for is scored as an empty text: a refusal costs what it loses. Because that is a
choice, every figure is given twice - over all documents, and over the documents every tool gave text for - and the
number each tool gave none for is written beside them.

A round is a sample, so every mean comes with the interval that 2,000 resamplings of its documents give (95%), and
every tool with its difference to OpenDocKit on the same documents. Writes <results-dir>/fresh-scores.json.
"""

import json
from pathlib import Path
import random
import re
import sys
import tempfile

from evals.metrics import _words_of
from evals.run import run


RESAMPLINGS = 2000
METRICS = ("overall", "nid", "teds", "mhs")
_MARKS = re.compile(r"<!--.*?-->|!\[[^\]\n]*\]\([^)\n]*\)", re.DOTALL)


def cleaned(folder: Path, names: list[str], target: Path) -> set[str]:
    """Every tool's text without the marks it adds, written to `target`; the names it gave no text for."""
    target.mkdir(parents=True, exist_ok=True)
    none = set()
    for name in names:
        written = folder / f"{name}.md"
        text = _MARKS.sub("", written.read_text(encoding="utf-8", errors="replace")) if written.exists() else ""
        if not text.strip():
            none.add(name)
        (target / f"{name}.md").write_text(text, encoding="utf-8")
    return none


def interval(values: list[float], seed: str) -> dict[str, float | int | None]:
    """The mean of the values and the 95% interval of the mean over resamplings of them."""
    if not values:
        return {"mean": None, "low": None, "high": None, "documents": 0}
    generator = random.Random(seed)
    count = len(values)
    means = sorted(sum(generator.choices(values, k=count)) / count for _ in range(RESAMPLINGS))
    return {"mean": sum(values) / count, "low": means[int(RESAMPLINGS * 0.025)], "high": means[int(RESAMPLINGS * 0.975) - 1], "documents": count}


def summary(per_tool: dict[str, dict[str, dict[str, float | None]]], none: dict[str, set[str]], metrics: tuple[str, ...], seed: str) -> dict:
    out: dict = {}
    ours = per_tool.get("opendockit", {})
    unread = set().union(*none.values()) if none else set()
    for tool, documents in per_tool.items():
        out[tool] = {"means": {}, "means_read_by_all": {}, "against_opendockit": {}, "against_opendockit_read_by_all": {},
                     "no_text": sorted(none.get(tool, ())), "documents": documents}
        for label, left_out in (("", set()), ("_read_by_all", unread)):
            for metric in metrics:
                scored = {name: scores[metric] for name, scores in documents.items() if scores.get(metric) is not None and name not in left_out}
                out[tool]["means" + label][metric] = interval(list(scored.values()), f"{seed}/{metric}")
                if tool != "opendockit":
                    both = [value - ours[name][metric] for name, value in scored.items() if ours.get(name, {}).get(metric) is not None]
                    out[tool]["against_opendockit" + label][metric] = interval(both, f"{seed}/{metric}/difference")
    return out


def main() -> None:
    results, drawn = Path(sys.argv[1]), Path(sys.argv[2])
    record = json.loads((drawn / "round.json").read_text(encoding="utf-8"))
    seed = record["seed"]
    scores: dict = {"round": {key: value for key, value in record.items() if key not in ("structure", "words")}}
    with tempfile.TemporaryDirectory() as scratch:
        for track in ("structure", "words"):
            references = drawn / track / "reference"
            names = sorted(path.stem for path in references.glob("*.md"))
            per_tool: dict = {}
            none: dict = {}
            for folder in sorted(path for path in (results / f"fresh-{track}").iterdir() if path.is_dir()):
                clean = Path(scratch) / track / folder.name
                none[folder.name] = cleaned(folder, names, clean)
                if track == "structure":
                    per_tool[folder.name] = run(references, None, clean, None)["documents"]
                    continue
                per_tool[folder.name] = {}
                for name in names:
                    wanted = _words_of((references / f"{name}.md").read_text(encoding="utf-8"))
                    found = _words_of((clean / f"{name}.md").read_text(encoding="utf-8"))
                    per_tool[folder.name][name] = {"words": sum((wanted & found).values()) / sum(wanted.values()) if wanted else None}
            scores[track] = summary(per_tool, none, METRICS if track == "structure" else ("words",), seed)
            scores[track + "_read_by_all"] = len(names) - len(set().union(*none.values())) if none else len(names)
            for tool, card in scores[track].items():
                print(f"{track:10}{tool:13}", {metric: round(value["mean"], 4) for metric, value in card["means"].items() if value["mean"] is not None},
                      "no text:", len(card["no_text"]), flush=True)
    (results / "fresh-scores.json").write_text(json.dumps(scores, indent=1))


if __name__ == "__main__":
    main()
