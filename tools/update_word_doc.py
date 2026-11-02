from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from pathlib import Path
from PIL import Image
import datetime

DESKTOP = Path.home() / "Desktop"
PROJECT = Path(r"C:\Users\Asus\Desktop\prescription-reader")
SCREENSHOTS = PROJECT / "screenshots"
CODE_SCREENSHOTS = SCREENSHOTS / "code"
OUT = DESKTOP / "Roshtaty - Prescription Reader Screenshots and Explanation.docx"

EXPLANATIONS = [
    ("01-upload-empty.png", "01. Landing Page – Empty Upload State",
     "This is the Roshtaty homepage. It shows the hero section explaining the app, a list of key benefits (private, structured results, fast), and the two-panel layout: the left panel is the upload section in its default state with a drag-and-drop zone, while the right panel shows the empty results placeholder waiting for a prescription to be scanned."),
    ("02-upload-selected.png", "02. Upload Section – Prescription Selected",
     "After choosing or dropping an image, the dropzone is replaced by a file preview card showing the selected prescription thumbnail, filename, and file size. The 'Extract prescription' button becomes active, ready to run OCR on the uploaded image."),
    ("03-results.png", "03. Scan Results – Full Result View",
     "After scanning, the results panel shows a completed status with OCR confidence, number of medicines found, and processing time. The medicine list is structured with each entry showing the medicine name, strength, form badge, and a grid with Dose, Frequency, and Duration. Patient metadata (name, date) and source filename are also displayed at the top."),
    ("03b-results-workspace.png", "03b. Workspace View – Scanner Panels Focus",
     "A focused view of the main workspace showing both panels side by side. This highlights the clean two-column layout: upload controls on the left, and the organized prescription summary on the right."),
    ("04-results-full.png", "04. Full Page View – Results With Additional Sections",
     "The complete page view including the hero, workspace with results, the 'Recent scans' (history) section, and the 'How it works' section at the bottom. This demonstrates the full app flow and supporting content."),
    ("05-history.png", "05. Recent Scans – History Section",
     "The history section shows previously scanned prescriptions saved locally in the browser. Each history card displays a thumbnail, patient/clinic name, date/time, medicine count, and OCR confidence. Users can click any card to restore a past scan result."),
    ("05b-history-section.png", "05b. History Section – Close-Up",
     "A closer view of the Recent scans cards, showing multiple saved prescriptions (Northbridge Medical Center and Al Shifa Children's Clinic) with their respective details and badges."),
    ("06-results-sample-2.png", "06. Results – Second Sample Prescription (Pediatrics)",
     "Results from scanning the second sample prescription (Al Shifa Children's Clinic). It correctly extracts medicines like Zithromax, Ventolin (with 'As needed' instruction), and Cetirizine (with 'At bedtime' instruction), showing how the parser handles different formats and special instructions."),
    ("07-results-sample-2-full.png", "07. Full Page View – Second Sample",
     "Full-page view of the app displaying the results for the pediatric sample prescription, along with history and supporting sections."),
    ("08-mobile-results.png", "08. Mobile Responsive View – Results",
     "The app is fully responsive. On mobile (390px width), the layout stacks vertically with the upload panel followed by the results panel. The medicine cards, stats, and action buttons adapt cleanly to the smaller screen."),
    ("09-mobile-full.png", "09. Mobile Full Page View",
     "Complete mobile view of the Roshtaty app showing the stacked layout across the hero, workspace, history, and how-it-works sections."),
]

