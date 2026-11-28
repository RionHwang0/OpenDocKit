"""The output of the scripts of `evals/`: UTF-8 with LF line ends, whatever the code page or locale, as the command line
writes its own (`opendockit.cli._write_output_as_utf8_lines`)."""

import ast
import os
from pathlib import Path
import subprocess
import sys

import pytest


_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = sorted(path for path in (_ROOT / "evals").glob("*.py") if "__main__" in path.read_text(encoding="utf-8"))
# Characters the code page of Korean Windows (cp949) has no byte for, beside Hangul it has
_NAMES = ["보고서.txt", "emoji \U0001f600.txt", "Tiếng Việt ệ.txt"]


def _run(*arguments: str) -> subprocess.CompletedProcess:
    """Run a script as a redirect under cp949 would see it: standard output and error in that code page. `PYTHONIOENCODING`
    makes them so on every system."""
    environment = {**os.environ, "PYTHONIOENCODING": "cp949"}
    return subprocess.run([sys.executable, *arguments], cwd=_ROOT, env=environment, capture_output=True, timeout=300, check=False)


class TestScriptOutput:
    def test_a_report_naming_documents_outside_the_code_page_is_written(self, tmp_path):
        """A report names documents and quotes their words, and the corpora are written in nineteen scripts and more. Sent
        to a file under cp949 it stopped with UnicodeEncodeError at the first character cp949 has no byte for."""
        folder = tmp_path / "corpus"
        folder.mkdir()
        for name in _NAMES:
            (folder / name).write_text("Hello 안녕하세요\n", encoding="utf-8")
        saved = tmp_path / "before.json.gz"
        assert _run("-m", "evals.changes", "--documents", str(folder), "--save", str(saved)).returncode == 0
        for name in _NAMES:
            (folder / name).write_text("Changed 바뀜\n", encoding="utf-8")

        compared = _run("-m", "evals.changes", "--documents", str(folder), "--against", str(saved))

        assert compared.returncode == 0, compared.stderr.decode("utf-8", "replace")
        report = compared.stdout.decode("utf-8")
        assert all(f"corpus/{name}" in report for name in _NAMES)
        assert "Hello 안녕하세요" in report and b"\r" not in compared.stdout

    def test_a_script_run_by_its_path_still_starts(self):
        """Some scripts are run by their path (`python evals/fetch_hangul_samples.py` in CI), where the `evals` package is
        not on the path: what sets the output is imported from the installed package."""
        shown = _run(str(Path("evals") / "fetch_korean_pairs.py"), "--help")

        assert shown.returncode == 0, shown.stderr.decode("utf-8", "replace")
        assert shown.stdout.startswith(b"usage:")

    def test_every_script_sets_its_output_before_it_starts(self):
        """Each `if __name__ == "__main__":` calls it first. Not in `main`, which the tests call with the output captured."""
        assert len(_SCRIPTS) >= 11
        for script in _SCRIPTS:
            tree = ast.parse(script.read_text(encoding="utf-8"))
            blocks = [node for node in tree.body if isinstance(node, ast.If) and "__main__" in ast.unparse(node.test)]
            first = blocks[0].body[0] if blocks else None
            assert isinstance(first, ast.Expr) and ast.unparse(first.value) == "_write_output_as_utf8_lines()", script.name


def _text_writes(tree: ast.AST) -> list[ast.Call]:
    """The calls that write a text file: `write_text`, and `open` or `gzip.open` with a mode that writes and is not binary."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if name == "write_text":
            found.append(node)
        elif name == "open":
            mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"), None)
            if isinstance(mode, ast.Constant) and set(mode.value) & set("wax") and "b" not in mode.value:
                found.append(node)
    return found


def _function(script: Path, name: str) -> ast.FunctionDef:
    tree = ast.parse(script.read_text(encoding="utf-8"))
    return next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)


class TestFilesTheScriptsWrite:
    """The line ends of the files `examples/run_examples.py` and the scripts of `evals/` write.

    The outputs of the samples, the baselines and `korean_pairs.tsv` are committed with LF and have no line-end attribute
    (`.gitattributes`), so a checkout has them as `core.autocrlf` asks. Written with the line end of the system, every line
    of them showed as changed on Windows where it was false; written with LF, Git for Windows showed them all as modified
    where it was true, with nothing to commit. So they are written with the line ends they have (`line_ends_of`), and every
    other file with LF, as the command line writes its own."""

    _SCRIPTS = [_ROOT / "examples" / "run_examples.py", *sorted((_ROOT / "evals").glob("*.py"))]
    _COMMITTED = {"run_examples.py": 1, "encodings.py": 1, "parity.py": 1, "recall.py": 1, "run.py": 1,
                  "fetch_korean_pairs.py": 1}

    def test_every_text_file_is_written_with_lf_or_the_line_ends_it_has(self):
        kept: dict[str, int] = {}
        for script in self._SCRIPTS:
            for call in _text_writes(ast.parse(script.read_text(encoding="utf-8"))):
                newline = next((k.value for k in call.keywords if k.arg == "newline"), None)
                if isinstance(newline, ast.Call) and getattr(newline.func, "id", "") in ("line_ends_of", "_line_ends_of"):
                    kept[script.name] = kept.get(script.name, 0) + 1
                else:
                    assert isinstance(newline, ast.Constant) and newline.value == "\n", f"{script.name}:{call.lineno}"

        assert kept == self._COMMITTED

    def test_the_copies_of_the_scripts_run_by_their_path_are_the_function_itself(self):
        def body(function: ast.FunctionDef) -> str:
            return ast.dump(ast.Module(body=function.body[1:], type_ignores=[]))   # without the docstring

        original = body(_function(_ROOT / "evals" / "__init__.py", "line_ends_of"))
        for script in (_ROOT / "examples" / "run_examples.py", _ROOT / "evals" / "fetch_korean_pairs.py"):
            assert body(_function(script, "_line_ends_of")) == original, script.name

    def test_the_line_end_of_a_file_is_the_one_it_has(self, tmp_path):
        from evals import line_ends_of

        (tmp_path / "crlf.json").write_bytes(b'{\r\n "a": 1\r\n}\r\n')
        (tmp_path / "lf.json").write_bytes(b'{\n "a": 1\n}\n')

        assert line_ends_of(tmp_path / "crlf.json") == "\r\n"
        assert line_ends_of(tmp_path / "lf.json") == "\n"
        assert line_ends_of(tmp_path / "missing.json") == "\n"

    @pytest.mark.parametrize("before", [None, b"\n", b"\r\n"], ids=["new", "lf", "crlf"])
    def test_a_baseline_written_again_keeps_its_line_ends(self, tmp_path, before):
        from evals.encodings import main
        from tests.test_evals_encodings import _ITALIAN, _texts

        folder, baseline = _texts(tmp_path, ita=_ITALIAN), tmp_path / "baseline.json"
        if before is not None:
            baseline.write_bytes(b"{" + before + b"}" + before)

        assert main(["--texts", str(folder), "--baseline", str(baseline), "--update-baseline"]) == 0
        written = baseline.read_bytes()
        lines = written.count(b"\n")
        assert lines > 3
        if before == b"\r\n":
            assert written.count(b"\r\n") == lines   # every line, as the checkout had it
        else:
            assert b"\r" not in written   # a new baseline, or one with LF
