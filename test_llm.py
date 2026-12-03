
from concall import config
import requests

url = f"{config.LLM_BASE_URL}/chat/completions"

headers = {
    "Authorization": f"Bearer {config.LLM_API_KEY}",
    "Content-Type": "application/json"
}

payload = {
    "model": config.LLM_MODEL,
    "messages": [
        {"role": "user", "content": "Reply with only: API WORKING"}
    ],
    "temperature": 0
}

try:
    response = requests.post(
        url, headers=headers, json=payload, timeout=30
    )

    print("HTTP Status:", response.status_code)

    if response.status_code == 200:
        print("Response:", response.json()["choices"][0]["message"]["content"])
    else:
        print("Error:", response.text[:1000])

except Exception as e:
    print("Connection error:", e)
