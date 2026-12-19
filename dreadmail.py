#!/usr/bin/env python3
"""DREADMAIL - a dark-fantasy terminal client for free disposable email.
For educational purposes only. See DISCLAIMER.md.

Stdlib only (Python 3.8+).  Run:  python3 dreadmail.py
Flags:  --quick     summon a mailbox and open the inbox immediately
        --doctor    check your setup (portals, VPN clients, clipboard)
        --safe      plain ASCII glyphs (use if skulls/boxes look crooked)
        --no-intro  skip the opening animation

Your active mailbox ("vessel") is saved to ~/.dreadmail_session.json.
Burn it from the menu when you are done.
"""
import contextlib
import html
import io
import json
import os
import random
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import textwrap
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

USER_AGENT = "dreadmail/1.0"
SESSION_FILE = Path.home() / ".dreadmail_session.json"
VPN_FILE = Path.home() / ".dreadmail_vpn.json"
OPENVPN_PID = Path.home() / ".dreadmail_openvpn.pid"

SAFE = "--safe" in sys.argv or bool(os.environ.get("DREADMAIL_SAFE"))
NO_INTRO = "--no-intro" in sys.argv
QUICK = "--quick" in sys.argv
DOCTOR = "--doctor" in sys.argv

# ---------- terminal setup ----------
os.system("")  # enables ANSI escape codes on Windows terminals
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def c256(n):
    return f"\033[38;5;{n}m"


X = "\033[0m"
B = "\033[1m"
BONE = c256(253)
PURP = c256(98)
DPURP = c256(60)
CRIM = c256(160)
EMBER = c256(208)
GOLD = c256(178)
DIM = c256(240)

ICON = "x" if SAFE else "☠"
EYE = "#" if SAFE else "▓"
BAR = "=" if SAFE else "▀"
HLINE = "-" if SAFE else "─"
RUNES = "01" if SAFE else "ᚠᚢᚦᚨᚱᚲᚷᚹᚺᚾᛁᛃᛇᛈᛉᛊᛏᛒᛖᛗᛚᛜᛞᛟ"
BOXC = ("+", "-", "+", "|", "+", "-", "+", "+", "-", "+") if SAFE else \
       ("╔", "═", "╗", "║", "╚", "═", "╝", "╠", "═", "╣")
WIDTH = 68

# ---------- art (built in code so it can never come out crooked) ----------
_MIRROR = str.maketrans("/\\()[]{}<>", "\\/)(][}{><")


def mirror(s):
    return s[::-1].translate(_MIRROR)


# each row = (left half, center column); the right half is the mirrored left
SKULL_HALVES = [
    ("     _.-~~", "~"),
    ("   .'     ", " "),
    ("  /       ", " "),
    (" | .---.  ", " "),
    (" | |" + EYE * 3 + "|  ", " "),
    (" | '---'  ", " "),
    ("  |      /", "_"),
    ("   \\      ", " "),
    ("    '.    ", " "),
    ("    |_|_|_", "|"),
    ("    '-.___", "_"),
]
SKULL = [left + mid + mirror(left) for left, mid in SKULL_HALVES]
SKULL_COLORS = [60, 61, 97, 97, 98, 98, 134, 133, 167, 160, 124]

_LETTERS = {
    "D": [" ____  ", "|  _ \\ ", "| | | |", "| |_| |", "|____/ "],
    "R": [" ____  ", "|  _ \\ ", "| |_) |", "|  _ < ", "|_| \\_\\"],
    "E": [" _____ ", "| ____|", "|  _|  ", "| |___ ", "|_____|"],
    "A": ["    _    ", "   / \\   ", "  / _ \\  ", " / ___ \\ ", "/_/   \\_\\"],
    "M": [" __  __ ", "|  \\/  |", "| |\\/| |", "| |  | |", "|_|  |_|"],
    "I": [" ___ ", "|_ _|", " | | ", " | | ", "|___|"],
    "L": [" _     ", "| |    ", "| |    ", "| |___ ", "|_____|"],
}
TITLE = ["".join(_LETTERS[ch][row] for ch in "DREADMAIL") for row in range(5)]
TITLE_COLORS = [231, 189, 183, 141, 98]

TAGLINES = [
    "ABANDON ALL TRACES, YE WHO ENTER HERE",
    "THE VEIL HIDES ALL",
    "SPEAK NO NAME. LEAVE NO TRACE.",
    "THE DARK NET REMEMBERS NOTHING",
    "WHAT IS SUMMONED MUST BE BANISHED",
    "WALK THE SHADOWS, LEAVE NO FOOTPRINT",
]


def term_size():
    s = shutil.get_terminal_size((80, 24))
    return s.columns, s.lines


def term_width():
    return term_size()[0]


def refresh_layout():
    """Fit the layout width to the current terminal."""
    global WIDTH
    cols, _ = term_size()
    WIDTH = max(46, min(68, cols - 1))


def clear():
    """Clear the screen AND the scrollback so old frames can never pile up."""
    sys.stdout.write("\033[3J\033[2J\033[H")
    sys.stdout.flush()


# ---------- text safety and display-width helpers ----------
_STRIP = {"\ufe0f", "\ufe0e"}


def clean(s, keep_nl=False):
    """Remove control characters (incl. terminal escape codes) from untrusted text."""
    s = str(s).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    if not keep_nl:
        s = s.replace("\n", " ")
    return "".join(ch for ch in s
                   if ch not in _STRIP
                   and (ch == "\n" or unicodedata.category(ch)[0] != "C"))


def _cw(ch):
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def dwidth(s):
    """Width of a string in terminal cells (emoji and CJK take two)."""
    return sum(_cw(ch) for ch in s)


def fit(s, n):
    """Single-line, sanitized text truncated to at most n terminal cells."""
    if n <= 0:
        return ""
    s = " ".join(clean(s).split())
    if dwidth(s) <= n:
        return s
    out, w = "", 0
    for ch in s:
        c = _cw(ch)
        if w + c > n - 1:
            break
        out += ch
        w += c
    return out + ("~" if SAFE else "…")


def pad_to(s, n):
    return s + " " * max(0, n - dwidth(s))


def fitpad(s, n):
    return pad_to(fit(s, n), n)


def wrap_dw(text, width):
    """Word-wrap by terminal cells. Always returns at least one line."""
    width = max(8, width)
    out, line, w = [], "", 0
    for ch in text:
        c = _cw(ch)
        if w + c > width:
            cut = line.rfind(" ")
            if cut > 0:
                out.append(line[:cut])
                line = line[cut + 1:]
            else:
                out.append(line)
                line = ""
            w = dwidth(line)
        line += ch
        w += c
    out.append(line)
    return out


def slow(text, delay=0.004):
    for ch in text:
        sys.stdout.write(ch)
        sys.stdout.flush()
        time.sleep(delay)
    print()


