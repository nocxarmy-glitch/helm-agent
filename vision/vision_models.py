import json
import requests
from agent.runtime import get_config, decrypt_key

OPENROUTER_VISION_URL = "https://openrouter.ai/api/v1/chat/completions"
# Using gpt-4o as it is one of the best for complex vision tasks including OCR
DEFAULT_VISION_MODEL = "openai/gpt-4o"

def _get_api_key():
    config = get_config()
    key_enc = config.get("openrouter_api_key", "")
    if not key_enc:
        return None
    try:
        return decrypt_key(key_enc)
    except Exception:
        return None

def call_vision_model(prompt: str, base64_image: str, max_tokens: int = 1500) -> str:
    """
    Sends an image and a prompt to a multimodal LLM via OpenRouter.
    """
    api_key = _get_api_key()
    if not api_key:
        return "ERROR: OpenRouter API key missing or invalid."

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/helm-agent",
        "X-Title": "HELM Vision Engine"
    }

    # Format specified by OpenRouter for multimodal
    payload = {
        "model": DEFAULT_VISION_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompt
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{base64_image}"
                        }
                    }
                ]
            }
        ],
        "max_tokens": max_tokens,
        "temperature": 0.2
    }

    try:
        resp = requests.post(OPENROUTER_VISION_URL, headers=headers, json=payload, timeout=90)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        err_msg = str(e)
        if hasattr(e, 'response') and e.response is not None:
            err_msg += f" - {e.response.text}"
        return f"ERROR: Vision model call failed: {err_msg}"
