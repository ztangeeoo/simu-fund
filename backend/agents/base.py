"""
Base agent — shared DeepSeek API caller
"""
import json
import os
import httpx

DS_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DS_URL = "https://api.deepseek.com/v1/chat/completions"
DS_MODEL = os.environ.get("DS_MODEL", "deepseek-chat")


def call_deepseek(prompt: str, max_retries: int = 2) -> str:
    if not DS_KEY:
        return json.dumps({"error": "DEEPSEEK_API_KEY not set"})

    for attempt in range(max_retries + 1):
        try:
            resp = httpx.post(
                DS_URL,
                json={
                    "model": DS_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 2000,
                },
                headers={
                    "Authorization": f"Bearer {DS_KEY}",
                    "Content-Type": "application/json",
                },
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]

            # Try to extract JSON if wrapped in markdown
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            return content
        except Exception as e:
            if attempt < max_retries:
                continue
            return json.dumps({"error": str(e), "prompt_truncated": prompt[:200]})
    return json.dumps({"error": "max retries exceeded"})
