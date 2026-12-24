import re


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # collapse runs of spaces inside a line, but keep its indentation (code, YAML, nested lists)
    lines = []
    for line in text.split("\n"):
        body = line.strip()
        lines.append(line[: len(line) - len(line.lstrip())] + re.sub(r"[ \t]+", " ", body) if body else "")
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip("\n").rstrip()
