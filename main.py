"""
Main application entry point for Quantum OCR V-PRO.
Refactored with thread-safe GUI operations.
"""
import sys
# Fix Windows console UTF-8 encoding for Arabic/emoji support
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
import os
import re
import shutil
import threading
import time
import gc
import queue
import traceback
import winsound

import torch  # For GPU memory management

import customtkinter as ctk
from tkinter import simpledialog, messagebox, filedialog
from tkinterdnd2 import DND_FILES, TkinterDnD
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Module imports
from config import SCAN_FOLDER, ERROR_FOLDER, FUZZY_DICT
from database import init_db, log_to_db
from pdf_utils import wait_for_file_ready, merge_pdfs_safe, move_file_safe
from ocr_engine import extract_text_fast
from app_logic import detect_doc_type_fuzzy
from async_worker import AsyncProcessor

# Thread locks
thread_lock = threading.Lock()
init_lock = threading.Lock()

# ==========================================
# رادار النواة
# ==========================================
class PDFHandler(FileSystemEventHandler):
    def __init__(self, app_instance):
        self.app = app_instance
    
    def trigger_processing(self, file_path):
        try:
            if file_path.lower().endswith('.pdf'):
                filename = os.path.basename(file_path)
                if self.app.is_final_file(filename) or filename in self.app.processed_files:
                    return
                self.app.log_message(f"👁️ التقاط: {filename}...")
                # Call wrapper directly - it handles async submission internally
                self.app.process_incoming_file_wrapper(filename, file_path)
        except:
            pass
    
    def on_created(self, event):
        if not event.is_directory:
            self.trigger_processing(event.src_path)
    
    def on_moved(self, event):
        if not event.is_directory:
            self.trigger_processing(event.dest_path)

