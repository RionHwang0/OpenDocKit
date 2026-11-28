"""Scripts that score and compare the conversions of whole corpora (README.md)."""

from pathlib import Path


def line_ends_of(path: Path) -> str:
    """The line end to write `path` with: the one it has, so that a committed file written again keeps the line ends its
    checkout gave it, and LF for a file that does not exist yet.

    The baselines are committed with LF and have no line-end attribute (`.gitattributes`), so a checkout has them as
    `core.autocrlf` asks: with CR LF on Windows where it is true, with LF where it is false. Written with the line end of the
    system, every line showed as changed where it was false; written with LF, Git for Windows showed every file as modified
    where it was true, with nothing to commit (Pinned by: test_evals_output.py::TestFilesTheScriptsWrite).
    """
    try:
        return "\r\n" if b"\r\n" in path.read_bytes() else "\n"
    except OSError:
        return "\n"
