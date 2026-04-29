"""
Application logic for document validation and fuzzy matching.
Uses modular tools from the tools/ directory.
"""
import re
from rapidfuzz import fuzz

from config import FUZZY_DICT
from database import get_known_cadastral_data
from ocr_engine import clean_moroccan_cin

# 🧰 Modular Tool Imports
from tools.if1_tool import is_if1
from tools.origine_tool import is_origine
from tools.pv_tool import is_pv
from tools.acte_tool import is_acte

def detect_doc_type_fuzzy(text, threshold=75):
    """
    Detect document type using modular tool-based classification.
    Assumes text is cleaned from newlines before calling tool functions.
    """
    found_types = set()
    debug_log = ["\n" + "═"*45, "🧠 [نظام الـ 5 أصناف - Modular Tools Edition]"]
    
    # 🧹 1. Clean text from broken lines and extra spaces
    text_clean = text.replace('\n', ' ').replace('  ', ' ')

    # 👑 2. IF1 - Royal/Sovereign match (immediate exit)
    if is_if1(text_clean):
        debug_log.append("👑 سيادي: رصد مطلب تحفيظ (IF1)")
        return {"IF1"}, "\n".join(debug_log + ["🎯 القرار النهائي: IF1", "═"*45])

    # 👑 3. ORIGINE - Royal/Sovereign match (immediate exit)
    if is_origine(text_clean):
        debug_log.append("👑 سيادي: رصد أصل تملك (ORIGINE)")
        return {"ORIGINE"}, "\n".join(debug_log + ["🎯 القرار النهائي: ORIGINE", "═"*45])

    # 🛡️ 4. PV - Simple substring match
    if is_pv(text_clean):
        debug_log.append("✅ رصد: محضر تحديد (PV)")
        found_types.add("PV")

    # 🛡️ 5. ACTE - Simple substring match
    if is_acte(text_clean):
        debug_log.append("✅ رصد: شهادة ملكية (ACTE)")
        found_types.add("ACTE")

    # 🛡️ 6. PLAN - Regex patterns
    if re.search(r'Plan\s+Provisoire|DIRECTION\s+DU\s+CADASTRE|تصميم\s*طبوغرافي|المهندس\s*المساح|Mappe|Echelle', text_clean, re.IGNORECASE):
        debug_log.append("✅ رصد: تصميم / بلان (PLAN)")
        found_types.add("PLAN")

    # ⚖️ 7. Business Logic Guardrail
    if "PV" in found_types and "PLAN" in found_types:
        debug_log.append("🚧 حاجز أمني: المحضر يفرض انتظار الماپ. تم حذف PLAN مؤقتاً.")
        found_types.discard("PLAN")

    # 🚀 8. Fast Exit
    if found_types:
        debug_log.append(f"🎯 القرار النهائي: {found_types}")
        debug_log.append("═"*45 + "\n")
        return found_types, "\n".join(debug_log)

    return set(), "\n".join(debug_log + ["⚠️ تنبيه: لم يتم التعرف.", "═"*45 + "\n"])

def validate_and_correct_cin(extracted_cin, known_cins, threshold=75):
    """
    التحقق من CIN المستخرج وتصحيحه تلقائياً إذا كان مشابهاً جداً لبيانات معروفة
    """
    if not extracted_cin or extracted_cin == "SANS_CIN":
        return extracted_cin, False
    
    if not known_cins:
        return extracted_cin, False
    
    # تنظيف CIN المستخرج
    clean_extracted = clean_moroccan_cin(extracted_cin)
    
    # التحقق من التطابق التام أولاً
    if clean_extracted in known_cins:
        return clean_extracted, False  # لا يحتاج تصحيح
    
    # البحث عن التشابه باستخدام rapidfuzz
    best_match = None
    best_score = 0
    
    for known_cin in known_cins:
        # حساب درجة التشابه
        score = fuzz.ratio(clean_extracted.upper(), known_cin.upper())
        if score > best_score and score >= threshold:
            best_score = score
            best_match = known_cin
    
    if best_match and best_score >= threshold:
        # التصحيح التلقائي
        return best_match, True
    
    return clean_extracted, False

def validate_and_correct_parcelle(extracted_parcelle, known_parcelles, threshold=80):
    """
    التحقق من رقم القطعة المستخرج وتصحيحه تلقائياً
    """
    if not extracted_parcelle or extracted_parcelle == "N/A":
        return extracted_parcelle, False
    
    if not known_parcelles:
        return extracted_parcelle, False
    
    # توحيد تنسيق القطعة
    clean_extracted = re.sub(r'\D', '', extracted_parcelle).zfill(2)
    
    # التحقق من التطابق التام
    if clean_extracted in known_parcelles:
        return clean_extracted, False
    
    # البحث عن التشابه
    best_match = None
    best_score = 0
    
    for known_parcelle in known_parcelles:
        score = fuzz.ratio(clean_extracted, known_parcelle)
        if score > best_score and score >= threshold:
            best_score = score
            best_match = known_parcelle
    
    if best_match and best_score >= threshold:
        return best_match, True
    
    return clean_extracted, False

def cross_validate_extraction(extracted_cin, extracted_parcelle, log_func=None):
    """
    التحقق المتبادل من البيانات المستخرجة مقابل قاعدة البيانات
    """
    known_cins, known_parcelles = get_known_cadastral_data()
    
    corrections = []
    
    # التحقق من CIN
    corrected_cin, was_corrected_cin = validate_and_correct_cin(
        extracted_cin, known_cins, threshold=75
    )
    if was_corrected_cin:
        corrections.append(f"CIN: {extracted_cin} → {corrected_cin}")
    
    # التحقق من Parcelle
    corrected_parcelle, was_corrected_parcelle = validate_and_correct_parcelle(
        extracted_parcelle, known_parcelles, threshold=80
    )
    if was_corrected_parcelle:
        corrections.append(f"Parcelle: {extracted_parcelle} → {corrected_parcelle}")
    
    # تسجيل التصحيحات إذا وجدت
    if corrections and log_func:
        log_func(f"🔄 تصحيح تلقائي: {' | '.join(corrections)}")
    
    return corrected_cin, corrected_parcelle
