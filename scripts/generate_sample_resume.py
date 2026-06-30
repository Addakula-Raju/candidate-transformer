"""One-off script that generates ``sample_data/sample_resume.pdf``.

This is a *fixture generator*, not part of the pipeline itself -- it is
kept here (rather than under ``src/``) so it is obvious it is only used
to produce the sample/test PDF input, run once during repository setup.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

OUTPUT_PATH = Path(__file__).parent.parent / "sample_data" / "sample_resume.pdf"

RESUME_LINES = [
    ("name", "Raju Kumar"),
    ("headline", "AI/ML Engineer & Backend Developer (Spring Boot)"),
    ("location", "Hyderabad, Telangana, India"),
    ("contact", "Email: raju.kumar@example.com | Phone: +91 98765 12345"),
    ("links", "LinkedIn: linkedin.com/in/rajukumar | GitHub: github.com/rajukumar"),
    ("section", "SUMMARY"),
    (
        "body",
        "Graduating Computer Science Engineering (AI & ML) student with hands-on experience "
        "building production-grade backend services and machine learning pipelines.",
    ),
    ("section", "SKILLS"),
    (
        "body",
        "Python, Java, Spring Boot, Machine Learning, Natural Language Processing, SQL, "
        "PostgreSQL, AWS, Docker, Git, REST APIs",
    ),
    ("section", "EXPERIENCE"),
    ("body", "Software Engineering Intern - Acme Technologies"),
    ("body", "Jan 2025 - Present"),
    ("body", "- Built and shipped backend microservices using Spring Boot and PostgreSQL."),
    ("body", "- Designed REST APIs consumed by three internal teams."),
    ("body", "Machine Learning Intern - DataWorks Labs"),
    ("body", "Jun 2024 - Dec 2024"),
    ("body", "- Trained and deployed NLP classification models for support-ticket triage."),
    ("section", "EDUCATION"),
    ("body", "Bachelor of Technology in Computer Science Engineering (AI & ML)"),
    ("body", "Vardhaman College of Engineering"),
    ("body", "2022 - 2026"),
]


def build_resume_pdf() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle("Name", parent=styles["Title"], fontSize=18, spaceAfter=4)
    section_style = ParagraphStyle(
        "Section", parent=styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4
    )
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10, leading=14)

    doc = SimpleDocTemplate(
        str(OUTPUT_PATH),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    story = []
    for kind, text in RESUME_LINES:
        if kind == "name":
            story.append(Paragraph(text, name_style))
        elif kind == "section":
            story.append(Paragraph(text, section_style))
        else:
            story.append(Paragraph(text, body_style))
            story.append(Spacer(1, 2))

    doc.build(story)
    print(f"Generated sample resume PDF at: {OUTPUT_PATH}")


if __name__ == "__main__":
    build_resume_pdf()