CODE_EXPLANATIONS = [
    ("code-01-frontend-index.html.png", "10. Source Code – Frontend HTML Structure",
     "The HTML structure defines the complete user interface of Roshtaty. It includes the header with branding, hero section with features, the two-panel workspace (upload and results), history section, how-it-works guide, footer, and all necessary UI elements with proper semantic markup and accessibility attributes."),
    ("code-02-frontend-style.css.png", "11. Source Code – Frontend CSS Styling",
     "The CSS file implements the modern, clean design system with CSS variables for colors, spacing, and shadows. It features responsive layouts using CSS Grid and Flexbox, smooth animations, hover effects, and mobile breakpoints to ensure the app looks great on all devices."),
    ("code-03-frontend-script.js.png", "12. Source Code – Frontend JavaScript Logic",
     "The JavaScript handles all client-side functionality: file upload with drag-and-drop, image preview, API communication with the Flask backend, dynamic result rendering, localStorage-based scan history, copy to clipboard, CSV/TXT export, and sample prescription loading."),
    ("code-04-backend-app.py.png", "13. Source Code – Backend Flask API",
     "The Flask application serves the frontend as static files and provides REST API endpoints. It handles file uploads with validation, processes images through OCR, parses results, manages temporary file storage with automatic cleanup, and includes proper error handling and CORS support."),
    ("code-05-backend-ocr.py.png", "14. Source Code – OCR Engine with OpenCV",
     "The OCR module uses OpenCV for advanced image preprocessing including EXIF orientation correction, upscaling, noise reduction with fastNlMeansDenoising, CLAHE enhancement, and multiple thresholding techniques (Otsu and Adaptive). It runs Tesseract with different preprocessing variants and page segmentation modes to maximize accuracy."),
    ("code-06-backend-parser.py.png", "15. Source Code – Prescription Parser",
     "The parser uses regex patterns to intelligently extract structured information from raw OCR text. It identifies medicine names, strengths, dosage forms, doses, frequencies (including abbreviations like BD, TDS, PRN), durations, and special instructions. It also extracts patient information like name, age, date, and doctor details."),
    ("code-07-backend-requirements.txt.png", "16. Source Code – Python Dependencies",
     "The requirements file lists all Python packages needed to run the application: Flask and Flask-CORS for the web server, OpenCV for image processing, pytesseract for OCR, Pillow for image handling, and NumPy for numerical operations."),
]

def main():
    doc = Document()

    # Title
    title = doc.add_heading("Roshtaty - Prescription Reader", 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = doc.add_paragraph("Screenshots & Source Code Explanation")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle.runs[0]
    subtitle_run.font.size = Pt(16)
    subtitle_run.font.color.rgb = RGBColor(100, 100, 100)

    doc.add_paragraph()
    date_para = doc.add_paragraph(f"Generated on: {datetime.datetime.now().strftime('%B %d, %Y')}")
    date_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()

    # Overview
    doc.add_heading("Overview", level=1)
    overview = doc.add_paragraph(
        "Roshtaty is a web-based prescription reader that uses OCR (Tesseract) with OpenCV preprocessing "
        "to extract and structure information from prescription images. It converts raw text into a clean, "
        "organized list of medicines with details like name, strength, dosage form, dose, frequency, duration, "
        "and special instructions. The application features a modern responsive UI, local scan history, "
        "and export functionality."
    )
    doc.add_paragraph()

    # App Screenshots
    doc.add_heading("Application Screenshots with Explanations", level=1)

    for filename, heading_text, explanation in EXPLANATIONS:
        img_path = SCREENSHOTS / filename
        if not img_path.exists():
            continue

        doc.add_heading(heading_text, level=2)
        doc.add_paragraph(explanation)

        try:
            max_width = Inches(6.5)
            doc.add_picture(str(img_path), width=max_width)
            last_paragraph = doc.paragraphs[-1]
            last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        except Exception as e:
            doc.add_paragraph(f"[Image could not be inserted: {e}]")

        doc.add_paragraph()
        doc.add_page_break()

    # Code Screenshots
    doc.add_heading("Source Code Screenshots with Explanations", level=1)
    doc.add_paragraph("The following screenshots show the actual source code files that make up the Roshtaty application, demonstrating the implementation details of both frontend and backend components.")
    doc.add_paragraph()

    for filename, heading_text, explanation in CODE_EXPLANATIONS:
        img_path = CODE_SCREENSHOTS / filename
        if not img_path.exists():
            continue

        doc.add_heading(heading_text, level=2)
        doc.add_paragraph(explanation)

        try:
            max_width = Inches(6.5)
            doc.add_picture(str(img_path), width=max_width)
            last_paragraph = doc.paragraphs[-1]
            last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        except Exception as e:
            doc.add_paragraph(f"[Image could not be inserted: {e}]")

        doc.add_paragraph()
        doc.add_page_break()

    # Conclusion
    doc.add_heading("Conclusion", level=1)
    conclusion = doc.add_paragraph(
        "Roshtaty provides a complete solution for digitizing and structuring prescription information. "
        "The combination of advanced image preprocessing, intelligent OCR, and smart parsing ensures accurate "
        "extraction of medicine details. The clean, user-friendly interface makes it accessible to everyone, "
        "while features like history tracking and export options add practical utility."
    )

    doc.save(str(OUT))
    print(f"Updated: {OUT}")
    print(f"Total screenshots: {len(EXPLANATIONS) + len(CODE_EXPLANATIONS)}")

if __name__ == "__main__":
    main()