# ==========================================
# واجهة V-PRO مع دعم السحب والإفلات + المعاينة المباشرة
# ==========================================
class QuantumProcessorApp(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("الكوانتم V-PRO Max 🚀 (معزول + إجماع + معاينة مباشرة)")
        self.geometry("1350x800")  # Expanded for preview panel
        
        init_db()
        
        self.scan_folder = SCAN_FOLDER
        self.error_folder = ERROR_FOLDER
        os.makedirs(self.scan_folder, exist_ok=True)
        os.makedirs(self.error_folder, exist_ok=True)
        
        self.processed_files = set()
        self.current_parcel = None  # 🎯 رقم القطعة الحالي (الإدخال اليدوي)
        self.session_waiting_room = {}
        self.session_file_count = 0
        
        self.forced_merge_active = False
        self.forced_merge_parcelle = None
        self.forced_merge_first_file = None
        self.forced_merge_type = None
        
        # Deep memory management counter
        self.files_since_cleanup = 0
        
        # Thread-safe input queue for background thread to request GUI input
        self._input_queue = queue.Queue()
        self._error_queue = queue.Queue()
        
        # Async processor for non-blocking UI (supports 50+ simultaneous PDFs)
        self.async_processor = AsyncProcessor(max_workers=max(8, (os.cpu_count() or 4) * 2))
        self._pending_futures = set()  # Track pending async operations
        self.observer = None
        self.bind('<F5>', self.reset_session)
        
        # ==========================================
        # تصميم الواجهة الموحدة - Unified UI
        # ==========================================
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # 🧭 الشريط الجانبي
        self.sidebar_frame = ctk.CTkFrame(self, width=250, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        
        ctk.CTkLabel(self.sidebar_frame, text="الكوانتم V-PRO", font=ctk.CTkFont(size=24, weight="bold"), text_color="#00cec9").pack(pady=20)
        
        self.btn_new_parcel = ctk.CTkButton(self.sidebar_frame, text="👤 ملف جديد (رقم القطعة)", font=ctk.CTkFont(size=14, weight="bold"), command=self.ask_for_parcel, fg_color="#2980b9", height=40)
        self.btn_new_parcel.pack(pady=10, padx=20, fill="x")
        
        self.btn_batch_process = ctk.CTkButton(self.sidebar_frame, text="📂 معالجة مجلد أم (Batch)", font=ctk.CTkFont(size=14, weight="bold"), command=self.process_parent_folder, fg_color="#8e44ad", height=40)
        self.btn_batch_process.pack(pady=10, padx=20, fill="x")
        
        self.btn_recover = ctk.CTkButton(self.sidebar_frame, text="📂 استدراك ملف قديم", font=ctk.CTkFont(size=14, weight="bold"), command=self.recover_old_session, fg_color="#e67e22", height=40)
        self.btn_recover.pack(pady=10, padx=20, fill="x")
        
        self.btn_listen = ctk.CTkButton(self.sidebar_frame, text="📡 تفعيل الرادار", font=ctk.CTkFont(size=14, weight="bold"), command=self.start_monitoring, fg_color="#27ae60", height=40)
        self.btn_listen.pack(pady=10, padx=20, fill="x")
        
        self.btn_stop = ctk.CTkButton(self.sidebar_frame, text="⏹️ إيقاف النظام", font=ctk.CTkFont(size=14, weight="bold"), command=self.stop_monitoring, fg_color="#c0392b", state="disabled", height=40)
        self.btn_stop.pack(pady=10, padx=20, fill="x")
        
        ctk.CTkLabel(self.sidebar_frame, text="التقارير و الأرشيف", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(40, 10))
        self.btn_excel = ctk.CTkButton(self.sidebar_frame, text="📊 استخراج تقرير Excel", font=ctk.CTkFont(size=14), command=self.export_excel, fg_color="#8e44ad", height=40)
        self.btn_excel.pack(pady=10, padx=20, fill="x")
        
        # 🎯 الإطار الرئيسي الموحد
        self.main_frame = ctk.CTkFrame(self, corner_radius=10)
        self.main_frame.grid(row=0, column=1, padx=20, pady=20, sticky="nsew")
        self.main_frame.grid_rowconfigure(1, weight=1)
        self.main_frame.grid_columnconfigure(0, weight=1)
        
        # 🔷 شريط المعلومات
        self.info_frame = ctk.CTkFrame(self.main_frame, fg_color="#1a1c23", corner_radius=10)
        self.info_frame.grid(row=0, column=0, padx=20, pady=20, sticky="ew")
        
        self.lbl_parcelle = ctk.CTkLabel(self.info_frame, text="القطعة: ❌ غير محدد", font=ctk.CTkFont(size=20, weight="bold"), text_color="#e74c3c")
        self.lbl_parcelle.pack(side="left", padx=30, pady=15)
        
        self.lbl_count = ctk.CTkLabel(self.info_frame, text="الملفات المنجزة: 0", font=ctk.CTkFont(size=14, weight="bold"), text_color="#bdc3c7")
        self.lbl_count.pack(side="top", pady=15)
        
        # 🔷 Live Preview + Drag & Drop
        self.preview_frame = ctk.CTkFrame(self.main_frame, fg_color="#0d1117", corner_radius=10, width=280)
        self.preview_frame.grid(row=1, column=1, padx=(0, 20), pady=(0, 20), sticky="nsew")
        
        ctk.CTkLabel(self.preview_frame, text="Live Preview", font=ctk.CTkFont(size=14, weight="bold"), text_color="#00cec9").pack(pady=10)
        
        self.preview_label = ctk.CTkLabel(self.preview_frame, text="Drop PDF here\nor wait for preview",
                                         font=ctk.CTkFont(size=12), text_color="#666", width=250, height=300)
        self.preview_label.pack(padx=10, pady=10)
        
        self.drop_frame = ctk.CTkFrame(self.preview_frame, fg_color="#1a1c23", corner_radius=5)
        self.drop_frame.pack(fill="x", padx=10, pady=(0, 10))
        self.drop_label = ctk.CTkLabel(self.drop_frame, text="Drop PDF files here", font=ctk.CTkFont(size=11), text_color="#27ae60")
        self.drop_label.pack(pady=8)
        
        # تفعيل السحب والإفلات
        self.preview_label.drop_target_register(DND_FILES)
        self.preview_label.dnd_bind('<<Drop>>', self.on_file_drop)
        self.drop_frame.drop_target_register(DND_FILES)
        self.drop_frame.dnd_bind('<<Drop>>', self.on_file_drop)
        
        # 🔷 سجل النصوص الموحد
        self.txt_log = ctk.CTkTextbox(self.main_frame, font=ctk.CTkFont(family="Consolas", size=13), text_color="#00ff00", fg_color="#0d1117")
        self.txt_log.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="nsew")
        
        self.log_message("✓ النظام مفعل V-PRO (واجهة موحدة + أدوات معيارية خلفية).")
    
    # ==========================================
    # Thread-Safe UI Helper Methods
    # ==========================================
    def _request_input_from_main_thread(self, title, prompt, initialvalue=""):
        """Request string input from main thread (thread-safe for Tkinter)."""
        result_container = [None]
        event = threading.Event()
        
        def ask_in_main():
            try:
                result = simpledialog.askstring(title, prompt, initialvalue=initialvalue)
                result_container[0] = result
            except Exception as e:
                result_container[0] = None
            finally:
                event.set()
        
        self.after(0, ask_in_main)
        event.wait(timeout=60)  # Wait up to 60 seconds
        return result_container[0]
    
    def _show_error_from_main_thread(self, title, message):
        """Show error dialog from main thread (thread-safe for Tkinter)."""
        event = threading.Event()
        
        def show_in_main():
            try:
                messagebox.showerror(title, message)
            except:
                pass
            finally:
                event.set()
        
        self.after(0, show_in_main)
        event.wait(timeout=10)
    
    # ==========================================
    # Logging and UI Updates
    # ==========================================
    def log_message(self, message):
        """Thread-safe logging to the UI."""
        def update_log():
            self.txt_log.insert("end", message + "\n")
            self.txt_log.see("end")
        
        self.after(0, update_log)
        
        # Audio feedback
        if "❌" in message or "⚠️" in message or "🚨" in message:
            threading.Thread(target=lambda: winsound.Beep(500, 800), daemon=True).start()
        elif "✅" in message or "⚡" in message or "🧩" in message or "💳" in message:
            threading.Thread(target=lambda: winsound.Beep(1200, 150), daemon=True).start()
    
    def update_count(self):
        """Update the processed file count."""
        with thread_lock:
            self.session_file_count += 1
        self.after(0, lambda: self.lbl_count.configure(text=f"الملفات المنجزة: {self.session_file_count}"))
    
    def reset_session(self, event=None):
        """Reset the session for a new workflow."""
        with thread_lock:
            self.current_parcel = None
            self.session_waiting_room.clear()
            self.session_file_count = 0
            self.forced_merge_active = False
            self.forced_merge_parcelle = None
            self.forced_merge_first_file = None
            self.forced_merge_type = None
            self.processed_files.clear()
        
        self.lbl_parcelle.configure(text="القطعة: ❌ غير محدد", text_color="#e74c3c")
        self.lbl_count.configure(text="الملفات المنجزة: 0")
        self.log_message("\n" + "⚡" * 40 + "\n🆕 تم تصفير الجلسة...\n" + "⚡" * 40 + "\n")
        gc.collect()
    
    def ask_for_parcel(self):
        """🎯 طلب رقم القطعة يدوياً من المستخدم."""
        dialog = ctk.CTkInputDialog(text="أدخل رقم القطعة (مثال: 615):", title="👤 ملف جديد")
        result = dialog.get_input()
        
        if result:
            # تنظيف المدخل: الاحتفاظ بالأرقام فقط
            parcel_num = re.sub(r'\D', '', result)
            if parcel_num:
                self.current_parcel = parcel_num.zfill(3)  # تنسيق: 001, 015, 615
                self.lbl_parcelle.configure(
                    text=f"القطعة: P{self.current_parcel}",
                    text_color="#2ecc71"
                )
                self.log_message(f"✅ تم تحديد القطعة الحالية: P{self.current_parcel}")
                winsound.Beep(1000, 200)
            else:
                self.log_message("⚠️ رقم القطعة غير صالح!")
    
    def process_parent_folder(self):
        """📂 معالجة مجلد أم (Batch) - يتعرف على المجلدات الفرعية كأرقام قطع.
        
        هذا الإجراء يجمع الملفات في الخيط الرئيسي (UI thread) ثم يرسل العمل 
        الثقيل إلى خيط خلفي (background thread) لمنع تجميد الواجهة.
        """
        folder = filedialog.askdirectory(title="اختر المجلد الأم")
        if not folder:
            return
        
        self.log_message(f"\n{'═'*50}\n📂 بدء المعالجة المجمعة للمجلد: {folder}\n{'═'*50}\n")
        
        # ==========================================
        # 🔍 المرحلة 1: جمع جميع ملفات PDF (في الخيط الرئيسي)
        # ==========================================
        pdf_files_to_process = []
        
        for root, dirs, files in os.walk(folder):
            folder_name = os.path.basename(root)
            
            # تجاهل المجلدات الخاصة بالنظام
            if folder_name.startswith('.') or folder_name.startswith('__'):
                continue
            
            for file in files:
                # ✅ فحص غير حساس لحالة الأحرف (case-insensitive)
                if file.lower().endswith('.pdf'):
                    file_path = os.path.join(root, file)
                    
                    # تحديد رقم القطعة من اسم المجلد (إذا كان رقمياً)
                    if re.match(r'^\d+$', folder_name):
                        parcel_num = folder_name.zfill(3)
                    elif folder_name.upper().startswith('P') and folder_name[1:].isdigit():
                        parcel_num = folder_name[1:].zfill(3)
                    else:
                        # إذا لم يكن المجلد رقمياً، نستخدم UNKNOWN
                        parcel_num = "UNKNOWN"
                    
                    pdf_files_to_process.append((file_path, file, parcel_num, root))
        
        # عرض إحصائيات الجمع
        total_files = len(pdf_files_to_process)
        if total_files == 0:
            self.log_message("⚠️ لم يتم العثور على ملفات PDF في المجلد المحدد!")
            return
        
        self.log_message(f"📊 تم العثور على {total_files} ملف PDF، جاري إرسالها للمعالجة الخلفية...")
        
        # ==========================================
        # 🚀 المرحلة 2: إطلاق المعالجة في خيط خلفي
        # ==========================================
        # Launch the heavy work in a background thread so UI stays 100% responsive
        threading.Thread(
            target=self._batch_process_worker, 
            args=(pdf_files_to_process, total_files), 
            daemon=True
        ).start()
    
    def _batch_process_worker(self, pdf_files_to_process, total_files):
        """🏭 العامل الخلفي: ينفذ المعالجة الثقيلة (OCR + إعادة التسمية) في خيث منفصل.
        
        هذا الإجراء يعمل في خيث خلفي (background thread) لمنع تجميد واجهة المستخدم.
        جميع تحديثات الواجهة يتم إرسالها عبر self.after() للخيط الرئيسي.
        """
        processed = 0
        errors = 0
        
        for file_path, file, parcel_num, root in pdf_files_to_process:
            try:
                # استخراج النص وتصنيفه (هذه العملية ثقيلة وتستغرق وقتًا)
                text = extract_text_fast(file_path)
                if not text.strip():
                    # Thread-safe logging via main thread
                    self.after(0, lambda f=file: self.log_message(f"⚠️ فارغ: {f}"))
                    errors += 1
                    continue
                
                found_types, _ = detect_doc_type_fuzzy(text, threshold=75)
                
                if not found_types:
                    self.after(0, lambda f=file: self.log_message(f"❌ غير معروف: {f}"))
                    errors += 1
                    continue
                
                doc_type = list(found_types)[0]
                
                # معالجة حالات خاصة
                if doc_type == "PV_TEXT" and "PLAN" in found_types:
                    doc_type = "PV_AQUIESSEMENT"
                
                # 📝 إعادة التسمية الحتمية
                new_name = f"P{parcel_num}-{doc_type}.pdf"
                dest_path = os.path.join(root, new_name)
                
                # ✅ تجنب التعارض (معالجة إجبارية)
                counter = 1
                while os.path.exists(dest_path):
                    new_name = f"P{parcel_num}-{doc_type}_{counter}.pdf"
                    dest_path = os.path.join(root, new_name)
                    counter += 1
                
                # النقل والتسمية
                shutil.move(file_path, dest_path)
                processed += 1
                
                # 🔄 تحديث الواجهة عبر الخيط الرئيسي (thread-safe)
                self.after(0, lambda p=processed, tf=total_files, f=file, nn=new_name: 
                    self.log_message(f"✅ [{p}/{tf}] {f} → {nn}"))
                
                # تسجيل في قاعدة البيانات
                log_to_db("N/A", parcel_num, doc_type, new_name)
                
            except Exception as e:
                # Thread-safe error logging
                self.after(0, lambda f=file, err=str(e): 
                    self.log_message(f"❌ خطأ في {f}: {err[:100]}"))
                errors += 1
        
        # 🎯 إشعار انتهاء المعالجة (thread-safe)
        self.after(0, lambda p=processed, tf=total_files, e=errors: self._batch_completed(p, tf, e))
    
    def _batch_completed(self, processed, total_files, errors):
        """🎉 يُستدعى في الخيط الرئيسي عند اكتمال المعالجة الخلفية."""
        self.log_message(f"\n{'═'*50}")
        self.log_message(f"✅ انتهت المعالجة: {processed}/{total_files} ملف | ❌ أخطاء: {errors}")
        self.log_message(f"{'═'*50}\n")
        winsound.Beep(1500, 300)
    
    def deep_memory_cleanup(self):
        """Deep memory cleanup to prevent RAM and VRAM leaks from PaddleOCR, PyTorch, and Tesseract."""
        try:
            # Force Python garbage collection
            gc.collect()
            
            # Clear GPU memory cache if CUDA is available
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
            
            self.log_message("🧹 تم تنظيف الذاكرة العميق (RAM + VRAM)")
        except Exception as e:
            self.log_message(f"⚠️ فشل تنظيف الذاكرة: {str(e)[:100]}")
    
    def recover_old_session(self):
        """Recover an old session to route new scans to an existing folder."""
        from config import SCAN_FOLDER
        
        selected_folder = filedialog.askdirectory(
            initialdir=SCAN_FOLDER,
            title="حدد مجلد القطعة القديم (مثال: C:/SCAN/F12345/P02)"
        )
        
        if not selected_folder:
            return
        
        try:
            # Parse the path: .../P##
            parcelle_folder_name = os.path.basename(selected_folder)  # e.g., "P02" or "123"
            if parcelle_folder_name.upper().startswith('P'):
                parcelle = parcelle_folder_name[1:].zfill(3)
            else:
                parcelle = parcelle_folder_name.zfill(3)
            
            # Validate extracted values
            if not parcelle or not parcelle.isdigit():
                messagebox.showerror("خطأ", "لا يمكن تحديد القطعة من المسار المحدد!")
                return
            
            # Set the session
            with thread_lock:
                self.current_parcel = parcelle
            
            # Update UI
            self.lbl_parcelle.configure(text=f"القطعة: P{self.current_parcel}", text_color="#2ecc71")
            
            self.log_message("\n" + "=" * 50)
            self.log_message(f"📂 تم استعادة الجلسة القديمة:")
            self.log_message(f"   القطعة: P{parcelle}")
            self.log_message(f"   المسار: {selected_folder}")
            self.log_message("=" * 50)
            self.log_message("✅ الرادار جاهز لاستدراك الملفات إلى هذا المجلد!\n")
            
        except Exception as e:
            messagebox.showerror("خطأ", f"حدث خطأ أثناء استعادة الجلسة: {str(e)}")
    
    def manual_add_parcelle(self):
        """Manually add another parcelle."""
        with thread_lock:
            if not self.current_parcel:
                messagebox.showwarning("تنبيه", "يجب تحديد رقم القطعة أولاً!")
                return
        
        ans = simpledialog.askstring("قطعة إضافية ➕", "أدخل رقم القطعة الجديدة:")
        if ans:
            new_p = re.sub(r'\D', '', ans).zfill(3)
            with thread_lock:
                self.current_parcel = new_p
                if new_p not in self.session_waiting_room:
                    self.session_waiting_room[new_p] = {}
            self.lbl_parcelle.configure(text=f"القطعة: P{self.current_parcel}", text_color="#2ecc71")
            self.log_message(f"\n🔄 تم التبديل للقطعة: P{new_p}...\n")
    
    def is_final_file(self, filename):
        """Check if file is already a final processed file."""
        return any(keyword in filename for keyword in ["IF1", "PV-AQUIESSEMENT", "ACTE", "ORIGINE", "PLAN", "PV"])
    
    def export_excel(self):
        """Export database records to CSV."""
        try:
            import csv
            from database import get_known_cadastral_data
            import sqlite3
            
            conn = sqlite3.connect(os.path.join(self.scan_folder, "quantum_database.db"))
            c = conn.cursor()
            c.execute("SELECT parcelle, doc_type, date_time FROM archives ORDER BY id DESC")
            rows = c.fetchall()
            conn.close()
            
            if not rows:
                messagebox.showinfo("معلومة", "قاعدة البيانات فارغة.")
                return
            
            export_path = os.path.join(self.scan_folder, f"تقرير_الكوانتم_{int(time.time())}.csv")
            with open(export_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(['القطعة', 'نوع الوثيقة', 'التاريخ والوقت'])
                writer.writerows(rows)
            self.log_message(f"📊 تم استخراج التقرير بنجاح! تجده هنا: {export_path}")
            os.startfile(export_path)
        except Exception as e:
            self.log_message(f"❌ خطأ في استخراج التقرير: {str(e)}")
    
    # ==========================================
    # Monitoring and File Processing
    # ==========================================
    def start_monitoring(self):
        """Start the file system watcher."""
        self.btn_listen.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        try:
            self.observer = Observer()
            self.observer.schedule(PDFHandler(self), self.scan_folder, recursive=False)
            self.observer.start()
            self.log_message("📡 رادار النواة مفعل (محمي بنظام التعافي الذاتي).")
        except Exception:
            self.log_message("⚠️ فشل في تشغيل الرادار، سيتم المحاولة مجدداً...")
            self.after(2000, self.start_monitoring)
    
    def stop_monitoring(self):
        """Stop the file system watcher."""
        if self.observer:
            self.observer.stop()
            self.observer.join()
            self.observer = None
        self.btn_listen.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.log_message("🛑 تم إيقاف المراقبة.")
        
        # Wait for pending async operations to complete (with timeout)
        self._wait_for_pending_operations(timeout=10)
    
    def move_to_error_folder(self, filename, file_path):
        """Move a problematic file to the error folder."""
        try:
            dest = os.path.join(self.error_folder, filename)
            if os.path.exists(dest):
                dest = os.path.join(self.error_folder, f"ERR_{int(time.time())}_{filename}")
            shutil.move(file_path, dest)
        except:
            pass
    
    def _get_unique_dest_path(self, folder, filename_base, extension=".pdf"):
        """Generate a unique destination path. Use clean name if available, otherwise append timestamp."""
        clean_path = os.path.join(folder, f"{filename_base}{extension}")
        if not os.path.exists(clean_path):
            return clean_path
        # File exists, append timestamp
        return os.path.join(folder, f"{filename_base}_{int(time.time())}{extension}")
    
    def on_file_drop(self, event):
        """Handle drag & drop PDF files into the UI."""
        try:
            # Extract file paths from drop event
            files = self.tk.splitlist(event.data)
            for file_path in files:
                if file_path.lower().endswith('.pdf'):
                    filename = os.path.basename(file_path)
                    self.log_message(f"📥 ملف مسحوب: {filename}")
                    # Copy to scan folder and process
                    dest_path = os.path.join(self.scan_folder, filename)
                    try:
                        shutil.copy2(file_path, dest_path)
                        self.process_incoming_file_wrapper(filename, dest_path)
                    except Exception as e:
                        self.log_message(f"❌ خطأ في نسخ الملف المسحوب: {str(e)}")
                else:
                    self.log_message(f"⚠️ الملف {file_path} ليس PDF")
        except Exception as e:
            self.log_message(f"❌ خطأ في معالجة السحب والإفلات: {str(e)}")
    
    def update_preview(self, pdf_path):
        """Update the preview panel with first page of PDF."""
        try:
            import fitz
            from PIL import Image, ImageTk
            
            with fitz.open(pdf_path) as doc:
                if len(doc) > 0:
                    page = doc.load_page(0)
                    pix = page.get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
                    
                    # Convert to PhotoImage
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    img = img.resize((250, 300), Image.Resampling.LANCZOS)
                    photo = ImageTk.PhotoImage(img)
                    
                    def update_preview_ui():
                        self.preview_label.configure(image=photo, text="")
                        self.preview_label.image = photo  # Keep reference
                    
                    self.after(0, update_preview_ui)
        except Exception as e:
            def show_error():
                self.preview_label.configure(text=f"Preview error: {str(e)[:50]}")
            self.after(0, show_error)
    
    # ==========================================
    # Core File Processing Logic
    # ==========================================
    def process_incoming_file_wrapper(self, filename, file_path):
        """Async wrapper for processing files without blocking the UI."""
        with thread_lock:
            if filename in self.processed_files:
                return
            self.processed_files.add(filename)
        
        def process_task():
            """The actual processing task to run asynchronously."""
            try:
                if wait_for_file_ready(file_path, timeout=30):
                    self.process_incoming_file(filename, file_path)
                    self.check_and_merge_pv_plan()
                    return True
                else:
                    self.log_message(f"⚠️ تجاوز الوقت: الملف {filename} مقفل جداً. سيتم تحويله للـ ERRORS.")
                    self.move_to_error_folder(filename, file_path)
                    return False
            except Exception as e:
                error_msg = f"\n❌ [خطأ غير متوقع في {filename}]: {str(e)}\n{traceback.format_exc()}\n"
                self.log_message(error_msg[:500])  # Limit log size
                self.move_to_error_folder(filename, file_path)
                return False
            finally:
                # Cleanup: remove from pending set when done
                with thread_lock:
                    self._pending_futures.discard(filename)
        
        # Submit to async processor for non-blocking execution
        future = self.async_processor.submit(process_task)
        
        # Track pending operation
        with thread_lock:
            self._pending_futures.add(filename)
        
        # Add completion callback for cleanup
        def on_complete(fut):
            with thread_lock:
                self._pending_futures.discard(filename)
            try:
                fut.result()  # This will re-raise any exception
            except Exception as e:
                self.log_message(f"❌ فشل معالجة {filename}: {str(e)[:200]}")
            finally:
                # Increment cleanup counter and trigger if threshold reached
                self.files_since_cleanup += 1
                if self.files_since_cleanup >= 10:
                    self.after(0, self.deep_memory_cleanup)
        
        future.add_done_callback(on_complete)
        
        # Log queue status periodically
        pending_count = len(self._pending_futures)
        if pending_count > 10:
            self.log_message(f"⚡ الملفات قيد المعالجة: {pending_count}...")
    
    def process_incoming_file(self, filename, file_path):
        """Process incoming file with DETERMINISTIC workflow (100% Manual Parcel Entry)."""
        try:
            # 🎯 التحقق الحتمي: يجب تحديد رقم القطعة يدوياً أولاً
            if self.current_parcel is None:
                self.log_message(f"🚫 رفض {filename}: لم يتم تحديد رقم القطعة!")
                # نقل الملف لمجلد UNASSIGNED
                unassigned_folder = os.path.join(self.scan_folder, "UNASSIGNED")
                os.makedirs(unassigned_folder, exist_ok=True)
                dest_path = os.path.join(unassigned_folder, filename)
                shutil.move(file_path, dest_path)
                return
            
            # استخراج النص
            text = extract_text_fast(file_path)
            if not text.strip():
                self.log_message(f"⚠️ تنبيه: الملف {filename} فارغ. تم تحويله للـ ERRORS.")
                self.move_to_error_folder(filename, file_path)
                return
            
            # التصنيف الذكي
            found_types, ai_debug_report = detect_doc_type_fuzzy(text, threshold=75)
            self.log_message(ai_debug_report)
            
            # تحديد نوع الوثيقة
            doc_type = "UNKNOWN"
            if found_types:
                doc_type = list(found_types)[0]
            
            # معالجة حالات خاصة
            if doc_type == "PV_TEXT" and "PLAN" in found_types:
                doc_type = "PV_AQUIESSEMENT_READY"
            
            # إنشاء مجلد القطعة
            parcel_folder = os.path.join(self.scan_folder, f"P{self.current_parcel}")
            os.makedirs(parcel_folder, exist_ok=True)
            
            # 📝 تسمية حتمية: P{PARCEL}-{TYPE}.pdf
            suffix_map = {
                "IF1": "IF1",
                "ACTE": "ACTE",
                "ORIGINE": "ORIGINE",
                "PV_TEXT": "PV",
                "PLAN": "PLAN",
                "PV_AQUIESSEMENT_READY": "PV-AQUIESSEMENT"
            }
            
            if doc_type in suffix_map:
                new_name = f"P{self.current_parcel}-{suffix_map[doc_type]}.pdf"
                dest_path = self._get_unique_dest_path(parcel_folder, new_name.replace('.pdf', ''))
                
                if move_file_safe(file_path, dest_path):
                    self.update_count()
                    log_to_db("N/A", self.current_parcel, suffix_map[doc_type], os.path.basename(dest_path))
                    self.log_message(f"✅ تم فرز: {os.path.basename(dest_path)} ⬅️ القطعة {self.current_parcel}")
            else:
                # نوع غير معروف
                self.move_to_error_folder(filename, file_path)
                
        except Exception as e:
            self.log_message(f"❌ خطأ في معالجة {filename}: {str(e)}")
            self.move_to_error_folder(filename, file_path)
    
    def check_and_merge_pv_plan(self):
        """Check for PV_TEXT and PLAN pairs to merge."""
        try:
            merges_to_do = []
            with thread_lock:
                for parcelle, room in list(self.session_waiting_room.items()):
                    if "PV_TEXT" in room and "PLAN" in room:
                        merges_to_do.append((parcelle, room["PV_TEXT"], room["PLAN"]))
            
            for parcelle, txt_data, pln_data in merges_to_do:
                parcelle_folder = os.path.join(self.scan_folder, f"P{parcelle}")
                os.makedirs(parcelle_folder, exist_ok=True)
                dest_path = self._get_unique_dest_path(parcelle_folder, f"P{parcelle}-PV-AQUIESSEMENT")
                
                if merge_pdfs_safe(txt_data['path'], pln_data['path'], dest_path):
                    try:
                        os.remove(txt_data['path'])
                        os.remove(pln_data['path'])
                    except:
                        pass
                    with thread_lock:
                        self.session_waiting_room[parcelle].clear()
                        del self.session_waiting_room[parcelle]
                    self.update_count()
                    log_to_db("N/A", parcelle, "PV-AQUIESSEMENT", os.path.basename(dest_path))
                    self.log_message(f"🧩 اندماج مضغوط لـ P{parcelle} ⬅️ {os.path.basename(dest_path)}\n")
        except:
            pass
    
    def _wait_for_pending_operations(self, timeout=10):
        """Wait for pending async operations to complete during shutdown."""
        start = time.time()
        while time.time() - start < timeout:
            with thread_lock:
                if not self._pending_futures:
                    return True
            time.sleep(0.5)
        
        pending_count = len(self._pending_futures)
        if pending_count > 0:
            self.log_message(f"⚠️ {pending_count} عملية لم تكتمل خلال مهلة الإيقاف")
        return pending_count == 0
    
    def on_closing(self):
        """Graceful shutdown handler."""
        self.log_message("🔄 جاري إيقاف النظام بأمان...")
        self.stop_monitoring()
        self._wait_for_pending_operations(timeout=15)
        
        # Shutdown async processor
        try:
            self.async_processor.shutdown()
        except:
            pass
        
        self.log_message("✅ تم إيقاف النظام بنجاح")
        self.destroy()

# ==========================================
# Entry Point
# ==========================================
if __name__ == "__main__":
    app = QuantumProcessorApp()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()
