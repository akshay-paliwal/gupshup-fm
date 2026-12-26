"""The Indian languages Gupshup FM supports, and how to tell them apart by script."""

# code -> (English name, name in its own script)
LANGUAGES = {
    "hi-IN": ("Hindi", "हिन्दी"),
    "bn-IN": ("Bengali", "বাংলা"),
    "ta-IN": ("Tamil", "தமிழ்"),
    "te-IN": ("Telugu", "తెలుగు"),
    "kn-IN": ("Kannada", "ಕನ್ನಡ"),
    "ml-IN": ("Malayalam", "മലയാളം"),
    "mr-IN": ("Marathi", "मराठी"),
    "gu-IN": ("Gujarati", "ગુજરાતી"),
    "pa-IN": ("Punjabi", "ਪੰਜਾਬੀ"),
    "od-IN": ("Odia", "ଓଡ଼ିଆ"),
    "en-IN": ("English", "English"),
}

# Unicode blocks of each script. Devanagari is shared by Hindi and Marathi, so it maps to Hindi.
SCRIPTS = [
    (0x0980, 0x09FF, "bn-IN"), (0x0A00, 0x0A7F, "pa-IN"), (0x0A80, 0x0AFF, "gu-IN"),
    (0x0B00, 0x0B7F, "od-IN"), (0x0B80, 0x0BFF, "ta-IN"), (0x0C00, 0x0C7F, "te-IN"),
    (0x0C80, 0x0CFF, "kn-IN"), (0x0D00, 0x0D7F, "ml-IN"), (0x0900, 0x097F, "hi-IN"),
]


def script_language(text: str) -> str:
    """The language whose script most letters in the text belong to; English if none."""
    counts: dict[str, int] = {}
    for ch in text:
        c = ord(ch)
        for lo, hi, code in SCRIPTS:
            if lo <= c <= hi:
                counts[code] = counts.get(code, 0) + 1
                break
    return max(counts, key=counts.get) if counts else "en-IN"
