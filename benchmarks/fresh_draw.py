"""Draw the documents of a round: PDFs nobody chose, from 8.4 million of the public web, by a seed nobody knew.

    python fresh_draw.py <out-dir> --seed drand:<round> | drand | <hex> [--structure 200] [--with-tables 100] [--with-headings 100]
                         [--words 300] [--metadata <csv.gz>]

A fixed set of documents with published answers can be learned: a converter that is developed against it scores
higher on it than on the documents its users have. A round is drawn after the converters were released, so none of
them, OpenDocKit included, was written with its documents in view.

- **The pool** is CC-MAIN-2021-31-PDF-UNTRUNCATED (Digital Corpora, the SafeDocs programme): every PDF Common Crawl
  found in July and August 2021, 8.4 million files, with a table saying for each what `pdfinfo` reports.
- **The seed** is a value of the drand randomness beacon, which gives a new number every few seconds that nobody can
  choose and anyone can look up again. A round that is published names its beacon round BEFORE the beacon reaches it
  (`ROUNDS.md`, in a commit that also fixes this code, its thresholds and the versions of the tools), and is drawn
  with `--seed drand:<round>`: there is one value, so no drawing again until the documents please. `--seed drand`
  (the latest value) and a seed in hex are for trials and for drawing a round again.
- **The order** of the pool is the SHA-256 of seed, track and file name; a track takes documents in that order.
- **Structure track**: files the table calls tagged, of 1 to 30 pages, written by Word, Excel, PowerPoint, Publisher,
  Acrobat PDFMaker for Office or LibreOffice (their tags are the structure of the source document, not a guess), at
  most 3 MB. Each is taken when its tree makes a reference that can be trusted (`fresh_truth.problems`) and its tags
  come out cleanly (`fresh_strip.py`), until the track is full. Most such documents hold neither a table nor a
  heading, so the track goes on until it also has `--with-tables` documents with a table and `--with-headings` with a
  heading, taking past its size only documents that fill one of the two. No converter is run to decide.
- **Words track**: any file of 1 to 50 pages and at most 8 MB that `pdftotext` reads at least 300 letters from.

Writes `<out>/structure/pdf` (tags taken out, what the tools are given), `<out>/structure/reference`, `<out>/words/pdf`,
`<out>/words/reference` (the text `pdftotext` reads) and `<out>/round.json`: the seed, every file taken with its
SHA-256, and how many were passed over for which reason. The documents themselves belong to their authors: the list
is published, the files are not.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import heapq
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request
import zipfile

import fresh_strip
import fresh_truth


POOL = "https://digitalcorpora.s3.amazonaws.com/corpora/files/CC-MAIN-2021-31-PDF-UNTRUNCATED"
METADATA = f"{POOL}/metadata/pdfinfo-20230315.csv.gz"
BEACON = "https://api.drand.sh/public/"
OFFICE = re.compile(r"microsoft.{0,14}(word|excel|powerpoint|publisher)|^microsoft office|pdfmaker|libreoffice|openoffice")
STRUCTURE_PAGES_MAX, STRUCTURE_BYTES_MAX = 30, 3_000_000
WORDS_PAGES_MAX, WORDS_BYTES_MAX = 50, 8_000_000
CANDIDATES = 40  # names kept for every document wanted; a round that runs out of them says so
BATCH = 64  # fetched at a time, eight at once
CHUNK = 1 << 18


class _Remote:
    """A file on a server, read by ranges: one member of a 1 GB archive costs two small requests."""

    closed = False

    def __init__(self, url: str) -> None:
        self.url, self.position, self.held = url, 0, {}
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as reply:
            self.size = int(reply.headers["Content-Length"])

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.position

    def seek(self, offset: int, whence: int = 0) -> int:
        self.position = offset if whence == 0 else self.position + offset if whence == 1 else self.size + offset
        return self.position

    def read(self, count: int = -1) -> bytes:
        if count < 0:
            count = self.size - self.position
        if count == 0 or self.position >= self.size:
            return b""
        end = min(self.size, self.position + count) - 1
        for (first, last), data in self.held.items():
            if first <= self.position and end <= last:
                piece = data[self.position - first:end - first + 1]
                self.position = end + 1
                return piece
        first, last = self.position, min(self.size - 1, max(end, self.position + CHUNK - 1))
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={first}-{last}"})
        with urllib.request.urlopen(request, timeout=300) as reply:
            data = reply.read()
        if len(self.held) > 4:
            self.held.pop(next(iter(self.held)))
        self.held[(first, last)] = data
        self.position = end + 1
        return data[:end - first + 1]


def _archive(file_name: str) -> str:
    number = int(file_name[:4])
    return f"{POOL}/zipfiles/{number // 1000 * 1000:04d}-{number // 1000 * 1000 + 999:04d}/{number:04d}.zip"


def _fetch(job: tuple[str, int, Path]) -> str:
    """One file out of its archive. A file that is not there is passed over; a server that does not answer ends the
    draw, because a round that silently lacks a file is another round."""
    file_name, limit, folder = job
    target = folder / file_name
    if target.exists():
        return "fetched"
    for attempt in range(4):
        try:
            with zipfile.ZipFile(_Remote(_archive(file_name))) as archive:
                entry = archive.getinfo(file_name)
                if entry.file_size > limit:
                    return "larger than the track takes"
                part = target.with_suffix(".part")
                part.write_bytes(archive.read(entry))
                part.replace(target)
            return "fetched"
        except KeyError:
            return "not in its archive"
        except (OSError, zipfile.BadZipFile, ValueError):
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return "not fetched"


def _key(seed: str, track: str, file_name: str) -> bytes:
    return hashlib.sha256(f"{seed}/{track}/{file_name}".encode()).digest()


def candidates(metadata: Path, seed: str, structure: int, words: int) -> tuple[list[str], list[str], dict[str, int]]:
    """The first names of each track in the order of the seed, and how large each pool is."""
    pools = {"structure": [], "words": []}
    sizes = Counter()
    csv.field_size_limit(10**9)
    with gzip.open(metadata, "rt", encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        head = next(rows)
        name, status, producer, creator, tagged, pages = (head.index(column) for column in
                                                          ("file_name", "exit_value", "producer", "creator", "tagged", "pages"))
        for row in rows:
            sizes["files"] += 1
            if len(row) <= pages or row[status] not in ("0", ""):
                continue
            try:
                count = int(row[pages] or 0)
            except ValueError:
                continue
            if 0 < count <= WORDS_PAGES_MAX:
                sizes["words"] += 1
                pools["words"].append((_key(seed, "words", row[name]), row[name]))
            if 0 < count <= STRUCTURE_PAGES_MAX and row[tagged] == "yes" and OFFICE.search(f"{row[producer]} || {row[creator]}".lower()):
                sizes["structure"] += 1
                pools["structure"].append((_key(seed, "structure", row[name]), row[name]))
            if len(pools["words"]) > 2_000_000:  # keep the memory of the pass small
                pools["words"] = heapq.nsmallest(words * CANDIDATES, pools["words"])
    # the table names some files twice: a name is a candidate once (dict.fromkeys keeps the order)
    first = {track: list(dict.fromkeys(file for _, file in heapq.nsmallest(wanted * CANDIDATES, pools[track])))
             for track, wanted in (("structure", structure), ("words", words))}
    return first["structure"], first["words"], dict(sizes)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fetched(names: list[str], limit: int, scratch: Path):
    """The candidates in their order, fetched a batch ahead."""
    with ThreadPoolExecutor(8) as pool:
        for start in range(0, len(names), BATCH):
            batch = names[start:start + BATCH]
            yield from zip(batch, pool.map(_fetch, [(name, limit, scratch) for name in batch]), strict=True)


def draw_structure(names: list[str], wanted: int, tables: int, headings: int, out: Path, scratch: Path) -> tuple[list[dict], Counter]:
    passed = Counter()
    taken: list[dict] = []
    for name, state in _fetched(names, STRUCTURE_BYTES_MAX, scratch):
        with_tables = sum(1 for document in taken if document["tables"])
        with_headings = sum(1 for document in taken if document["headings"])
        if len(taken) >= wanted and with_tables >= tables and with_headings >= headings:
            break
        source = scratch / name
        if state != "fetched":
            passed[state] += 1
            continue
        root = fresh_truth.structure(source)
        if root is None:
            passed["no structure tree"] += 1
            continue
        try:
            reference = fresh_truth.Reference(root)
            found = fresh_truth.problems(reference, fresh_truth.page_letters(source))
        except (RecursionError, ValueError):
            found = ["tree not read"]
        if found:
            passed[found[0]] += 1
            continue
        if len(taken) >= wanted and not ((reference.tables and with_tables < tables) or (reference.headings and with_headings < headings)):
            passed["track full but for tables and headings"] += 1
            continue
        target = out / "structure" / "pdf" / name
        try:
            fresh_strip.strip(source, target)
            clean = fresh_strip.same_text(source, target)
        except Exception:  # noqa: BLE001 - a file that cannot be rewritten is passed over and counted
            clean = False
        if not clean:
            target.unlink(missing_ok=True)
            passed["tags did not come out cleanly"] += 1
            continue
        (out / "structure" / "reference" / f"{Path(name).stem}.md").write_text(reference.markdown, encoding="utf-8")
        taken.append({"file": name, "sha256": _sha256(source), "headings": reference.headings, "tables": reference.tables})
    return taken, passed


def draw_words(names: list[str], wanted: int, out: Path, scratch: Path) -> tuple[list[dict], Counter]:
    passed = Counter()
    taken: list[dict] = []
    for name, state in _fetched(names, WORDS_BYTES_MAX, scratch):
        if len(taken) >= wanted:
            break
        source = scratch / name
        if state != "fetched":
            passed[state] += 1
            continue
        try:
            text = subprocess.run(["pdftotext", "-enc", "UTF-8", str(source), "-"], capture_output=True, timeout=fresh_truth.TIMEOUT,
                                  check=False)
        except (OSError, subprocess.TimeoutExpired):
            passed["pages not read"] += 1
            continue
        words = text.stdout.decode("utf-8", "replace") if text.returncode == 0 else ""
        if sum(fresh_truth.letters(words).values()) < fresh_truth.LETTERS_MIN:
            passed["little text"] += 1
            continue
        (out / "words" / "pdf" / name).write_bytes(source.read_bytes())
        (out / "words" / "reference" / f"{Path(name).stem}.md").write_text(words, encoding="utf-8")
        taken.append({"file": name, "sha256": _sha256(source)})
    return taken, passed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--seed", required=True, help="'drand:<round>' for a round of the public beacon, 'drand' for its latest, or hex digits")
    parser.add_argument("--structure", type=int, default=200)
    parser.add_argument("--with-tables", type=int, default=100, help="documents with a table the structure track goes on for")
    parser.add_argument("--with-headings", type=int, default=100, help="documents with a heading it goes on for")
    parser.add_argument("--words", type=int, default=300)
    parser.add_argument("--metadata", type=Path, help="the table of the pool, when it is already on disk")
    args = parser.parse_args()
    record: dict = {"pool": POOL, "metadata": METADATA}
    try:  # which documents make a trusted reference is Poppler's reading: the version is part of the round
        record["poppler"] = subprocess.run(["pdfinfo", "-v"], capture_output=True, text=True, check=False).stderr.split("\n")[0].strip()
        record["pikepdf"] = fresh_strip.pikepdf.__version__
        record["commit"] = os.environ.get("GITHUB_SHA", "")
        record["rules"] = {name: getattr(fresh_truth, name) for name in ("LETTERS_MIN", "TREE_HOLDS_PAGE_MIN", "PAGE_HOLDS_TREE_MIN",
                                                                         "HEADING_SHARE_MAX", "HEADINGS_MIN")}
    except OSError:
        print("pdfinfo and pdftotext (Poppler) are needed.", file=sys.stderr)
        return 2
    seed = args.seed
    if seed == "drand" or re.fullmatch(r"drand:\d{1,12}", seed):
        try:
            with urllib.request.urlopen(BEACON + (seed.partition(":")[2] or "latest"), timeout=60) as reply:
                beacon = json.load(reply)
        except OSError:
            print("The beacon has not reached that round, or does not answer.", file=sys.stderr)
            return 2
        seed = str(beacon["randomness"])
        record["beacon"] = {"source": BEACON, "round": beacon["round"], "named_before": args.seed != "drand"}
    if not re.fullmatch(r"[0-9a-f]{8,128}", seed):
        print("The seed is hex digits.", file=sys.stderr)
        return 2
    record["seed"] = seed
    for folder in ("structure/pdf", "structure/reference", "words/pdf", "words/reference", "fetched"):
        (args.out / folder).mkdir(parents=True, exist_ok=True)
    metadata = args.metadata
    if metadata is None:
        metadata = args.out / "pdfinfo.csv.gz"
        if not metadata.exists():
            urllib.request.urlretrieve(METADATA, metadata)
    structure, words, sizes = candidates(metadata, seed, args.structure, args.words)
    record["pool_sizes"] = sizes
    scratch = args.out / "fetched"
    taken, passed = draw_structure(structure, args.structure, args.with_tables, args.with_headings, args.out, scratch)
    full = (len(taken) >= args.structure and sum(1 for document in taken if document["tables"]) >= args.with_tables
            and sum(1 for document in taken if document["headings"]) >= args.with_headings)
    record["structure"] = {"wanted": args.structure, "with_tables": args.with_tables, "with_headings": args.with_headings,
                           "documents": taken, "passed_over": dict(passed)}
    taken, passed = draw_words(words, args.words, args.out, scratch)
    record["words"] = {"wanted": args.words, "documents": taken, "passed_over": dict(passed)}
    (args.out / "round.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    print({track: len(record[track]["documents"]) for track in ("structure", "words")}, record["pool_sizes"])
    return 0 if full and len(record["words"]["documents"]) == args.words else 1


if __name__ == "__main__":
    sys.exit(main())