def glitch(text, color=PURP, frames=7):
    junk = "#@%&$!?*<>/\\|0123456789"
    for i in range(frames):
        shown = "".join(
            ch if (ch == " " or random.random() < i / frames) else random.choice(junk)
            for ch in text
        )
        sys.stdout.write(f"\r{color}{shown}{X}")
        sys.stdout.flush()
        time.sleep(0.05)
    sys.stdout.write(f"\r{color}{B}{text}{X}\n")


def rune_rain(duration=1.3):
    width = min(term_width(), 100)
    cols = [random.random() < 0.3 for _ in range(width)]
    end = time.time() + duration
    while time.time() < end:
        line = ""
        for i in range(width):
            if random.random() < 0.08:
                cols[i] = not cols[i]
            if cols[i]:
                r = random.random()
                color = EMBER if r < 0.08 else (CRIM if r < 0.25 else DPURP)
                line += color + random.choice(RUNES)
            else:
                line += " "
        print(line + X)
        time.sleep(0.03)


def divider(color=DPURP):
    print(f"{color}{BAR * WIDTH}{X}")


def banner(full=True):
    """Header. Size adapts to the terminal so a screen never overflows it."""
    clear()
    refresh_layout()
    _, rows = term_size()
    level = 0
    if WIDTH >= 66 and rows >= 34:
        level = 2 if (full and rows >= 46) else 1
    if level == 2:
        for line, col in zip(SKULL, SKULL_COLORS):
            colored = line.replace(EYE, f"{EMBER}{EYE}{c256(col)}")
            pad = " " * ((WIDTH - len(line)) // 2)
            print(f"{pad}{c256(col)}{colored}{X}")
    if level >= 1:
        for line, col in zip(TITLE, TITLE_COLORS):
            print(c256(col) + B + line.center(WIDTH) + X)
        sub = f"{ICON} T H E   D A R K   P O S T   O F   T H E   V O I D {ICON}"
        print(f"{DPURP}{sub.center(WIDTH)}{X}")
    else:
        print(f"{PURP}{B}{(ICON + ' D R E A D M A I L ' + ICON).center(WIDTH)}{X}")
    tag = fit("~ " + random.choice(TAGLINES) + " ~", WIDTH)
    print(f"{CRIM}{B}{tag.center(WIDTH)}{X}")
    divider()


def box(title, rows):
    """Draw a box. rows = list of (plain_text, colored_text)."""
    tl, h, tr, v, bl, h2, br, ml, h3, mr = BOXC
    inner = WIDTH - 2
    print(f"{DPURP}{tl}{h * inner}{tr}{X}")
    if title:
        t = f" {ICON} {fit(title, inner - 6)} {ICON} "
        print(f"{DPURP}{v}{X}{PURP}{B}{t.center(inner)}{X}{DPURP}{v}{X}")
        print(f"{DPURP}{ml}{h3 * inner}{mr}{X}")
    for plain, colored in rows:
        pad = max(0, inner - 2 - dwidth(plain))
        print(f"{DPURP}{v}{X} {colored}{' ' * pad} {DPURP}{v}{X}")
    print(f"{DPURP}{bl}{h2 * inner}{br}{X}")


def info(msg):
    print(f"{PURP}[*]{X} {msg}")


def ok(msg):
    print(f"{GOLD}[+]{X} {msg}")


def warn(msg):
    print(f"{EMBER}[~]{X} {msg}")


def err(msg):
    print(f"{CRIM}[!]{X} {msg}")


def prompt(label):
    return input(f"{PURP}{B}{label}{X} {CRIM}>{X} ").strip()


def pause():
    input(f"\n{DIM}{ICON} press ENTER to return to the console {ICON}{X}")


def spinner(label, seconds=0.7):
    frames = "|/-\\" if SAFE else "▁▂▃▄▅▆▇█▇▆▅▄▃▂"
    end = time.time() + seconds
    i = 0
    while time.time() < end:
        sys.stdout.write(f"\r{PURP}[{frames[i % len(frames)]}]{X} {label}...")
        sys.stdout.flush()
        time.sleep(0.05)
        i += 1
    sys.stdout.write("\r" + " " * (len(label) + 14) + "\r")


def boot_sequence():
    steps = [
        "kindling the ritual circle",
        "binding the gates of the void",
        "whispering to the relays",
        "awakening the dread",
    ]
    for step in steps:
        sys.stdout.write(f"{PURP}{step:<48}{X}")
        sys.stdout.flush()
        time.sleep(0.25)
        print(f"{GOLD}[ OK ]{X}")
    time.sleep(0.2)


# ---------- shared helpers ----------
class ApiError(Exception):
    pass


def http(method, url, data=None, headers=None):
    h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        h.update(headers)
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        raise ApiError(f"HTTP {exc.code} {exc.reason}")
    except Exception as exc:
        raise ApiError(str(exc))
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode("utf-8", "replace")


def fmt_time(value):
    if value in (None, "", 0, "0"):
        return "-"
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            n = int(value)
            if n > 10 ** 11:  # milliseconds
                n //= 1000
            return datetime.fromtimestamp(n).strftime("%Y-%m-%d %H:%M:%S")
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo:
            dt = dt.astimezone()
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return str(value) if value else "?"


def random_name():
    words = ["wraith", "necro", "hollow", "grim", "raven", "umbra", "lich",
             "crypt", "shade", "doom", "ember", "thorn", "dusk", "vex", "bane",
             "rune", "ghoul", "morrow", "dread", "hex"]
    return f"{random.choice(words)}{random.choice(words)}{random.randint(10, 99)}"


def clean_handle(raw):
    return re.sub(r"[^a-z0-9._-]", "", raw.lower())


# ---------- mail providers ----------
class Provider:
    key = name = note = ""
    domains = None          # list -> user may choose a domain
    custom_handle = True    # False -> service picks the name itself

    def create(self, handle, domain):
        raise NotImplementedError

    def list_messages(self, st):
        raise NotImplementedError

    def get_message(self, st, mid):
        raise NotImplementedError

    def burn(self, st):
        """Server-side cleanup if the service supports it."""


class Guerrilla(Provider):
    key = "guerrilla"
    name = "Guerrilla Mail"
    note = "sharklasers, grr.la + 8 more domains. 1 hour life."
    domains = ["sharklasers.com", "guerrillamail.com", "guerrillamail.net",
               "guerrillamail.org", "guerrillamail.biz", "guerrillamail.de",
               "guerrillamailblock.com", "grr.la", "pokemail.net", "spam4.me"]
    API = "https://api.guerrillamail.com/ajax.php"

    def _call(self, func, token=None, **params):
        q = {"f": func, "ip": "127.0.0.1", "agent": USER_AGENT, **params}
        if token:
            q["sid_token"] = token
        data = http("GET", f"{self.API}?{urllib.parse.urlencode(q)}")
        if not isinstance(data, dict):
            raise ApiError("unexpected response")
        return data

    def create(self, handle, domain):
        d = self._call("get_email_address", lang="en")
        token, api_addr = d["sid_token"], d["email_addr"]
        if handle:
            d = self._call("set_email_user", token, email_user=handle, lang="en")
            api_addr = d["email_addr"]
        local = api_addr.split("@")[0]
        # every Guerrilla domain delivers to the same mailbox
        return {"token": token, "api_address": api_addr,
                "address": f"{local}@{domain or self.domains[0]}"}

    def list_messages(self, st):
        # get_email_list returns the whole inbox every time (check_email only returns new mail once)
        d = self._call("get_email_list", st["token"], offset=0)
        return [{"id": str(m["mail_id"]), "from": m.get("mail_from", ""),
                 "subject": m.get("mail_subject", ""),
                 "date": fmt_time(m.get("mail_timestamp")),
                 "seen": str(m.get("mail_read")) == "1"}
                for m in d.get("list", [])]

    def get_message(self, st, mid):
        m = self._call("fetch_email", st["token"], email_id=mid)
        if "mail_body" not in m:
            raise ApiError("message not found (expired?)")
        return {"from": m.get("mail_from", ""), "subject": m.get("mail_subject", ""),
                "date": fmt_time(m.get("mail_timestamp")), "body": m["mail_body"]}

    def burn(self, st):
        try:
            self._call("forget_me", st["token"], email_addr=st["api_address"])
        except (ApiError, KeyError):
            pass


class MailTm(Provider):
    """mail.tm and mail.gw share one REST API."""

    def __init__(self, key, name, base, note):
        self.key, self.name, self.base, self.note = key, name, base, note

    def _auth(self, st):
        return {"Authorization": f"Bearer {st['token']}"}

    def create(self, handle, domain):
        doms = http("GET", f"{self.base}/domains")
        members = doms.get("hydra:member", []) if isinstance(doms, dict) else doms
        if not members:
            raise ApiError("service returned no domains")
        local = handle or random_name()
        address = f"{local}@{members[0]['domain']}"
        password = secrets.token_urlsafe(14)
        try:
            acct = http("POST", f"{self.base}/accounts", {"address": address, "password": password})
        except ApiError as exc:
            if "422" in str(exc):
                raise ApiError("that name is already taken or not allowed - pick another")
            raise
        tok = http("POST", f"{self.base}/token", {"address": address, "password": password})
        return {"address": address, "password": password,
                "token": tok["token"], "id": acct["id"]}

    def list_messages(self, st):
        d = http("GET", f"{self.base}/messages", headers=self._auth(st))
        members = d.get("hydra:member", []) if isinstance(d, dict) else []
        return [{"id": m["id"], "from": (m.get("from") or {}).get("address", ""),
                 "subject": m.get("subject", ""), "date": fmt_time(m.get("createdAt")),
                 "seen": bool(m.get("seen"))} for m in members]

    def get_message(self, st, mid):
        m = http("GET", f"{self.base}/messages/{mid}", headers=self._auth(st))
        if not isinstance(m, dict):
            raise ApiError("message not found (expired?)")
        html_parts = m.get("html") or []
        body = "\n".join(html_parts) if isinstance(html_parts, list) else str(html_parts)
        return {"from": (m.get("from") or {}).get("address", ""),
                "subject": m.get("subject", ""), "date": fmt_time(m.get("createdAt")),
                "body": body or m.get("text", "")}

    def burn(self, st):
        try:
            http("DELETE", f"{self.base}/accounts/{st['id']}", headers=self._auth(st))
        except (ApiError, KeyError):
            pass


class TempMailIo(Provider):
    key = "tempmailio"
    name = "Temp-Mail.io"
    note = "random address, unofficial public API."
    custom_handle = False
    API = "https://api.internal.temp-mail.io/api/v3"

    def create(self, handle, domain):
        d = http("POST", f"{self.API}/email/new",
                 {"min_name_length": 10, "max_name_length": 10})
        if not isinstance(d, dict) or "email" not in d:
            raise ApiError("unexpected response")
        return {"address": d["email"]}

    def _fetch(self, st):
        addr = urllib.parse.quote(st["address"], safe="@")
        data = http("GET", f"{self.API}/email/{addr}/messages")
        if not isinstance(data, list):
            raise ApiError("unexpected response")
        return data

    def list_messages(self, st):
        return [{"id": m["id"], "from": m.get("from", ""), "subject": m.get("subject", ""),
                 "date": fmt_time(m.get("created_at")), "seen": False}
                for m in self._fetch(st)]

    def get_message(self, st, mid):
        for m in self._fetch(st):
            if m.get("id") == mid:
                return {"from": m.get("from", ""), "subject": m.get("subject", ""),
                        "date": fmt_time(m.get("created_at")),
                        "body": m.get("body_html") or m.get("body_text") or ""}
        raise ApiError("message not found (expired?)")

    def burn(self, st):
        try:
            http("DELETE", f"{self.API}/email/{urllib.parse.quote(st['address'], safe='@')}")
        except ApiError:
            pass


class Maildrop(Provider):
    key = "maildrop"
    name = "Maildrop.cc"
    note = "pick any name. PUBLIC inbox: anyone can read it."
    API = "https://api.maildrop.cc/graphql"

    def _gql(self, query):
        d = http("POST", self.API, {"query": query})
        if not isinstance(d, dict) or d.get("errors") or "data" not in d:
            raise ApiError("GraphQL error from Maildrop")
        return d["data"]

    def create(self, handle, domain):
        box = handle or random_name()
        self._gql('query{inbox(mailbox:"%s"){id}}' % box)  # confirms service is up
        return {"box": box, "address": f"{box}@maildrop.cc"}

    def list_messages(self, st):
        q = 'query{inbox(mailbox:"%s"){id headerfrom subject date}}' % st["box"]
        return [{"id": m["id"], "from": m.get("headerfrom", ""),
                 "subject": m.get("subject", ""), "date": fmt_time(m.get("date")),
                 "seen": False} for m in self._gql(q)["inbox"]]

    def get_message(self, st, mid):
        q = ('query{message(mailbox:"%s",id:"%s"){headerfrom subject date html data}}'
             % (st["box"], mid))
        m = self._gql(q).get("message")
        if not m:
            raise ApiError("message not found (expired?)")
        return {"from": m.get("headerfrom", ""), "subject": m.get("subject", ""),
                "date": fmt_time(m.get("date")), "body": m.get("html") or m.get("data") or ""}

    def burn(self, st):
        try:
            for m in self.list_messages(st):
                self._gql('mutation{delete(mailbox:"%s",id:"%s")}' % (st["box"], m["id"]))
        except (ApiError, KeyError):
            pass


PROVIDERS = [
    Guerrilla(),
    MailTm("mailtm", "Mail.tm", "https://api.mail.tm",
           "open API, real account, clean delete on burn."),
    TempMailIo(),
    Maildrop(),
]
PROVIDER_MAP = {p.key: p for p in PROVIDERS}


def load_session():
    if SESSION_FILE.exists():
        try:
            return json.loads(SESSION_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return None


def save_session(data):
    SESSION_FILE.write_text(json.dumps(data))
    try:
        SESSION_FILE.chmod(0o600)
    except OSError:
        pass


def current():
    """Return (session, provider) or (None, None) after telling the user."""
    session = load_session()
    prov = PROVIDER_MAP.get(session.get("provider")) if session else None
    if not prov:
        err("You don't have a temp email yet. Press 1 on the main menu to create one.")
        return None, None
    return session, prov


# ---------- message helpers ----------
def extract_links(body):
    links = re.findall(r'(?i)href=["\']([^"\']+)["\']', body)
    links += re.findall(r"https?://[^\s<>\"']+", body)
    seen, out = set(), []
    for link in links:
        link = clean(html.unescape(link))
        if link.startswith(("http://", "https://")) and link not in seen:
            seen.add(link)
            out.append(link)
    return out


def extract_codes(text):
    """Guess activation codes: tokens near words like code/pin/otp, plus 4-8 digit numbers."""
    found = []
    pattern = (r"(?i)(?:code|pin|otp|token|verification|activation)"
               r"\D{0,40}?\b([A-Z0-9]{4,10})\b")
    for m in re.finditer(pattern, text):
        if m.group(1) not in found and any(c.isdigit() for c in m.group(1)):
            found.append(m.group(1))
    for m in re.finditer(r"\b\d{4,8}\b", text):
        if m.group(0) not in found:
            found.append(m.group(0))
    return found


def html_to_text(body):
    body = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", body)
    # keep link targets visible: <a href="URL">text</a> -> text (URL)
    body = re.sub(r'(?is)<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                  r"\2 (\1)", body)
    body = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", body)
    body = re.sub(r"<[^>]+>", "", body)
    body = html.unescape(body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


# ---------- mail actions ----------
def choose(title, options, default=1):
    """Show a numbered box and return the chosen index (0-based) or None."""
    rows = [(f"{ICON} [{i}] {label}", f"{ICON} {PURP}[{i}]{X} {label}")
            for i, label in enumerate(options, 1)]
    box(title, rows)
    raw = prompt(f"choose (ENTER = {default})")
    if not raw:
        return default - 1
    if raw.isdigit() and 1 <= int(raw) <= len(options):
        return int(raw) - 1
    err("Invalid choice.")
    return None


def action_summon():
    banner(full=False)
    if load_session():
        warn("You already have a temp email. Creating a new one replaces it.")
        warn("(Use option 8 first if you want the old one deleted from its service.)")
        if prompt("continue? [y/N]").lower() != "y":
            return
        print()
    rows = []
    for i, p in enumerate(PROVIDERS, 1):
        note = fit(p.note, WIDTH - 10)
        rows.append((f"{ICON} [{i}] {p.name}", f"{ICON} {PURP}[{i}]{X} {BONE}{B}{p.name}{X}"))
        rows.append((f"      {note}", f"      {DIM}{note}{X}"))
    box("STEP 1 // PICK A MAIL SERVICE", rows)
    raw = prompt("service # (ENTER = 1)")
    idx = 0 if not raw else (int(raw) - 1 if raw.isdigit() else -1)
    if not 0 <= idx < len(PROVIDERS):
        err("Invalid choice.")
        return
    prov = PROVIDERS[idx]

    domain = None
    if prov.domains:
        print()
        d_idx = choose("STEP 2 // PICK A DOMAIN (the part after @)", prov.domains)
        if d_idx is None:
            return
        domain = prov.domains[d_idx]
    handle = None
    if prov.custom_handle:
        print()
        handle = clean_handle(prompt("STEP 3 // name for your address (ENTER = random)")) or None
    try:
        spinner("creating your temp email")
        st = prov.create(handle, domain)
    except (ApiError, KeyError) as exc:
        err(f"Could not create the temp email: {fit(exc, 60)}")
        warn("The service may be down or rate-limiting. Try another mail service.")
        return
    save_session({"provider": prov.key, **st})
    ok("Your temp email is ready.\n")
    box("YOUR NEW TEMP EMAIL", [
        (f"Service : {prov.name}", f"{DIM}Service :{X} {BONE}{prov.name}{X}"),
        (st["address"], f"{GOLD}{B}{st['address']}{X}"),
    ])
    warn("Not private. Anyone who learns the address can read it.")
    warn("Delete it with option 8 when you are done.")
    if prompt("open your inbox now? [Y/n]").lower() != "n":
        if mailbox_view(load_session(), prov):
            ok("Temp email deleted. Session cleared.")


def action_show():
    banner(full=False)
    session, prov = current()
    if session:
        box("YOUR TEMP EMAIL", [
            (f"Service : {prov.name}", f"{DIM}Service :{X} {BONE}{prov.name}{X}"),
            (session["address"], f"{GOLD}{B}{session['address']}{X}"),
        ])


def print_inbox(session, messages):
    print(f"{PURP}EMAIL:{X} {GOLD}{fit(session['address'], WIDTH - 30)}{X}   "
          f"{PURP}MESSAGES:{X} {GOLD}{len(messages)}{X}\n")
    if not messages:
        info("Inbox is empty. Nothing has arrived yet.")
        return
    subj_w = WIDTH - 40
    print(f"{DIM}{'#':<4}{'TIME':<12}{'FROM':<22}  SUBJECT{X}")
    print(DPURP + HLINE * WIDTH + X)
    for n, m in enumerate(messages, 1):
        mark = f"{EMBER}*{X}" if not m["seen"] else " "
        date = m["date"][5:16] if len(m["date"]) >= 16 else m["date"]
        print(f"{PURP}{n:<4}{X}{pad_to(fit(date, 11), 12)}{fitpad(m['from'], 21)} "
              f"{mark} {fit(m['subject'], subj_w)}")
    print(f"\n{DIM}(* = unread){X}")


def action_inbox():
    banner(full=False)
    session, prov = current()
    if not session:
        return
    try:
        spinner("checking your inbox")
        print_inbox(session, prov.list_messages(session))
    except ApiError as exc:
        err(f"Failed: {fit(exc, 60)}")


def pick_message(session, prov, label):
    messages = prov.list_messages(session)
    print_inbox(session, messages)
    if not messages:
        return None
    raw = prompt(f"{label} (ENTER = cancel)")
    if not raw:
        return None
    if not raw.isdigit() or not 1 <= int(raw) <= len(messages):
        err("Invalid selection.")
        return None
    return messages[int(raw) - 1]["id"]


def action_read():
    banner(full=False)
    session, prov = current()
    if not session:
        return
    try:
        mid = pick_message(session, prov, "open message #")
        if not mid:
            return
        spinner("opening message")
        m = prov.get_message(session, mid)
    except ApiError as exc:
        err(f"Failed: {fit(exc, 60)}")
        return
    banner(full=False)
    print(f"{PURP}FROM   :{X} {fit(m['from'], WIDTH - 10)}")
    print(f"{PURP}SUBJECT:{X} {fit(m['subject'], WIDTH - 10)}")
    print(f"{PURP}DATE   :{X} {m['date']}")
    print(DPURP + HLINE * WIDTH + X)
    lines, codes, links = message_lines(m, WIDTH - 2)
    for text, color in lines:
        print(f"{color}{text}{X}")
    info("Tip: option 2 (Mailbox) scrolls long messages and copies codes for you.")


def action_raw():
    banner(full=False)
    session, prov = current()
    if not session:
        return
    try:
        mid = pick_message(session, prov, "show raw source of message #")
        if mid:
            m = prov.get_message(session, mid)
            print(DPURP + HLINE * WIDTH + X)
            print(clean(m["body"], keep_nl=True))
    except ApiError as exc:
        err(f"Failed: {fit(exc, 60)}")


def action_watch():
    banner(full=False)
    session, prov = current()
    if not session:
        return
    info(f"Watching {GOLD}{fit(session['address'], WIDTH - 40)}{X} for new mail (Ctrl+C to stop)")
    seen = set()
    try:
        while True:
            try:
                for m in prov.list_messages(session):
                    if m["id"] not in seen:
                        seen.add(m["id"])
                        print(f"{CRIM}{B}[NEW MAIL]{X} {m['date']} {fit(m['from'], 24)} "
                              f":: {GOLD}{fit(m['subject'], WIDTH - 60)}{X}")
            except ApiError as exc:
                err(f"Check failed: {fit(exc, 60)}")
            time.sleep(8)
    except KeyboardInterrupt:
        print()
        info("Stopped watching.")


def action_burn():
    banner(full=False)
    session, prov = current()
    if not session:
        return
    if prompt(f"{CRIM}delete {fit(session['address'], 40)}? [y/N]{X}").lower() != "y":
        return
    spinner("deleting")
    prov.burn(session)
    SESSION_FILE.unlink(missing_ok=True)
    ok("Temp email deleted. Session cleared.")


# ---------- interactive mailbox (TUI) ----------
REFRESH_SECONDS = 10


@contextlib.contextmanager
def keyboard():
    """Single-key mode for the whole TUI session (no echo, no per-key toggling)."""
    if os.name == "nt":
        import msvcrt
        try:
            yield
        finally:
            while msvcrt.kbhit():
                msvcrt.getwch()
        return
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        yield
    finally:
        termios.tcflush(fd, termios.TCIFLUSH)
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def getkey(timeout=None):
    """Read one keypress: 'up', 'enter', 'q', ... or None if the timeout passes."""
    if os.name == "nt":
        import msvcrt
        end = time.time() + timeout if timeout else None
        while True:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\x00", "\xe0"):
                    code = msvcrt.getwch()
                    return {"H": "up", "P": "down", "K": "left", "M": "right",
                            "G": "home", "O": "end", "I": "pgup", "Q": "pgdn"}.get(code, "")
                if ch == "\r":
                    return "enter"
                if ch == "\x1b":
                    return "esc"
                if ch == "\x03":
                    raise KeyboardInterrupt
                return ch
            if end is not None and time.time() >= end:
                return None
            time.sleep(0.03)
    import select
    fd = sys.stdin.fileno()
    if not select.select([fd], [], [], timeout)[0]:
        return None
    ch = os.read(fd, 1).decode("utf-8", "ignore")
    if ch == "\x1b":
        seq = ""
        while select.select([fd], [], [], 0.03)[0] and len(seq) < 4:
            seq += os.read(fd, 1).decode("utf-8", "ignore")
        return {"[A": "up", "[B": "down", "[C": "right", "[D": "left",
                "[5~": "pgup", "[6~": "pgdn", "[H": "home", "[F": "end",
                "[1~": "home", "[4~": "end"}.get(seq, "esc" if not seq else "")
    if ch in ("\r", "\n"):
        return "enter"
    if ch == "\x03":
        raise KeyboardInterrupt
    return ch


def copy_to_clipboard(text):
    cmds = [["clip"]] if os.name == "nt" else \
        [["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"],
         ["xsel", "--clipboard", "--input"]]
    for cmd in cmds:
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text.encode("utf-8"), check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def render(draw, clear_first=False):
    """Draw one whole frame in a single write. Never taller than the terminal,
    every line is cleared to its end, and there is no trailing newline, so the
    screen can never scroll or leave stale text behind."""
    refresh_layout()
    _, rows = term_size()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        draw()
    lines = buf.getvalue().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    lines = lines[:max(1, rows - 1)] or [""]
    out = ("\033[2J" if clear_first else "") + "\033[H"
    out += "".join(line + "\033[K\n" for line in lines[:-1]) + lines[-1] + "\033[K\033[J"
    sys.stdout.write(out)
    sys.stdout.flush()


def inbox_row(n, m, selected, fresh, cols):
    flag = "*" if (fresh or not m["seen"]) else " "
    date = m["date"][5:16] if len(m["date"]) >= 16 else m["date"]
    line = (f"{'>' if selected else ' '}{flag}{n:>3} {pad_to(fit(date, 11), 11)} "
            f"{fitpad(m['from'], 18)} {fitpad(m['subject'], cols - 37)}")
    if selected:
        return line, f"\033[7m{PURP}{line}{X}"
    return line, f"{EMBER if (fresh or not m['seen']) else BONE}{line}{X}"


def mailbox_frame(session, prov, messages, cursor, top, visible, status, fresh):
    cols = WIDTH - 4
    addr, st = fit(session["address"], cols - 10), fit(status, cols - 10)
    box("MAILBOX", [
        (f"Service : {prov.name}", f"{DIM}Service :{X} {BONE}{prov.name}{X}"),
        (f"Email   : {addr}", f"{DIM}Email   :{X} {GOLD}{B}{addr}{X}"),
        (f"Status  : {st}", f"{DIM}Status  : {st}{X}"),
    ])
    head = f"{'':>2}{'#':>3} {'DATE':<11} {'FROM':<18} SUBJECT".ljust(cols)
    rows = [(head, f"{DIM}{head}{X}")]
    if not messages:
        for text in ("", "No messages yet. Waiting for mail...",
                     fit("Use the email above to sign up somewhere. This screen updates itself.", cols)):
            rows.append((text, f"{DIM}{text}{X}"))
    for i in range(top, min(len(messages), top + visible)):
        m = messages[i]
        rows.append(inbox_row(i + 1, m, i == cursor, m["id"] in fresh, cols))
    box(None, rows)
    keys = fit("UP/DN pick  ENTER read  R refresh  A copy email  B delete  Q back", WIDTH)
    print(f"{DIM}{keys.center(WIDTH)}{X}")


def message_lines(m, width):
    text = clean(html_to_text(m["body"]), keep_nl=True)
    codes, links = extract_codes(text), extract_links(m["body"])
    lines = []
    for para in text.split("\n"):
        for w in wrap_dw(para, width):
            lines.append((w, BONE))
    if codes:
        lines += [("", ""), (f"{ICON} POSSIBLE CODES {ICON}", EMBER + B)]
        lines += [("   " + fit(c, width - 3), GOLD + B) for c in codes]
    if links:
        lines += [("", ""), (f"{ICON} LINKS {ICON}", EMBER + B)]
        for link in links:
            lines += [("   " + w, PURP) for w in wrap_dw(link, width - 3)]
    return lines, codes, links


def message_view(m):
    pos, status, size = 0, "", None
    lines, codes, links = [], [], []
    dirty = wipe = True
    view = 5
    while True:
        if term_size() != size:
            size = term_size()
            refresh_layout()
            lines, codes, links = message_lines(m, WIDTH - 4)
            dirty = wipe = True
        if dirty:
            view = max(3, size[1] - 9)
            pos = max(0, min(pos, max(0, len(lines) - view)))

            def draw():
                print(f"{PURP}FROM   :{X} {fit(m['from'], WIDTH - 10)}")
                print(f"{PURP}SUBJECT:{X} {fit(m['subject'], WIDTH - 10)}")
                print(f"{PURP}DATE   :{X} {m['date']}")
                print(DPURP + HLINE * WIDTH + X)
                window = lines[pos:pos + view]
                for text, color in window:
                    print(f"  {color}{text}{X}")
                for _ in range(view - len(window)):
                    print()
                print(DPURP + HLINE * WIDTH + X)
                keys = fit("UP/DN scroll  PGUP/PGDN page  Y copy code  L copy link  Q back", WIDTH)
                print(f"{DIM}{keys.center(WIDTH)}{X}")
                end = min(len(lines), pos + view)
                print(f"{DIM}lines {min(pos + 1, len(lines))}-{end} of {len(lines)}{X}  "
                      f"{EMBER}{status}{X}")

            render(draw, clear_first=wipe)
            dirty = wipe = False
        key = getkey(timeout=1)
        if key is None:
            continue
        dirty = True
        status = ""
        if key in ("q", "esc", "left", "b"):
            return
        if key in ("down", "j"):
            pos += 1
        elif key in ("up", "k"):
            pos -= 1
        elif key in ("pgdn", " "):
            pos += view
        elif key == "pgup":
            pos -= view
        elif key == "home":
            pos = 0
        elif key == "end":
            pos = len(lines)
        elif key == "y":
            if not codes:
                status = "no code detected in this message"
            else:
                status = (f"copied {codes[0]}" if copy_to_clipboard(codes[0])
                          else "no clipboard tool found")
        elif key == "l":
            if not links:
                status = "no links in this message"
            else:
                status = ("copied first link" if copy_to_clipboard(links[0])
                          else "no clipboard tool found")


def mailbox_view(session, prov):
    """Full-screen live inbox. Returns True if the user deleted the temp email."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        err("The interactive inbox needs a real terminal window.")
        if os.name == "nt":
            info("Use Windows Terminal, PowerShell or cmd. In Git Bash run: winpty python dreadmail.py")
        return False
    messages, cursor, top = [], 0, 0
    fresh, known = set(), None
    status, last_sync, size = "loading...", 0.0, None
    refresh = dirty = wipe = True
    visible = 5
    burned = False
    sys.stdout.write("\033[?1049h\033[?25l")  # alternate screen + hide cursor
    sys.stdout.flush()
    try:
        with keyboard():
            while True:
                if refresh or time.time() - last_sync >= REFRESH_SECONDS:
                    try:
                        latest = prov.list_messages(session)
                        ids = {m["id"] for m in latest}
                        if known is not None:
                            fresh |= ids - known
                        known, messages = ids, latest
                        status = (f"synced {datetime.now():%H:%M:%S} - {len(messages)} "
                                  f"message(s) - auto-refresh {REFRESH_SECONDS}s")
                    except ApiError as exc:
                        status = f"sync failed: {exc}"
                    last_sync, refresh, dirty = time.time(), False, True
                if term_size() != size:
                    size = term_size()
                    dirty = wipe = True
                if dirty:
                    visible = max(3, size[1] - 12)
                    cursor = max(0, min(cursor, len(messages) - 1)) if messages else 0
                    top = max(0, min(top, max(0, len(messages) - visible)))
                    if cursor < top:
                        top = cursor
                    elif cursor >= top + visible:
                        top = cursor - visible + 1
                    render(lambda: mailbox_frame(session, prov, messages, cursor, top,
                                                 visible, status, fresh), clear_first=wipe)
                    dirty = wipe = False
                key = getkey(timeout=1)
                if key is None:
                    continue
                dirty = True
                if key in ("q", "esc", "left"):
                    break
                elif key in ("down", "j"):
                    cursor += 1
                elif key in ("up", "k"):
                    cursor -= 1
                elif key == "pgdn":
                    cursor += visible
                elif key == "pgup":
                    cursor -= visible
                elif key == "home":
                    cursor = 0
                elif key == "end":
                    cursor = len(messages) - 1
                elif key == "r":
                    refresh = True
                    status = "refreshing..."
                elif key == "a":
                    status = ("email address copied to clipboard"
                              if copy_to_clipboard(session["address"])
                              else "no clipboard tool found")
                elif key in ("enter", "right", "o") and messages:
                    m = messages[cursor]
                    try:
                        full = prov.get_message(session, m["id"])
                    except ApiError as exc:
                        status = f"could not open: {exc}"
                        continue
                    fresh.discard(m["id"])
                    m["seen"] = True
                    message_view(full)
                    wipe = True
                elif key == "b":
                    status = "Delete this temp email? Press Y to confirm, any other key cancels"
                    render(lambda: mailbox_frame(session, prov, messages, cursor, top,
                                                 visible, status, fresh))
                    if getkey() == "y":
                        prov.burn(session)
                        SESSION_FILE.unlink(missing_ok=True)
                        burned = True
                        break
                    status = "delete cancelled"
    finally:
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()
    return burned


def action_mailbox():
    session, prov = current()
    if session:
        return mailbox_view(session, prov)
    return False


def quick_summon():
    """Summon the first portal that works. Used by --quick and first-run."""
    for prov in PROVIDERS:
        try:
            spinner(f"creating email via {prov.name}")
            st = prov.create(None, prov.domains[0] if prov.domains else None)
        except (ApiError, KeyError):
            warn(f"{prov.name} did not answer, trying the next service")
            continue
        save_session({"provider": prov.key, **st})
        ok(f"Your temp email: {GOLD}{B}{st['address']}{X}  ({prov.name})")
        return True
    err("Every mail service failed. Check your connection and try again.")
    return False


def doctor():
    ok(f"Python {sys.version.split()[0]}")
    if sys.version_info < (3, 8):
        err("Python 3.8 or newer is required.")
    print(f"{PURP}Mail services{X} (creates and deletes a throwaway mailbox on each):")
    for prov in PROVIDERS:
        try:
            st = prov.create(None, prov.domains[0] if prov.domains else None)
            prov.burn(st)
            ok(f"{prov.name}")
        except (ApiError, KeyError) as exc:
            err(f"{prov.name}: {exc}")
    print(f"\n{PURP}VPN clients{X} (optional):")
    for v in VPNS:
        if v["bin"] is None:
            continue
        if shutil.which(v["bin"]):
            ok(f"{v['name']}")
        else:
            info(f"{v['name']}: not installed - {v['url']}")
    print(f"\n{PURP}Terminal{X}: UTF-8 skulls need a modern font. If art looks crooked, run with --safe.")
    print(f"Clipboard: {'available' if any(shutil.which(c) for c in ('clip','pbcopy','wl-copy','xclip','xsel')) else 'no tool found (install xclip or wl-clipboard to copy codes)'}")


# ---------- VPN gate ----------
def priv(cmd):
    """Prefix sudo on Unix when not already root."""
    if os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0):
        return cmd
    return ["sudo"] + cmd


VPNS = [
    {"key": "wireguard", "name": "WireGuard (open source)", "bin": "wg-quick",
     "config": True, "root": True,
     "up": ["wg-quick", "up", "{cfg}"], "down": ["wg-quick", "down", "{cfg}"],
     "status": ["wg", "show"], "url": "wireguard.com/install"},
    {"key": "openvpn", "name": "OpenVPN (open source)", "bin": "openvpn",
     "config": True, "root": True,
     "up": ["openvpn", "--config", "{cfg}", "--daemon", "--writepid", str(OPENVPN_PID)],
     "down": None, "status": None, "url": "openvpn.net/community"},
    {"key": "mullvad", "name": "Mullvad VPN", "bin": "mullvad",
     "up": ["mullvad", "connect"], "down": ["mullvad", "disconnect"],
     "status": ["mullvad", "status"], "url": "mullvad.net/download"},
    {"key": "proton", "name": "Proton VPN", "bin": "protonvpn-cli",
     "up": ["protonvpn-cli", "connect", "--fastest"],
     "down": ["protonvpn-cli", "disconnect"],
     "status": ["protonvpn-cli", "status"], "url": "protonvpn.com/download-linux"},
    {"key": "nord", "name": "NordVPN", "bin": "nordvpn",
     "up": ["nordvpn", "connect"], "down": ["nordvpn", "disconnect"],
     "status": ["nordvpn", "status"], "url": "nordvpn.com/download/linux"},
    {"key": "express", "name": "ExpressVPN", "bin": "expressvpn",
     "up": ["expressvpn", "connect"], "down": ["expressvpn", "disconnect"],
     "status": ["expressvpn", "status"], "url": "expressvpn.com/vpn-software/vpn-linux"},
    {"key": "pia", "name": "Private Internet Access", "bin": "piactl",
     "up": ["piactl", "connect"], "down": ["piactl", "disconnect"],
     "status": ["piactl", "get", "connectionstate"], "url": "privateinternetaccess.com/download"},
    {"key": "windscribe", "name": "Windscribe", "bin": "windscribe-cli",
     "up": ["windscribe-cli", "connect"], "down": ["windscribe-cli", "disconnect"],
     "status": ["windscribe-cli", "status"], "url": "windscribe.com/guides/linux"},
    {"key": "custom", "name": "Custom (your own commands)", "bin": None,
     "up": None, "down": None, "status": None, "url": ""},
]


def run_cmd(cmd):
    print(f"{DIM}$ {' '.join(cmd)}{X}")
    try:
        subprocess.run(cmd, check=False)
    except FileNotFoundError:
        err(f"Command not found: {cmd[0]}")
    except KeyboardInterrupt:
        warn("Interrupted.")


def public_ip():
    try:
        d = http("GET", "https://api.ipify.org?format=json")
        return d["ip"] if isinstance(d, dict) else str(d)
    except (ApiError, KeyError) as exc:
        return f"unknown ({exc})"


def load_vpn_state():
    try:
        return json.loads(VPN_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def fill(cmd, cfg):
    return [part.replace("{cfg}", cfg or "") for part in cmd]


def vpn_connect(vpn, state):
    cfg = state.get("cfg")
    if vpn.get("config"):
        cfg = os.path.expanduser(prompt("path to your .conf / .ovpn file"))
        if not cfg or not Path(cfg).is_file():
            err("Config file not found.")
            return
    if vpn["key"] == "custom":
        state["custom_up"] = prompt("connect command")
        state["custom_down"] = prompt("disconnect command")
        state["custom_status"] = prompt("status command (optional)")
        if not state["custom_up"]:
            return
        cmd = shlex.split(state["custom_up"])
    else:
        cmd = fill(vpn["up"], cfg)
        if vpn.get("root"):
            cmd = priv(cmd)
    run_cmd(cmd)
    state.update({"vpn": vpn["key"], "cfg": cfg})
    VPN_FILE.write_text(json.dumps(state))
    ok("Command sent. Check status / public IP to confirm the tunnel is up.")


def vpn_disconnect(vpn, state):
    if vpn["key"] == "custom":
        if not state.get("custom_down"):
            err("No disconnect command stored. Connect through 'Custom' first.")
            return
        run_cmd(shlex.split(state["custom_down"]))
    elif vpn["key"] == "openvpn":
        try:
            pid = OPENVPN_PID.read_text().strip()
        except OSError:
            err("No OpenVPN process recorded by dreadmail.")
            return
        run_cmd(priv(["kill", pid]))
    else:
        cmd = fill(vpn["down"], state.get("cfg"))
        if vpn.get("root"):
            cmd = priv(cmd)
        run_cmd(cmd)
    ok("Disconnect command sent.")


def vpn_status(vpn, state):
    if vpn["key"] == "custom":
        if state.get("custom_status"):
            run_cmd(shlex.split(state["custom_status"]))
        else:
            info("No status command stored.")
    elif vpn.get("status"):
        cmd = fill(vpn["status"], state.get("cfg"))
        run_cmd(priv(cmd) if vpn.get("root") else cmd)
    else:
        info("This client has no status command. Use 'Check public IP'.")


def action_vpn():
    banner(full=False)
    rows = []
    for i, v in enumerate(VPNS, 1):
        if v["bin"] is None:
            tag, tcol = "", ""
        elif shutil.which(v["bin"]):
            tag, tcol = " [installed]", f" {GOLD}[installed]{X}"
        else:
            tag, tcol = " [not found]", f" {DIM}[not found]{X}"
        rows.append((f"{ICON} [{i}] {v['name']}{tag}",
                     f"{ICON} {PURP}[{i}]{X} {v['name']}{tcol}"))
    box("SHADOW GATE // CONNECT A VPN", rows)
    print(f"{DIM}Wraps the official VPN client already on your machine. It does not")
    print(f"include a VPN or handle your login. Install your provider's CLI first.{X}\n")
    raw = prompt("VPN # (ENTER = back)")
    if not raw.isdigit() or not 1 <= int(raw) <= len(VPNS):
        return
    vpn = VPNS[int(raw) - 1]
    if vpn["bin"] and not shutil.which(vpn["bin"]):
        err(f"'{vpn['bin']}' is not installed.")
        if vpn["url"]:
            info(f"Get it at {vpn['url']}")
        return
    state = load_vpn_state()
    while True:
        print()
        box(vpn["name"].upper(), [
            (f"{ICON} [1] Connect", f"{ICON} {PURP}[1]{X} Connect"),
            (f"{ICON} [2] Disconnect", f"{ICON} {PURP}[2]{X} Disconnect"),
            (f"{ICON} [3] Status", f"{ICON} {PURP}[3]{X} Status"),
            (f"{ICON} [4] Check public IP", f"{ICON} {PURP}[4]{X} Check public IP"),
            (f"{ICON} [0] Back", f"{ICON} {CRIM}[0]{X} Back"),
        ])
        choice = prompt("choose")
        if choice == "1":
            vpn_connect(vpn, state)
        elif choice == "2":
            vpn_disconnect(vpn, state)
        elif choice == "3":
            vpn_status(vpn, state)
        elif choice == "4":
            spinner("checking your public IP")
            info(f"Public IP: {GOLD}{public_ip()}{X}")
        elif choice == "0":
            return
        else:
            err("Unknown command.")


# ---------- menu ----------
# (key, edgy name, plain-English description)
MENU_ITEMS = [
    ("1", "Summon", "Create a new temp email address"),
    ("2", "Mailbox", "Open your inbox (live, interactive)"),
    ("3", "Identity", "Show the temp email you are using"),
    ("4", "Scry", "Quick inbox list (not interactive)"),
    ("5", "Unseal", "Read one message in full, find codes"),
    ("6", "Raw Runes", "Show a message's raw source / HTML"),
    ("7", "Watch", "Alert me when new mail arrives"),
    ("8", "Banish", "Delete your temp email (burn it)"),
    ("9", "Shadow Gate", "Connect a VPN to hide your IP"),
    ("0", "Depart", "Exit DREADMAIL"),
]


def show_menu():
    _, rows_avail = term_size()
    compact = rows_avail < 34
    session = load_session()
    prov = PROVIDER_MAP.get(session.get("provider")) if session else None
    if session and prov:
        if compact:
            line = fit(f"Your temp email: {session['address']}  ({prov.name})", WIDTH)
            print(f"{GOLD}{B}{line}{X}")
        else:
            box("YOUR CURRENT TEMP EMAIL", [
                (f"Service : {prov.name}", f"{DIM}Service :{X} {BONE}{prov.name}{X}"),
                (session["address"], f"{GOLD}{B}{session['address']}{X}"),
            ])
    else:
        msg = "No temp email yet. Press 1 to create one."
        if compact:
            print(f"{EMBER}{msg}{X}")
        else:
            box("YOUR CURRENT TEMP EMAIL", [(msg, f"{EMBER}{msg}{X}")])
    if not compact:
        print()
    tight = rows_avail < 24
    rows = []
    if not tight:
        hint = fit("Type a number and press ENTER. New here? Press 1, then 2.", WIDTH - 4)
        rows.append((hint, f"{DIM}{hint}{X}"))
    for key, name, desc in MENU_ITEMS:
        color = CRIM if key == "0" else PURP
        desc = fit(desc, WIDTH - 22)
        plain = f"{ICON} [{key}] {name:<12}{desc}"
        rows.append((plain, f"{ICON} {color}[{key}]{X} {color}{B}{name:<12}{X}{BONE}{desc}{X}"))
    box("MAIN MENU // THE CRYPT", rows)
    if not tight:
        note = fit("For educational purposes only. See DISCLAIMER.md.", WIDTH)
        print(f"{DIM}{note.center(WIDTH)}{X}")


def cli():
    try:
        main()
    except KeyboardInterrupt:
        sys.stdout.write("\033[?25h\033[?1049l")
        print(f"\n{CRIM}[!] Interrupted.{X}")


def main():
    if DOCTOR:
        doctor()
        return
    clear()
    if not NO_INTRO:
        rune_rain()
        banner()
        glitch(f"{ICON} THE VEIL PARTS {ICON}")
        boot_sequence()
        time.sleep(0.4)
    actions = {
        "1": action_summon, "2": action_mailbox, "3": action_show,
        "4": action_inbox, "5": action_read, "6": action_raw,
        "7": action_watch, "8": action_burn, "9": action_vpn,
    }
    if not load_session():
        banner(full=False)
        if QUICK or prompt("You don't have a temp email yet. Create one now? [Y/n]").lower() != "n":
            print()
            if quick_summon():
                time.sleep(1.2)
                if action_mailbox():
                    ok("Temp email deleted. Session cleared.")
                    pause()
    elif QUICK:
        if action_mailbox():
            ok("Temp email deleted. Session cleared.")
            pause()
    while True:
        banner()
        show_menu()
        try:
            choice = input(f"\n{CRIM}{B}reaper{X}{DIM}@{X}{PURP}{B}dreadmail{X}{DIM}:~#{X} ").strip()
        except (EOFError, KeyboardInterrupt):
            choice = "0"
        if choice == "0":
            print()
            glitch(f"{ICON} THE VEIL CLOSES. LEAVE NO TRACE. {ICON}", CRIM)
            break
        action = actions.get(choice)
        if not action:
            err("Unknown option. Type a number from the menu.")
            time.sleep(0.9)
            continue
        result = action()
        if choice == "2" and result:
            ok("Temp email deleted. Session cleared.")
        if choice != "2" or result:
            pause()


if __name__ == "__main__":
    cli()
