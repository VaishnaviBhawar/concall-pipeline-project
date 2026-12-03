import json

data = {
    "company": "Infosys",
    "quarter": "Q2 FY27",
    "metrics": {
        "revenue": {
            "value": 5145,
            "unit": "USD million",
            "period": "Q2 FY27",
            "source_line": 769
        },
        "revenue_growth_yoy": {
            "value": 1.5,
            "unit": "%",
            "source_line": 66
        },
        "revenue_growth_sequential": {
            "value": 1.2,
            "unit": "%",
            "source_line": 66
        },
        "ai_revenue_contribution": {
            "value": 10.5,
            "unit": "%",
            "source_line": 773
        },
        "ai_revenue_growth": {
            "value": 29,
            "unit": "%",
            "source_line": 773
        },
        "operating_margin": {
            "value": 21,
            "unit": "%",
            "source_line": 766
        },
        "free_cash_flow": {
            "value": 928,
            "unit": "USD million",
            "source_line": 813
        },
        "fcf_as_percentage_of_net_profit": {
            "value": 113,
            "unit": "%",
            "source_line": 813
        },
        "revenue_growth_guidance": {
            "min": 1,
            "max": 2,
            "unit": "%",
            "source_line": 855
        },
        "operating_margin_guidance": {
            "min": 20,
            "max": 22,
            "unit": "%",
            "source_line": 861
        }
    }
}

with open("infosys_clean_metrics.json", "w") as file:
    json.dump(data, file, indent=4)

print("CLEAN FINANCIAL METRICS CREATED")
print("Total metrics:", len(data["metrics"]))
print("Saved: infosys_clean_metrics.json")