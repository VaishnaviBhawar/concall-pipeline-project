
import re
import json
from pathlib import Path

# Read transcript
text = Path("infosys_transcript.txt").read_text(
    encoding="utf-8"
)

# Financial keywords
patterns = {
    "revenue": r"revenue",
    "operating_margin": r"operating margin",
    "net_profit": r"net profit",
    "free_cash_flow": r"free cash flow",
    "guidance": r"guidance",
    "ai_revenue": r"AI revenue",
    "growth": r"growth"
}

results = {
    "company": "Infosys",
    "quarter": "Q2 FY27",
    "financial_highlights": {}
}

# Extract matching sentences/lines
lines = text.splitlines()

for metric, pattern in patterns.items():

    matches = []

    for line_number, line in enumerate(lines, start=1):

        if re.search(pattern, line, re.IGNORECASE):

            matches.append({
                "line_number": line_number,
                "text": line.strip()
            })

    results["financial_highlights"][metric] = matches

# Save JSON
output_file = Path("infosys_financials.json")

output_file.write_text(
    json.dumps(results, indent=4, ensure_ascii=False),
    encoding="utf-8"
)

# Display summary
print("FINANCIAL DATA EXTRACTION COMPLETED")
print("=" * 45)

for metric, matches in results["financial_highlights"].items():
    print(f"{metric}: {len(matches)} matches")

print("\nJSON file saved:", output_file)
