"""
LEGEND Bot — admin panel se controlled
--------------------------------------------
- Saari settings admin panel ke "API / Bot" tab (Firebase: APP_CONFIG/bot) se control hoti hain.
- Admin Telegram commands se bhi wahi settings badal sakta hai (/admin dekho).
- Panel me API key REVOKE karte hi poora bot band ho jata hai.
- Free key flow: /getkey -> button -> shortener link -> bot par redirect -> key.
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import hmac
import html
import logging
import os
import re
import secrets
import string
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from telegram import (
    BotCommand,
    BotCommandScopeChat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

load_dotenv()

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
# httpx INFO logs me poora URL aata hai (token / secret leak) — isliye band
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("LEGEND-bot")

# ----------------------------------------------------------------------------
# CONFIG (.env se)
# ----------------------------------------------------------------------------
# ============================================================================
#  👇👇  YAHAN APNI SAB DETAILS DALO (quotes ke andar)  👇👇
# ============================================================================
BOT_TOKEN = "9103297767:AAF5bAPfN9UEm0T__P0ueZUiNJyAZieixO4"      # BotFather wala token          jaise "123456:ABC-xyz"
ADMIN_ID = "8719190961"       # Telegram admin ID(s)          jaise "123456789"  ya  "111, 222"
PANEL_API = "fxa_l1L8c1SMopSD9W9jHjSoKi06bIJQJZSKfWAcydn694vqfeO9"      # Panel -> API / Bot -> API KEY  jaise "fxa_xxxxxxxx"
DATABASE_URL = "https://zxsahab-b24b4-default-rtdb.firebaseio.com"   # Firebase Database URL

# --- Optional ---
FIREBASE_AUTH_SECRET = "{
  "rules": {
    "admins": {
      ".read": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
      ".write": false
    },
    "FIXAMODS_USERS": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
      "$key": {
        ".read": true,
        ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
        "devices": {
          "$deviceId": {
            ".write": true
          }
        },
        "lastLogin": {
          ".write": true
        },
        "firstLogin": {
          ".write": true
        },
        "validity": {
          ".write": "auth != null"
        },
        "boundDevices": {
          ".write": true
        }
      }
    },
    "FIXAMODS_FILES": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    },
    "FIXAMODS_CONFIG": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    },
    "APP_CONFIG": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    },
    "ADMIN_ACTIVITY": {
      ".read": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    }
  }
}"   # Firebase rules locked ho to database secret
SHORTENER_KEY = ""          # Shortener API key (panel wali key se upar chalegi)
KEYS_NODE = "LEGEND_USER"  # Keys ka Firebase node (panel jaisa)
TIME_ZONE = "Asia/Kolkata"
# ============================================================================
# (Hosting par .env / environment variables se bhi de sakte ho — wo upar wali values se pehle chalenge)
BOT_TOKEN = (os.getenv("9103297767:AAF5bAPfN9UEm0T__P0ueZUiNJyAZieixO4") or BOT_TOKEN).strip()
DB_URL = (os.getenv("https://zxsahab-b24b4-default-rtdb.firebaseio.com") or DATABASE_URL).strip().rstrip("/")
API_KEY = (os.getenv("fxa_l1L8c1SMopSD9W9jHjSoKi06bIJQJZSKfWAcydn694vqfeO9") or PANEL_API).strip()
FIREBASE_AUTH = (os.getenv("{
  "rules": {
    "admins": {
      ".read": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
      ".write": false
    },
    "FIXAMODS_USERS": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
      "$key": {
        ".read": true,
        ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
        "devices": {
          "$deviceId": {
            ".write": true
          }
        },
        "lastLogin": {
          ".write": true
        },
        "firstLogin": {
          ".write": true
        },
        "validity": {
          ".write": "auth != null"
        },
        "boundDevices": {
          ".write": true
        }
      }
    },
    "FIXAMODS_FILES": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    },
    "FIXAMODS_CONFIG": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    },
    "APP_CONFIG": {
      ".read": true,
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    },
    "ADMIN_ACTIVITY": {
      ".read": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'",
      ".write": "auth != null && auth.uid === 'eILJX95fZ9gmw5yPuy130W85EfA3'"
    }
  }
}") or FIREBASE_AUTH_SECRET).strip()
SHORTENER_ENV_KEY = (os.getenv("SHORTENER_API_KEY") or SHORTENER_KEY).strip()
ADMIN_IDS = {int(x) for x in re.split(r"[,\s]+", os.getenv("ADMIN_IDS") or ADMIN_ID) if x.strip().isdigit()}
TZ = ZoneInfo((os.getenv("TIMEZONE") or TIME_ZONE).strip() or "Asia/Kolkata")

USERS = (os.getenv("USERS_NODE") or KEYS_NODE).strip()     # panel jaisa hi node
BOT_CFG = "APP_CONFIG/bot"
BOT_USERS = "@LEGEND_M5_BOT"
BOT_TOKENS = "9103297767:AAF5bAPfN9UEm0T__P0ueZUiNJyAZieixO4"

DEVICE_FIELDS = ["devices", "deviceId", "deviceID", "deviceid", "device_id", "hwid", "HWID", "androidId", "android_id"]
KEY_RE = re.compile(r"^[A-Za-z0-9_-]{1,200}$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
DATE_FMT = "%d-%m-%Y %H:%M:%S"
HTML = ParseMode.HTML
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)
UNITS = ("minutes", "hours", "days")

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "keyMode": "",                      # free | paid | off  (khaali = enabled se)
    "buyUrl": "",
    "buyButtonText": "💳 BUY KEY",
    "buyText": "<b>Buy Key 💳</b>\n\nKey kharidne ke liye neeche button dabao ⬇️",
    "maintenance": False,
    "maintenanceMessage": "🛠 Bot maintenance par hai. Thodi der baad try karo.",
    "botName": "LEGEND",
    "welcomeText": (
        "👋 Hello <b>{name}</b> ❗\n"
        "Welcome to <b>{botname}</b> ✅\n\n"
        "👉 To obtain your key for free, you must click the link and complete the shortener step.\n\n"
        "🎬 Tutorial: /tutorial\n"
        "🔑 Key: /getkey\n"
        "🆘 Need help? : Type /help for commands\n\n"
        "📢 Channel: {channel}"
    ),
    "channel": "",
    "tutorialVideoUrl": "",
    "tutorialText": (
        "🎬 <b>Key kaise generate karein</b>\n\n"
        "1️⃣ /getkey bhejo\n"
        "2️⃣ Button dabao\n"
        "3️⃣ Link open karke shortener complete karo\n"
        "4️⃣ Bot par wapas aate hi key mil jayegi"
    ),
    "helpText": (
        "<b>🆘 Help — Commands</b>\n\n"
        "/start — Welcome message\n"
        "/getkey — Free key lo\n"
        "/tutorial — Key kaise banayein\n"
        "/help — Ye list\n"
        "/id — Apni Telegram ID"
    ),
    "getKeyButtonText": "🎁 Get {duration} Free Key",
    "keyDurationValue": 1,
    "keyDurationUnit": "days",
    "keyValidityMode": "absolute",      # absolute = abhi se, duration = pehle login se
    "keyMaxDevices": 1,
    "cooldownHours": 24,
    "shortenerEnabled": True,
    "shortenerApiUrl": "https://vplink.in/api?api={api}&url={url}",
    "shortenerApiKey": "",
    "minSeconds": 15,
    "tokenExpiryMin": 30,
    "adminIds": "",
}
# in fields ko panel se khaali save kiya ho to default use hoga
NONEMPTY = {
    "maintenanceMessage", "botName", "welcomeText", "tutorialText", "helpText",
    "getKeyButtonText", "keyDurationUnit", "keyValidityMode", "shortenerApiUrl",
    "buyButtonText", "buyText",
}


# ----------------------------------------------------------------------------
# Firebase REST client
# ----------------------------------------------------------------------------
class FirebaseError(Exception):
    pass


class ApiDisabled(Exception):
    pass


class ShortenerError(Exception):
    pass


class Firebase:
    def __init__(self) -> None:
        self.http = httpx.AsyncClient(timeout=15)

    def _url(self, path: str) -> str:
        return f"{DB_URL}/{path.strip('/')}.json"

    def _params(self) -> dict[str, str]:
        return {"auth": FIREBASE_AUTH} if FIREBASE_AUTH else {}

    @staticmethod
    def _check(r: httpx.Response, path: str = "") -> Any:
        if r.status_code >= 400:
            raise FirebaseError(f"HTTP {r.status_code} on /{path.strip('/')}: {r.text[:120]}")
        return r.json()

    async def get(self, path: str) -> Any:
        return self._check(await self.http.get(self._url(path), params=self._params()), path)

    async def put(self, path: str, data: Any) -> Any:
        return self._check(await self.http.put(self._url(path), params=self._params(), json=data), path)

    async def patch(self, path: str, data: Any) -> Any:
        return self._check(await self.http.patch(self._url(path), params=self._params(), json=data), path)

    async def post(self, path: str, data: Any) -> Any:
        return self._check(await self.http.post(self._url(path), params=self._params(), json=data), path)

    async def delete(self, path: str) -> Any:
        return self._check(await self.http.delete(self._url(path), params=self._params()), path)


fb = Firebase()
_token_lock = asyncio.Lock()


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------
def to_int(v: Any, default: int, lo: int, hi: int) -> int:
    try:
        n = int(float(v))
    except Exception:
        return default
    return max(lo, min(hi, n))


def to_bool(v: Any, default: bool) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "on", "yes")
    if isinstance(v, (int, float)):
        return bool(v)
    return default


def now_tz() -> datetime:
    return datetime.now(TZ)


def parse_iso(s: Any) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(s))
    except Exception:
        return None


def make_key() -> str:
    """NK + 48 English letters, 8-8 ke 6 groups."""
    body = "".join(secrets.choice(string.ascii_uppercase) for _ in range(48))
    return "NK-" + "-".join(body[i:i + 8] for i in range(0, 48, 8))


def parse_duration(text: str) -> Optional[tuple[int, str]]:
    """'30d' / '12h' / '90m' -> (30, 'days')."""
    m = re.fullmatch(r"(\d{1,4})\s*([mhd])", (text or "").strip().lower())
    if not m:
        return None
    n = int(m.group(1))
    if not 1 <= n <= 9999:
        return None
    return n, {"m": "minutes", "h": "hours", "d": "days"}[m.group(2)]


def delta_for(n: int, unit: str) -> timedelta:
    return {"minutes": timedelta(minutes=n), "hours": timedelta(hours=n)}.get(unit, timedelta(days=n))


def duration_text(n: int, unit: str) -> str:
    return f"{n} {unit[:-1] if n == 1 else unit}"


def parse_validity(text: str) -> Optional[datetime]:
    try:
        return datetime.strptime(text.strip(), DATE_FMT).replace(tzinfo=TZ)
    except Exception:
        return None


def fmt_validity(dt: datetime) -> str:
    return dt.astimezone(TZ).strftime(DATE_FMT)


def fmt_left(delta: timedelta) -> str:
    s = int(delta.total_seconds())
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d}d {h}h {m}m"
    if h:
        return f"{h}h {m}m"
    return f"{max(m, 1)}m"


def device_list(d: dict) -> list[str]:
    dev = d.get("devices")
    if isinstance(dev, dict):
        return [str(k) for k, v in dev.items() if v]
    if isinstance(dev, list):
        return [str(x) for x in dev if x]
    return []


def key_duration(cfg: dict) -> tuple[int, str]:
    n = to_int(cfg["keyDurationValue"], 1, 1, 9999)
    unit = str(cfg["keyDurationUnit"]).lower()
    return n, unit if unit in UNITS else "days"


def norm_channel(v: Any) -> str:
    v = str(v or "").strip()
    if not v:
        return ""
    if v.startswith("@") or "://" in v:
        return v
    if v.startswith("t.me/"):
        return "https://" + v
    return "@" + v


def parse_ids(v: Any) -> set[int]:
    return {int(x) for x in re.split(r"[,\s]+", str(v or "")) if x.strip().isdigit()}


def is_admin(uid: int, cfg: dict) -> bool:
    return uid in ADMIN_IDS or uid in parse_ids(cfg.get("adminIds"))


def key_mode(cfg: dict) -> str:
    m = str(cfg.get("keyMode") or "").strip().lower()
    if m in ("free", "paid", "off"):
        return m
    return "free" if cfg.get("enabled", True) else "off"


def norm_link(v: Any) -> str:
    v = str(v or "").strip()
    if not v:
        return ""
    if v.startswith("@"):
        return "https://t.me/" + v[1:]
    if "://" in v:
        return v
    return "https://" + v


def shortener_api_key(cfg: dict) -> str:
    return SHORTENER_ENV_KEY or str(cfg.get("shortenerApiKey") or "").strip()


def shortener_ready(cfg: dict) -> bool:
    """Shortener tabhi chalega jab ON ho AUR API key set ho. Warna seedha key milegi."""
    tpl = str(cfg.get("shortenerApiUrl") or "")
    if not cfg["shortenerEnabled"] or "{url}" not in tpl:
        return False
    return bool(shortener_api_key(cfg)) or "{api}" not in tpl


def buy_content(cfg: dict):
    link = norm_link(cfg["buyUrl"])
    if not link:
        return "🛒 Buy link abhi set nahi hai. Admin se contact karo.", None
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(str(cfg["buyButtonText"]), url=link)]])
    return str(cfg["buyText"]), kb


# stateless token (DB me likhna nahi padta): uid-time-nonce-signature
_TOKEN_SECRET = hashlib.sha256(b"legend-token:" + BOT_TOKEN.encode()).digest()
_used_tokens: dict[str, float] = {}
_last_key: dict[int, datetime] = {}


def make_token(uid: int) -> str:
    body = f"{uid}-{int(time.time())}-{secrets.token_hex(4)}"
    return f"{body}-{hmac.new(_TOKEN_SECRET, body.encode(), hashlib.sha256).hexdigest()[:16]}"


def parse_token(token: str) -> Optional[tuple[int, int]]:
    p = token.split("-")
    if len(p) != 4 or not p[0].isdigit() or not p[1].isdigit():
        return None
    sig = hmac.new(_TOKEN_SECRET, "-".join(p[:3]).encode(), hashlib.sha256).hexdigest()[:16]
    return (int(p[0]), int(p[1])) if hmac.compare_digest(sig, p[3]) else None


def render(tpl: str, user, cfg: dict) -> str:
    n, unit = key_duration(cfg)
    ch = norm_channel(cfg["channel"])
    lines = [ln for ln in str(tpl).split("\n") if ch or "{channel}" not in ln]
    return (
        "\n".join(lines)
        .replace("{name}", html.escape(user.first_name or "User"))
        .replace("{botname}", html.escape(str(cfg["botName"])))
        .replace("{channel}", ch)
        .replace("{duration}", duration_text(n, unit))
    )


async def send(msg, text: str, **kw) -> None:
    """HTML me bhejo; admin ke HTML me galti ho to plain text me bhej do."""
    kw.setdefault("link_preview_options", NO_PREVIEW)
    try:
        await msg.reply_text(text, parse_mode=HTML, **kw)
    except BadRequest:
        await msg.reply_text(text, **kw)


async def reply(update: Update, text: str) -> None:
    await send(update.effective_message, text)


# ----------------------------------------------------------------------------
# Config load + panel API key check
# ----------------------------------------------------------------------------
async def load_cfg() -> dict[str, Any]:
    data = await fb.get("APP_CONFIG")
    data = data if isinstance(data, dict) else {}
    api = data.get("api") if isinstance(data.get("api"), dict) else {}
    panel_key = str(api.get("key") or "")
    if not panel_key:
        raise ApiDisabled("panel me API key nahi hai (revoked). Panel -> API / Bot me GENERATE karo.")
    if not secrets.compare_digest(panel_key.encode(), API_KEY.encode()):
        raise ApiDisabled("PANEL_API panel wali key se match nahi karti. bot.py me PANEL_API update karo.")
    raw = data.get("bot") if isinstance(data.get("bot"), dict) else {}
    cfg = dict(DEFAULTS)
    for k, v in raw.items():
        if v is None or (k in NONEMPTY and isinstance(v, str) and not v.strip()):
            continue
        cfg[k] = v
    for k in ("enabled", "maintenance", "shortenerEnabled"):
        cfg[k] = to_bool(cfg[k], DEFAULTS[k])
    return cfg


async def log_activity(action: str, key: str, user) -> None:
    """Panel ke Activity tab me entry."""
    try:
        await fb.post("ADMIN_ACTIVITY", {
            "action": action,
            "key": key,
            "time": datetime.now(timezone.utc).isoformat(),
            "admin": f"telegram:{user.id}",
        })
    except Exception as e:
        log.warning("activity log failed: %s", e)


# ----------------------------------------------------------------------------
# Handler wrappers
# ----------------------------------------------------------------------------
def handler(admin: bool = False):
    def deco(fn):
        @functools.wraps(fn)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
            user, msg = update.effective_user, update.effective_message
            if user is None or msg is None:
                return
            try:
                cfg = await load_cfg()
                adm = is_admin(user.id, cfg)
                if admin and not adm:
                    await msg.reply_text("⛔ Ye command sirf admin ke liye hai. Apni ID dekhne ke liye /id bhejo.")
                    return
                if cfg["maintenance"] and not adm:
                    await send(msg, str(cfg["maintenanceMessage"]))
                    return
                await fn(update, context, cfg)
            except ApiDisabled as e:
                await msg.reply_text(f"🔒 Bot disabled: {e}" if user.id in ADMIN_IDS else "🔒 Bot abhi offline hai.")
            except FirebaseError as e:
                log.error("Firebase error: %s", e)
                hint = ("\n\n💡 Firebase rules ne block kiya. bot.py me FIREBASE_AUTH_SECRET (Database secret) daalo ya rules me ye path allow karo."
                        if ("401" in str(e) or "403" in str(e)) else "")
                await msg.reply_text(f"❌ Database error: {e}{hint}" if user.id in ADMIN_IDS else "❌ Server error, baad me try karo.")
            except Exception:
                log.exception("command failed")
                await msg.reply_text("❌ Kuch gadbad ho gayi. Thodi der baad try karo.")
        return wrapper
    return deco


def cb_handler(admin: bool = False):
    def deco(fn):
        @functools.wraps(fn)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
            q = update.callback_query
            if q is None:
                return
            try:
                cfg = await load_cfg()
                adm = is_admin(q.from_user.id, cfg)
                if admin and not adm:
                    await q.answer("Access denied", show_alert=True)
                    return
                if cfg["maintenance"] and not adm:
                    await q.answer("🛠 Maintenance chal rahi hai", show_alert=True)
                    return
                await fn(update, context, cfg)
            except ApiDisabled:
                await q.answer("Bot abhi offline hai", show_alert=True)
            except Exception as e:
                log.exception("callback failed")
                try:
                    await q.answer()
                    await q.message.reply_text(
                        f"❌ {e}\n\n💡 bot.py me FIREBASE_AUTH_SECRET (Database secret) daalo ya Firebase rules me ye path allow karo." if isinstance(e, FirebaseError) and q.from_user.id in ADMIN_IDS
                        else "❌ Kuch gadbad ho gayi. Thodi der baad try karo."
                    )
                except TelegramError:
                    pass
        return wrapper
    return deco


# ----------------------------------------------------------------------------
# Key creation / cooldown / shortener
# ----------------------------------------------------------------------------
async def cooldown_left(uid: int, cfg: dict) -> Optional[timedelta]:
    hours = to_int(cfg["cooldownHours"], 24, 0, 8760)
    if hours <= 0:
        return None
    last = _last_key.get(uid)
    if last is None:
        try:
            rec = await fb.get(f"{BOT_USERS}/{uid}")
        except FirebaseError:
            rec = None
        last = parse_iso(rec.get("lastKeyAt")) if isinstance(rec, dict) else None
    if last is None:
        return None
    left = last + timedelta(hours=hours) - datetime.now(timezone.utc)
    return left if left.total_seconds() > 0 else None


def cooldown_text(left: timedelta) -> str:
    return f"⏳ Tum pehle hi free key le chuke ho.\nAgli key <b>{fmt_left(left)}</b> baad milegi."


async def issue_key(user, cfg: dict, source: str = "telegram-bot") -> dict[str, str]:
    n, unit = key_duration(cfg)
    mode = "duration" if str(cfg["keyValidityMode"]).lower() == "duration" else "absolute"
    max_dev = to_int(cfg["keyMaxDevices"], 1, 1, 999)
    key = make_key()
    while await fb.get(f"{USERS}/{key}") is not None:
        key = make_key()
    payload: dict[str, Any] = {
        "username": f"TG-{user.username or user.id}"[:64],
        "status": "ACTIVE",
        "keyStatus": "ACTIVE",
        "maxDevices": max_dev,
        "validityMode": mode,
        "firstLogin": "",
        "lastLogin": "",
        "source": source,
        "tgUserId": user.id,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    expiry = ""
    if mode == "duration":
        payload.update({"validity": "", "durationValue": n, "durationUnit": unit})
    else:
        expiry = fmt_validity(now_tz() + delta_for(n, unit))
        payload["validity"] = expiry
    await fb.put(f"{USERS}/{key}", payload)
    now_utc = datetime.now(timezone.utc)
    _last_key[user.id] = now_utc
    try:
        await fb.patch(f"{BOT_USERS}/{user.id}", {
            "name": user.full_name,
            "username": user.username or "",
            "lastKeyAt": now_utc.isoformat(),
            "lastKey": key,
        })
    except FirebaseError as e:   # key ban chuki hai — tracking fail hone se kaam na ruke
        log.warning("BOT_USERS write nahi hua (rules?): %s", e)
    await log_activity("Free Key Created (Bot)", key, user)
    return {"key": key, "mode": mode, "expiry": expiry, "duration": duration_text(n, unit)}


def key_message(info: dict[str, str]) -> str:
    if info["mode"] == "duration":
        tail = f"⏳ Validity: {info['duration']} (pehle login se shuru)"
    else:
        tail = f"⏳ Validity: {info['duration']} · {info['expiry']}"
    return (
        "✅ <b>Key ban gayi!</b>\n\n"
        f"🔑 <code>{html.escape(info['key'])}</code>\n"
        "👆 Key par tap karke copy karo.\n\n"
        f"<i>{html.escape(tail)}</i>"
    )


def _extract_link(r: httpx.Response) -> Optional[str]:
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict):
        if str(j.get("status", "")).lower() in ("error", "fail", "failed"):
            return None
        for src in (j, j.get("data") if isinstance(j.get("data"), dict) else {}):
            for k in ("shortenedUrl", "shortened_url", "short_url", "shortUrl", "url", "link"):
                v = src.get(k)
                if isinstance(v, str) and v.startswith("http"):
                    return v
        return None
    text = r.text.strip()
    return text if text.startswith("http") and "\n" not in text else None


async def shorten(cfg: dict, target: str) -> str:
    api_key = shortener_api_key(cfg)
    tpl = str(cfg["shortenerApiUrl"]).strip()
    if "{url}" not in tpl:
        raise ShortenerError("shortenerApiUrl me {url} nahi hai")
    url = tpl.replace("{api}", quote(api_key, safe="")).replace("{url}", quote(target, safe=""))
    try:
        r = await fb.http.get(url, follow_redirects=True)
    except Exception as e:  # URL me api key hoti hai — error text log nahi karte
        raise ShortenerError(type(e).__name__) from None
    if r.status_code >= 400:
        raise ShortenerError(f"HTTP {r.status_code}")
    link = _extract_link(r)
    if not link:
        raise ShortenerError("shortener ne valid link nahi diya (API key / URL check karo)")
    return link


# ----------------------------------------------------------------------------
# User commands
# ----------------------------------------------------------------------------
async def verify_and_issue(update: Update, cfg: dict, token: str) -> None:
    user, msg = update.effective_user, update.effective_message
    adm = is_admin(user.id, cfg)
    mode = key_mode(cfg)
    if mode == "paid":
        text, kb = buy_content(cfg)
        await send(msg, text, reply_markup=kb)
        return
    if mode == "off" and not adm:
        await msg.reply_text("⛔ Free key generation abhi band hai.")
        return
    parsed = parse_token(token) if TOKEN_RE.fullmatch(token) else None
    if parsed is None:
        await msg.reply_text("❌ Ye link invalid ya purana hai. /getkey se naya link lo.")
        return
    uid, created = parsed
    if uid != user.id:
        await msg.reply_text("❌ Ye link kisi aur account ke liye bana tha. Apne account se /getkey karo.")
        return
    age = time.time() - created
    if age > to_int(cfg["tokenExpiryMin"], 30, 1, 1440) * 60:
        await msg.reply_text("⌛ Link expire ho gaya. /getkey se naya link lo.")
        return
    if not adm and age < to_int(cfg["minSeconds"], 15, 0, 600):
        await msg.reply_text("🚫 Shortener step complete nahi hua. Link poora open karke complete karo, phir wapas aao.")
        return
    used_msg = "⚠️ Ye link pehle hi use ho chuka hai. Naya key chahiye to /getkey karo."
    async with _token_lock:
        now = time.time()
        for t in [t for t, exp in _used_tokens.items() if exp < now]:
            del _used_tokens[t]
        if token in _used_tokens:
            await msg.reply_text(used_msg)
            return
        try:
            rec = await fb.get(f"{BOT_TOKENS}/{token}")
        except FirebaseError:
            rec = None
        if isinstance(rec, dict) and rec.get("used"):
            await msg.reply_text(used_msg)
            return
        if not adm:
            wait = await cooldown_left(user.id, cfg)
            if wait:
                await send(msg, cooldown_text(wait))
                return
        _used_tokens[token] = now + 86400
    try:
        info = await issue_key(user, cfg)
    except Exception:
        _used_tokens.pop(token, None)
        raise
    try:
        await fb.put(f"{BOT_TOKENS}/{token}", {"uid": user.id, "used": True, "usedAt": int(time.time())})
    except FirebaseError:
        pass
    await send(msg, key_message(info))


@handler()
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    user = update.effective_user
    if context.args and context.args[0].startswith("v_"):
        await verify_and_issue(update, cfg, context.args[0][2:])
        return
    text = render(cfg["welcomeText"], user, cfg)
    if is_admin(user.id, cfg):
        text += "\n\n⚙️ Admin: /admin"
    await send(update.effective_message, text)


@handler()
async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    text = render(cfg["helpText"], update.effective_user, cfg)
    if is_admin(update.effective_user.id, cfg):
        text += "\n\n⚙️ Admin commands: /admin"
    await send(update.effective_message, text)


@handler()
async def cmd_tutorial(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    msg, user = update.effective_message, update.effective_user
    text = render(cfg["tutorialText"], user, cfg)
    video = str(cfg["tutorialVideoUrl"]).strip()
    if not video:
        await send(msg, text)
        return
    if "youtube.com" in video or "youtu.be" in video:
        await send(msg, f"{text}\n\n▶️ {html.escape(video)}", link_preview_options=LinkPreviewOptions(is_disabled=False))
        return
    try:
        await msg.reply_video(video=video, caption=text[:1000], parse_mode=HTML)
    except TelegramError as e:
        log.warning("tutorial video failed: %s", e)
        extra = f"\n\n▶️ {html.escape(video)}" if video.startswith("http") else ""
        await send(msg, text + extra)


@handler()
async def cmd_getkey(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    user, msg = update.effective_user, update.effective_message
    adm = is_admin(user.id, cfg)
    mode = key_mode(cfg)
    if mode == "paid":
        text, kb = buy_content(cfg)
        await send(msg, text, reply_markup=kb)
        return
    if mode == "off" and not adm:
        await msg.reply_text("⛔ Free key generation abhi band hai.")
        return
    wait = None if adm else await cooldown_left(user.id, cfg)
    if wait:
        await send(msg, cooldown_text(wait))
        return
    n, unit = key_duration(cfg)
    label = str(cfg["getKeyButtonText"]).replace("{duration}", duration_text(n, unit))
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data="gk:new")]])
    await msg.reply_text("<b>Get Free Key 🔑</b>\n\nClick Below ⬇️", parse_mode=HTML, reply_markup=kb)


@cb_handler()
async def on_getkey(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    q = update.callback_query
    user = q.from_user
    await q.answer()
    adm = is_admin(user.id, cfg)
    mode = key_mode(cfg)
    if mode == "paid":
        text, kb = buy_content(cfg)
        await q.edit_message_text(text, parse_mode=HTML, reply_markup=kb)
        return
    if mode == "off" and not adm:
        await q.edit_message_text("⛔ Free key generation abhi band hai.")
        return
    wait = None if adm else await cooldown_left(user.id, cfg)
    if wait:
        await q.edit_message_text(cooldown_text(wait), parse_mode=HTML)
        return
    if not shortener_ready(cfg):          # shortener OFF ya API key set nahi -> seedha key
        info = await issue_key(user, cfg)
        await q.edit_message_text(key_message(info), parse_mode=HTML)
        return
    token = make_token(user.id)
    target = f"https://t.me/{context.bot.username}?start=v_{token}"
    try:
        link = await shorten(cfg, target)
    except ShortenerError as e:
        log.error("shortener failed: %s", e)
        await q.edit_message_text(
            f"❌ Shortener se link nahi bana ({e}).\nPanel me Shortener API URL / KEY check karo." if adm
            else "❌ Link nahi ban paya. Thodi der baad /getkey try karo.")
        return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔗 Open Link & Verify", url=link)]])
    mins = to_int(cfg["tokenExpiryMin"], 30, 1, 1440)
    await q.edit_message_text(
        "🔗 <b>Step 1:</b> Neeche button se link open karke shortener complete karo.\n"
        "✅ <b>Step 2:</b> Complete hote hi tum bot par wapas aa jaoge aur key yahin mil jayegi.\n\n"
        f"<i>⏳ Ye link {mins} minute tak valid hai.</i>",
        parse_mode=HTML, reply_markup=kb,
    )


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reply(update, f"🆔 Tumhari Telegram ID: <code>{update.effective_user.id}</code>")


# ----------------------------------------------------------------------------
# Admin: key management (pehle jaisa)
# ----------------------------------------------------------------------------
ADMIN_HELP = (
    "<b>⚙️ LEGEND — Admin Commands</b>\n\n"
    "<b>Keys</b>\n"
    "/genkey &lt;username&gt; &lt;duration&gt; [maxdevices] — jaise <code>/genkey rahul 30d 1</code>\n"
    "/keyinfo &lt;key&gt; · /find &lt;text&gt; · /stats\n"
    "/extend &lt;key&gt; &lt;duration&gt; · /block · /unblock · /ban &lt;key&gt;\n"
    "/resetdevices &lt;key&gt; · /delete &lt;key&gt;\n\n"
    "<b>Bot control</b> (panel ke API / Bot tab jaisa hi)\n"
    "/botstatus — current settings\n"
    "/maintenance on|off [message]\n"
    "/keymode free|paid|off — free key ya BUY KEY link\n"
    "/setbuy &lt;link&gt; · /setbuytext &lt;text&gt;\n"
    "/freekey on|off — free key generation\n"
    "/shortener on|off\n"
    "/setduration &lt;30d|12h|90m&gt; — free key ki validity\n"
    "/setdevices &lt;n&gt; · /setcooldown &lt;hours&gt;\n"
    "/setchannel &lt;@channel|link|off&gt;\n"
    "/settutorial &lt;video url|off&gt; — ya video par reply karke\n"
    "/setwelcome &lt;text&gt; · /sethelp &lt;text&gt; · /setbotname &lt;name&gt;\n"
    "Text me <code>{name} {botname} {channel} {duration}</code> use kar sakte ho."
)


def key_summary(key: str, d: dict) -> str:
    exp = parse_validity(str(d.get("validity") or ""))
    if exp is None:
        timer = "expiry set nahi"
    elif exp <= now_tz():
        timer = "❌ EXPIRED"
    else:
        timer = f"⏳ {fmt_left(exp - now_tz())} bacha"
    devs = device_list(d)
    lines = [
        f"🔑 <code>{html.escape(key)}</code>",
        f"👤 User: {html.escape(str(d.get('username') or '—'))}",
        f"📌 Status: {html.escape(str(d.get('status') or '—'))} / {html.escape(str(d.get('keyStatus') or '—'))}",
        f"📅 Validity: {html.escape(str(d.get('validity') or '—'))}  ({timer})",
        f"📱 Devices: {len(devs)}/{html.escape(str(d.get('maxDevices') or 1))}",
    ]
    lines += [f"   • <code>{html.escape(x)}</code>" for x in devs[:10]]
    lines.append(f"🕒 Last login: {html.escape(str(d.get('lastLogin') or '—'))}")
    return "\n".join(lines)


async def fetch_key(update: Update, context: ContextTypes.DEFAULT_TYPE, usage: str) -> Optional[tuple[str, dict]]:
    if not context.args:
        await reply(update, f"Use: {usage}")
        return None
    key = context.args[0].strip()
    if not KEY_RE.fullmatch(key):
        await reply(update, "❌ Key format galat hai (sirf A-Z, 0-9, -, _).")
        return None
    data = await fb.get(f"{USERS}/{key}")
    if not isinstance(data, dict):
        await reply(update, "❌ Ye key database me nahi mili.")
        return None
    return key, data


@handler(admin=True)
async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await reply(update, ADMIN_HELP)


@handler(admin=True)
async def cmd_genkey(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    usage = "/genkey &lt;username&gt; &lt;duration&gt; [maxdevices]\njaise: <code>/genkey rahul 30d 1</code>"
    args = context.args
    if len(args) < 2:
        await reply(update, f"Use: {usage}")
        return
    username = args[0][:64]
    dur = parse_duration(args[1])
    if dur is None:
        await reply(update, f"❌ Duration galat. <code>30d</code>, <code>12h</code> ya <code>90m</code> likho (1-9999).\n\n{usage}")
        return
    max_devices = 1
    if len(args) >= 3:
        if not args[2].isdigit() or not 1 <= int(args[2]) <= 999:
            await reply(update, "❌ maxdevices 1 se 999 ke beech hona chahiye.")
            return
        max_devices = int(args[2])
    n, unit = dur
    key = make_key()
    while await fb.get(f"{USERS}/{key}") is not None:
        key = make_key()
    validity = fmt_validity(now_tz() + delta_for(n, unit))
    await fb.put(f"{USERS}/{key}", {
        "username": username, "status": "ACTIVE", "keyStatus": "ACTIVE",
        "maxDevices": max_devices, "validity": validity, "validityMode": "absolute",
        "firstLogin": "", "lastLogin": "",
    })
    await log_activity("Key Created (Bot)", key, update.effective_user)
    await reply(update, (
        "✅ <b>Key ban gayi</b>\n\n"
        f"🔑 <code>{key}</code>\n"
        f"👤 User: {html.escape(username)}\n"
        f"⏳ Duration: {duration_text(n, unit)}\n"
        f"📅 Expiry: {validity}\n"
        f"📱 Max devices: {max_devices}\n\n"
        "👆 Key par tap karke copy karo."
    ))


@handler(admin=True)
async def cmd_keyinfo(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    got = await fetch_key(update, context, "/keyinfo &lt;key&gt;")
    if got:
        await reply(update, key_summary(*got))


@handler(admin=True)
async def cmd_find(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    q = " ".join(context.args).strip().lower()
    if not q:
        await reply(update, "Use: /find &lt;key ya username ka hissa&gt;")
        return
    data = await fb.get(USERS) or {}
    hits = [(k, v) for k, v in data.items()
            if isinstance(v, dict) and (q in k.lower() or q in str(v.get("username", "")).lower())]
    if not hits:
        await reply(update, "❌ Kuch nahi mila.")
        return
    lines = [f"🔎 <b>{len(hits)} mili</b> (max 10 dikha raha hoon)\n"]
    for k, v in hits[:10]:
        lines.append(f"<code>{html.escape(k)}</code>\n   👤 {html.escape(str(v.get('username') or '—'))} · {html.escape(str(v.get('keyStatus') or '—'))} · {html.escape(str(v.get('validity') or '—'))}")
    await reply(update, "\n".join(lines))


@handler(admin=True)
async def cmd_extend(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    got = await fetch_key(update, context, "/extend &lt;key&gt; &lt;duration&gt;  (jaise <code>/extend KEY 7d</code>)")
    if not got:
        return
    key, d = got
    dur = parse_duration(context.args[1]) if len(context.args) > 1 else None
    if dur is None:
        await reply(update, "❌ Duration do: <code>7d</code>, <code>12h</code> ya <code>90m</code>.")
        return
    n, unit = dur
    current = parse_validity(str(d.get("validity") or ""))
    base = current if current and current > now_tz() else now_tz()
    new_validity = fmt_validity(base + delta_for(n, unit))
    await fb.patch(f"{USERS}/{key}", {"validity": new_validity, "validityMode": "absolute"})
    await log_activity("Expiry Extended (Bot)", key, update.effective_user)
    await reply(update, f"✅ +{duration_text(n, unit)}\n🔑 <code>{html.escape(key)}</code>\n📅 Naya expiry: {new_validity}")


async def _set_status(update: Update, context: ContextTypes.DEFAULT_TYPE, key_status: str, label: str, usage: str) -> None:
    got = await fetch_key(update, context, usage)
    if not got:
        return
    key, _ = got
    patch = {"keyStatus": key_status}
    if key_status == "ACTIVE":
        patch["status"] = "ACTIVE"
    await fb.patch(f"{USERS}/{key}", patch)
    await log_activity(f"Key {label} (Bot)", key, update.effective_user)
    await reply(update, f"✅ {label}: <code>{html.escape(key)}</code>")


@handler(admin=True)
async def cmd_block(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await _set_status(update, context, "BLOCKED", "Blocked", "/block &lt;key&gt;")


@handler(admin=True)
async def cmd_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await _set_status(update, context, "ACTIVE", "Activated", "/unblock &lt;key&gt;")


@handler(admin=True)
async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await _set_status(update, context, "BANNED", "Banned", "/ban &lt;key&gt;")


@handler(admin=True)
async def cmd_resetdevices(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    got = await fetch_key(update, context, "/resetdevices &lt;key&gt;")
    if not got:
        return
    key, d = got
    count = len(device_list(d))
    patch: dict[str, Any] = {f: None for f in DEVICE_FIELDS}
    patch["deviceCount"] = 0
    await fb.patch(f"{USERS}/{key}", patch)
    await log_activity("All Devices Removed (Bot)", key, update.effective_user)
    await reply(update, f"✅ {count} device hata diye\n🔑 <code>{html.escape(key)}</code>")


@handler(admin=True)
async def cmd_delete(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    got = await fetch_key(update, context, "/delete &lt;key&gt;")
    if not got:
        return
    key, d = got
    context.user_data["pending_delete"] = key
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🗑 Haan, delete karo", callback_data="del:yes"),
        InlineKeyboardButton("✖ Cancel", callback_data="del:no"),
    ]])
    await update.effective_message.reply_text(
        f"⚠️ Ye key permanently delete hogi:\n\n{key_summary(key, d)}", parse_mode=HTML, reply_markup=kb)


@cb_handler(admin=True)
async def on_delete_cb(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    q = update.callback_query
    await q.answer()
    if q.data == "del:no":
        context.user_data.pop("pending_delete", None)
        await q.edit_message_text("✖ Cancel kar diya.")
        return
    key = context.user_data.pop("pending_delete", None)
    if not key:
        await q.edit_message_text("⌛ Request purani ho gayi. /delete dobara chalao.")
        return
    await fb.delete(f"{USERS}/{key}")
    await log_activity("Key Deleted (Bot)", key, q.from_user)
    await q.edit_message_text(f"🗑 Delete ho gayi: {key}")


@handler(admin=True)
async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    data = await fb.get(USERS) or {}
    total = active = expired = blocked = banned = devices = 0
    now = now_tz()
    for v in data.values():
        if not isinstance(v, dict):
            continue
        total += 1
        devices += len(device_list(v))
        ks = str(v.get("keyStatus") or "").upper()
        exp = parse_validity(str(v.get("validity") or ""))
        if exp is not None and exp <= now:
            expired += 1
        elif ks == "BLOCKED":
            blocked += 1
        elif ks == "BANNED":
            banned += 1
        elif ks == "ACTIVE" and str(v.get("status") or "").upper() == "ACTIVE":
            active += 1
    await reply(update, (
        "📊 <b>Stats</b>\n\n"
        f"🔑 Total keys: {total}\n✅ Active: {active}\n⌛ Expired: {expired}\n"
        f"🚧 Blocked: {blocked}\n⛔ Banned: {banned}\n📱 Device logins: {devices}"
    ))


# ----------------------------------------------------------------------------
# Admin: bot settings (panel ke saath same Firebase node)
# ----------------------------------------------------------------------------
async def save_cfg(update: Update, patch: dict[str, Any], note: str) -> None:
    patch["updatedAt"] = datetime.now(timezone.utc).isoformat()
    await fb.patch(BOT_CFG, patch)
    await log_activity(f"Bot Config: {note} (Bot)", BOT_CFG, update.effective_user)


def onoff(args: list[str]) -> Optional[bool]:
    if args and args[0].lower() in ("on", "off"):
        return args[0].lower() == "on"
    return None


def text_arg(update: Update, parts: int = 2) -> str:
    bits = (update.effective_message.text or "").split(None, parts - 1)
    return bits[parts - 1].strip() if len(bits) >= parts else ""


@handler(admin=True)
async def cmd_botstatus(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    n, unit = key_duration(cfg)
    st = lambda b: "ON ✅" if b else "OFF ❌"  # noqa: E731
    await reply(update, (
        "🤖 <b>Bot Settings</b>\n\n"
        f"🔑 Key mode: <b>{key_mode(cfg).upper()}</b>\n"
        f"🛒 Buy link: {html.escape(norm_link(cfg['buyUrl']) or '—')}\n"
        f"🛠 Maintenance: {st(cfg['maintenance'])}\n"
        f"🔗 Shortener: {st(cfg['shortenerEnabled'])}\n"
        f"⏳ Key validity: {duration_text(n, unit)} ({html.escape(str(cfg['keyValidityMode']))})\n"
        f"📱 Max devices: {to_int(cfg['keyMaxDevices'], 1, 1, 999)}\n"
        f"🕒 Cooldown: {to_int(cfg['cooldownHours'], 24, 0, 8760)}h\n"
        f"📢 Channel: {html.escape(norm_channel(cfg['channel']) or '—')}\n"
        f"🎬 Tutorial video: {'set ✅' if str(cfg['tutorialVideoUrl']).strip() else '—'}\n"
        f"🏷 Bot name: {html.escape(str(cfg['botName']))}\n\n"
        "Baaki settings panel ke API / Bot tab me hain."
    ))


@handler(admin=True)
async def cmd_maintenance(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    on = onoff(context.args)
    if on is None:
        await reply(update, "Use: /maintenance on|off [message]")
        return
    patch: dict[str, Any] = {"maintenance": on}
    msg_text = text_arg(update, 3)
    if on and msg_text:
        patch["maintenanceMessage"] = msg_text
    await save_cfg(update, patch, "maintenance " + ("ON" if on else "OFF"))
    await reply(update, f"🛠 Maintenance: {'ON ✅ (users ko message dikhega)' if on else 'OFF ❌'}")


@handler(admin=True)
async def cmd_freekey(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    on = onoff(context.args)
    if on is None:
        await reply(update, "Use: /freekey on|off")
        return
    await save_cfg(update, {"enabled": on, "keyMode": "free" if on else "off"}, "free key " + ("ON" if on else "OFF"))
    await reply(update, f"🔑 Free key generation: {'ON ✅' if on else 'OFF ❌'}")


@handler(admin=True)
async def cmd_keymode(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    m = context.args[0].lower() if context.args else ""
    if m not in ("free", "paid", "off"):
        await reply(update, "Use: /keymode free|paid|off")
        return
    await save_cfg(update, {"keyMode": m, "enabled": m != "off"}, f"key mode {m}")
    note = {"free": "FREE ✅ — /getkey par free key milegi",
            "paid": "PAID 💳 — /getkey par BUY KEY link khulega",
            "off": "OFF ❌ — /getkey band"}[m]
    await reply(update, f"🔑 Key mode: {note}")


@handler(admin=True)
async def cmd_setbuy(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    v = text_arg(update)
    if not v:
        await reply(update, "Use: /setbuy &lt;link | @username | off&gt;")
        return
    val = "" if v.lower() == "off" else norm_link(v)
    await save_cfg(update, {"buyUrl": val}, "buy link")
    await reply(update, f"✅ Buy link: {html.escape(val) if val else 'hata diya'}")


@handler(admin=True)
async def cmd_setbuytext(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await _set_text(update, "buyButtonText", "Buy button text", "/setbuytext &lt;text&gt;  (jaise 💳 BUY KEY)")


@handler(admin=True)
async def cmd_shortener(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    on = onoff(context.args)
    if on is None:
        await reply(update, "Use: /shortener on|off")
        return
    await save_cfg(update, {"shortenerEnabled": on}, "shortener " + ("ON" if on else "OFF"))
    await reply(update, f"🔗 Shortener: {'ON ✅' if on else 'OFF ❌ (users ko seedha key milegi)'}")


@handler(admin=True)
async def cmd_setduration(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    dur = parse_duration(context.args[0]) if context.args else None
    if dur is None:
        await reply(update, "Use: /setduration &lt;30d | 12h | 90m&gt;")
        return
    n, unit = dur
    await save_cfg(update, {"keyDurationValue": n, "keyDurationUnit": unit}, "duration")
    await reply(update, f"✅ Free key validity ab: <b>{duration_text(n, unit)}</b>")


@handler(admin=True)
async def cmd_setdevices(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    a = context.args
    if not a or not a[0].isdigit() or not 1 <= int(a[0]) <= 999:
        await reply(update, "Use: /setdevices &lt;1-999&gt;")
        return
    await save_cfg(update, {"keyMaxDevices": int(a[0])}, "max devices")
    await reply(update, f"✅ Free key max devices: {int(a[0])}")


@handler(admin=True)
async def cmd_setcooldown(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    a = context.args
    if not a or not a[0].isdigit() or int(a[0]) > 8760:
        await reply(update, "Use: /setcooldown &lt;hours&gt;  (0 = no limit)")
        return
    await save_cfg(update, {"cooldownHours": int(a[0])}, "cooldown")
    await reply(update, f"✅ Cooldown: {int(a[0])} hour(s)")


@handler(admin=True)
async def cmd_setchannel(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    v = text_arg(update)
    if not v:
        await reply(update, "Use: /setchannel &lt;@channel | link | off&gt;")
        return
    val = "" if v.lower() == "off" else norm_channel(v)
    await save_cfg(update, {"channel": val}, "channel")
    await reply(update, f"✅ Channel: {html.escape(val) if val else 'hata diya'}")


@handler(admin=True)
async def cmd_settutorial(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    rm = update.effective_message.reply_to_message
    v = text_arg(update)
    if rm and rm.video:
        val = rm.video.file_id
    elif v:
        val = "" if v.lower() == "off" else v
    else:
        await reply(update, "Use: /settutorial &lt;video url | off&gt;\nYa kisi video par reply karke <code>/settutorial</code> bhejo.")
        return
    await save_cfg(update, {"tutorialVideoUrl": val}, "tutorial video")
    await reply(update, "✅ Tutorial video set ho gaya." if val else "✅ Tutorial video hata diya.")


async def _set_text(update: Update, field: str, label: str, usage: str) -> None:
    v = text_arg(update)
    if not v:
        await reply(update, f"Use: {usage}")
        return
    await save_cfg(update, {field: v}, label)
    await send(update.effective_message, f"✅ {label} update ho gaya. Preview ke liye /start ya /help bhejo.")


@handler(admin=True)
async def cmd_setwelcome(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await _set_text(update, "welcomeText", "Welcome text", "/setwelcome &lt;text&gt;  (HTML + {name} {botname} {channel})")


@handler(admin=True)
async def cmd_sethelp(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await _set_text(update, "helpText", "Help text", "/sethelp &lt;text&gt;")


@handler(admin=True)
async def cmd_setbotname(update: Update, context: ContextTypes.DEFAULT_TYPE, cfg: dict) -> None:
    await _set_text(update, "botName", "Bot name", "/setbotname &lt;name&gt;")


# ----------------------------------------------------------------------------
# Start
# ----------------------------------------------------------------------------
async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Unhandled error", exc_info=context.error)


PUBLIC_COMMANDS = [
    BotCommand("start", "Welcome"),
    BotCommand("getkey", "Free key lo"),
    BotCommand("tutorial", "Key kaise banayein"),
    BotCommand("help", "Help"),
    BotCommand("id", "Meri Telegram ID"),
]
ADMIN_COMMANDS = PUBLIC_COMMANDS + [
    BotCommand("admin", "Admin commands"),
    BotCommand("genkey", "Nayi key banao"),
    BotCommand("keyinfo", "Key ki detail"),
    BotCommand("find", "Key / username dhundo"),
    BotCommand("extend", "Validity badhao"),
    BotCommand("block", "Key block"),
    BotCommand("unblock", "Key active"),
    BotCommand("ban", "Key ban"),
    BotCommand("resetdevices", "Devices reset"),
    BotCommand("delete", "Key delete"),
    BotCommand("stats", "Stats"),
    BotCommand("botstatus", "Bot settings"),
    BotCommand("maintenance", "Maintenance on/off"),
    BotCommand("freekey", "Free key on/off"),
    BotCommand("keymode", "Free / Paid mode"),
]


async def post_init(app: Application) -> None:
    await app.bot.set_my_commands(PUBLIC_COMMANDS)
    for admin_id in ADMIN_IDS:
        try:
            await app.bot.set_my_commands(ADMIN_COMMANDS, scope=BotCommandScopeChat(admin_id))
        except TelegramError as e:   # admin ne bot start nahi kiya ho to
            log.warning("admin commands set nahi hue (%s): %s", admin_id, e)


async def post_shutdown(app: Application) -> None:
    await fb.http.aclose()


def main() -> None:
    missing = [n for n, v in (("BOT_TOKEN", BOT_TOKEN), ("PANEL_API", API_KEY), ("ADMIN_ID", ADMIN_IDS)) if not v]
    if missing:
        sys.exit("❌ bot.py ke upar CONFIG me ye cheezein bharo: " + ", ".join(missing))

    app = Application.builder().token(BOT_TOKEN).post_init(post_init).post_shutdown(post_shutdown).build()
    for name, fn in (
        ("start", cmd_start), ("help", cmd_help), ("tutorial", cmd_tutorial), ("getkey", cmd_getkey),
        ("admin", cmd_admin), ("genkey", cmd_genkey), ("keyinfo", cmd_keyinfo), ("find", cmd_find),
        ("extend", cmd_extend), ("block", cmd_block), ("unblock", cmd_unblock), ("ban", cmd_ban),
        ("resetdevices", cmd_resetdevices), ("delete", cmd_delete), ("stats", cmd_stats),
        ("botstatus", cmd_botstatus), ("maintenance", cmd_maintenance), ("freekey", cmd_freekey),
        ("shortener", cmd_shortener), ("setduration", cmd_setduration), ("setdevices", cmd_setdevices),
        ("setcooldown", cmd_setcooldown), ("setchannel", cmd_setchannel), ("settutorial", cmd_settutorial),
        ("setwelcome", cmd_setwelcome), ("sethelp", cmd_sethelp), ("setbotname", cmd_setbotname),
        ("keymode", cmd_keymode), ("setbuy", cmd_setbuy), ("setbuytext", cmd_setbuytext),
    ):
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CallbackQueryHandler(on_getkey, pattern=r"^gk:new$"))
    app.add_handler(CallbackQueryHandler(on_delete_cb, pattern=r"^del:(yes|no)$"))
    app.add_error_handler(on_error)

    log.info("Bot chal raha hai… env admins: %s", sorted(ADMIN_IDS))
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
