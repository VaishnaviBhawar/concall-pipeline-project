
from pypdf import PdfReader
from pathlib import Path

pdf_path = "infosys_earnings_transcript.pdf"
output_path = "infosys_transcript.txt"

reader = PdfReader(pdf_path)

all_text = []

for page_number, page in enumerate(reader.pages, start=1):
    text = page.extract_text() or ""
    all_text.append(text)

full_text = "\n".join(all_text)

clean_text = "\n".join(
    line.strip()
    for line in full_text.splitlines()
    if line.strip()
)

Path(output_path).write_text(clean_text, encoding="utf-8")

print("Total pages:", len(reader.pages))
print("Total characters:", len(clean_text))
print("Transcript saved:", output_path)
print("\nFirst 2000 characters:\n")
print(clean_text[:2000])
