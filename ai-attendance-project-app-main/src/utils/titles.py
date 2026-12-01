"""Honorific titles for teacher names (Mr., Mrs., Miss ...)."""
TITLES = ["Mr.", "Mrs.", "Miss", "Ms.", "Dr.", "Prof."]
NONE = "No title"


def split_title(name):
    """'Mrs. Rehansh' -> ('Mrs.', 'Rehansh'). A name without a known title returns (NONE, name)."""
    text = (name or "").strip()
    for title in TITLES:
        if text.lower().startswith(title.lower() + " "):
            return title, text[len(title):].strip()
    return NONE, text


def with_title(title, name):
    """Puts the title in front of the name, replacing any title already there."""
    base = split_title(name)[1]
    return f"{title} {base}".strip() if title in TITLES else base
