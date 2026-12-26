"""Generate local, fictional source files for the three-step case."""
import pymupdf as pdf
from PIL import Image, ImageDraw, ImageFont
from app.services.redaction_service import png


def documents() -> list[tuple[str, bytes]]:
    """Use synthetic attributes present in the default reference population."""
    files = []
    for title, name, field, body in [
        ("Hospital letter", "Ravi Kumar Reddy", "Age: 34", "The patient attended a routine checkup."),
        ("Job reference", "R. K. Reddy", "Occupation: Accountant", "This letter confirms the role held by the employee."),
    ]:
        with pdf.open() as doc:
            page = doc.new_page(width=480, height=340)
            page.draw_rect((0, 0, 480, 75), fill=(.08, .14, .29))
            page.insert_text((30, 48), title, fontsize=22, color=(1, 1, 1))
            for i, line in enumerate([f"Name: {name}", field, body]):
                page.insert_text((30, 120+i*50), line, fontsize=14)
            files.append((title.lower().replace(" ", "-")+".pdf", doc.tobytes()))
    image = Image.new("RGB", (1000, 480), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1000, 95), fill="#17264a")
    for i, line in enumerate(["Utility bill", "Name: Reddy, Ravi", "PIN: 500081", "Payment received"]):
        draw.text((55, 20+i*110), line, font=ImageFont.load_default(size=46),
                  fill="white" if not i else "#142244")
    files.append(("utility-bill.png", png(image)))
    return files
