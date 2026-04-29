"""
PDF utility functions for safe merging, compression, and file operations.
"""
import os
import time
import fitz  # PyMuPDF
import pikepdf

# ==========================================
# 🗜️ الضغط الخارق و الدمج
# ==========================================

def wait_for_file_ready(filepath, timeout=30):
    """Wait for a file to be ready (not locked by another process)."""
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            os.rename(filepath, filepath)
            with fitz.open(filepath) as doc:
                if len(doc) > 0:
                    return True
        except:
            pass
        time.sleep(0.5)
    return False

def merge_pdfs_safe(pdf1_path, pdf2_path, output_path):
    """Safely merge two PDFs with compression."""
    try:
        temp_path = output_path + ".temp.pdf"
        with fitz.open(pdf1_path) as doc1, fitz.open(pdf2_path) as doc2:
            doc1.insert_pdf(doc2)
            doc1.save(temp_path, deflate=True, garbage=4)
        with pikepdf.Pdf.open(temp_path) as pdf:
            pdf.save(output_path, object_stream_mode=pikepdf.ObjectStreamMode.generate)
        os.remove(temp_path)
        return True
    except Exception:
        return False

def compress_single_pdf(src_path, dst_path):
    """Compress a single PDF file."""
    try:
        with pikepdf.Pdf.open(src_path) as pdf:
            pdf.save(dst_path, object_stream_mode=pikepdf.ObjectStreamMode.generate)
        return True
    except:
        return False

def move_file_safe(src, dst):
    """Safely move a file with compression and retries."""
    for _ in range(5):
        try:
            compress_single_pdf(src, dst)
            os.remove(src)
            return True
        except:
            time.sleep(0.5)
    return False
