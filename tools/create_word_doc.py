from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from pathlib import Path
from PIL import Image
import datetime

DESKTOP = Path.home() / "Desktop"
PROJECT = Path(r"C:\Users\Asus\Desktop\prescription-reader")
SCREENSHOTS = PROJECT / "screenshots"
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

def main():
    doc = Document()

    # Title
    title = doc.add_heading("Roshtaty - Prescription Reader", 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = doc.add_paragraph("Screenshots & Explanation")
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
        "and special instructions."
    )
    doc.add_paragraph()

    # Screenshots
    doc.add_heading("Screenshots with Explanations", level=1)

    for filename, heading_text, explanation in EXPLANATIONS:
        img_path = SCREENSHOTS / filename
        if not img_path.exists():
            continue

        doc.add_heading(heading_text, level=2)
        doc.add_paragraph(explanation)

        # Add image - scale to fit page
        try:
            img = Image.open(img_path)
            width, height = img.size
            # Scale to max width 6 inches
            max_width = Inches(6)
            aspect_ratio = height / width if width > 0 else 1
            doc.add_picture(str(img_path), width=max_width)
            last_paragraph = doc.paragraphs[-1]
            last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        except Exception as e:
            doc.add_paragraph(f"[Image could not be inserted: {e}]")

        doc.add_paragraph()
        doc.add_page_break()

    doc.save(str(OUT))
    print(f"Created: {OUT}")

if __name__ == "__main__":
    main()
