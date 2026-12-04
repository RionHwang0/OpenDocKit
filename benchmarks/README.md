# Benchmark: OpenDocKit and six other document converters

OpenDocKit and [MarkItDown](https://github.com/microsoft/markitdown), [Kreuzberg](https://kreuzberg.dev), [Unstructured](https://github.com/Unstructured-IO/unstructured), [Docling](https://github.com/docling-project/docling), [kordoc](https://github.com/chrisryugj/kordoc) and [DocVortex](https://github.com/myhloli/DocVortex) were given the same files on the same machine. This page
reports what came out, including the places where OpenDocKit is not the best choice.

> **Read this first.** OpenDocKit's maintainers wrote this benchmark, so treat it as you would any vendor's. Sections 1
> and 2 use documents and checks we made. Sections 3 and 4 use a PDF benchmark we did not make, and sections 5 and 6 use
> other projects' test files. Section 3 ends with a round of documents drawn by a public random number after every tool was released. A program does the scoring and the results are saved in [`results/`](results/).
> Everything needed to rerun it on a free GitHub runner is in this folder. If a check is unfair to a tool, or a tool
> was set up badly, please open an issue and we will fix the benchmark.

## Summary

- **Formats.** OpenDocKit reads 26 of the 31 formats tested (31 with a vision model for images
  and scans). That is the most of the seven. Without a model it does not read PDF (scanned, no text layer), Image (.png), Image (.jpg), Image (multi-page .tiff), Image (.heic): it has no OCR of its own.
- **Structure.** Of 49 yes/no checks such as "is the merged cell still attached to its row", OpenDocKit passes
  49 and the next tool, Docling, passes 37. The checks are ours; section 2 says how to read that.
- **The other formats, on the same documents.** The 200 documents of a PDF benchmark we did not write, written as
  DOCX, ODT, RTF, HTML and EPUB and scored against its references: OpenDocKit is at 0.95 or above in all five. Every other tool reads none of one format or falls under 0.95 in one.
- **PDF, on a public benchmark we did not write.** On the 200 PDFs of
  [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench): kordoc 0.965, DocVortex 0.907, Docling 0.892, OpenDocKit 0.891, Unstructured 0.697, Kreuzberg 0.689, MarkItDown 0.589.
  OpenDocKit is fourth of the seven. kordoc and Docling run models: kordoc needed 850 s and
  Docling 1,402 s for the 200 files, OpenDocKit 35 s and DocVortex 30 s. Where
  OpenDocKit loses is tables (0.831 against 0.981, 0.925 and 0.921). The documents
  and their answers are public: kordoc and DocVortex were developed with them at hand, and OpenDocKit keeps them as a
  regression gate (section 3).
- **PDF, on documents nobody could prepare for.** 321 tagged office PDFs of the public web, drawn by a
  public random number after every tool was released, with answers from the documents' own tags and every tool
  given the file without them. On the 303 every tool gave text for: kordoc 0.806, Docling 0.804, OpenDocKit 0.804, DocVortex 0.787, Kreuzberg 0.689, Unstructured 0.664, MarkItDown 0.646.
  Behind OpenDocKit by more than chance: DocVortex, Kreuzberg, Unstructured and MarkItDown; not told apart from it by this sample: kordoc and Docling. Of the 621 documents of the round's two draws, OpenDocKit returned text for every one; no text came from DocVortex for 47, Docling for 27, Unstructured for 3 and kordoc for 1. Section 3 has the rules, the limits and the other tables.
- **Korean documents.** OpenDocKit and kordoc read HWP and HWPX; the other five do not.
- **Speed.** Kreuzberg is in a class of its own (7 s for 743 real files). OpenDocKit takes
  212 s, of which 121 s goes to 200 legacy `.doc` and `.ppt` files, read through LibreOffice;
  MarkItDown 141 s, DocVortex 372 s, kordoc 384 s, Unstructured 478 s and Docling 2,604 s on a machine without a GPU.
- **Hostile input.** On 113 fuzzer findings and attack files, MarkItDown and Unstructured went past the 6 GB cap on one file; kordoc ran into the 60-second limit on one. OpenDocKit, Kreuzberg, Docling and DocVortex got
  through all of them; OpenDocKit's largest process was 97 MB.
- **Footprint.** OpenDocKit installs 105 MB in 21 packages and downloads no model.

![The same 200 documents in five more formats](charts/formats-scored.svg)

![Structure checks passed](charts/structure-checks.svg)

![Score on the 200 PDFs of opendataloader-bench](charts/pdf-benchmark.svg)

![Seconds to convert the 200 PDFs](charts/pdf-time.svg)

![Formats read without a model or a service](charts/formats.svg)

![Installed size](charts/install-size.svg)

## What was compared

| Tool | Version | Installed as | License |
| :--- | :--- | :--- | :--- |
| [OpenDocKit](https://github.com/hyeonsang010716/OpenDocKit) | 0.4.0 | `opendockit[heic]` | MIT |
| [MarkItDown](https://github.com/microsoft/markitdown) | 0.1.9 | `markitdown[all]` | MIT |
| [Kreuzberg](https://kreuzberg.dev) | 4.10.4 | `kreuzberg[all]` | MIT |
| [Unstructured](https://github.com/Unstructured-IO/unstructured) | 0.27.38 | `unstructured[all-docs]` | Apache-2.0 |
| [Docling](https://github.com/docling-project/docling) | 2.154.0 | `docling` + `docling-slim[format-opendocument,format-office,format-email]` | MIT |
| [kordoc](https://github.com/chrisryugj/kordoc) | 4.25.33 | `npm install kordoc` | MIT |
| [DocVortex](https://github.com/myhloli/DocVortex) | 0.8.0 | `docvortex` | MIT |

Each Python tool was installed in its own virtual environment with the extras its documentation lists for full
document support, and kordoc with `npm install` (see [`setup_tools.sh`](setup_tools.sh)). Each was called through its
default entry point with default options (see [`adapters.py`](adapters.py) and
[`worker_kordoc.mjs`](worker_kordoc.mjs)). No tool was given an API key or a remote model. The system packages that
Unstructured and Kreuzberg use for OCR and legacy formats (Tesseract with English and Korean data, LibreOffice,
pandoc, Poppler, libmagic) were installed for everyone.

Machine: GitHub-hosted runner, AMD EPYC 9V74 80-Core Processor, 4 cores, 16 GB RAM, no GPU, Linux-7.0.0-1020-azure-x86_64-with-glibc2.43. Run from commit `d148ff8`;
OpenDocKit was built from the commit above (0.4.0 plus what has been merged since).

## 1. Which formats does each tool read?

One representative file per format. ✅ means the output contains every piece of text we looked for; 🟡 some of it;
❌ none, an error, or an empty result. The documents are in [`cases/`](cases/) and the expected strings in
[`probes.py`](probes.py).

| Format | OpenDocKit | … + vision model | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Office** |  |  |  |  |  |  |  |  |
| Word (.docx) | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| PowerPoint (.pptx) | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Excel (.xlsx) | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Excel 97-2003 (.xls) | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Excel 2003 XML | ✅ |  | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| Word 97-2003 (.doc) | ✅ |  | ❌ | ✅ | ✅ | ✅ | ❌ | ✅ |
| PowerPoint 97-2003 (.ppt) | ✅ |  | ❌ | ✅ | ✅ | ✅ | ❌ | ✅ |
| Rich Text (.rtf) | ✅ |  | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| OpenDocument Text (.odt) | ✅ |  | ❌ | ✅ | ✅ | ✅ | ❌ | ✅ |
| OpenDocument Spreadsheet (.ods) | ✅ |  | ❌ | ✅ | ❌ | ✅ | ❌ | ✅ |
| OpenDocument Presentation (.odp) | ✅ |  | ❌ | ❌ | ❌ | ✅ | ❌ | ✅ |
| **Korean office** |  |  |  |  |  |  |  |  |
| Hangul (.hwp) | ✅ |  | ❌ | ❌ | ❌ | ❌ | ✅ | ❌ |
| Hangul (.hwpx) | ✅ |  | ❌ | ❌ | ❌ | ❌ | ✅ | ❌ |
| CSV in CP949 | ✅ |  | ✅ | ✅ | ❌ | 🟡 | ❌ | 🟡 |
| Text in CP949 | ✅ |  | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ |
| **PDF** |  |  |  |  |  |  |  |  |
| PDF (text) | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| PDF (scanned, no text layer) | ❌ | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ | ❌ |
| **Web and mail** |  |  |  |  |  |  |  |  |
| HTML | ✅ |  | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| MHTML (.mht) | ✅ |  | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| Email (.eml) | ✅ |  | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| Mailbox (.mbox) | ✅ |  | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Text and data** |  |  |  |  |  |  |  |  |
| Plain text | ✅ |  | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ |
| Markdown | ✅ |  | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ |
| CSV | ✅ |  | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| Jupyter notebook | ✅ |  | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| EPUB | ✅ |  | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| **Images** |  |  |  |  |  |  |  |  |
| Image (.png) | ❌ | ✅ | ❌ | ✅ | ✅ | ✅ | ✅ | ❌ |
| Image (.jpg) | ❌ | ✅ | ❌ | ✅ | ✅ | ✅ | ✅ | ❌ |
| Image (multi-page .tiff) | ❌ | ✅ | ❌ | 🟡 | ✅ | ✅ | ✅ | ❌ |
| Image (.heic) | ❌ | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ | ❌ |
| **Mislabeled** |  |  |  |  |  |  |  |  |
| HTML table saved as .xls | ✅ |  | ✅ | ❌ | ✅ | 🟡 | ❌ | ✅ |
| **Formats read** | **26** | **31** | **19** | **22** | **24** | **22** | **11** | **16** |

Notes:

- The "… + vision model" column is OpenDocKit with `OpenAIImageDescriber`, run separately
  ([`vision_cases.py`](vision_cases.py)) and not repeated for this report: it was last run with OpenDocKit 0.2.0 + gpt-5.6-terra. It needs
  an API key and costs money, while the tools that read images here do their OCR on the machine for free. Compare
  like with like: without a model, OpenDocKit does not read images or scans.
- kordoc is a converter for Korean office documents and says so. It reads HWP, HWPX, PDF, the Office formats and
  images, and was not built for the rest of this list.
- Not tested, and supported by some of the other tools but not by OpenDocKit: audio and video, YouTube and web URLs,
  ZIP archives, Outlook `.msg`, Apple Pages/Numbers/Keynote, LaTeX, XBRL.
- A ✅ here only says the text came through. How well the structure survived is the next section.

## 2. How much of the structure survives?

49 yes/no questions about documents whose content we know exactly, because we generated them
([`make_cases.py`](make_cases.py)). Each question is a few lines of code in [`probes.py`](probes.py); matching ignores
case, whitespace, Markdown escapes and emphasis markers, and accepts both Markdown and HTML tables.

| Checks | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Word (11) | **11** | 9 | 9 | 4 | **11** | 8 | **11** |
| PowerPoint (5) | **5** | 4 | 3 | 2 | 4 | 4 | **5** |
| Excel (6) | **6** | 2 | 2 | 1 | 4 | 3 | 3 |
| PDF (6) | **6** | 2 | 3 | 1 | **6** | 4 | 5 |
| HTML (10) | **10** | 7 | 9 | 3 | 9 | 0 | **10** |
| Email (5) | **5** | **5** | 2 | 0 | 3 | 0 | 0 |
| Korean documents (5) | **5** | 1 | 1 | 0 | 0 | 3 | 0 |
| Mislabeled file (1) | **1** | **1** | 0 | **1** | 0 | 0 | **1** |
| **All (49)** | **49** | 31 | 29 | 12 | 37 | 22 | 35 |

OpenDocKit passes all 49. Read that with the note on author bias at the end of this page in mind.

These are the same 49 checks, unchanged, that were published with the report for OpenDocKit 0.1.0, which passed 43
of them. Every release since was written with the checks known, so the score says those gaps are closed. It does not
say OpenDocKit would do as well on checks somebody else wrote; section 3 is the closest this page comes to that.

<details>
<summary>Every check, every tool</summary>

| Check | Document | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Section titles are Markdown headings | `report.docx` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Bulleted list items are list items | `report.docx` | ✅ | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ |
| Numbered steps keep their numbers | `report.docx` | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ | ✅ |
| The table is a table (a row holds North, 150, 170) | `report.docx` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| The vertically merged 'Domestic' cell still applies to the South row | `report.docx` | ✅ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| The equation is written as LaTeX | `report.docx` | ✅ | ❌ | ✅ | ❌ | ✅ | ✅ | ✅ |
| The picture leaves a marker between the text before and after it | `report.docx` | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ |
| A hyperlink keeps its address | `rich-text.docx` | ✅ | ✅ | ✅ | ❌ | ✅ | ✅ | ✅ |
| Bold text stays bold | `rich-text.docx` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| Italic text stays italic | `rich-text.docx` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| Page header and footer text is kept out of the body | `rich-text.docx` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| Each slide title is a heading | `deck.pptx` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| A second-level bullet is visibly nested under its parent | `deck.pptx` | ✅ | ❌ | ✅ | ❌ | ✅ | ✅ | ✅ |
| Speaker notes are included | `deck.pptx` | ✅ | ✅ | ❌ | ❌ | ❌ | ✅ | ✅ |
| The slide table is a table | `deck.pptx` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| The native chart becomes its numbers (Week 4: 8100 and 1650 in one row) | `deck.pptx` | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ | ✅ |
| Cell values come out as a table | `sales.xlsx` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| The second table on the sheet is its own table, with its own header row | `sales.xlsx` | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| Percentages read as Excel shows them (46.4%) | `sales.xlsx` | ✅ | ❌ | ❌ | ❌ | ✅ | ❌ | ❌ |
| Dates read as dates, without a spurious time | `sales.xlsx` | ✅ | ❌ | ❌ | ❌ | ✅ | ✅ | ❌ |
| The second sheet is included and named | `sales.xlsx` | ✅ | ✅ | ✅ | ❌ | ❌ | ✅ | ✅ |
| A hidden sheet is left out | `sales.xlsx` | ✅ | ❌ | ❌ | ❌ | ✅ | ❌ | ✅ |
| Headings are detected from the layout | `service-report.pdf` | ✅ | ❌ | ✅ | ❌ | ✅ | ❌ | ✅ |
| The ruled table is a table with all five columns in a row | `service-report.pdf` | ✅ | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ |
| The table without borders is still a table | `service-report.pdf` | ✅ | ✅ | ❌ | ❌ | ✅ | ✅ | ❌ |
| The header repeated on every page is not repeated in the output | `service-report.pdf` | ✅ | ❌ | ✅ | ❌ | ✅ | ✅ | ✅ |
| Page-number lines are removed | `service-report.pdf` | ✅ | ❌ | ✅ | ❌ | ✅ | ❌ | ✅ |
| Two-column pages are read down the left column, then the right | `service-report.pdf` | ✅ | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ |
| Navigation, script and footer boilerplate is dropped | `article.html` | ✅ | ❌ | ✅ | ✅ | ✅ | ❌ | ✅ |
| Hidden elements are dropped | `article.html` | ✅ | ❌ | ✅ | ❌ | ✅ | ❌ | ✅ |
| A two-row header with rowspan/colspan still labels the columns | `article.html` | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| The nested list keeps its nesting | `article.html` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| The code block is fenced | `article.html` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| MathML is written as LaTeX | `article.html` | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| A hyperlink keeps its address | `rich-text.html` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| Bold text stays bold | `rich-text.html` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| Italic text stays italic | `rich-text.html` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ✅ |
| An image's alt text is kept | `rich-text.html` | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ |
| Subject, sender and recipient are kept | `meeting.eml` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| The body is read once (not the HTML and the plain-text copy) | `meeting.eml` | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| The table in the HTML body is a table | `meeting.eml` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| The meeting invitation's place and time are readable | `meeting.eml` | ✅ | ✅ | ❌ | ❌ | ✅ | ❌ | ❌ |
| Both mails of the mailbox are read, in order | `mailbox.mbox` | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| The HWP table is a table | `table.hwp` | ✅ | ❌ | ❌ | ❌ | ❌ | ✅ | ❌ |
| The HWPX table is a table | `score-table.hwpx` | ✅ | ❌ | ❌ | ❌ | ❌ | ✅ | ❌ |
| Multi-level numbering is kept (3.1., 가.) | `numbered-outline.hwpx` | ✅ | ❌ | ❌ | ❌ | ❌ | ✅ | ❌ |
| A CP949 CSV is decoded and its rows are a table | `branch-sales-cp949.csv` | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| Title lines above the header row do not become the header | `branch-sales-cp949.csv` | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| An HTML table named .xls is read as the table it is | `html-table-named.xls` | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ | ✅ |

</details>

Some checks encode an opinion about what is right for LLM input rather than a fact about the document: dropping
navigation and hidden elements, leaving hidden sheets out, removing running headers and page numbers, and showing a
cell the way Excel displays it (`46.4%`) instead of its stored value (`0.464459`). A tool that deliberately does the
opposite fails those checks by design, not by mistake.

## 3. A PDF benchmark we did not write

[opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench) is 200 PDFs, mostly English
reports and papers, each with a hand-checked Markdown reference. It scores reading order (NID), tables (TEDS,
42 documents have one) and headings (MHS, 107 documents), and averages the three. We ran all seven
tools on those PDFs in this run and scored every output with the same program
([`score_pdfbench.py`](score_pdfbench.py), which calls OpenDocKit's scorer in [`evals/`](../evals/README.md); that
scorer was checked against the per-document scores the benchmark itself publishes).

| 200 PDFs | kordoc | DocVortex | Docling | OpenDocKit | Unstructured | Kreuzberg | MarkItDown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Overall** | **0.965** | 0.907 | 0.892 | 0.891 | 0.697 | 0.689 | 0.589 |
| Reading order (NID) | **0.964** | 0.914 | 0.906 | 0.920 | 0.883 | 0.850 | 0.844 |
| Tables (TEDS) | **0.981** | 0.921 | 0.925 | 0.831 | 0.000 | 0.018 | 0.273 |
| Headings (MHS) | **0.953** | 0.886 | 0.830 | 0.837 | 0.427 | 0.479 | 0.000 |
| Words kept | **0.972** | 0.932 | 0.925 | 0.951 | 0.944 | 0.920 | 0.904 |
| Time for the 200 files, seconds | 850 | 30 | 1,402 | 35 | 56 | **4** | 50 |
| Peak memory, MB | 1,242 | 167 | 3,029 | 220 | 2,129 | **79** | 309 |
| Ran a model on these files | yes | no | yes | no | no | no | no |

- DocVortex did not return text for every file.
- **kordoc is the best of the seven here, and by a clear margin.** DocVortex, Docling and OpenDocKit follow
  within 0.016 of one another, OpenDocKit fourth. kordoc and Docling read a page with models as well as
  with rules; DocVortex and OpenDocKit have only rules. OpenDocKit's weakest row is tables.
- **The price of a model is time and memory.** kordoc took 24 times as long as OpenDocKit and Docling
  40 times, on a machine without a GPU; OpenDocKit's largest process was 220 MB.
- **Three of these scores are not blind tests.** kordoc's
  [changelog](https://github.com/chrisryugj/kordoc/blob/main/docs/benchmarks.md) tracks these 200 documents one by
  one. DocVortex's repository keeps at least 85 of them as test files, with the note that their expected results
  come from the look of the pages and not from the benchmark's answers
  ([`tests/unittest/pdfs/flash_review_20261003`](https://github.com/myhloli/DocVortex/tree/main/tests/unittest/pdfs/flash_review_20261003),
  [`tests/fixtures/benchmark_native_manifest.json`](https://github.com/myhloli/DocVortex/blob/main/tests/fixtures/benchmark_native_manifest.json)).
  OpenDocKit keeps the 200 as a regression gate (no change may lower a mean,
  [`evals/README.md`](../evals/README.md)). All three are likely to score higher here than on PDFs none of them has
  seen; the round at the end of this section is that test.
- **Half of them OpenDocKit only runs.** Since November 2026 its rules are written on 100 of the
  documents and the other 100 are scored but never read
  ([`evals/pdf_benchmark_holdout.txt`](../evals/pdf_benchmark_holdout.txt); before that, all 200 were open). On that
  half OpenDocKit scores 0.858, Docling 0.871, DocVortex 0.890 and kordoc 0.965; on the open
  half 0.924, 0.913, 0.924 and 0.965. The half is held out from OpenDocKit only: the other
  tools' authors had all 200.
- The benchmark is English: it says little about Korean PDFs, which is what kordoc is built for.
- The benchmark's own leaderboard lists engines we did not run (OpenDataLoader, Marker, MinerU and others). Their
  published figures are in its README; the scores here are from this run only, with each tool's current version.
- OpenDocKit ran with page markers and image placeholders switched off, as in its own scorecard: they are marks it
  adds, not text of the document ([`adapters.py`](adapters.py)).

### A round nobody could prepare for

The 200 PDFs of section 3 and their answers are public, and a converter can be developed against them until it scores
well there. So we drew documents that did not exist as a test set when any of these tools was released:
round 6,698,100 of the drand beacon, named in [`ROUNDS.md`](ROUNDS.md) before the beacon reached it. The number orders 8,410,703 PDFs of the public web (Common Crawl, 2021, as kept by
Digital Corpora); nobody chose it and nobody chose the documents ([`fresh_draw.py`](fresh_draw.py)). The round is a
run of its own on a runner of the same kind, from commit `0eb1ec6`.

The answers are not ours either. 2,049,985 of those PDFs were exported with tags by Word, Excel, PowerPoint, Publisher,
Acrobat PDFMaker or LibreOffice, with 1 to 30 pages and at most 3 MB: the file itself says which lines the author made
headings and which cells form a table. The draw takes them in the order the number gives, passes over a document
whose reference fails a check, and goes on until it has 200 documents, 100 with a table and 100 with headings:
321 documents.
Poppler's `pdfinfo` (version 26.01.0) reads those tags into a reference ([`fresh_truth.py`](fresh_truth.py)), no converter takes part, and a
reference is used only when checks that look at no converter's output pass. Every tool was then given the PDF with the
tags and the outline taken out ([`fresh_strip.py`](fresh_strip.py)) and scored exactly as in section 3. 119
of them have a table and 100 have headings. In brackets: the range the mean stays in when the documents are
drawn again from the same sample 2,000 times (95%).

| 321 documents | kordoc | OpenDocKit | Docling | DocVortex | Kreuzberg | Unstructured | MarkItDown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Overall | 0.803 (0.780–0.826) | 0.800 (0.777–0.823) | 0.787 (0.763–0.811) | 0.753 (0.725–0.781) | 0.685 (0.655–0.716) | 0.660 (0.630–0.690) | 0.646 (0.617–0.675) |
| Reading order (NID) | 0.916 (0.901–0.929) | 0.923 (0.909–0.937) | 0.902 (0.883–0.919) | 0.879 (0.853–0.901) | 0.907 (0.891–0.922) | 0.891 (0.872–0.909) | 0.890 (0.873–0.906) |
| Tables (TEDS) | 0.632 (0.561–0.702) | 0.572 (0.497–0.646) | 0.567 (0.497–0.642) | 0.522 (0.439–0.604) | 0.011 (0.001–0.026) | 0.000 (0.000–0.000) | 0.126 (0.093–0.161) |
| Headings (MHS) | 0.434 (0.374–0.496) | 0.439 (0.382–0.496) | 0.474 (0.416–0.532) | 0.415 (0.358–0.474) | 0.326 (0.275–0.383) | 0.233 (0.196–0.274) | 0.001 (0.000–0.004) |
| Documents it gave no text for | 0 | 0 | 5 | 13 | 0 | 0 | 0 |
| … stopped at the 300-second limit | 0 | 0 | 3 | 0 | 0 | 0 | 0 |
| … refused with an error | 0 | 0 | 0 | 13 | 0 | 0 | 0 |
| Seconds for all of them | 96 | 406 | 14,729 | 359 | 37 | 349 | 364 |

A document a tool gave no text for counts as an empty text above. On the documents every tool gave text for:

| 303 documents every tool gave text for | kordoc | OpenDocKit | Docling | DocVortex | Kreuzberg | Unstructured | MarkItDown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Overall | 0.806 (0.783–0.830) | 0.804 (0.781–0.827) | 0.804 (0.783–0.826) | 0.787 (0.764–0.811) | 0.689 (0.659–0.719) | 0.664 (0.633–0.694) | 0.646 (0.618–0.676) |
| Reading order (NID) | 0.922 (0.908–0.935) | 0.929 (0.916–0.941) | 0.921 (0.909–0.934) | 0.917 (0.905–0.930) | 0.913 (0.897–0.928) | 0.897 (0.879–0.914) | 0.895 (0.879–0.911) |
| Tables (TEDS) | 0.636 (0.563–0.704) | 0.580 (0.504–0.657) | 0.588 (0.515–0.660) | 0.553 (0.472–0.630) | 0.011 (0.001–0.028) | 0.000 (0.000–0.000) | 0.123 (0.087–0.159) |
| Headings (MHS) | 0.435 (0.374–0.498) | 0.439 (0.381–0.499) | 0.487 (0.428–0.547) | 0.421 (0.362–0.480) | 0.330 (0.275–0.388) | 0.237 (0.197–0.280) | 0.001 (0.000–0.004) |

| Difference to OpenDocKit, same documents | kordoc | Docling | DocVortex | Kreuzberg | Unstructured | MarkItDown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Overall | +0.003 (-0.016 to +0.021) | +0.000 (-0.014 to +0.014) | **-0.017 (-0.031 to -0.001)** | **-0.115 (-0.141 to -0.091)** | **-0.140 (-0.166 to -0.116)** | **-0.157 (-0.181 to -0.135)** |
| Reading order (NID) | -0.007 (-0.015 to +0.001) | -0.007 (-0.017 to +0.002) | **-0.012 (-0.020 to -0.004)** | **-0.015 (-0.030 to -0.001)** | **-0.032 (-0.047 to -0.018)** | **-0.034 (-0.046 to -0.021)** |
| Tables (TEDS) | +0.056 (-0.028 to +0.138) | +0.008 (-0.049 to +0.067) | -0.028 (-0.097 to +0.042) | **-0.569 (-0.644 to -0.490)** | **-0.580 (-0.655 to -0.500)** | **-0.458 (-0.531 to -0.383)** |
| Headings (MHS) | -0.005 (-0.052 to +0.042) | **+0.047 (+0.001 to +0.099)** | -0.018 (-0.063 to +0.026) | **-0.109 (-0.168 to -0.053)** | **-0.202 (-0.252 to -0.153)** | **-0.438 (-0.496 to -0.379)** |

A difference in bold is one whose range does not include zero; the others may be chance. These are 24 comparisons
read one by one, and a range that ends within 0.005 of zero can fall on either side when the resampling is done again:
read a bold figure at such an edge as "probably".

**Words.** A second draw takes PDFs of any kind (1 to 50 pages, at most 8 MB, with a text layer) and asks how many of the words `pdftotext` reads on the pages are in
each tool's output:

| 300 PDFs of any kind | kordoc | OpenDocKit | MarkItDown | Unstructured | Kreuzberg | Docling | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Words of the page in the output | 0.953 (0.940–0.965) | 0.952 (0.937–0.965) | 0.950 (0.932–0.966) | 0.937 (0.916–0.957) | 0.918 (0.900–0.934) | 0.852 (0.818–0.883) | 0.821 (0.785–0.856) |
| The same, on the 250 every tool gave text for | 0.962 (0.952–0.971) | 0.965 (0.955–0.974) | 0.967 (0.955–0.978) | 0.969 (0.955–0.980) | 0.927 (0.910–0.942) | 0.934 (0.915–0.951) | 0.927 (0.908–0.944) |
| Documents it gave no text for | 1 | 0 | 0 | 3 | 0 | 22 | 34 |
| … stopped at the 300-second limit | 0 | 0 | 0 | 3 | 0 | 22 | 0 |
| … refused with an error | 1 | 0 | 0 | 0 | 0 | 0 | 33 |
| Seconds for all of them | 259 | 740 | 449 | 2,550 | 55 | 22,027 | 496 |

**The same tools on the public set and on the fresh round:**

|  | kordoc | DocVortex | Docling | OpenDocKit | Unstructured | Kreuzberg | MarkItDown |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| The 200 public PDFs (section 3) | 0.965 | 0.907 | 0.892 | 0.891 | 0.697 | 0.689 | 0.589 |
| Rank there | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| The fresh round (303 documents every tool gave text for) | 0.806 | 0.787 | 0.804 | 0.804 | 0.664 | 0.689 | 0.646 |
| Rank here | 1 | 4 | 2 | 3 | 6 | 5 | 7 |
| Against OpenDocKit on the public PDFs | +0.074 | +0.016 | +0.000 | · | -0.195 | -0.202 | -0.303 |
| Against OpenDocKit on the fresh round | +0.003 | -0.017 | +0.000 | · | -0.140 | -0.115 | -0.157 |

![The public PDF benchmark and a round nobody could prepare for](charts/fresh-round.svg)

The last two rows are what the round is for. A lead that comes from having had the public documents has no reason to
hold on documents nobody had. The two sets are also different kinds of document: the public one has more ruled and
hard tables, where a model helps, and the round is office documents. A lead that shrinks is therefore not proof that a
tool was fitted, and a lead that holds is not proof that it was not; the round says who reads unseen office PDFs
best, and only that. [`ROUNDS.md`](ROUNDS.md) has the rules and says plainly what a round cannot show: the references
are the author's styles, not the look of the page; there are no scans and few merged cells; and OpenDocKit's
maintainers wrote it.

## 4. The same documents in five more formats

The references of that benchmark are Markdown, so the same 200 documents can be written in other formats and scored
against the same right answer. pandoc wrote each reference as a DOCX, an HTML page and an EPUB, and LibreOffice saved
the DOCX as ODT and RTF ([`evals/make_twins.py`](../evals/make_twins.py)). Each tool read all of them, and each output
was scored as in section 3 ([`score_twins.py`](score_twins.py)).

| Score against the reference | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| DOCX (200 files) | 0.992 | 0.992 | 0.990 | **0.996** | 0.990 | 0.990 | 0.989 |
| ODT (200 files) | 0.992 | reads none | 0.988 | **0.996** | 0.990 | reads none | 0.950 |
| RTF (200 files) | **0.992** | 0.168 | 0.741 | 0.740 | 0.988 | reads none | 0.950 |
| HTML (200 files) | 0.990 | **0.992** | 0.888 | **0.992** | 0.909 | reads none | 0.953 |
| EPUB (200 files) | 0.992 | 0.938 | **0.993** | 0.992 | 0.963 | reads none | 0.933 |
| **Formats at 0.95 or above, of 5** | **5** | 2 | 3 | 4 | 4 | 1 | 4 |

- OpenDocKit is at 0.95 or above in all five. OpenDocKit's lowest is 0.990.
- "reads none" means the tool returned text for none of the 200 files of that format.
- What the low scores are, from the saved outputs of this run: MarkItDown returns an RTF file as its source, control
  words and all; Kreuzberg and Unstructured read the text and tables of the RTF files and write none of their
  headings; Kreuzberg opens each HTML page with the metadata of its head, the title as a heading among it. We did
  not look into the others.
- These are clean documents written by a program: headings carry heading styles and tables are tables. A score near 1
  says a reader loses nothing the format states. It does not say how a reader copes with a document a person
  made, where a heading is often only a bold line; section 5 looks at real files.
- OpenDocKit keeps these twins as a regression gate, as it does the PDFs of section 3
  ([`evals/README.md`](../evals/README.md)), so its scores here are not a blind test either.

<details>
<summary>OpenDocKit, measure by measure</summary>

| OpenDocKit | Reading order (NID) | Tables (TEDS) | Headings (MHS) | Words kept |
| :--- | :---: | :---: | :---: | :---: |
| DOCX | 0.991 | 0.967 | 0.995 | 1.000 |
| ODT | 0.991 | 0.967 | 0.997 | 1.000 |
| RTF | 0.991 | 0.967 | 0.995 | 1.000 |
| HTML | 0.988 | 0.967 | 0.997 | 0.998 |
| EPUB | 0.991 | 0.967 | 0.997 | 1.000 |

</details>

### The same documents as new PDFs

LibreOffice saved each of those DOCX files as a PDF twice: as it does by default, with a structure tree that states
the headings and tables (a tagged PDF, as Word writes too), and without one, so that a reader has only the page.
They are new PDFs of the same 200 documents, with the same answers, and none of the PDFs of section 3.

| New PDFs of the 200 documents | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| The same PDFs without tags: overall | **0.931** | 0.676 | 0.868 | 0.782 | 0.916 | **0.931** | 0.850 |
| Saved with tags (LibreOffice's default): overall | **0.979** | 0.676 | 0.870 | 0.782 | 0.916 | 0.931 | 0.969 |
| The same PDFs without tags: reading order | 0.962 | 0.959 | 0.950 | 0.949 | **0.967** | 0.966 | 0.953 |
| Saved with tags (LibreOffice's default): reading order | **0.980** | 0.959 | 0.948 | 0.949 | 0.967 | 0.966 | 0.953 |
| The same PDFs without tags: tables | **0.474** | 0.358 | 0.014 | 0.000 | 0.437 | 0.455 | 0.050 |
| Saved with tags (LibreOffice's default): tables | 0.907 | 0.358 | 0.014 | 0.000 | 0.437 | 0.455 | **0.927** |
| The same PDFs without tags: headings | **0.982** | 0.000 | 0.924 | 0.561 | 0.927 | 0.971 | 0.806 |
| Saved with tags (LibreOffice's default): headings | **0.986** | 0.000 | 0.936 | 0.561 | 0.927 | 0.971 | 0.983 |

- Table scores, on the PDFs of section 3 and then on these PDFs without tags: kordoc 0.981 → 0.455, Docling 0.925 → 0.437, DocVortex 0.921 → 0.050, OpenDocKit 0.831 → 0.474, MarkItDown 0.273 → 0.358, Kreuzberg 0.018 → 0.014, Unstructured 0.000 → 0.000. pandoc writes these tables
  without rules, and with no rule and no tag a table is found from the alignment of its text alone.
- A reader that uses the tags gets the tables back from them: OpenDocKit and DocVortex did.
  OpenDocKit reads the structure tree where the page agrees with it. MarkItDown, Unstructured, Docling and kordoc scored the same with tags and without.
- OpenDocKit keeps both sets of PDFs as a regression gate too ([`evals/README.md`](../evals/README.md)), and has
  looked at the untagged ones while working on tables. No other tool here was made with them in view.

## 5. Real files from other projects

743 documents taken from the test suites of Apache POI, pdfplumber, hwplib and hwpxlib
([`corpus.py`](corpus.py) picks up to 100 per format at even intervals). Nobody here wrote or chose these files for a
particular tool. We do not know their correct output, so this section counts what happened, and then counts words.

| Returned text | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| DOCX (100) | 87 | 85 | 86 | 85 | 88 | **90** | 86 |
| PPTX (84) | **83** | **83** | 81 | 62 | 72 | 70 | 71 |
| XLSX (100) | 92 | 97 | 88 | 88 | 89 | **99** | 89 |
| XLS (100) | 91 | **99** | 86 | 84 | 87 | 97 | 88 |
| PDF (66) | **63** | 62 | 61 | **63** | 56 | 59 | 48 |
| HWP (44) | 29 | 0 | 0 | 0 | 0 | **41** | 0 |
| HWPX (49) | **40** | 0 | 0 | 0 | 0 | 38 | 0 |
| DOC (100) | 93 | 0 | 79 | 89 | **94** | 1 | 85 |
| PPT (100) | **90** | 0 | 77 | 82 | 82 | 0 | 83 |
| **All (743)** | **668** | **426** | **558** | **553** | **568** | **495** | **550** |

| Of the same files | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Error (refused or failed) | 21 | 303 | 76 | 116 | 112 | 210 | 137 |
| No text returned | 54 | 14 | 109 | 74 | 55 | 36 | 55 |
| Timed out (120 s) | 0 | 0 | 0 | 0 | 8 | 2 | 1 |
| Crashed the process | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- "Returned text" means the result was not empty, nothing more. Many of these test files are blank pages, pictures or
  shapes, so "no text" is often the right answer: of the 93 Hangul files OpenDocKit returned text for
  69, and the rest state no text in their own records. kordoc returns a short placeholder for some of the same
  files, which this table counts as text. The word counts below are the fairer comparison.
- OpenDocKit reads legacy `.doc` and `.ppt` by handing them to LibreOffice where a machine has it, as this one does:
  183 of 200 returned text. Without LibreOffice it reads them with its own readers, which were not
  measured here.
- Kreuzberg accepts `.hwp` files but returned no text for any of them.

### How many words of the source are in the output?

A DOCX, PPTX, XLSX or HWPX states its text in its own XML, and an HWP 5 file in its paragraph records. For every file
of the corpus that a tool returned text for, we looked up each word of the source in that tool's output
([`recall_corpus.py`](recall_corpus.py)). Nobody has to know the right Markdown for this.

| Words missing | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| DOCX (97 files) | 319 of 84,464 | 104 of 84,452 | 123 of 84,455 | 228 of 84,454 | 171 of 84,454 | 13 of 84,476 | 161 of 83,665 |
| PPTX (83 files) | 163 of 23,464 | 141 of 23,464 | 1,417 of 23,454 | 1,369 of 23,458 | 1,545 of 23,459 | 426 of 23,460 | 162 of 23,462 |
| XLSX (99 files) | 47 of 28,339 | 294 of 28,185 | 1 of 28,322 | 0 of 28,185 | 46 of 28,185 | 0 of 28,343 | 46 of 28,339 |
| HWPX (49 files) | 40 of 32,166 | reads none | reads none | reads none | reads none | 915 of 32,166 | reads none |
| HWP (43 files) | 35 of 297,600 | reads none | reads none | reads none | reads none | 43 of 297,606 | reads none |

A word left out on purpose counts exactly like a word that was lost, so the number needs the place beside it:

<details>
<summary>Where the missing words sit</summary>

| Format | Tool | Files it returned text for | Where the missing words sit in the source |
| :--- | :--- | :--- | :--- |
| DOCX | OpenDocKit | 87 | `document sdtContent/p/r/t` 134, `document tc/p/r/t` 85, `footer ftr/p/r/t` 37, `header hdr/p/r/t` 32, `header tc/p/r/t` 10, `footer tc/p/r/t` 7, `header sdt/sdtContent/r/t` 5, `document p/hyperlink/r/t` 4 |
| DOCX | MarkItDown | 85 | `footer ftr/p/r/t` 37, `header hdr/p/r/t` 32, `header tc/p/r/t` 10, `footer tc/p/r/t` 7, `header sdt/sdtContent/r/t` 5, `comments comment/p/r/t` 5, `document p/hyperlink/r/t` 2, `document txbxContent/p/r/t` 2 |
| DOCX | Kreuzberg | 86 | `footer ftr/p/r/t` 37, `header hdr/p/r/t` 32, `footnotes footnote/p/r/t` 14, `header tc/p/r/t` 10, `footer tc/p/r/t` 7, `header sdt/sdtContent/r/t` 5, `document p/hyperlink/r/t` 5, `comments comment/p/r/t` 5 |
| DOCX | Unstructured | 85 | `document sdtContent/p/r/t` 141, `footnotes footnote/p/r/t` 58, `document sdt/sdtContent/r/t` 6, `document txbxContent/p/r/t` 6, `comments comment/p/r/t` 5, `document tc/p/r/t` 3, `footer txbxContent/p/r/t` 2, `endnotes endnote/p/r/t` 2 |
| DOCX | Docling | 87 | `footnotes footnote/p/r/t` 58, `footer ftr/p/r/t` 37, `header hdr/p/r/t` 32, `header tc/p/r/t` 10, `footer tc/p/r/t` 7, `header sdt/sdtContent/r/t` 5, `comments comment/p/r/t` 5, `document body/p/r/t` 5 |
| DOCX | kordoc | 90 | `comments comment/p/r/t` 5, `footer sdtContent/p/r/t` 2, `document p/hyperlink/r/t` 2, `footer ftr/p/r/t` 1, `footer tc/p/r/t` 1, `footer p/fldSimple/r/t` 1, `footnotes footnote/p/r/t` 1 |
| DOCX | DocVortex | 86 | `footnotes footnote/p/r/t` 58, `footer ftr/p/r/t` 37, `header hdr/p/r/t` 32, `header tc/p/r/t` 10, `header sdt/sdtContent/r/t` 5, `comments comment/p/r/t` 5, `document p/hyperlink/r/t` 4, `footer tc/p/r/t` 2 |
| PPTX | OpenDocKit | 83 | `notesSlide txBody/p/r/t` 97, `notesSlide txBody/p/fld/t` 47, `slide txBody/p/r/t` 19 |
| PPTX | MarkItDown | 83 | `notesSlide txBody/p/r/t` 94, `notesSlide txBody/p/fld/t` 47 |
| PPTX | Kreuzberg | 81 | `notesSlide txBody/p/r/t` 1,248, `notesSlide txBody/p/fld/t` 117, `slide txBody/p/fld/t` 52 |
| PPTX | Unstructured | 62 | `notesSlide txBody/p/r/t` 1,271, `notesSlide txBody/p/fld/t` 98 |
| PPTX | Docling | 72 | `notesSlide txBody/p/r/t` 1,270, `notesSlide txBody/p/fld/t` 131, `slide txBody/p/r/t` 89, `slide txBody/p/fld/t` 55 |
| PPTX | kordoc | 70 | `notesSlide txBody/p/r/t` 164, `notesSlide txBody/p/fld/t` 117, `slide txBody/p/r/t` 88, `slide txBody/p/fld/t` 57 |
| PPTX | DocVortex | 71 | `notesSlide txBody/p/r/t` 82, `notesSlide txBody/p/fld/t` 80 |
| XLSX | OpenDocKit | 92 | `Sheet c[t=s]` 45, `sheet c[t=inlineStr]` 1, `sheet c[t=s]` 1 |
| XLSX | MarkItDown | 97 | `sheet c[t=s]` 294 |
| XLSX | Kreuzberg | 88 | `sheet c[t=inlineStr]` 1 |
| XLSX | Docling | 88 | `Sheet c[t=s]` 45, `sheet c[t=s]` 1 |
| XLSX | DocVortex | 89 | `Sheet c[t=s]` 45, `sheet c[t=s]` 1 |
| HWPX | OpenDocKit | 40 | `section subList/p/run/t` 36, `section sec/p/run/t` 4 |
| HWPX | kordoc | 38 | `section subList/p/run/t` 905, `section sec/p/run/t` 10 |
| HWP | OpenDocKit | 28 | `Section body` 35 |
| HWP | kordoc | 40 | `Section body` 35, `Section tcmt` 4, `Section secd` 2, `Section eqed` 2 |

</details>

- OpenDocKit's missing words are almost all left out by design: placeholder prompts ("click here to enter text",
  `sdtContent` in DOCX, and one template each in HWP and HWPX), page headers and footers in DOCX
  (`include_headers_footers` brings them back), a hidden sheet in XLSX (`include_hidden_sheets`), and the date and
  footer placeholders of notes pages in PPTX. One DOCX is a measuring artefact: its `ﬁ` ligatures are written as two
  letters, and the count takes `identified` for a different word.
- We have not gone through the other tools' missing words one by one. The places say most of it: speaker notes in
  PPTX, footnotes, headers and footers in DOCX, and text inside table cells and boxes (`subList`) in HWPX.

### Time

| Time to convert, seconds | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DOCX | 4.8 | 39.9 | 0.8 | 31.3 | 30.1 | 4.1 | 25.8 |
| PPTX | 2.7 | 3.2 | 0.3 | 6.6 | 12.8 | 2.3 | 8.1 |
| XLSX | 7.0 | 16.4 | 0.4 | 9.3 | 11.1 | 1.7 | 16.3 |
| XLS | 5.6 | 32.0 | 0.5 | 9.0 | 76.9 | 2.6 | 40.4 |
| PDF | 67.5 | 43.4 | 4.3 | 64.7 | 2,174.7 | 369.0 | 75.3 |
| HWP | 1.5 | 0.4 | 0.1 | 0.1 | 0.1 | 2.1 | 0.4 |
| HWPX | 2.1 | 0.4 | 0.0 | 0.0 | 0.1 | 1.6 | 0.1 |
| DOC | 61.9 | 4.1 | 0.3 | 152.4 | 225.3 | 0.2 | 54.4 |
| PPT | 58.9 | 0.9 | 0.2 | 204.6 | 72.6 | 0.2 | 151.1 |
| **All, seconds** | 212 | 141 | **7** | 478 | 2,604 | 384 | 372 |
| Median PDF, seconds | 0.20 | 0.12 | 0.02 | 0.21 | 16.74 | 0.15 | 0.14 |

Three workers per tool ran in parallel on the 4-core machine; times are the sum over files of the time inside the
conversion call. Docling, Unstructured and kordoc run layout or OCR models, which is why they are slow on a machine
without a GPU and why they can read scans that OpenDocKit, without a model, cannot.

## 6. Hostile input

The 113 files those same projects keep as fuzzer findings and proof-of-concept attacks (ClusterFuzz test
cases, XML bombs, deeply nested tables). Each file ran in a fresh process with a 60-second limit and a 6 GB memory cap.

| 113 hostile files | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Returned text | 23 | 12 | 15 | 22 | 28 | 21 | 15 |
| Refused with an error | 86 | 94 | 91 | 85 | 77 | 82 | 94 |
| No text returned | 4 | 6 | 7 | 5 | 8 | 9 | 4 |
| Timed out (60 s) | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| Crashed the process | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Stopped above 6 GB of memory | 0 | 1 | 0 | 1 | 0 | 0 | 0 |
| Slowest single file, seconds | 1.2 | 21.4 | 0.2 | 29.2 | 11.9 | 60.3 | 0.9 |
| Peak memory on a single file, MB | 97 | 6,000 | 58 | 6,000 | 1,631 | 401 | 155 |

The clear difference is `poc-shared-strings.xlsx`, an Excel file whose shared-string table expands enormously: it
pushed MarkItDown and Unstructured past the 6 GB cap. OpenDocKit bounds what it unpacks; its slowest file took 1.2 s
and its largest process was 97 MB. This is a small sample. It shows the absence of obvious problems,
not robustness in general.

## 7. Footprint

|  | OpenDocKit | MarkItDown | Kreuzberg | Unstructured | Docling | kordoc | DocVortex |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Installed size, MB | **105** | 337 | 5,792 | 6,763 | 6,000 | 670 | 259 |
| Packages installed | 21 | 48 | 46 | 158 | 128 | 138 | 43 |
| Runs models on your machine | no | no | OCR (Tesseract) | layout and OCR | layout, tables and OCR | OCR (ONNX) | no |
| System packages it uses | LibreOffice, optional, for `.doc` / `.ppt` | none | Tesseract | libmagic, Poppler, Tesseract, LibreOffice, pandoc | LibreOffice for legacy Office files | none | none |
| Runtime | Python | Python | Rust core, Python package | Python | Python | Node.js | Rust core, Python package |

Sizes were measured on the runner after installing each tool as above, with every extra the comparison uses; a tool
installed without its extras is smaller. A model that is downloaded on first use is not in those sizes; after this
run the caches held Docling 1,373 MB, Hugging Face 823 MB, kordoc 18 MB.

## Which one should you use?

- **Many formats through one function, on a server that takes uploads from strangers, with no GPU** → OpenDocKit.
- **Korean office documents (HWP, HWPX)** → OpenDocKit or kordoc. kordoc if you work in Node.js, need OCR on the
  machine, or want to write HWPX as well as read it; OpenDocKit if you work in Python or the same pipeline also takes
  the other formats.
- **Scanned PDFs and images, without calling a service** → kordoc or Docling. They run models on the machine;
  OpenDocKit needs a vision-model API for scans.
- **PDFs like those of the public benchmark, with ruled and hard tables** → kordoc scores highest there; DocVortex is
  second, without a model and as fast as OpenDocKit. On the fresh round of office PDFs neither is ahead of OpenDocKit.
- **Sheer throughput** → Kreuzberg.
- **Audio, video, web URLs, archives, Outlook `.msg`** → MarkItDown or Unstructured; OpenDocKit does not read them.

## Run it yourself

On GitHub: fork the repository, open **Actions → Benchmark → Run workflow**. It takes about an hour on a free runner
and uploads the raw results as an artifact.

Locally, on an x86-64 Linux machine (the ML-based tools crash under Docker on Apple silicon):

```bash
docker build -t opendockit-bench benchmarks
sh benchmarks/fetch_corpus.sh /tmp/corpus
docker run --rm -v "$PWD/benchmarks":/bench -v /tmp/corpus:/corpus:ro opendockit-bench sh run_all.sh
python benchmarks/make_report.py && python benchmarks/charts.py
```

The container holds the six Python tools. kordoc needs Node.js 20 or newer and the PDF benchmark needs its documents
(`sh evals/fetch_corpus.sh <dir>`, then `PDFBENCH=<dir>/opendataloader-bench`); the workflow sets up both.

| File | What it does |
| --- | --- |
| [`setup_tools.sh`](setup_tools.sh) | Installs the seven tools, pinned, each in its own environment, and measures their size |
| [`adapters.py`](adapters.py), [`worker_kordoc.mjs`](worker_kordoc.mjs) | The one function per tool that the benchmark calls |
| [`make_cases.py`](make_cases.py), [`make_legacy_cases.sh`](make_legacy_cases.sh) | Build the documents in [`cases/`](cases/) |
| [`probes.py`](probes.py) | The expected text per format and the structure checks |
| [`corpus.py`](corpus.py), [`fetch_corpus.sh`](fetch_corpus.sh) | Select and download the public test files, at fixed revisions |
| [`harness.py`](harness.py), [`worker.py`](worker.py) | Run each tool in worker processes with time and memory limits |
| [`score_pdfbench.py`](score_pdfbench.py), [`score_twins.py`](score_twins.py), [`score_pairs.py`](score_pairs.py), [`recall_corpus.py`](recall_corpus.py) | Score the PDF benchmark, the format twins and the Korean pairs, and count the missing words |
| [`fresh_draw.py`](fresh_draw.py), [`fresh_truth.py`](fresh_truth.py), [`fresh_strip.py`](fresh_strip.py), [`score_fresh.py`](score_fresh.py), [`ROUNDS.md`](ROUNDS.md) | Draw a fresh round by a public random number, write its references from the documents' tags, take the tags out, score it; the rules and every round |
| [`report.py`](report.py), [`make_report.py`](make_report.py), [`charts.py`](charts.py) | Score the saved outputs, write this page and the charts |
| [`results/`](results/) | Raw results: per-file outcomes, timings, scores, and each tool's output for every case |

## Limits of this benchmark

- **Author bias.** We chose the documents and wrote the checks of sections 1 and 2, and a maintainer of another tool
  would have picked different ones. OpenDocKit was developed with all of them in view, which no other tool here was.
- **Small and synthetic.** The documents of sections 1 and 2 are 31 files we generated. They are realistic but
  not real, and several tools were not built for the Korean formats that make up part of the set.
- **Defaults only.** Each tool ran with default options. Docling, Unstructured, kordoc and DocVortex in particular have settings
  (OCR engines, table modes, a GPU) that change both quality and speed.
- **One kind of machine, no GPU.** Timings come from one run on a shared 4-core runner (the fresh round from a second
  one); treat differences under 2× as noise.
  The suite of section 4 was run a second time on another runner and gave the same scores. With a GPU the model-based tools are faster.
- **Little Korean.** The PDF benchmark is English, and the Hangul files of section 5 are small library samples, not
  the long official documents people actually convert.
- **A snapshot.** The other tools are pinned to what was current on 2026-11-30 (DocVortex: 2026-12-03). All seven projects move quickly.
