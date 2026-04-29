def is_acte(text_clean):
    """Check if text matches ACTE (administrative certificate) patterns using simple substring matching."""
    acte_markers = [
        "شهادة بالملك",
        "شهاده بالملك",
        "شهادة ملكية",
        "شهاده ملكيه",
        "شهادة إدارية"
    ]
    return any(marker in text_clean for marker in acte_markers)
