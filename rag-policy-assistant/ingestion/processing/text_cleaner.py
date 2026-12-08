import re


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    lines = [line.rstrip() for line in text.split("\n")]

    cleaned_lines = []

    for line in lines:
        line = re.sub(r"[ \t]+", " ", line)
        cleaned_lines.append(line.strip())

    text = "\n".join(cleaned_lines)

    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
