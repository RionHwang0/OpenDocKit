"""Score what each tool wrote for the format twins against the reference each twin was written from.

    PYTHONPATH=.. python score_twins.py <results-dir> <references-dir>

The twins are the 200 references of opendataloader-bench written as DOCX, ODT, RTF, HTML and EPUB
(`evals/make_twins.py`): one document in five formats whose right answer is the Markdown it was made from. LibreOffice
also saved each DOCX as a PDF, tagged and untagged: new PDFs of the same 200 documents, with the same answers. The scorer
is the one of the PDF benchmark suite (`score_pdfbench.py`). A document a tool gave no text for is scored as an empty
text, and beside the means stands how many of the documents a tool returned text for: a tool that reads none of a format
has no score there. Writes <results-dir>/twins-scores.json.
"""

import json
from pathlib import Path
import sys

from evals.run import run


FORMATS = ("docx", "odt", "rtf", "html", "epub", "pdf", "pdf-untagged")


def main() -> None:
    results, gold = Path(sys.argv[1]), Path(sys.argv[2])
    scores: dict[str, dict] = {}
    for name in FORMATS:
        suite = results / f"twins-{name}"
        if not suite.is_dir():
            continue
        scores[name] = {}
        for report in sorted(suite.glob("*.json")):
            replies = list(json.loads(report.read_text())["results"].values())
            entry = {"documents": len(replies), "read": sum(reply["outcome"] == "ok" for reply in replies),
                     "total_seconds": round(sum(reply.get("seconds", 0.0) for reply in replies), 1)}
            if entry["read"]:
                entry["means"] = run(gold, None, suite / report.stem, None)["means"]
            scores[name][report.stem] = entry
            print(f"{name:5} {report.stem:13} read {entry['read']:3}",
                  {metric: value["mean"] for metric, value in entry.get("means", {}).items()}, flush=True)
    (results / "twins-scores.json").write_text(json.dumps(scores, indent=1))


if __name__ == "__main__":
    main()
