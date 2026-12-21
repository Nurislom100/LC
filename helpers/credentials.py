import re, base64, hashlib
from cryptography.fernet import Fernet
from django.conf import settings

def _fernet():
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.CREDENTIALS_SECRET.encode()).digest())
    return Fernet(key)

def encrypt_password(raw):
    return _fernet().encrypt(raw.encode()).decode()

def decrypt_password(token):
    try:
        return _fernet().decrypt(token.encode()).decode()
    except Exception:
        return ""

def normalize_login(value):
    """bo'sh joy, katta-kichik harf va apostrof turlarini birxillashtiradi"""
    value = (value or "").strip().lower()
    value = re.sub(r"[ʻʼ’‘`´]", "'", value)
    return re.sub(r"\s+", " ", value)