import re
import requests
from flask import current_app
from app.service import phone_book_service

SMSFACTOR_SEND_URL = "https://api.smsfactor.com/send"


def normalize_phone(number: str) -> str | None:
    if not number:
        return None
    digits = re.sub(r'\D', '', number.strip())
    if not digits:
        return None
    if digits.startswith('0039'):
        digits = digits[4:]
    elif digits.startswith('39') and len(digits) >= 12:
        digits = digits[2:]
    # Strip leading zero errato (es. 0333... invece di 333...)
    if digits.startswith('0') and len(digits) == 11:
        digits = digits[1:]
    return f'+39{digits}'


def get_sms_recipients(current_year: int) -> list[str]:
    raw = phone_book_service.get_phonebook_subscribers(current_year)
    result = []
    for _first, _last, phone in raw:
        normalized = normalize_phone(phone)
        if normalized:
            result.append(normalized)
    return result


def send_sms(recipients: list[str], message: str) -> dict:
    api_key = current_app.config.get("SMSFACTOR_API_KEY", "")
    sender = current_app.config.get("SMS_SENDER", "Mascagni")

    payload = {
        "sms": {
            "message": {
                "text": message,
                "sender": sender,
            },
            "recipients": {
                "gsm": [{"gsmsmsid": str(i), "value": num} for i, num in enumerate(recipients)]
            }
        }
    }

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    try:
        response = requests.post(SMSFACTOR_SEND_URL, json=payload, headers=headers, timeout=30)
        response.raise_for_status()
        data = response.json()
        return {"success": True, "data": data, "recipients_count": len(recipients)}
    except requests.exceptions.RequestException as e:
        return {"success": False, "error": str(e), "recipients_count": len(recipients)}
