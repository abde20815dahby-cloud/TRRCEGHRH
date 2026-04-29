import re

def is_origine(text_clean):
    """Check if text matches ORIGINE (property origin/contract) patterns."""
    pattern = r'محكم[ةه]\s*الاستئناف|وزار[ةه]\s*العدل|قضاء\s*الأسر[ةه]|عقد\s*بيع|رسم\s*شراء|موجب\s*ملكي[ةه]|[إا]راث[ةه]'
    return bool(re.search(pattern, text_clean, re.IGNORECASE))
