"""
Configuration and constants for the Quantum OCR application.
"""
import os

# ==========================================
# ⚙️ الإعدادات الأساسية
# ==========================================
import customtkinter as ctk

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# Tesseract Configuration
TESSERACT_CMD = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
TESSDATA_PREFIX = r'C:\Program Files\Tesseract-OCR\tessdata'
TESS_CONFIG = r'--oem 3 --psm 3 -c preserve_interword_spaces=1'

# Folder Paths
SCAN_FOLDER = r"C:\SCAN"
ERROR_FOLDER = r"C:\SCAN\ERRORS"
DATABASE_PATH = r"C:\SCAN\quantum_database.db"

# Ensure folders exist
os.makedirs(SCAN_FOLDER, exist_ok=True)
os.makedirs(ERROR_FOLDER, exist_ok=True)

# ==========================================
# 🧠 الذكاء الاصطناعي المرن (Fuzzy Logic)
# ==========================================
FUZZY_DICT = {
    "IF1": ["مطلب تحفيظ", "مطلب تحفیظ", "رمضان 1331", "التحفيظ العقاري", "المحافظة العقارية", "المسح العقاري", " مطلب "],
    "PV_TEXT": ["الموافقة على عملية التحديد", "أوافق على عملية التحديد", "محضر التحديد", "PROCES - VERBAL DE BORNAGE", "عملية التحديد"],
    "PLAN": ["Mappe", "Echelle", "Plan Provisoire", "CADASTRE", "تصميم طبوغرافي", "المهندس المساح", "Croquis", "Plan établi par", "DIRECTION DU CADASTRE"],
    "ACTE": ["شهادة بالملك", "استمرار", "شهادة ملكية", "شهادة إدارية", "شهادة مطابقة"],
    "ORIGINE": ["أصل التملك", "عقد هبة", "صدقة", "موجب ملكية", "عقد بيع", "عقد شراء", "إراثة", "رسم شراء", "رسم بيع", "وزارة العدل", "محكمة", "الحمد لله وحده", "قضاء الأسرة", "محكمة الاستئناف", "قسم التوثيق", "عقد تفويت"]
}
