import re
PATTERNS = {
    "CPF":      r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b",
    "PLACA":    r"\b[A-Z]{3}-?\d[A-Z0-9]\d{2}\b",
    "EMAIL":    r"\b[\w.+-]+@[\w-]+\.[\w.]+\b",
    "TELEFONE": r"\(?\b\d{2}\)?\s?9?\d{4}-?\d{4}\b",
}

def mask(text):
    found = []
    for label, rx in PATTERNS.items():
        found += [label] * len(re.findall(rx, text))
        text = re.sub(rx, f"<{label}>", text)
    return text, found