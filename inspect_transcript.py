
from pathlib import Path

text = Path("infosys_transcript.txt").read_text(
    encoding="utf-8"
)

keywords = [
    "revenue",
    "operating margin",
    "net profit",
    "guidance",
    "question",
    "answer",
    "Q&A",
    "digital",
    "growth",
    "FY27"
]

print("TRANSCRIPT KEYWORD ANALYSIS")
print("=" * 50)

for keyword in keywords:
    matches = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        if keyword.lower() in line.lower():
            matches.append((line_number, line.strip()))

    print(f"\n{keyword.upper()}: {len(matches)} matches")

    for number, line in matches[:5]:
        print(f"Line {number}: {line[:200]}")
