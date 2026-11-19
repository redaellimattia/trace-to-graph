"""Render an Investigation Report (Markdown) as one HTML page and print its path.

python3 render_report.py investigations/<date>-<slug>.md [--open] [--out <file>]
"""

import argparse
import html
import re
import sys
import tempfile
import webbrowser
from collections.abc import Callable
from pathlib import Path

_INLINE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*")
_ORDERED_ITEM = re.compile(r"\d+\.\s+")
_LANGUAGE = re.compile(r"[A-Za-z0-9_-]+")
_TABLE_RULE = re.compile(r"\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?")


def render(markdown: str) -> str:
    title, body = _blocks(markdown.splitlines())
    return _PAGE.format(title=html.escape(title), body=body)


def _blocks(lines: list[str]) -> tuple[str, str]:
    title, out, i = "Investigation Report", [], 0
    in_section = False
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            end = next(
                (j for j in range(i + 1, len(lines)) if lines[j].startswith("```")), len(lines)
            )
            out.append(_code(line[3:].strip(), lines[i + 1 : end]))
            i = end + 1
        elif line.startswith("# "):
            title = line[2:].strip()
            out.append(f"<header><h1>{_inline(title)}</h1></header>")
            i += 1
        elif line.startswith("## "):
            heading = line[3:].strip()
            if in_section:
                out.append("</section>")
            slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
            out.append(f'<section id="{slug}">\n<h2>{_inline(heading)}</h2>')
            in_section = True
            i += 1
        elif line.startswith("### "):
            out.append(f"<h3>{_inline(line[4:].strip())}</h3>")
            i += 1
        elif line.lstrip().startswith("|"):
            end = _run(lines, i, lambda text: text.lstrip().startswith("|"))
            out.append(_table(lines[i:end]))
            i = end
        elif line.startswith(("- ", "* ")):
            end = _run(lines, i, lambda text: text.startswith(("- ", "* ")))
            out.append(_list("ul", [item[2:] for item in lines[i:end]]))
            i = end
        elif _ORDERED_ITEM.match(line):
            end = _run(lines, i, lambda text: bool(_ORDERED_ITEM.match(text)))
            out.append(_list("ol", [_ORDERED_ITEM.sub("", item, count=1) for item in lines[i:end]]))
            i = end
        else:
            end = _run(lines, i, _is_paragraph)
            out.append(f"<p>{_inline(' '.join(text.strip() for text in lines[i:end]))}</p>")
            i = end
    if in_section:
        out.append("</section>")
    return title, "\n".join(out)


def _run(lines: list[str], start: int, belongs: Callable[[str], bool]) -> int:
    end = start
    while end < len(lines) and lines[end].strip() and belongs(lines[end]):
        end += 1
    return max(end, start + 1)


def _is_paragraph(line: str) -> bool:
    return not (
        line.startswith(("#", "```", "- ", "* "))
        or line.lstrip().startswith("|")
        or _ORDERED_ITEM.match(line)
    )


def _code(language: str, lines: list[str]) -> str:
    source = html.escape("\n".join(lines))
    if language == "mermaid":
        return f'<div class="diagram"><pre class="mermaid">\n{source}\n</pre></div>'
    css = f' class="language-{language}"' if _LANGUAGE.fullmatch(language) else ""
    return f"<pre><code{css}>{source}</code></pre>"


def _table(lines: list[str]) -> str:
    rows = [_cells(line) for line in lines if not _TABLE_RULE.fullmatch(line.strip())]
    if not rows:
        return ""
    head, body = rows[0], rows[1:]
    out = [
        "<table>",
        "<thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead>",
    ]
    out += ["<tbody>"]
    out += ["<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in row) + "</tr>" for row in body]
    out += ["</tbody>", "</table>"]
    return "\n".join(out)


def _cells(line: str) -> list[str]:
    text = line.strip().removeprefix("|").removesuffix("|")
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", text)]


def _list(tag: str, items: list[str]) -> str:
    return "\n".join(
        [f"<{tag}>", *(f"<li>{_inline(item.strip())}</li>" for item in items), f"</{tag}>"]
    )


def _inline(text: str) -> str:
    out, last = [], 0
    for match in _INLINE.finditer(text):
        out.append(html.escape(text[last : match.start()]))
        code, strong = match.groups()
        out.append(
            f"<code>{html.escape(code)}</code>" if code else f"<strong>{_inline(strong)}</strong>"
        )
        last = match.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ margin: 0; background: #f7f6f3; color: #1f2937; font: 16px/1.6 system-ui, sans-serif; }}
main {{ max-width: 960px; margin: 0 auto; padding: 48px 24px; }}
h1 {{ font: 600 2rem/1.25 Georgia, serif; margin: 0 0 32px; }}
h2 {{ font-size: .8rem; letter-spacing: .08em; text-transform: uppercase; color: #6b7280; }}
section {{ margin: 0 0 40px; }}
#answer {{ background: #fff; border-left: 4px solid #c00; padding: 4px 24px; font-size: 1.1rem; }}
table {{ border-collapse: collapse; background: #fff; margin: 0 0 16px; }}
th, td {{ border: 1px solid #e5e7eb; padding: 6px 12px; text-align: left; }}
th {{ background: #f3f4f6; }}
code {{ font: .9em ui-monospace, monospace; background: #eceae4; padding: 1px 4px; }}
pre {{ background: #111827; color: #e5e7eb; padding: 16px; border-radius: 6px; overflow-x: auto; }}
pre code {{ background: none; padding: 0; color: inherit; }}
pre:has(> code) {{ position: relative; }}
button.copy {{ position: absolute; top: 8px; right: 8px; font-size: .75rem; border: 0;
  padding: 2px 8px; background: #374151; color: #e5e7eb; cursor: pointer; }}
.diagram {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 6px; padding: 16px; }}
.diagram pre.mermaid {{ background: none; color: #1f2937; text-align: center; }}
</style>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
mermaid.initialize({{ startOnLoad: true, securityLevel: "strict", theme: "neutral" }});
for (const code of document.querySelectorAll("pre > code")) {{
  const button = document.createElement("button");
  Object.assign(button, {{ className: "copy", textContent: "Copy" }});
  button.addEventListener("click", () => navigator.clipboard.writeText(code.textContent));
  code.parentElement.append(button);
}}
</script>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render an Investigation Report as HTML.")
    parser.add_argument("report", type=Path, help="the report's Markdown file")
    parser.add_argument("--out", type=Path, help="where to write the page (default: temp folder)")
    parser.add_argument("--open", action="store_true", help="open the page in the browser")
    args = parser.parse_args()
    out = args.out or Path(tempfile.gettempdir()) / "trace-forensics" / f"{args.report.stem}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(args.report.read_text(encoding="utf-8")), encoding="utf-8")
    sys.stdout.write(f"{out.resolve()}\n")
    if args.open:
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
