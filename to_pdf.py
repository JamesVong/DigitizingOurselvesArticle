import os
import re
import requests
from io import BytesIO
from reportlab.lib.pagesizes import LETTER
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER
from PIL import Image as PilImage

# We use Matplotlib to render LaTeX to images for BLOCK math ($$ ... $$)
import matplotlib
matplotlib.use('Agg') 
import matplotlib.pyplot as plt

# Configuration
INPUT_FILE = "article.txt"
OUTPUT_FILE = "Digitizing_Ourselves.pdf"
MAX_CONTENT_WIDTH = 460

# --- 1. Helper: LaTeX to Image (Block Math only) ---
def render_latex_to_image(latex_str, fontsize=14, dpi=200):
    if not latex_str or latex_str.strip() == "":
        return None
    try:
        fig = plt.figure(figsize=(0.1, 0.1))
        clean_latex = latex_str.replace('$', '')
        # Render math centered
        fig.text(0.5, 0.5, f"${clean_latex}$", fontsize=fontsize, 
                 ha='center', va='center')
        
        buf = BytesIO()
        fig.savefig(buf, format='png', dpi=dpi, bbox_inches='tight', transparent=True)
        plt.close(fig)
        buf.seek(0)
        
        pil_img = PilImage.open(buf)
        w, h = pil_img.size
        
        scale_factor = 0.5 
        display_width = w * scale_factor
        display_height = h * scale_factor

        if display_width > MAX_CONTENT_WIDTH:
            ratio = MAX_CONTENT_WIDTH / float(display_width)
            display_width = MAX_CONTENT_WIDTH
            display_height = display_height * ratio

        return Image(buf, width=display_width, height=display_height)
    except Exception as e:
        print(f"Failed to render Block LaTeX: '{latex_str}' | Error: {e}")
        return None

# --- 2. Helper: Inline Math Parser ---
def format_inline_math(text):
    """
    Parses a string, finds segments between $...$, and converts 
    LaTeX syntax to ReportLab XML tags (<sub>, <super>) and Unicode.
    """
    
    # Map of common LaTeX symbols to Unicode
    symbol_map = {
        r'\mathcal{F}': 'F', # Script F usually just represented as F or fancy F
        r'\Pi': 'Π',
        r'\theta': 'θ',
        r'\cdot': '⋅',
        r'\times': '×',
        r'\sim': '~',
        r'\le': '≤',
        r'\ge': '≥',
        r'\in': '∈',
        r'\int': '∫',
        r'\mathrm{d}': 'd',
        r'\|': '|', 
        r'\ ': ' ',
        r'\_': '_'
    }

    def process_math_segment(match):
        content = match.group(1) # The stuff inside $...$
        
        # 1. Clean wrappers: \mathrm{x} -> x
        content = re.sub(r'\\mathrm\{([^}]+)\}', r'\1', content)
        content = re.sub(r'\\mathcal\{([^}]+)\}', r'\1', content)
        content = re.sub(r'\\mathbf\{([^}]+)\}', r'<b>\1</b>', content)
        
        # 2. Replace Symbols
        for latex, char in symbol_map.items():
            content = content.replace(latex, char)
            
        # 3. Handle Subscripts: _{text} or _t
        # Case A: _{...}
        content = re.sub(r'_\{([^}]+)\}', r'<sub>\1</sub>', content)
        # Case B: _x (single char)
        content = re.sub(r'_([a-zA-Z0-9θΠ])', r'<sub>\1</sub>', content)
        
        # 4. Handle Superscripts: ^{text} or ^t
        content = re.sub(r'\^\{([^}]+)\}', r'<super>\1</super>', content)
        content = re.sub(r'\^([a-zA-Z0-9])', r'<super>\1</super>', content)
        
        # 5. Handle \left and \right brackets (remove commands, keep brackets)
        content = content.replace(r'\left', '').replace(r'\right', '')
        
        # 6. Return wrapped in Italics (standard for math variables)
        return f"<i>{content}</i>"

    # Regex finds $...$ and runs process_math_segment on it
    # We use non-greedy matching .*?
    return re.sub(r'\$(.*?)\$', process_math_segment, text)


# --- 3. Helper: Image Download ---
def get_web_image(url):
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        img_data = BytesIO(response.content)
        
        pil_img = PilImage.open(img_data)
        width, height = pil_img.size
        aspect = height / float(width)

        if width > MAX_CONTENT_WIDTH:
            d_width = MAX_CONTENT_WIDTH
            d_height = MAX_CONTENT_WIDTH * aspect
        else:
            d_width = width
            d_height = height
            
        return Image(img_data, width=d_width, height=d_height)
    except Exception as e:
        print(f"Could not download image {url}: {e}")
        return None

