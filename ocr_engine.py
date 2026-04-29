"""
OCR Engine with PaddleOCR and Tesseract for Arabic/French document processing.
"""
import sys
# Fix Windows console UTF-8 encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
import re
import logging
import cv2
import numpy as np
import pytesseract
import torch
from PIL import Image, ImageEnhance
from collections import Counter
from paddleocr import PaddleOCR

from config import TESSERACT_CMD, TESSDATA_PREFIX, TESS_CONFIG

# Configure Tesseract
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
import os
os.environ['TESSDATA_PREFIX'] = TESSDATA_PREFIX

# ==========================================
# 🚀 محرك الذكاء الاصطناعي الفائق (PaddleOCR) - GPU Accelerated
# ==========================================

def initialize_paddle_ocr():
    """Initialize PaddleOCR with GPU detection and safe fallback."""
    print("⏳ جاري تحميل محرك الذكاء الاصطناعي المزدوج (PaddleOCR)...")
    logging.getLogger("ppocr").setLevel(logging.ERROR)
    
    # GPU Detection for logging only (new PaddleOCR uses different params)
    device_info = "CPU"
    try:
        if torch.cuda.is_available():
            gpu_count = torch.cuda.device_count()
            gpu_name = torch.cuda.get_device_name(0)
            gpu_memory = torch.cuda.get_device_properties(0).total_memory / 1024**3  # GB
            device_info = f"GPU: {gpu_name} ({gpu_memory:.1f} GB)"
            print(f"✅ {device_info}")
        else:
            print("ℹ️ No GPU detected, using CPU mode")
    except Exception as e:
        print(f"⚠️ GPU detection failed: {e}, using CPU")
    
    try:
        print(f"Initializing PaddleOCR with device: {device_info}")
        ocr = PaddleOCR(lang='ar')
        print(f"✅ PaddleOCR initialized successfully ({device_info})")
        return ocr
    except Exception as e:
        print(f"❌ PaddleOCR initialization failed: {e}")
        print("🔄 Retrying with default config...")
        return PaddleOCR()

# Initialize global paddle engine
paddle_engine = initialize_paddle_ocr()

# ==========================================
# 🛡️ الغسالة الجينية & نظام الإجماع (Consensus System)
# ==========================================

def clean_moroccan_cin(raw_cin):
    """Clean and normalize Moroccan CIN format."""
    try:
        raw_cin = re.sub(r'[\s\-\._]', '', raw_cin.upper())
        if not raw_cin:
            return ""
        if len(raw_cin) > 4:
            if raw_cin[0] in ['8', '6', '7', 'B', '0', 'O'] and raw_cin[1].isalpha() and (len(raw_cin) < 3 or not raw_cin[2].isalpha()):
                raw_cin = raw_cin[1:]
        if raw_cin.isdigit() and raw_cin[0] in ['6', '7', '8']:
            raw_cin = 'F' + raw_cin[1:]
        match = re.match(r'^([A-Z]{1,2})(.*)$', raw_cin)
        if not match:
            return raw_cin
        letters = match.group(1)
        rest = match.group(2)
        replacements = {'O': '0', 'D': '0', 'U': '0', 'Q': '0', 'C': '0', 'I': '1', 'L': '1',
                         '|': '1', 'Z': '2', 'S': '5', 'G': '6', 'T': '7', 'B': '8', 'P': '9', 'A': '4'}
        cleaned_rest = "".join([replacements.get(c, c) for c in rest])
        return letters + re.sub(r'\D', '', cleaned_rest)
    except:
        return raw_cin

def extract_cin_with_consensus(cv_image):
    """Extract CIN using multiple image versions and voting consensus."""
    try:
        pil_image = Image.fromarray(cv_image)
        versions = [
            pil_image,
            ImageEnhance.Contrast(pil_image).enhance(2.0),
            ImageEnhance.Sharpness(pil_image).enhance(2.0)
        ]
        extracted_cins = []
        
        for img in versions:
            try:
                text = pytesseract.image_to_string(img, lang='ara+fra', config=TESS_CONFIG)
                match = re.search(r'(?:(?:تعريفه|بطاق[ةه]|بطاقت[هه]ا|الوطنية|رقم|CIN|C\.I\.N|N°|N\s*°|\bN\b)[\s\W]*|<[0-9]?)([A-Za-z]{1,2}[\s\-\.]*\d{4,8})', text, re.IGNORECASE)
                if match:
                    clean_cin = clean_moroccan_cin(match.group(1).upper())
                    if clean_cin and bool(re.match(r'^[A-Z]{1,2}\d{4,8}$', clean_cin)):
                        extracted_cins.append(clean_cin)
            except Exception:
                continue
        
        if not extracted_cins:
            return None
        votes = Counter(extracted_cins)
        winning_cin, _ = votes.most_common(1)[0]
        return winning_cin
    except Exception:
        return None

def extract_text_fast(pdf_path, max_pages=3):
    """Extract text from PDF using Tesseract and PaddleOCR with consensus."""
    full_text = ""
    consensus_cin = None
    try:
        with fitz.open(pdf_path) as doc:
            for page_num in range(min(len(doc), max_pages)):
                try:
                    page = doc.load_page(page_num)
                    text = page.get_text().strip()
                    if len(text) > 50:
                        full_text += text + "\n"
                        continue
                    
                    pix = page.get_pixmap(matrix=fitz.Matrix(3, 3))
                    img_bytes = pix.tobytes("png")
                    np_arr = np.frombuffer(img_bytes, np.uint8)
                    
                    original_img_color = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                    if original_img_color is None:
                        continue
                    original_img_gray = cv2.cvtColor(original_img_color, cv2.COLOR_BGR2GRAY)
                    
                    if not consensus_cin:
                        consensus_cin = extract_cin_with_consensus(original_img_gray)
                    
                    best_text = ""
                    tesseract_success = False
                    
                    # 🚀 المحرك 1: Tesseract (معزول تماماً عن البقية)
                    try:
                        angles = [None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180, cv2.ROTATE_90_COUNTERCLOCKWISE]
                        for angle in angles:
                            img_tess = original_img_gray.copy()
                            if angle is not None:
                                img_tess = cv2.rotate(img_tess, angle)
                            
                            img_tess = cv2.resize(img_tess, None, fx=1.2, fy=1.2, interpolation=cv2.INTER_CUBIC)
                            extracted = pytesseract.image_to_string(Image.fromarray(img_tess), lang='ara+fra', config=TESS_CONFIG)
                            
                            if angle is None:
                                best_text = extracted
                            # Check if we found document type indicators
                            if len(extracted) > 20:
                                best_text = extracted
                                tesseract_success = True
                                break
                    except Exception:
                        pass
                    
                    # 🛡️ المحرك 2: PaddleOCR (الوحش الصيني للإنقاذ)
                    if not tesseract_success:
                        try:
                            result = paddle_engine.ocr(original_img_color, cls=True)
                            if result and result[0]:
                                paddle_text = " \n ".join([line[1][0] for line in result[0]])
                                if paddle_text.strip():
                                    best_text = paddle_text
                        except Exception:
                            pass
                    
                    full_text += best_text + "\n"
                except Exception:
                    continue
    except Exception:
        pass
    
    if consensus_cin:
        full_text += f"\nCIN {consensus_cin}\n"
    
    return full_text

# Import fitz here to avoid circular imports
import fitz
