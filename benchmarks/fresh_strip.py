"""A tagged PDF without its tags: what every tool is given when the tags are the reference (`fresh_truth.py`).

    python fresh_strip.py <tagged.pdf> <out.pdf>

The structure tree goes, and with it what points into it: the mark of a tagged document, the parent tree keys of the
pages, the role of every marked-content sequence in the content streams (`/H1 <</MCID 3>> BDC` becomes
`/Span <<>> BDC`). What changes the text itself stays: `/ActualText`, and optional content (`/OC`), which decides what
is shown. The pages draw what they drew. Exit status 1 when the file cannot be rewritten; `same_text` then tells
whether Poppler still reads the same words, and a document that fails either is left out of the round.
"""

from pathlib import Path
import subprocess
import sys

import pikepdf


_KEPT = ("/ActualText",)
_FORMS_MAX = 5000


def _plain_properties(operand: object, resources: object) -> pikepdf.Dictionary:
    """The properties of a marked-content sequence with nothing but what changes its text."""
    if isinstance(operand, pikepdf.Name):  # a name of the resources' /Properties
        try:
            operand = resources["/Properties"][str(operand)]
        except (KeyError, TypeError, AttributeError, ValueError):
            return pikepdf.Dictionary()
    plain = pikepdf.Dictionary()
    if isinstance(operand, pikepdf.Dictionary):
        for key in _KEPT:
            if key in operand:
                plain[key] = operand[key]
    return plain


def _rewritten(holder: object, resources: object) -> bytes:
    instructions = []
    for instruction in pikepdf.parse_content_stream(holder):
        if isinstance(instruction, pikepdf.ContentStreamInstruction):
            operator, operands = str(instruction.operator), list(instruction.operands)
            if operator == "BMC" and operands:
                instruction = pikepdf.ContentStreamInstruction([pikepdf.Name.Span], instruction.operator)
            elif operator == "BDC" and len(operands) == 2 and str(operands[0]) != "/OC":
                instruction = pikepdf.ContentStreamInstruction([pikepdf.Name.Span, _plain_properties(operands[1], resources)],
                                                               instruction.operator)
        instructions.append(instruction)
    return pikepdf.unparse_content_stream(instructions)


def strip(source: Path, target: Path) -> None:
    with pikepdf.open(source) as pdf:
        for key in ("/StructTreeRoot", "/MarkInfo"):
            if key in pdf.Root:
                del pdf.Root[key]
        seen: set[tuple[int, int]] = set()
        for page in pdf.pages:
            for key in ("/StructParents", "/Tabs"):
                if key in page.obj:
                    del page.obj[key]
            resources = page.obj.get("/Resources", pikepdf.Dictionary())
            page.obj["/Contents"] = pdf.make_stream(_rewritten(page, resources))
            _strip_forms(pdf, resources, seen)
            for annotation in page.obj.get("/Annots", []):
                if isinstance(annotation, pikepdf.Dictionary) and "/StructParent" in annotation:
                    del annotation["/StructParent"]
        pdf.save(target)


def _strip_forms(pdf: pikepdf.Pdf, resources: object, seen: set[tuple[int, int]]) -> None:
    """The forms a page draws hold marked content of their own."""
    try:
        forms = list(resources.get("/XObject", {}).values())
    except (AttributeError, TypeError, ValueError):
        return
    for form in forms:
        if not isinstance(form, pikepdf.Stream) or form.get("/Subtype") != "/Form" or form.objgen in seen or len(seen) >= _FORMS_MAX:
            continue
        seen.add(form.objgen)
        for key in ("/StructParent", "/StructParents"):
            if key in form:
                del form[key]
        inner = form.get("/Resources", resources)
        form.write(_rewritten(form, inner))
        _strip_forms(pdf, inner, seen)


def same_text(first: Path, second: Path) -> bool:
    """Whether Poppler reads the same text in both."""
    texts = []
    for path in (first, second):
        try:
            done = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return False
        if done.returncode != 0:
            return False
        texts.append(done.stdout)
    return texts[0] == texts[1]


def main() -> int:
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    try:
        strip(source, target)
    except Exception:  # noqa: BLE001 - any file pikepdf cannot rewrite is left out
        return 1
    return 0 if same_text(source, target) else 1


if __name__ == "__main__":
    sys.exit(main())