# --- 4. Helper: XML Escaping ---
def escape_xml(text):
    text = text.replace('&', '&amp;')
    text = text.replace('<', '&lt;')
    text = text.replace('>', '&gt;')
    return text

def create_pdf():
    if not os.path.exists(INPUT_FILE):
        print(f"Error: {INPUT_FILE} not found.")
        return

    doc = SimpleDocTemplate(
        OUTPUT_FILE,
        pagesize=LETTER,
        rightMargin=72, leftMargin=72,
        topMargin=72, bottomMargin=72
    )
    
    styles = getSampleStyleSheet()
    
    styles.add(ParagraphStyle(name='CustomTitle', parent=styles['Title'], fontSize=24, spaceAfter=24, leading=28))
    styles.add(ParagraphStyle(name='SubHeader', parent=styles['Heading2'], fontSize=16, spaceBefore=18, spaceAfter=8, textColor=colors.midnightblue))
    styles.add(ParagraphStyle(name='MinorHeader', parent=styles['Heading3'], fontSize=14, spaceBefore=12, spaceAfter=6))
    styles.add(ParagraphStyle(name='CustomBody', parent=styles['Normal'], fontSize=11, leading=16, spaceAfter=12, alignment=TA_JUSTIFY))
    styles.add(ParagraphStyle(
        name='CustomQuote', parent=styles['Normal'], 
        fontSize=11, leading=15, spaceAfter=12, 
        leftIndent=30, rightIndent=30, 
        textColor=colors.dimgrey, fontName='Helvetica-Oblique'
    ))

    story = []

    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    in_math_block = False
    math_buffer = []

    for line in lines:
        line = line.strip()
        if not line: continue

        # --- State Machine for Block Math ($$ ... $$) ---
        if line == "$$":
            if in_math_block:
                # Render accumulated block
                tex_content = " ".join(math_buffer)
                print(f"Rendering Block Math: {tex_content[:20]}...")
                math_img = render_latex_to_image(tex_content)
                if math_img:
                    math_img.hAlign = 'CENTER'
                    story.append(Spacer(1, 5))
                    story.append(math_img)
                    story.append(Spacer(1, 12))
                in_math_block = False
                math_buffer = []
            else:
                in_math_block = True
                math_buffer = []
            continue
        
        if line.startswith("$$") and line.endswith("$$") and len(line) > 2:
            tex_content = line.replace("$$", "").strip()
            print(f"Rendering Block Math: {tex_content[:20]}...")
            math_img = render_latex_to_image(tex_content)
            if math_img:
                math_img.hAlign = 'CENTER'
                story.append(Spacer(1, 5))
                story.append(math_img)
                story.append(Spacer(1, 12))
            continue

        if in_math_block:
            math_buffer.append(line)
            continue

        # --- Standard Content ---

        # 1. Images
        if line.startswith("http") and any(ext in line for ext in ['.jpg', '.png', '.jpeg']):
            print(f"Downloading image: {line}")
            img = get_web_image(line)
            if img:
                story.append(Spacer(1, 10))
                story.append(img)
                story.append(Spacer(1, 10))
            continue

        # 2. Titles/Headers
        if line.startswith("**") and line.endswith("**"):
            txt = escape_xml(line.replace("**", ""))
            story.append(Paragraph(txt, styles['CustomTitle']))
            continue
            
        if line.startswith("### "):
            txt = escape_xml(line.replace("### ", ""))
            story.append(Paragraph(txt, styles['SubHeader']))
            continue
            
        if line.startswith("#### ") or line in ["Reconstruction", "Generation", "Head", "Body", "Prior-free", "Prior-guided", "End"]:
            txt = line.replace("#### ", "")
            txt = escape_xml(txt)
            story.append(Paragraph(txt, styles['MinorHeader']))
            continue

        # 3. Blockquotes
        style_to_use = styles['CustomBody']
        if line.startswith(">"):
            style_to_use = styles['CustomQuote']
            line = line.replace(">", "").strip()

        # 4. Text Processing
        # Step A: Escape XML characters to prevent crashes
        processed_line = escape_xml(line)
        
        # Step B: Handle Bold (**...**)
        processed_line = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', processed_line)
        
        # Step C: Handle Inline Math ($...$)
        # This converts LaTeX to <sub>, <super>, and Unicode
        processed_line = format_inline_math(processed_line)

        try:
            story.append(Paragraph(processed_line, style_to_use))
        except Exception as e:
            print(f"Error parsing paragraph: {line[:30]}... | {e}")

    print("Building PDF...")
    try:
        doc.build(story)
        print(f"Success! PDF saved to {OUTPUT_FILE}")
    except Exception as e:
        print(f"Error building PDF: {e}")

if __name__ == "__main__":
    create_pdf()