#!/bin/sh
# Run the suites. Needs the tools from setup_tools.sh and, for the corpus suites, the files from fetch_corpus.sh;
# the PDF benchmark suite needs the documents evals/fetch_corpus.sh downloads.
#   sh run_all.sh [all|cases|corpus|pdfbench|twins|pairs|fresh]   (CORPUS=/path/to/corpus, default /corpus; PDFBENCH=/path/to/opendataloader-bench;
#   TWINS=/path/to/the folder evals/make_twins.py wrote; PAIRS=/path/to/the folder evals/fetch_korean_pairs.py wrote;
#   FRESH=/path/to/the folder fresh_draw.py wrote)
set -e
cd "$(dirname "$0")"
venvs="${BENCH_VENVS:-/venvs}"
python="$venvs/opendockit/bin/python"
scorer="$venvs/scorer/bin/python"
corpus="${CORPUS:-/corpus}"
pdfbench="${PDFBENCH:-/corpus/opendataloader-bench}"
twins="${TWINS:-/corpus/twins}"
pairs="${PAIRS:-/corpus/korean}"
fresh="${FRESH:-/corpus/fresh}"
suite="${1:-all}"
listing() {  # folder, file to write: every file of the folder under the name it has without its ending
    $python -c "
import json, pathlib, sys
files = sorted(p for p in pathlib.Path(sys.argv[1]).iterdir() if p.is_file() and not p.name.startswith('.'))
pathlib.Path(sys.argv[2]).write_text(json.dumps([{'id': p.stem, 'path': str(p.resolve()), 'format': p.suffix[1:].upper()} for p in files], indent=1))" "$1" "$2"
}
mkdir -p results
[ -f "$venvs/install.json" ] && cp "$venvs/install.json" results/install.json
$python -c "
import json, pathlib
files = sorted(p for p in pathlib.Path('cases').iterdir() if p.is_file())
pathlib.Path('results/cases.json').write_text(json.dumps([{'id': p.name, 'path': str(p.resolve())} for p in files], indent=1))"
if [ "$suite" = all ] || [ "$suite" = cases ]; then
    $python harness.py cases results/cases.json results --workers 1 --timeout 300
fi
if [ "$suite" = all ] || [ "$suite" = corpus ]; then
    $python corpus.py "$corpus" results
    $python harness.py ordinary results/ordinary.json results --workers 3 --timeout 120
    # Words each document states in its own XML or records, looked for in what each tool wrote (evals/recall.py)
    PYTHONPATH=.. $scorer recall_corpus.py results
    $python harness.py hostile results/hostile.json results --workers 3 --timeout 60 --fresh
fi
if { [ "$suite" = all ] && [ -d "$pdfbench/pdfs" ]; } || [ "$suite" = pdfbench ]; then
    # Left out of `all` when the documents are not there (the container). The 200 PDFs of opendataloader-bench, a benchmark none of the six projects here wrote, scored against its references
    $python -c "
import json, pathlib, sys
files = sorted(pathlib.Path(sys.argv[1], 'pdfs').glob('*.pdf'))
pathlib.Path('results/pdfbench.json').write_text(json.dumps([{'id': p.stem, 'path': str(p.resolve()), 'format': 'PDF'} for p in files], indent=1))" "$pdfbench"
    $python harness.py pdfbench results/pdfbench.json results --workers 3 --timeout 300
    PYTHONPATH=.. $scorer score_pdfbench.py results "$pdfbench/ground-truth/markdown"
fi
if { [ "$suite" = all ] && [ -d "$twins/docx" ]; } || [ "$suite" = twins ]; then
    # The references of that benchmark written as DOCX, ODT, RTF, HTML and EPUB (evals/make_twins.py): one document in
    # five formats, each scored against the reference it was written from. LibreOffice also saves each DOCX as a PDF,
    # with the structure tree it writes by default and without one: new PDFs of the same documents
    for format in docx odt rtf html epub pdf pdf-untagged; do
        listing "$twins/$format" "results/twins-$format.json"
        $python harness.py "twins-$format" "results/twins-$format.json" results --workers 3 --timeout 300
    done
    PYTHONPATH=.. $scorer score_twins.py results "$pdfbench/ground-truth/markdown"
fi
if { [ "$suite" = all ] && [ -d "$pairs/pdf" ]; } || [ "$suite" = pairs ]; then
    # Korean press releases a ministry published as HWPX and as PDF (evals/fetch_korean_pairs.py): the PDF by every
    # tool, the HWPX by the tools that read it
    listing "$pairs/pdf" results/pairs-pdf.json
    listing "$pairs/hwpx" results/pairs-hwpx.json
    $python harness.py pairs-pdf results/pairs-pdf.json results --workers 3 --timeout 300
    $python harness.py pairs-hwpx results/pairs-hwpx.json results --workers 3 --timeout 120 --tools opendockit,kordoc
    PYTHONPATH=.. $scorer score_pairs.py results "$pairs/hwpx"
fi
if { [ "$suite" = all ] && [ -f "$fresh/round.json" ]; } || [ "$suite" = fresh ]; then
    # A round of documents drawn after every tool here was released (fresh_draw.py): tagged PDFs given without their
    # tags and scored against what the tags say, and PDFs of any kind scored by the words pdftotext reads in them
    listing "$fresh/structure/pdf" results/fresh-structure.json
    listing "$fresh/words/pdf" results/fresh-words.json
    $python harness.py fresh-structure results/fresh-structure.json results --workers 3 --timeout 300
    $python harness.py fresh-words results/fresh-words.json results --workers 3 --timeout 300
    cp "$fresh/round.json" results/fresh-round.json
    PYTHONPATH=.. $scorer score_fresh.py results "$fresh"
fi
# What the tools downloaded into the home folder while they were set up and run (models, mostly), by folder
$python -c "
import json, pathlib, subprocess
home = pathlib.Path.home()
folders = [p for p in [*(home / '.cache').glob('*'), home / 'nltk_data', home / '.EasyOCR', home / '.paddleocr', home / '.kordoc'] if p.is_dir()]
sizes = {str(p.relative_to(home)): int(subprocess.run(['du', '-sm', str(p)], capture_output=True, text=True).stdout.split()[0]) for p in folders}
pathlib.Path('results/caches.json').write_text(json.dumps(sizes, indent=1)); print('caches', sizes)"
$python report.py results
