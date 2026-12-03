
import re
import json
from pathlib import Path

text = Path("infosys_transcript.txt").read_text(
    encoding="utf-8"
)

metrics = {
    "revenue": ["revenue"],
    "ai_revenue": ["AI revenue", "AI revenues"],
    "operating_margin": ["operating margin"],
    "free_cash_flow": ["free cash flow"],
    "net_profit": ["net profit", "profit after tax"],
    "guidance": ["guidance"],
    "growth": ["growth"]
}

number_pattern = re.compile(
    r"(?<![A-Za-z])(?:[$₹]\s*)?"
    r"\d+(?:,\d{3})*(?:\.\d+)?"
    r"\s*(?:%|mn|million|bn|billion)?",
    re.IGNORECASE
)

results = {
    "company": "Infosys",
    "quarter": "Q2 FY27",
    "metrics": {}
}

lines = text.splitlines()

for metric, keywords in metrics.items():

    extracted = []

    for line_number, line in enumerate(lines, start=1):

        if any(keyword.lower() in line.lower()
               for keyword in keywords):

            values = number_pattern.findall(line)

            if values:
                extracted.append({
                    "line_number": line_number,
                    "values": values,
                    "source_text": line.strip()
                })

    results["metrics"][metric] = extracted

Path("infosys_extracted_metrics.json").write_text(
    json.dumps(results, indent=4, ensure_ascii=False),
    encoding="utf-8"
)

print("FINANCIAL VALUE EXTRACTION COMPLETED")
print("=" * 45)

for metric, entries in results["metrics"].items():
    print(f"{metric}: {len(entries)} records")

print("\nSaved: infosys_extracted_metrics.json")
