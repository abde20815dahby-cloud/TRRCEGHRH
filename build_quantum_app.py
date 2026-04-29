"""
Quantum OCR Application Build Script
Builds the modular app into a clean, standalone executable folder.
"""
import sys
# Fix Windows console UTF-8 encoding for emoji/Arabic support
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

import os
import shutil
import subprocess
from pathlib import Path

# ==========================================
# ⚙️ Configuration
# ==========================================
APP_NAME = "Quantum_OCR"
MAIN_SCRIPT = "main.py"

# Source folder (where your Python files are)
SOURCE_DIR = r"C:\SCAN"

# Output directory (clean release folder)
OUTPUT_DIR = r"C:\SCAN\Quantum_Release"

# Build directory (temporary, will be cleaned)
BUILD_DIR = r"C:\SCAN\build"

# ==========================================
# 📦 Required Data Files Configuration
# ==========================================
# CustomTkinter themes path detection
def find_customtkinter_path():
    """Find the customtkinter installation path for --add-data."""
    try:
        import customtkinter as ctk
        ctk_path = os.path.dirname(ctk.__file__)
        return ctk_path
    except ImportError:
        print("❌ customtkinter not found. Please install it first: pip install customtkinter")
        sys.exit(1)

# ==========================================
# 🧹 Cleanup Functions
# ==========================================
def clean_output_directory():
    """Remove old build artifacts."""
    print("🧹 Cleaning output directories...")
    dirs_to_clean = [OUTPUT_DIR, BUILD_DIR, os.path.join(SOURCE_DIR, "dist")]
    for dir_path in dirs_to_clean:
        if os.path.exists(dir_path):
            try:
                shutil.rmtree(dir_path)
                print(f"   ✅ Removed: {dir_path}")
            except Exception as e:
                print(f"   ⚠️ Could not remove {dir_path}: {e}")

def create_output_structure():
    """Create clean output directory structure."""
    print(f"📁 Creating output directory: {OUTPUT_DIR}")
    os.makedirs(OUTPUT_DIR, exist_ok=True)

# ==========================================
# 🔧 Build Configuration
# ==========================================
def build_command():
    """Generate and execute PyInstaller command."""
    
    ctk_path = find_customtkinter_path()
    print(f"🔍 Found customtkinter at: {ctk_path}")
    
    # PyInstaller command components
    cmd = [
        sys.executable, "-m", "PyInstaller",
        
        # Main script
        os.path.join(SOURCE_DIR, MAIN_SCRIPT),
        
        # Output name
        "--name", APP_NAME,
        
        # Directory mode (faster loading for PaddleOCR/PyTorch)
        "--onedir",
        
        # Windowed application (no console window)
        "--noconsole",
        
        # Clean build
        "--clean",
        
        # Output directory
        "--distpath", OUTPUT_DIR,
        
        # Build directory (temporary)
        "--workpath", BUILD_DIR,
        
        # Add customtkinter assets
        "--add-data", f"{ctk_path}{os.pathsep}customtkinter",
        
        # Add Tesseract OCR data (if needed)
        # "--add-data", r"C:\Program Files\Tesseract-OCR\tessdata;tessdata",
        
        # Hidden imports (ensure all modules are included)
        "--hidden-import", "customtkinter",
        "--hidden-import", "tkinterdnd2",
        "--hidden-import", "watchdog",
        "--hidden-import", "paddleocr",
        "--hidden-import", "pytesseract",
        "--hidden-import", "fitz",  # PyMuPDF
        "--hidden-import", "rapidfuzz",
        "--hidden-import", "numpy",
        "--hidden-import", "PIL",
        "--hidden-import", "cv2",  # opencv-python
        "--hidden-import", "torch",
        "--hidden-import", "pikepdf",
        "--hidden-import", "sqlite3",
        
        # Collect all submodules from critical packages
        "--collect-all", "paddleocr",
        "--collect-all", "paddlepaddle",
        "--collect-all", "customtkinter",
        "--collect-all", "rapidfuzz",
        
        # Copy metadata for version info
        "--copy-metadata", "paddleocr",
        "--copy-metadata", "paddlepaddle",
        
        # Icon (optional - uncomment if you have an icon)
        # "--icon", os.path.join(SOURCE_DIR, "app_icon.ico"),
    ]
    
    return cmd

