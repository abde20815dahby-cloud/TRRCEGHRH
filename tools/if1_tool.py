import re

def is_if1(text_clean):
    """Check if text matches IF1 (mortgage/registration request) patterns."""
    pattern = r'تعرضات\s*وطلبات|Oppositions\s+et\s+demandes|مطلب\s*تحفيظ|الوكال[ةه]\s*الوطني[ةه]|تصريح\s*متعلق\s*بالحياز|relative\s*[aà]\s*la\s*possession'
    return bool(re.search(pattern, text_clean, re.IGNORECASE))
