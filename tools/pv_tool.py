def is_pv(text_clean):
    """Check if text matches PV (process-verbal) patterns using simple substring matching."""
    pv_markers = [
        "عملية التحديد",
        "عمليه التحديد",
        "محضر التحديد",
        "الموافقة على",
        "اوافق على"
    ]
    return any(marker in text_clean for marker in pv_markers)
