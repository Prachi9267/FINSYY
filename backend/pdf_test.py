import pdfplumber
from getpass import getpass

pdf_path = input("Enter the full PDF path: ")
password = getpass("PDF password (press Enter if none): ")

with pdfplumber.open(pdf_path, password=password or "") as pdf:
    for page_number, page in enumerate(pdf.pages[:2], start=1):
        print(f"\n{'=' * 25} PAGE {page_number} {'=' * 25}")

        text = page.extract_text(x_tolerance=3, y_tolerance=3)

        print(text if text else "NO TEXT EXTRACTED")

        print("\n--- DETECTED TABLES ---")
        tables = page.extract_tables()

        print("Number of tables:", len(tables))

        for table in tables:
            for row in table[:10]:
                print(row)
