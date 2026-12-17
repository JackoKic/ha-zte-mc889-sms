"""Async client for the ZTE MC889 web (goform) API.

Every operation logs in, does its job and logs out again, so the integration
never holds a session open and does not lock you out of the router's web panel.

Newer firmware ("RED" mode) encrypts SMS fields. Flow (same as in the
Kajkac/ZTE-MC-Home-assistant-repo client):
  1. GET cmd=web_crt_get              -> RSA public key (PEM) in "result"
  2. generate 32 random bytes (hex string), RSA PKCS#1 v1.5 encrypt the hex
     string, base64 -> POST goformId=web_http_enstr_set&web_enstr=...
  3. fields are AES-256-GCM with the 32 bytes as key:
        base64( iv(12) + tag(16) + ciphertext )
     SMS body = encrypt( UCS-2 hex of text ), Number = encrypt( number ).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import re
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import aiohttp
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=15)

# GSM 7-bit default alphabet + extension (same table as the router web UI uses
# to decide between encode_type GSM7_default and UNICODE).
_GSM7 = frozenset(
    int(x, 16)
    for x in (
        "000A 000C 000D 0020 0021 0022 0023 0024 0025 0026 0027 0028 0029 002A "
        "002B 002C 002D 002E 002F 0030 0031 0032 0033 0034 0035 0036 0037 0038 "
        "0039 003A 003B 003C 003D 003E 003F 0040 0041 0042 0043 0044 0045 0046 "
        "0047 0048 0049 004A 004B 004C 004D 004E 004F 0050 0051 0052 0053 0054 "
        "0055 0056 0057 0058 0059 005A 005B 005C 005D 005E 005F 0061 0062 0063 "
        "0064 0065 0066 0067 0068 0069 006A 006B 006C 006D 006E 006F 0070 0071 "
        "0072 0073 0074 0075 0076 0077 0078 0079 007A 007B 007C 007D 007E 00A0 "
        "00A1 00A3 00A4 00A5 00A7 00BF 00C4 00C5 00C6 00C7 00C9 00D1 00D6 00D8 "
        "00DC 00DF 00E0 00E4 00E5 00E6 00E8 00E9 00EC 00F1 00F2 00F6 00F8 00F9 "
        "00FC 0393 0394 0398 039B 039E 03A0 03A3 03A6 03A8 03A9 20AC"
    ).split()
)


class ZteError(Exception):
    """Generic API error."""


class ZteAuthError(ZteError):
    """Wrong password."""


class ZteBusyError(ZteError):
    """Another session is logged in (router allows only one)."""


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest().upper()


def _looks_hex_ucs2(value: str) -> bool:
    return bool(value) and len(value) % 4 == 0 and re.fullmatch(r"[0-9A-Fa-f]+", value) is not None


def _ucs2_hex_to_text(h: str) -> str:
    return bytes.fromhex(h).decode("utf-16-be", errors="replace")


def _text_to_ucs2_hex(text: str) -> str:
    return text.encode("utf-16-be").hex().upper()


def _parse_date(raw: str | None) -> str | None:
    """'26,12,17,12,43,00,+1' -> '2026-12-17 12:43:00' (router local time)."""
    if not raw:
        return None
    m = re.match(r"^(\d{2}),(\d{1,2}),(\d{1,2}),(\d{1,2}),(\d{1,2}),(\d{1,2})", raw)
    if not m:
        return raw
    y, mo, d, h, mi, s = (int(x) for x in m.groups())
    return f"20{y:02d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d}"


def _normalize_pem(pem: str) -> str:
    pem = (pem or "").strip()
    begin, end = "-----BEGIN PUBLIC KEY-----", "-----END PUBLIC KEY-----"
    if begin in pem and end in pem and "\n" not in pem:
        core = pem.replace(begin, "").replace(end, "").strip()
        chunks = [core[i : i + 64] for i in range(0, len(core), 64)]
        return begin + "\n" + "\n".join(chunks) + "\n" + end + "\n"
    return pem


class ZteMc889Api:
    """Talks to /goform/goform_get_cmd_process and goform_set_cmd_process."""

    def __init__(self, session: aiohttp.ClientSession, host: str, password: str) -> None:
        self._session = session
        self._base = f"http://{host}"
        self._password = password
        self._lock = asyncio.Lock()
        self._key: bytes | None = None  # AES key for the current session
        self._headers = {
            "Referer": f"{self._base}/index.html",
            "X-Requested-With": "XMLHttpRequest",
        }

    # -- low level -----------------------------------------------------
    async def _get(self, **params: str) -> dict[str, Any]:
        try:
            async with self._session.get(
                f"{self._base}/goform/goform_get_cmd_process",
                params=params,
                headers=self._headers,
                timeout=TIMEOUT,
            ) as resp:
                text = await resp.text(errors="replace")
            # router sometimes emits stray control characters
            text = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", "", text)
            return json.loads(text)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise ZteError(f"GET failed: {err}") from err

    async def _post(self, **data: str) -> dict[str, Any]:
        try:
            async with self._session.post(
                f"{self._base}/goform/goform_set_cmd_process",
                data=data,
                headers=self._headers,
                timeout=TIMEOUT,
            ) as resp:
                text = await resp.text(errors="replace")
            return json.loads(text)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise ZteError(f"POST failed: {err}") from err

    async def _ads(self) -> list[str]:
        """AD candidates: with cr_version (web UI), and without (older clients)."""
        a = await self._get(cmd="wa_inner_version,cr_version,RD", multi_data="1")
        try:
            ver, cr, rd = a["wa_inner_version"], a["cr_version"], a["RD"]
        except KeyError as err:
            raise ZteError(f"Unexpected response: {a}") from err
        out = [_sha256(_sha256(ver + cr) + rd)]
        if cr:
            out.append(_sha256(_sha256(ver) + rd))
        return out

    async def _ad(self) -> str:
        return (await self._ads())[0]

    async def _login(self) -> None:
        self._key = None
        a = await self._get(cmd="wa_inner_version,cr_version,RD,LD", multi_data="1")
        try:
            ad = _sha256(_sha256(a["wa_inner_version"] + a["cr_version"]) + a["RD"])
            pw = _sha256(_sha256(self._password) + a["LD"])
        except KeyError as err:
            raise ZteError(f"Unexpected response: {a}") from err
        res = await self._post(isTest="false", goformId="LOGIN", password=pw, AD=ad)
        result = str(res.get("result"))
        if result == "0":
            return
        if result == "3":
            raise ZteAuthError("Wrong password")
        if result == "1":
            raise ZteBusyError("Router busy / another session active")
        raise ZteError(f"Login failed: {res}")

    async def _logout(self) -> None:
        self._key = None
        try:
            await self._post(isTest="false", goformId="LOGOUT", AD=await self._ad())
        except ZteError:
            pass

    # -- "RED" field encryption ------------------------------------------
    async def _setup_crypto(self) -> bool:
        """Negotiate the AES key. False if the firmware doesn't offer it."""
        try:
            r = await self._get(isTest="false", cmd="web_crt_get")
            pem = _normalize_pem(r.get("result", ""))
            if "BEGIN PUBLIC KEY" not in pem:
                _LOGGER.debug("No RED crypto offered (web_crt_get=%s)", r)
                return False
            key_hex = secrets.token_hex(32)
            pub = serialization.load_pem_public_key(pem.encode())
            enc = pub.encrypt(key_hex.encode("ascii"), asym_padding.PKCS1v15())
            web_enstr = base64.b64encode(enc).decode("ascii")
            for with_ad in (True, False):
                data = {
                    "isTest": "false",
                    "goformId": "web_http_enstr_set",
                    "web_enstr": web_enstr,
                }
                if with_ad:
                    data["AD"] = await self._ad()
                res = await self._post(**data)
                if res.get("result") == "success":
                    self._key = bytes.fromhex(key_hex)
                    return True
                _LOGGER.debug("web_http_enstr_set (AD=%s) -> %s", with_ad, res)
        except ZteError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("RED crypto setup failed: %s", err)
        return False

    def _enc(self, plain: str) -> str:
        assert self._key is not None
        iv = secrets.token_bytes(12)
        out = AESGCM(self._key).encrypt(iv, plain.encode("utf-8"), None)
        return base64.b64encode(iv + out[-16:] + out[:-16]).decode("ascii")

    def _dec(self, text: str) -> str | None:
        if not self._key or not text:
            return None
        try:
            raw = base64.b64decode(text, validate=True)
        except ValueError:
            return None
        if len(raw) < 28:
            return None
        iv = raw[:12]
        for cipher, tag in ((raw[28:], raw[12:28]), (raw[12:-16], raw[-16:])):
            try:
                return AESGCM(self._key).decrypt(iv, cipher + tag, None).decode(
                    "utf-8", errors="replace"
                )
            except Exception:  # noqa: BLE001
                continue
        return None

    @asynccontextmanager
    async def session(self) -> AsyncIterator[None]:
        """Login, negotiate crypto, yield, always logout. Serialised."""
        async with self._lock:
            await self._login()
            try:
                await self._setup_crypto()
                yield
            finally:
                await self._logout()

    # -- operations (call inside `async with api.session()`) -----------
    def _decode_content(self, raw: str) -> str:
        if _looks_hex_ucs2(raw):
            return _ucs2_hex_to_text(raw)
        plain = self._dec(raw)
        if plain is None:
            return raw
        return _ucs2_hex_to_text(plain) if _looks_hex_ucs2(plain) else plain

    def _decode_number(self, raw: str) -> str:
        plain = self._dec(raw)
        return plain if plain is not None else raw

    async def fetch_sms(self) -> list[dict[str, Any]]:
        r = await self._get(
            isTest="false",
            cmd="sms_data_total",
            page="0",
            data_per_page="500",
            mem_store="1",
            tags="10",
            order_by="order by id desc",
        )
        out = []
        for m in r.get("messages", []):
            out.append(
                {
                    "id": str(m.get("id")),
                    "number": self._decode_number(m.get("number", "")),
                    "text": self._decode_content(m.get("content", "")),
                    "date": _parse_date(m.get("date")),
                    "unread": str(m.get("tag")) == "1",
                }
            )
        return out  # newest first

    async def mark_read(self, ids: list[str]) -> None:
        if not ids:
            return
        await self._post(
            isTest="false",
            goformId="SET_MSG_READ",
            msg_id="".join(f"{i};" for i in ids),
            tag="0",
            AD=await self._ad(),
        )

    async def send_sms(self, number: str, text: str) -> None:
        t = time.localtime()
        off = -(time.altzone if t.tm_isdst > 0 else time.timezone) // 3600
        sms_time = (
            f"{t.tm_year % 100};{t.tm_mon};{t.tm_mday};"
            f"{t.tm_hour};{t.tm_min};{t.tm_sec};{off:+d}"
        )
        body = _text_to_ucs2_hex(text)
        gsm = all(ord(c) in _GSM7 for c in text)
        # Same rule as the web UI; if the router rejects it, try the other one.
        types = ["GSM7_default", "UNICODE"] if gsm else ["UNICODE", "GSM7_default"]
        last: Any = None
        for enc_type in types:
            for ad in await self._ads():
                res = await self._post(
                    isTest="false",
                    goformId="SEND_SMS",
                    notCallback="true",
                    Number=self._enc(number) if self._key else number,
                    sms_time=sms_time,
                    MessageBody=self._enc(body) if self._key else body,
                    ID="-1",
                    encode_type=enc_type,
                    AD=ad,
                )
                if res.get("result") == "success":
                    return
                last = res
                _LOGGER.debug("SEND_SMS encode_type=%s -> %s", enc_type, res)
        raise ZteError(
            f"Send failed: {last} (crypto={'on' if self._key else 'off'})"
        )

    # -- convenience ----------------------------------------------------
    async def validate(self) -> None:
        async with self.session():
            pass

    async def send(self, number: str, text: str) -> None:
        async with self.session():
            await self.send_sms(number, text)