def run_build():
    """Execute the build process."""
    print("\n" + "=" * 60)
    print("🔨 QUANTUM OCR APPLICATION BUILDER")
    print("=" * 60)
    
    # Verify source files exist
    print("\n📋 Checking source files...")
    required_files = [
        "main.py", "config.py", "database.py", "pdf_utils.py",
        "ocr_engine.py", "app_logic.py", "async_worker.py"
    ]
    
    for file in required_files:
        file_path = os.path.join(SOURCE_DIR, file)
        if os.path.exists(file_path):
            print(f"   ✅ {file}")
        else:
            print(f"   ❌ {file} - NOT FOUND!")
            return False
    
    # Clean previous builds
    clean_output_directory()
    create_output_structure()
    
    # Generate build command
    cmd = build_command()
    
    print("\n🔧 Running PyInstaller...")
    print("   Command:")
    print("   " + " ".join(f'"{arg}"' if " " in str(arg) else str(arg) for arg in cmd))
    print()
    
    # Execute build
    try:
        result = subprocess.run(
            cmd,
            cwd=SOURCE_DIR,
            capture_output=False,
            text=True
        )
        
        if result.returncode != 0:
            print("\n❌ Build failed!")
            return False
        
        print("\n" + "=" * 60)
        print("✅ BUILD SUCCESSFUL!")
        print("=" * 60)
        
        # Move the executable to a cleaner location
        exe_dir = os.path.join(OUTPUT_DIR, APP_NAME)
        if os.path.exists(exe_dir):
            print(f"\n📦 Output location: {exe_dir}")
            print(f"🚀 Executable: {os.path.join(exe_dir, APP_NAME + '.exe')}")
            
            # Create a launcher shortcut info file
            launcher_info = os.path.join(OUTPUT_DIR, "LAUNCH_INFO.txt")
            with open(launcher_info, "w", encoding="utf-8") as f:
                f.write(f"Quantum OCR Application\n")
                f.write(f"======================\n\n")
                f.write(f"To run the application:\n")
                f.write(f"  1. Navigate to: {exe_dir}\n")
                f.write(f"  2. Run: {APP_NAME}.exe\n\n")
                f.write(f"Note: Ensure Tesseract OCR is installed at:\n")
                f.write(f"  C:\\Program Files\\Tesseract-OCR\\tesseract.exe\n")
            
            print(f"📝 Launcher info saved to: {launcher_info}")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Build error: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        # Cleanup build temp directory
        if os.path.exists(BUILD_DIR):
            try:
                shutil.rmtree(BUILD_DIR)
                print(f"\n🧹 Cleaned up temporary build files")
            except:
                pass

def main():
    """Main entry point."""
    print("Quantum OCR Build Script")
    print("This will package your modular application into an executable folder.\n")
    
    # Check if PyInstaller is installed
    try:
        import PyInstaller
        print(f"✅ PyInstaller found (version: {PyInstaller.__version__})")
    except ImportError:
        print("❌ PyInstaller not found!")
        print("\nPlease install it first:")
        print("  pip install pyinstaller")
        sys.exit(1)
    
    # Run build
    success = run_build()
    
    if success:
        print("\n" + "=" * 60)
        print("🎉 BUILD COMPLETE!")
        print("=" * 60)
        print(f"\nYour application is ready at:\n  {OUTPUT_DIR}")
        print("\nYou can now:")
        print("  1. Zip the 'Quantum_Release' folder for distribution")
        print("  2. Move it to any clean location")
        print("  3. Delete the old messy workspace if desired")
    else:
        print("\n❌ BUILD FAILED - Check errors above")
        sys.exit(1)

if __name__ == "__main__":
    main()
