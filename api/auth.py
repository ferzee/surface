import base64
import binascii
import hashlib
import hmac
import json
import os
import time

from django.conf import settings


def _secret():
    return settings.SURFACE_TOKEN_SECRET.encode()


def _sign(payload, purpose=b''):
    return base64.urlsafe_b64encode(
        hmac.new(_secret() + purpose, payload.encode(), hashlib.sha256).digest()
    ).rstrip(b'=').decode()


def _encode(data, purpose=b''):
    payload = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b'=').decode()
    return f'{payload}.{_sign(payload, purpose)}'


def _decode(token, purpose=b''):
    """Return the token's data if the signature is valid and it hasn't expired."""
    if not token:
        return None
    try:
        dot = token.rfind('.')
        if dot < 0:
            return None
        payload, sig = token[:dot], token[dot + 1:]
        if not hmac.compare_digest(_sign(payload, purpose), sig):
            return None
        padded = payload + '=' * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded).decode())
        if data['e'] < time.time() * 1000:
            return None
        return data
    except Exception:
        return None


def create_token(user_id, version=0):
    return _encode({'u': user_id, 'v': version, 'e': int(time.time() * 1000) + 30 * 24 * 60 * 60 * 1000})


def verify_token(token):
    """Return (user_id, token_version), or None. Tokens from before versioning count as version 0."""
    data = _decode(token)
    return (data['u'], data.get('v', 0)) if data else None


# Password reset links: valid for an hour, and only until the password changes
# (the token carries a fingerprint of the current password hash).
RESET_PURPOSE = b'|password-reset'
RESET_TTL_MS = 60 * 60 * 1000


def _pw_fingerprint(password_hash):
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def keyed_hash(kind, value):
    """A one-way hash of value that can't be reversed without the secret, e.g. for IP addresses."""
    return hmac.new(_secret() + b'|' + kind.encode(), value.encode(), hashlib.sha256).hexdigest()


def create_reset_token(user):
    return _encode({'u': user.id, 'h': _pw_fingerprint(user.password_hash),
                    'e': int(time.time() * 1000) + RESET_TTL_MS}, RESET_PURPOSE)


def user_for_reset_token(token, lookup):
    """Return the user for a reset token, or None. lookup(id) returns the user or None."""
    data = _decode(token, RESET_PURPOSE)
    if not data:
        return None
    user = lookup(data['u'])
    if not user or not hmac.compare_digest(_pw_fingerprint(user.password_hash), data.get('h', '')):
        return None
    return user


def hash_password(pw):
    salt = binascii.hexlify(os.urandom(16)).decode()
    h = hashlib.pbkdf2_hmac('sha512', pw.encode(), salt.encode(), 100000, 64)
    return f'{salt}:{binascii.hexlify(h).decode()}'


def check_password(pw, stored):
    parts = stored.split(':', 1)
    if len(parts) != 2:
        return False
    salt, expected_hash = parts
    h = hashlib.pbkdf2_hmac('sha512', pw.encode(), salt.encode(), 100000, 64)
    return hmac.compare_digest(binascii.hexlify(h).decode(), expected_hash)
