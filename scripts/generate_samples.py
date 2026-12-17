"""Regenerate the two fictional CIMs without network access."""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
LABELS = ("Revenue", "Gross profit", "EBITDA", "Adjusted EBITDA", "Net profit")


def generate(
    path: Path, name: str, facts: list[str], rows: list[list[int]], terms: list[str]
) -> None:
    """Write a two-page, reproducible broker brief in AUD."""
    doc = Canvas(str(path), pagesize=A4, invariant=1)
    doc.setTitle(f"Sample – fictional | {name}")
    for page, lines in enumerate((facts, terms), 1):
        doc.setFillColorRGB(0.04, 0.19, 0.24)
        doc.rect(0, 708, 596, 134, fill=1, stroke=0)
        doc.setFillColorRGB(1, 1, 1)
        doc.setFont("Helvetica-Bold", 11)
        doc.drawString(44, 798, "Sample – fictional")
        doc.drawRightString(
            550, 798, f"CONFIDENTIAL INFORMATION MEMORANDUM   /   {page}"
        )
        doc.setFont("Helvetica-Bold", 24)
        doc.drawString(44, 745, name)
        doc.setFillColorRGB(0.04, 0.19, 0.24)
        doc.setFont("Helvetica-Bold", 16)
        doc.drawString(
            44, 658, "Business overview" if page == 1 else "Financial summary (AUD)"
        )
        y = 620
        if page == 2:
            doc.setFont("Helvetica-Bold", 11)
            for i, year in enumerate(("FY2023", "FY2024", "FY2025")):
                doc.drawRightString(318 + i * 114, y, year)
            doc.setFont("Helvetica", 11)
            for label, values in zip(LABELS, rows, strict=True):
                y -= 32
                doc.drawString(44, y, label)
                for i, amount in enumerate(values):
                    doc.drawRightString(318 + 114 * i, y, f"A${amount * 1000:,}")
            y -= 52
        doc.setFont("Helvetica", 11)
        for line in lines:
            doc.drawString(44, y, line)
            y -= 32
        doc.showPage()
    doc.save()


def main(directory: Path = SAMPLES) -> None:
    """Create a clean opportunity and a higher-risk opportunity."""
    directory.mkdir(exist_ok=True, parents=True)
    generate(
        directory / "cim_fire_protection.pdf",
        "Ember Vale Fire Protection",
        [
            "Industry: Fire safety services",
            "Location: Melbourne, VIC",
            "Year founded: 2008",
            "Ownership: Two equal shareholders",
            "Reason for sale: Shareholder retirement",
            "Employees: 42",
            "Services: Sprinkler testing, fire door inspections and compliance reporting",
            "Customers: 180 commercial property managers",
            "Largest customer: 12%",
            "Recurring revenue: 78%",
            "Operations: Regional managers oversee field technicians and renewals.",
        ],
        [
            [7200, 8000, 8800],
            [3500, 4000, 4400],
            [1300, 1550, 1760],
            [1350, 1600, 1840],
            [800, 960, 1100],
        ],
        [
            "Add-backs: A$80,000 for a completed office relocation",
            "Asking price: A$8.8m",
            "Risks: Technician shortages and vehicle replacement costs.",
        ],
    )
    generate(
        directory / "cim_dental_group.pdf",
        "Moonleaf Dental Group",
        [
            "Industry: Dental care",
            "Location: Brisbane, QLD",
            "Year founded: 2011",
            "Ownership: Founder holds all shares",
            "Reason for sale: Career change",
            "Employees: 65",
            "Services: General dentistry and mobile workplace clinics",
            "Customers: Private patients and corporate health programmes",
            "Largest customer: 38%",
            "Recurring revenue: 46%",
            "Operations: Owner-dependent operations. The founder is the sole licence holder.",
        ],
        [
            [12000, 11000, 9900],
            [6000, 5100, 4400],
            [2400, 1870, 1188],
            [2600, 2220, 1800],
            [1400, 1020, 530],
        ],
        [
            "Add-backs: A$612,000 including recurring management costs",
            "Asking price: A$8,316,000",
            "Risks: Pending litigation over a lease and key-person risk in clinical oversight.",
        ],
    )


if __name__ == "__main__":
    main()
