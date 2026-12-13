"""Native Windows DPAPI secret vault using crypt32.dll and kernel32.dll."""

from __future__ import annotations

import base64
import binascii
import ctypes
from ctypes import wintypes
import logging
import sys

DPAPI_PREFIX = "dpapi-v1:"
APP_ENTROPY = b"HeyNova-DPAPI-v1"
CRYPTPROTECT_UI_FORBIDDEN = 0x01

_log = logging.getLogger("heynova.security")


class SecretDecryptionError(RuntimeError):
    """Raised when a DPAPI-protected blob cannot be decrypted."""


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _win32_libs():
    if sys.platform != "win32":
        raise RuntimeError("Windows DPAPI is only supported on win32.")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL

    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL

    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    return crypt32, kernel32


def _make_blob(raw: bytes) -> tuple[_DATA_BLOB, ctypes.Array[ctypes.c_char]]:
    buf = ctypes.create_string_buffer(raw, len(raw))
    ptr = ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))
    return _DATA_BLOB(cbData=len(raw), pbData=ptr), buf


def is_encrypted_secret(value: str) -> bool:
    """Return True if value carries the HeyNova DPAPI envelope prefix."""
    return isinstance(value, str) and value.startswith(DPAPI_PREFIX)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a plaintext secret with current-user Windows DPAPI."""
    if not isinstance(plaintext, str) or not plaintext.strip():
        return ""
    if is_encrypted_secret(plaintext):
        return plaintext

    crypt32, kernel32 = _win32_libs()
    raw = plaintext.encode("utf-8")
    in_blob, _in_buf = _make_blob(raw)
    ent_blob, _ent_buf = _make_blob(APP_ENTROPY)
    out_blob = _DATA_BLOB()

    if not crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        None,
        ctypes.byref(ent_blob),
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    ):
        err = ctypes.get_last_error()
        raise OSError(err, f"CryptProtectData failed (win32 error {err})")

    try:
        cipher_bytes = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))

    encoded = base64.b64encode(cipher_bytes).decode("ascii")
    return f"{DPAPI_PREFIX}{encoded}"


def decrypt_secret(value: str) -> str:
    """Decrypt a DPAPI-protected secret, passing plaintext or empty values through cleanly."""
    if not isinstance(value, str) or not value.strip():
        return ""
    if not is_encrypted_secret(value):
        return value

    payload_b64 = value[len(DPAPI_PREFIX) :].strip()
    if not payload_b64:
        _log.warning("Empty DPAPI secret payload encountered.")
        raise SecretDecryptionError("Corrupted DPAPI secret: empty payload.")

    try:
        cipher_bytes = base64.b64decode(payload_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        _log.warning("Invalid base64 payload in DPAPI secret (%s).", type(exc).__name__)
        raise SecretDecryptionError("Corrupted DPAPI secret: invalid base64.") from exc

    crypt32, kernel32 = _win32_libs()
    in_blob, _in_buf = _make_blob(cipher_bytes)
    ent_blob, _ent_buf = _make_blob(APP_ENTROPY)
    out_blob = _DATA_BLOB()

    if not crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        ctypes.byref(ent_blob),
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    ):
        err = ctypes.get_last_error()
        _log.warning("CryptUnprotectData failed (win32 error %s).", err)
        raise SecretDecryptionError(f"Unable to decrypt DPAPI secret (win32 error {err}).")

    try:
        plain_bytes = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(ctypes.cast(out_blob.pbData, ctypes.c_void_p))

    try:
        return plain_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        _log.warning("Decrypted DPAPI secret is not valid UTF-8.")
        raise SecretDecryptionError("Decrypted DPAPI secret is not valid UTF-8.") from exc
