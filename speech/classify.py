"""Call-driver classification over a transcript.

Reuses the project's model gateway (OpenAI GPT-4o / Anthropic Claude) to label a
customer call transcript with one call driver and a short reason — the
"call driver classification" an agent-assist / contact-center analytics stack needs.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.models import get_chat_model

DRIVERS = ["return", "exchange", "complaint", "inquiry"]

PROMPT = """You label a retail customer-service call transcript with exactly one call driver.

Call drivers:
- return: the customer wants to send an item back for a refund
- exchange: the customer wants to swap an item for a different one
- complaint: the customer is unhappy (damage, repeated issue, poor experience)
- inquiry: a general question (stock, shipping, product, policy) with no return/exchange/complaint

Return ONLY compact JSON:
{{"driver": "<one of return|exchange|complaint|inquiry>", "confidence": <0..1>, "summary": "<=15 words", "sentiment": "<positive|neutral|negative>"}}

Transcript:
\"\"\"{transcript}\"\"\"
"""


def classify(transcript: str, model_name: str = "gpt-4o") -> dict:
    model = get_chat_model(model_name, temperature=0)
    raw = model.invoke(PROMPT.format(transcript=transcript)).content.strip()
    if raw.startswith("```"):
        raw = raw.strip("`").split("\n", 1)[-1].rsplit("```", 1)[0]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[start:end + 1])
    if data.get("driver") not in DRIVERS:
        data["driver"] = "inquiry"
    data["confidence"] = round(min(1.0, max(0.0, float(data.get("confidence", 0.5)))), 2)
    return data
