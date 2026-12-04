# Fresh rounds: how a round is run, and every round that was

A fixed set of documents with published answers can be learned. A converter developed against it scores higher on it
than on the documents its users have, and the score stops saying which converter is better. A fresh round is drawn
after the converters were released, from 8.4 million PDFs of the public web, by a number nobody could know or choose
(`fresh_draw.py`); the references come from the documents' own tags, read by a program none of the converters ships
(`fresh_truth.py`); the converters are given the documents without those tags (`fresh_strip.py`).

OpenDocKit's maintainers wrote this, so the rules below are made to be checked by somebody who does not trust us.

## Rules

1. **A round is named before it exists.** A commit adds a row to the table below with a round number of the
   [drand](https://drand.love) beacon that the beacon has not reached yet. That commit fixes everything that decides
   the outcome: the code that draws, writes the references, strips and scores; its thresholds; the versions of the
   tools (`setup_tools.sh`). GitHub shows when the commit was pushed, and drand when the round was made.
2. **The round is drawn once, with that value** (`--seed drand:<round>`), by the workflow `benchmark.yml` on a GitHub
   runner, from that commit or a later one that changes none of those files. OpenDocKit is the code of that commit:
   it too was written before the documents were known.
3. **Every round that was named is published**, also one that failed or that we would rather not show: its row stays,
   with the run that drew it. `fresh-round.json` lists every document with its SHA-256, how many were passed over and why,
   and the versions of Poppler and pikepdf; `fresh-scores.json` holds every tool's score for every document.
4. **The documents are not ours.** The list is published, the files are fetched by anyone from Digital Corpora with
   `python fresh_draw.py <folder> --seed <hex of the round>`.
5. **After a round is published its documents are open to everybody**, to us as well. The next round is new.
   No rule of OpenDocKit is written from a round's documents before that round is published.

## What a round can and cannot say

- The references are what the author's program wrote into the tags: the styles the author used, not what the page
  looks like. A line that looks like a heading and was typed as bold text is no heading here, for any tool.
- Structure track: PDFs exported with tags by Word, Excel, PowerPoint, Publisher, Acrobat PDFMaker and LibreOffice,
  1 to 30 pages, at most 3 MB. No scans, no designed layouts. Mostly Word, mostly Latin script.
- The Microsoft programs do not write which cells are merged. A table whose rows have different numbers of cells
  cannot be trusted, and its document is passed over: the tables that are scored are mostly plain grids.
- A table of one column is written as paragraphs in the reference, which is also how OpenDocKit writes one.
- One or two tagged headings are written as paragraphs; headings and tables a tool writes in a document whose tags
  have none are not scored.
- Outlines are taken out of the files with the tags, because an office program writes them from the same headings.
  A converter that reads outlines (OpenDocKit does) gets nothing for it here.
- Words track: the reference is the text `pdftotext` reads. A converter that reads the text of pictures gets nothing
  for it, and a document without a text layer is not in the track.
- A document a tool gives no text for scores as an empty text; both means are published, with the counts.
- OpenDocKit was developed with other files of the same pool at hand (about seven thousand of 8.4 million), and
  their tags were used to study it. The documents of a round are new to it; the kind of document is not.
- The structure track goes on until it has documents with tables and with headings: its mean is the mean of that
  selection, not of the web.

## Rounds

| Round | Beacon round | Named in | Drawn by run | Result |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 6698100 (made 2026-12-04 08:47:00 UTC) | [`0f42229`](https://github.com/hyeonsang010716/OpenDocKit/commit/0f42229928f53873d85556af34f5ba08aaf36b85), pushed 08:00 UTC | [47300612114](https://github.com/hyeonsang010716/OpenDocKit/actions/runs/47300612114), from `0eb1ec6` | [section 3 of the report](README.md#a-round-nobody-could-prepare-for); [`fresh-round.json`](results/fresh-round.json), [`fresh-scores.json`](results/fresh-scores.json) |
