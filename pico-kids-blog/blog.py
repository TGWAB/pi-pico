# blog.py - the blog application for the Pico W kids' blog.
#
# Pure application logic: HTTP request parsing, form decoding, the tiny
# markup, HTML escaping, the post store (/posts on flash) and every page.
# It never touches sockets, Wi-Fi or the LED; main.py does that and calls
# handle_request() + send_response(). Keeping them apart means this file can
# be tested on a computer (MicroPython Unix port or CPython).
#
# Uses only built-in modules: json, os, time, gc, binascii.
#
# LAN ONLY. There is no HTTPS on a Pico, so everything (including the editor
# password) travels in plain text on the home network. Never port-forward it.

import gc
import json
import os
import time

import binascii

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# Shown in the header. secrets.BLOG_TITLE overrides this (see secrets_template.py).
BLOG_TITLE = "My Blog"
POSTS_DIR = "/posts"          # one JSON file per post: /posts/0001.json
INDEX_FILE = "/posts/index.json"   # small list of titles/status, rebuilt if lost
TMP_FILE = "/posts/_tmp.json"      # scratch file for safe (atomic) saves
SETTINGS_FILE = "/settings.json"   # blog settings, e.g. {"theme": "ocean"}
SETTINGS_TMP = "/settings.tmp"     # scratch file for safe (atomic) settings saves

MAX_POST_BYTES = 8 * 1024     # title + body, UTF-8 bytes
MAX_TITLE_CHARS = 120
MAX_POSTS = 50                # total posts (drafts + published)
MAX_BODY_BYTES = 28 * 1024    # biggest form POST accepted (8 KB of text can
                              # become ~24 KB when URL-encoded)
MAX_HEAD_BYTES = 4 * 1024     # biggest request line + headers accepted

CHUNK = 512                   # bytes per socket write
EDITOR_USER_HINT = "editor"   # any user name works; only the password matters

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def html_escape(s):
    """Escape text for HTML element content and quoted attributes."""
    if not isinstance(s, str):
        s = str(s)
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;").replace("'", "&#39;"))


def utf8_len(s):
    return len(s.encode("utf-8"))


def const_eq(a, b):
    """Compare two byte strings without an early exit on the first difference."""
    diff = len(a) ^ len(b)
    for i in range(min(len(a), len(b))):
        diff |= a[i] ^ b[i]
    return diff == 0


def human_bytes(n):
    if n is None:
        return "unknown"
    if n >= 1024 * 1024:
        return "{:.1f} MB".format(n / (1024 * 1024))
    if n >= 1024:
        return "{:.1f} KB".format(n / 1024)
    return "{} B".format(n)


def flash_free_bytes(path="/"):
    try:
        st = os.statvfs(path)
        # (f_bsize, f_frsize, f_blocks, f_bfree, f_bavail, ...)
        return st[1] * st[4]
    except Exception:
        return None


def _exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# Dates: stored as UTC seconds; shown in US Eastern time (with DST)
# ---------------------------------------------------------------------------

def _first_weekday(y, m):
    """Weekday of y-m-01, Monday=0 (Sakamoto's method)."""
    t = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)
    yy = y - (1 if m < 3 else 0)
    w = (yy + yy // 4 - yy // 100 + yy // 400 + t[m - 1] + 1) % 7  # 0=Sunday
    return (w + 6) % 7


def _days_from_civil(y, m, d):
    """Days since 1970-01-01 for a Gregorian date."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def eastern_offset_s(ts):
    """UTC offset for US Eastern at UTC timestamp ts: -4 h (EDT) or -5 h (EST).

    DST: second Sunday in March 02:00 local (= 07:00 UTC) until the first
    Sunday in November 02:00 local (= 06:00 UTC). US rule since 2007.
    """
    year = time.gmtime(ts)[0]
    mar1 = _first_weekday(year, 3)            # Monday=0 ... Sunday=6
    second_sun_mar = 1 + (6 - mar1) % 7 + 7
    nov1 = _first_weekday(year, 11)
    first_sun_nov = 1 + (6 - nov1) % 7
    start = (_days_from_civil(year, 3, second_sun_mar) * 86400) + 7 * 3600
    end = (_days_from_civil(year, 11, first_sun_nov) * 86400) + 6 * 3600
    return -4 * 3600 if start <= ts < end else -5 * 3600


def clock_is_set():
    """True if the Pico's clock has a believable year (NTP worked)."""
    try:
        return time.gmtime(time.time())[0] >= 2024
    except Exception:
        return False


def now_stamp():
    """UTC seconds if the clock is set, else 0 (= unknown)."""
    return int(time.time()) if clock_is_set() else 0


def format_date(ts):
    if not ts:
        return ""
    try:
        t = time.gmtime(ts + eastern_offset_s(ts))
        if t[0] < 2024:
            return ""
        hour = t[3] % 12
        if hour == 0:
            hour = 12
        ampm = "AM" if t[3] < 12 else "PM"
        return "{} {}, {} {:d}:{:02d} {}".format(
            _MONTHS[t[1] - 1], t[2], t[0], hour, t[4], ampm)
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# URL / form decoding (application/x-www-form-urlencoded)
# ---------------------------------------------------------------------------

def _is_ascii(b):
    for c in b:
        if c > 127:
            return False
    return True


def _hexval(c):
    if 48 <= c <= 57:
        return c - 48
    if 97 <= c <= 102:
        return c - 87
    if 65 <= c <= 70:
        return c - 55
    return -1


def url_decode(data, plus_is_space=True):
    """Percent-decode bytes (or str) into a UTF-8 string.

    '+' becomes a space in form bodies and query strings. Invalid %XX stays
    as-is; invalid UTF-8 becomes U+FFFD.
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        c = data[i]
        if c == 0x2B and plus_is_space:          # '+'
            out.append(0x20)
            i += 1
        elif c == 0x25 and i + 2 < n:            # '%'
            hi = _hexval(data[i + 1])
            lo = _hexval(data[i + 2])
            if hi >= 0 and lo >= 0:
                out.append((hi << 4) | lo)
                i += 3
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    try:
        return bytes(out).decode("utf-8")
    except UnicodeError:
        return bytes(out).decode("utf-8", "replace")


def parse_urlencoded(data):
    """b'a=1&b=x+y' -> {'a': '1', 'b': 'x y'} (last value wins)."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    result = {}
    if not data:
        return result
    for pair in data.split(b"&"):
        if not pair:
            continue
        if b"=" in pair:
            k, v = pair.split(b"=", 1)
        else:
            k, v = pair, b""
        result[url_decode(k)] = url_decode(v)
    return result


def split_path_query(target):
    if "?" in target:
        path, query = target.split("?", 1)
    else:
        path, query = target, ""
    return path, query


# ---------------------------------------------------------------------------
# HTTP request parsing
# ---------------------------------------------------------------------------

class Request:
    def __init__(self, method, target, version, headers, body):
        self.method = method
        self.target = target
        self.version = version
        self.headers = headers      # lower-case names -> str
        self.body = body            # bytes
        self.path, self.query = split_path_query(target)

    def form(self):
        ctype = self.headers.get("content-type", "")
        if ctype and not ctype.startswith("application/x-www-form-urlencoded"):
            return None
        return parse_urlencoded(self.body)


# parse_request() results
NEED_MORE = 0
COMPLETE = 1
BAD = 2


def parse_request(buf):
    """Look at the bytes received so far.

    Returns (NEED_MORE, None, None), (COMPLETE, Request, None) or
    (BAD, None, (status, reason)).
    """
    head_end = buf.find(b"\r\n\r\n")
    sep_len = 4
    if head_end < 0:
        head_end = buf.find(b"\n\n")   # tolerate bare LF line endings
        sep_len = 2
    if head_end < 0:
        if len(buf) > MAX_HEAD_BYTES:
            return BAD, None, (431, "Request Header Fields Too Large")
        return NEED_MORE, None, None
    if head_end > MAX_HEAD_BYTES:
        return BAD, None, (431, "Request Header Fields Too Large")

    head = bytes(buf[:head_end]).replace(b"\r\n", b"\n")
    lines = head.split(b"\n")
    parts = lines[0].split(b" ")
    if len(parts) != 3 or not parts[2].startswith(b"HTTP/"):
        return BAD, None, (400, "Bad Request")
    for piece in parts:
        if not _is_ascii(piece):
            return BAD, None, (400, "Bad Request")
    method = parts[0].decode().upper()
    target = parts[1].decode()
    version = parts[2].decode()

    # Absolute-form target (some proxies): GET http://host/path HTTP/1.1
    if target.startswith("http://") or target.startswith("https://"):
        rest = target.split("://", 1)[1]
        slash = rest.find("/")
        target = rest[slash:] if slash >= 0 else "/"

    headers = {}
    for line in lines[1:]:
        if not line:
            continue
        if b":" not in line:
            return BAD, None, (400, "Bad Request")
        k, v = line.split(b":", 1)
        if not _is_ascii(k):
            return BAD, None, (400, "Bad Request")
        headers[k.decode().strip().lower()] = v.decode("utf-8", "replace").strip()

    if "transfer-encoding" in headers:
        return BAD, None, (501, "Not Implemented")

    clen = 0
    if "content-length" in headers:
        try:
            clen = int(headers["content-length"])
        except ValueError:
            return BAD, None, (400, "Bad Request")
        if clen < 0:
            return BAD, None, (400, "Bad Request")
    if clen > MAX_BODY_BYTES:
        return BAD, None, (413, "Content Too Large")

    body_start = head_end + sep_len
    have = len(buf) - body_start
    if have < clen:
        return NEED_MORE, None, None
    body = bytes(buf[body_start:body_start + clen])
    return COMPLETE, Request(method, target, version, headers, body), None


# ---------------------------------------------------------------------------
# Tiny markup -> HTML
#   blank line      new paragraph
#   single newline  line break (<br>)
#   # heading       <h2>   (## = h3, ### = h4)
#   *bold*          <strong>
#   [text](https://example.com)   link (http/https only)
# Everything is HTML-escaped first, so raw HTML in a post is shown as text.
# ---------------------------------------------------------------------------

def _safe_link(url):
    u = url.strip()
    low = u.lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        return False
    for bad in ('"', "'", "<", ">", " ", "\t", "\\"):
        if bad in u:
            return False
    # after escaping, a quote is &quot; / &#39;
    if "&quot;" in low or "&#39;" in low or "&lt;" in low or "&gt;" in low:
        return False
    return len(u) > 8


def render_inline(escaped):
    """Apply *bold* and [text](url) to already-escaped text."""
    out = []
    i = 0
    n = len(escaped)
    plain_start = 0
    while i < n:
        ch = escaped[i]
        if ch == "[":
            close = escaped.find("]", i + 1)
            if close > i + 1 and close + 1 < n and escaped[close + 1] == "(":
                end = escaped.find(")", close + 2)
                if end > close + 2:
                    label = escaped[i + 1:close]
                    url = escaped[close + 2:end]
                    if "[" not in label and _safe_link(url):
                        out.append(escaped[plain_start:i])
                        out.append('<a href="' + url.strip()
                                   + '" rel="noopener noreferrer">')
                        out.append(_render_bold(label))
                        out.append("</a>")
                        i = end + 1
                        plain_start = i
                        continue
        if ch == "*":
            close = escaped.find("*", i + 1)
            if close > i + 1:
                inner = escaped[i + 1:close]
                if inner.strip() == inner:   # "* not bold *" stays literal
                    out.append(escaped[plain_start:i])
                    out.append("<strong>" + inner + "</strong>")
                    i = close + 1
                    plain_start = i
                    continue
        i += 1
    out.append(escaped[plain_start:])
    return "".join(out)


def _render_bold(escaped):
    out = []
    i = 0
    n = len(escaped)
    while i < n:
        if escaped[i] == "*":
            close = escaped.find("*", i + 1)
            if close > i + 1:
                inner = escaped[i + 1:close]
                if inner.strip() == inner:
                    out.append("<strong>" + inner + "</strong>")
                    i = close + 1
                    continue
        out.append(escaped[i])
        i += 1
    return "".join(out)


def _heading_level(line):
    level = 0
    while level < len(line) and line[level] == "#":
        level += 1
    if 1 <= level <= 6 and level < len(line) and line[level] == " ":
        return level, line[level + 1:].strip()
    return 0, line


def iter_markup(text):
    """Yield HTML pieces for a post body."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    para = []
    for raw in text.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            if para:
                yield "<p>" + "<br>".join(para) + "</p>\n"
                para = []
            continue
        level, rest = _heading_level(line.lstrip())
        if level:
            if para:
                yield "<p>" + "<br>".join(para) + "</p>\n"
                para = []
            tag = "h{}".format(min(level + 1, 6))   # # -> h2 (page title is h1)
            yield "<{0}>{1}</{0}>\n".format(tag, render_inline(html_escape(rest)))
            continue
        para.append(render_inline(html_escape(line)))
    if para:
        yield "<p>" + "<br>".join(para) + "</p>\n"


def render_markup(text):
    return "".join(iter_markup(text))


# ---------------------------------------------------------------------------
# Post store: /posts/0001.json ... plus /posts/index.json
# ---------------------------------------------------------------------------

def _post_path(pid):
    return "{}/{:04d}.json".format(POSTS_DIR, pid)


def _read_json(path):
    f = open(path, "r")
    try:
        return json.load(f)
    finally:
        f.close()


def _write_json_atomic(path, obj):
    """Write to a temp file, then rename over the target (safe if power drops)."""
    f = open(TMP_FILE, "w")
    try:
        json.dump(obj, f)
    finally:
        f.close()
    try:
        os.rename(TMP_FILE, path)
    except OSError:
        # Filesystem that won't rename over an existing file.
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(TMP_FILE, path)


def ensure_posts_dir():
    try:
        os.mkdir(POSTS_DIR)
    except OSError:
        pass


def _post_ids_on_flash():
    ids = []
    try:
        names = os.listdir(POSTS_DIR)
    except OSError:
        return ids
    for name in names:
        # "0001.json" ... ; skips index.json and _tmp.json
        if name.endswith(".json") and len(name) > 5 and name[:-5].isdigit():
            ids.append(int(name[:-5]))
    ids.sort()
    return ids


class Store:
    def __init__(self):
        self.index = None   # {"next_id": int, "posts": [meta, ...]}

    # -- index -------------------------------------------------------------
    def load_index(self):
        if self.index is not None:
            return self.index
        ensure_posts_dir()
        idx = None
        try:
            idx = _read_json(INDEX_FILE)
            if not isinstance(idx, dict) or "posts" not in idx:
                idx = None
        except (OSError, ValueError):
            idx = None
        if idx is None or not self._index_matches_files(idx):
            idx = self.rebuild_index()
        self.index = idx
        return idx

    @staticmethod
    def _index_matches_files(idx):
        try:
            listed = sorted(m["id"] for m in idx["posts"])
        except (KeyError, TypeError):
            return False
        return listed == _post_ids_on_flash()

    def rebuild_index(self):
        posts = []
        next_id = 1
        for pid in _post_ids_on_flash():
            try:
                p = _read_json(_post_path(pid))
            except (OSError, ValueError):
                continue
            posts.append(self._meta(p))
            if pid >= next_id:
                next_id = pid + 1
        # Keep counting up past deleted posts if we saved that number.
        try:
            old = _read_json(INDEX_FILE)
            if isinstance(old, dict) and old.get("next_id", 1) > next_id:
                next_id = old["next_id"]
        except (OSError, ValueError):
            pass
        idx = {"next_id": next_id, "posts": posts}
        try:
            _write_json_atomic(INDEX_FILE, idx)
        except OSError as e:
            print("store: cannot write index:", e)
        return idx

    @staticmethod
    def _meta(p):
        return {"id": p["id"], "title": p.get("title", ""),
                "status": p.get("status", "draft"),
                "created": p.get("created", 0),
                "updated": p.get("updated", 0)}

    def _save_index(self):
        _write_json_atomic(INDEX_FILE, self.index)

    # -- queries -----------------------------------------------------------
    def list_posts(self, include_drafts=False):
        """Newest first (by id; ids always increase)."""
        idx = self.load_index()
        posts = [m for m in idx["posts"]
                 if include_drafts or m.get("status") == "published"]
        posts.sort(key=lambda m: m["id"], reverse=True)
        return posts

    def count(self):
        return len(self.load_index()["posts"])

    def get(self, pid):
        try:
            p = _read_json(_post_path(pid))
        except (OSError, ValueError):
            return None
        if not isinstance(p, dict) or p.get("id") != pid:
            return None
        return p

    # -- changes -----------------------------------------------------------
    def create(self, title, body, status):
        idx = self.load_index()
        if len(idx["posts"]) >= MAX_POSTS:
            raise StoreFull("The blog is full ({} posts). Delete an old post first."
                            .format(MAX_POSTS))
        pid = idx["next_id"]
        now = now_stamp()
        post = {"id": pid, "title": title, "body": body, "status": status,
                "created": now, "updated": now}
        _write_json_atomic(_post_path(pid), post)
        idx["next_id"] = pid + 1
        idx["posts"].append(self._meta(post))
        self._save_index()
        return pid

    def update(self, pid, title, body, status):
        post = self.get(pid)
        if post is None:
            return False
        post["title"] = title
        post["body"] = body
        post["status"] = status
        post["updated"] = now_stamp()
        _write_json_atomic(_post_path(pid), post)
        idx = self.load_index()
        for i, m in enumerate(idx["posts"]):
            if m["id"] == pid:
                idx["posts"][i] = self._meta(post)
                break
        else:
            idx["posts"].append(self._meta(post))
        self._save_index()
        return True

    def delete(self, pid):
        existed = self.get(pid) is not None
        try:
            os.remove(_post_path(pid))
        except OSError:
            pass
        idx = self.load_index()
        before = len(idx["posts"])
        idx["posts"] = [m for m in idx["posts"] if m["id"] != pid]
        if len(idx["posts"]) != before:
            self._save_index()
        return existed


class StoreFull(Exception):
    pass


STORE = Store()


# ---------------------------------------------------------------------------
# Settings (theme) stored in /settings.json
# ---------------------------------------------------------------------------

_settings_cache = None


def load_settings():
    """Read /settings.json. Missing, unreadable or corrupt -> defaults."""
    global _settings_cache
    if _settings_cache is not None:
        return _settings_cache
    data = None
    try:
        data = _read_json(SETTINGS_FILE)
    except Exception:
        data = None
    if not isinstance(data, dict):
        data = {}
    theme = data.get("theme")
    if not isinstance(theme, str) or theme_entry(theme) is None:
        theme = DEFAULT_THEME
    _settings_cache = {"theme": theme}
    return _settings_cache


def current_theme():
    return load_settings()["theme"]


def save_theme(key):
    """Save the theme choice. Returns True if saved."""
    global _settings_cache
    if theme_entry(key) is None:
        return False
    settings = dict(load_settings())
    settings["theme"] = key
    f = open(SETTINGS_TMP, "w")
    try:
        json.dump(settings, f)
    finally:
        f.close()
    try:
        os.rename(SETTINGS_TMP, SETTINGS_FILE)
    except OSError:
        try:
            os.remove(SETTINGS_FILE)
        except OSError:
            pass
        os.rename(SETTINGS_TMP, SETTINGS_FILE)
    _settings_cache = settings
    return True


# ---------------------------------------------------------------------------
# Auth: HTTP Basic, editor password from secrets.py
# ---------------------------------------------------------------------------

def blog_title():
    """Title from secrets.BLOG_TITLE when that is a non-empty string, else BLOG_TITLE."""
    try:
        import secrets
        title = getattr(secrets, "BLOG_TITLE", None)
        if isinstance(title, str) and title.strip():
            return title
    except ImportError:
        pass
    return BLOG_TITLE


def editor_password():
    try:
        import secrets
        pw = getattr(secrets, "EDITOR_PASSWORD", "")
        return pw if isinstance(pw, str) else ""
    except ImportError:
        return ""


def check_basic_auth(headers, password):
    """True if the Authorization header carries the editor password."""
    if not password:
        return False          # no password configured -> editor stays locked
    value = headers.get("authorization", "")
    if not value:
        return False
    parts = value.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "basic":
        return False
    try:
        decoded = binascii.a2b_base64(parts[1].strip())
    except Exception:
        return False
    if b":" not in decoded:
        return False
    _user, pw = decoded.split(b":", 1)
    return const_eq(pw, password.encode("utf-8"))


# ---------------------------------------------------------------------------
# Responses (streamed in small chunks)
# ---------------------------------------------------------------------------

_REASONS = {200: "OK", 204: "No Content", 303: "See Other",
            400: "Bad Request", 401: "Unauthorized", 404: "Not Found",
            405: "Method Not Allowed", 413: "Content Too Large",
            431: "Request Header Fields Too Large", 500: "Internal Server Error",
            501: "Not Implemented", 503: "Service Unavailable"}

CSS = """\
:root{--bg:#fff8ef;--card:#fff;--ink:#2b2a33;--muted:#5f5c6c;--accent:#b8324f;--accent2:#1f5fbf;--draft:#8a5a00;--pub:#1f6b45;--btn-ink:#fff;--badge-ink:#fff;--header-bg:#fff;--line:#ffe0c2;--alt:#ece7f6;--field:#fff;--field-line:#e4dccf;--note:#fff3cd;--note-ink:#2b2a33;--ok:#d9f2e3;--ok-ink:#2b2a33;--err:#fbdada;--err-ink:#2b2a33;--code:#f3eee6;--danger:#c53030;--danger-ink:#fff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:18px/1.55 -apple-system,system-ui,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
a{color:var(--accent2)}
.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:4px 14px;padding:14px 18px;background:var(--header-bg);border-bottom:3px solid var(--line)}
.brand{font-size:1.4em;font-weight:800;color:var(--accent);text-decoration:none;white-space:nowrap}
nav{display:flex;flex-wrap:wrap;gap:4px 14px}
nav a{text-decoration:none;font-weight:600}
main{max-width:42rem;margin:0 auto;padding:18px}
.card{background:var(--card);border-radius:14px;padding:16px 18px;margin:0 0 14px;box-shadow:0 2px 6px rgba(0,0,0,.08)}
h1{font-size:1.8em;line-height:1.2;margin:.2em 0 .4em}
h2{font-size:1.4em;margin:1em 0 .3em}
.meta{color:var(--muted);font-size:.85em}
.badge{display:inline-block;border-radius:999px;padding:1px 10px;font-size:.8em;font-weight:700;color:var(--badge-ink)}
.draft{background:var(--draft)}.published{background:var(--pub)}
.btn,button{display:inline-block;border:0;border-radius:10px;padding:11px 18px;font-size:1em;font-weight:700;cursor:pointer;text-decoration:none;background:var(--accent);color:var(--btn-ink);margin:4px 6px 4px 0}
.btn.alt,button.alt{background:var(--alt);color:var(--ink)}
.btn.danger,button.danger{background:var(--danger);color:var(--danger-ink)}
label{display:block;font-weight:700;margin:12px 0 4px}
input[type=text],textarea{width:100%;font:inherit;padding:10px;border:2px solid var(--field-line);border-radius:10px;background:var(--field);color:var(--ink)}
textarea{min-height:16em}
.choice{display:block;background:var(--field);color:var(--ink);border:2px solid var(--field-line);border-radius:10px;padding:10px 12px;margin:6px 0;font-weight:400}
.choice input{transform:scale(1.3);margin-right:8px}
.note{background:var(--note);color:var(--note-ink);border-radius:10px;padding:10px 12px;margin:10px 0}
.ok{background:var(--ok);color:var(--ok-ink);border-radius:10px;padding:10px 12px;margin:10px 0}
.err{background:var(--err);color:var(--err-ink);border-radius:10px;padding:10px 12px;margin:10px 0}
.small{font-size:.85em;color:var(--muted)}
footer{max-width:42rem;margin:20px auto;padding:10px 18px;color:var(--muted);font-size:.85em;text-align:center}
.post-body img{max-width:100%}
code{background:var(--code);border-radius:4px;padding:0 4px}
"""

# ---------------------------------------------------------------------------
# Themes: each is a small set of overrides for the :root variables above.
# Only the active theme's overrides are sent, right after the base CSS.
# To add a theme, add an entry here (key = saved name, keep it short).
# ---------------------------------------------------------------------------

DEFAULT_THEME = "sunny"

THEMES = (
    # (key, display name, CSS overrides or "", swatch colors for the picker)
    ("sunny", "Sunny", "",
     ("#fff8ef", "#b8324f", "#1f5fbf")),
    ("ocean", "Ocean",
     ":root{--bg:#e8f6fb;--ink:#0b3d66;--muted:#4a6275;--accent:#0f6f8c;--accent2:#0a5a8f;"
     "--draft:#8a5a00;--pub:#0b6e74;--line:#bfe3ef;--alt:#d6f3ee;--field-line:#b9d9e6;--code:#e3f1f6}",
     ("#e8f6fb", "#0f6f8c", "#0b6e74")),
    ("forest", "Forest",
     ":root{--bg:#eef7ec;--ink:#16301f;--muted:#4c6352;--accent:#2f6b3a;--accent2:#1d5c8a;"
     "--draft:#7a4b00;--pub:#276b39;--line:#cfe6cb;--alt:#dceedd;--field-line:#c5dcc1;--code:#e6f1e4}",
     ("#eef7ec", "#2f6b3a", "#1d5c8a")),
    ("galaxy", "Galaxy",
     ":root{--bg:#1d1533;--card:#2a2046;--ink:#f3ecff;--muted:#cfc2ea;--accent:#ffd166;--accent2:#9ad1ff;"
     "--draft:#f6c453;--pub:#7ee0c3;--btn-ink:#1d1533;--badge-ink:#1d1533;--header-bg:#261b45;--line:#6d5aa8;"
     "--alt:#3a2d63;--field:#22193b;--field-line:#6d5aa8;--note:#ffe9a8;--note-ink:#3a2a00;"
     "--ok:#bff0dc;--ok-ink:#0d3326;--err:#ffd0d6;--err-ink:#4a0f1c;--code:#3a2d63;"
     "--danger:#ff8a80;--danger-ink:#1d1533}",
     ("#1d1533", "#ffd166", "#9ad1ff")),
    ("candy", "Candy",
     ":root{--bg:#fff0f6;--ink:#4a1d3a;--muted:#7a4a66;--accent:#a0346b;--accent2:#0f5f8f;"
     "--draft:#8a4b00;--pub:#0f766e;--line:#f8cfe0;--alt:#d9f5ee;--field-line:#f0c6d8;--code:#fdeaf1}",
     ("#fff0f6", "#a0346b", "#0f766e")),
    ("rainbow", "Rainbow",
     ":root{--bg:#fff7fb;--ink:#3b1f5c;--muted:#5a2a82;--accent:#7b2cbf;--accent2:#1f5fbf;"
     "--draft:#b5470a;--pub:#6b3fa0;--line:#f3c6e0;--alt:#ffe3f1;--field-line:#ecd0e6;--code:#f8ecf6;"
     "--header-bg:linear-gradient(90deg,#ffd6e8,#fff3c4,#d8f5df,#d6e8ff,#ecd9ff)}",
     ("linear-gradient(90deg,#ffd6e8,#fff3c4,#d8f5df,#d6e8ff,#ecd9ff)", "#e0559a", "#3f7fd6")),
)


def theme_keys():
    return [t[0] for t in THEMES]


def theme_entry(key):
    for t in THEMES:
        if t[0] == key:
            return t
    return None


def theme_css(key):
    t = theme_entry(key)
    return t[2] if t is not None else ""


class Response:
    """status + headers + an iterable of body pieces (str or bytes)."""

    def __init__(self, status, pieces=None, headers=None, ctype="text/html; charset=utf-8"):
        self.status = status
        self.pieces = pieces if pieces is not None else ()
        self.headers = headers or []
        self.ctype = ctype


def _header_bytes(resp, head_only):
    reason = _REASONS.get(resp.status, "OK")
    lines = ["HTTP/1.1 {} {}".format(resp.status, reason)]
    if resp.status != 204:
        lines.append("Content-Type: " + resp.ctype)
    lines.append("Connection: close")
    lines.append("Cache-Control: no-store")
    lines.append("X-Content-Type-Options: nosniff")
    for k, v in resp.headers:
        lines.append("{}: {}".format(k, v))
    return ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")


def _sleep_ms(ms):
    try:
        time.sleep_ms(ms)
    except AttributeError:      # CPython (tests on a computer)
        time.sleep(ms / 1000)


def _sock_send(sock, data):
    """Send all of data, coping with partial sends and a full TCP buffer."""
    mv = memoryview(data)
    total = len(mv)
    sent = 0
    stalls = 0
    while sent < total:
        end = sent + CHUNK
        if end > total:
            end = total
        try:
            n = sock.send(mv[sent:end])
        except OSError as e:
            if e.args and e.args[0] in (11, 35, 110):   # EAGAIN / ETIMEDOUT
                n = 0
            else:
                raise
        if not n:
            stalls += 1
            if stalls > 300:           # ~3 s of no progress
                raise OSError("send stalled")
            _sleep_ms(10)
            continue
        stalls = 0
        sent += n


def send_response(sock, resp, head_only=False):
    _sock_send(sock, _header_bytes(resp, head_only))
    if head_only or resp.status == 204:
        return
    for piece in resp.pieces:
        if isinstance(piece, str):
            piece = piece.encode("utf-8")
        if piece:
            _sock_send(sock, piece)


# ---------------------------------------------------------------------------
# Page layout
# ---------------------------------------------------------------------------

def page_start(title, editor=False):
    t = html_escape(title)
    nav = '<a href="/">Home</a>'
    if editor:
        nav += ('<a href="/editor">My posts</a><a href="/editor/new">New post</a>'
                '<a href="/editor/theme">Theme</a>')
    else:
        nav += '<a href="/editor">Editor</a>'
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>' + t + '</title><style>' + CSS + theme_css(current_theme())
            + '</style></head><body>'
            '<header class="top"><a class="brand" href="/">' + html_escape(blog_title())
            + '</a><nav>' + nav + '</nav></header><main>\n')


PAGE_END = ('</main><footer>This blog lives only on our home Wi-Fi. '
            'It is not on the internet.</footer></body></html>\n')


def simple_page(status, title, message_html):
    return Response(status, [page_start(title), "<h1>" + html_escape(title) + "</h1>",
                             '<div class="card">' + message_html + "</div>", PAGE_END])


def redirect(location):
    return Response(303, (), [("Location", location)])


def _badge(status):
    if status == "published":
        return '<span class="badge published">Published</span>'
    return '<span class="badge draft">Draft</span>'


def _post_meta_line(m):
    bits = []
    d = format_date(m.get("created", 0))
    if d:
        bits.append(html_escape(d))
    if m.get("updated") and m.get("updated") != m.get("created"):
        u = format_date(m.get("updated"))
        if u:
            bits.append("updated " + html_escape(u))
    return " &middot; ".join(bits)


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------

def home_page():
    posts = STORE.list_posts(include_drafts=False)

    def pieces():
        yield page_start(blog_title())
        yield "<h1>Welcome to " + html_escape(blog_title()) + "!</h1>\n"
        if not posts:
            yield ('<div class="card"><p>No posts yet. '
                   'The first one is coming soon!</p></div>\n')
        for m in posts:
            yield '<article class="card"><h2><a href="/post/{}">{}</a></h2>'.format(
                m["id"], html_escape(m.get("title") or "(untitled)"))
            meta = _post_meta_line(m)
            if meta:
                yield '<div class="meta">' + meta + "</div>"
            yield "</article>\n"
        yield PAGE_END
    return Response(200, pieces())


def post_page(pid, authed):
    post = STORE.get(pid)
    if post is None or (post.get("status") != "published" and not authed):
        return not_found()
    is_draft = post.get("status") != "published"

    def pieces():
        title = post.get("title") or "(untitled)"
        yield page_start(title, editor=authed)
        yield '<article class="card post-body">'
        if is_draft:
            yield ('<div class="note"><strong>Draft preview.</strong> Only someone '
                   'who knows the editor password can see this. It is not on the '
                   'home page yet.</div>')
        yield "<h1>" + html_escape(title) + "</h1>"
        meta = _post_meta_line(post)
        if meta:
            yield '<div class="meta">' + meta + "</div>"
        for part in iter_markup(post.get("body", "")):
            yield part
        yield "</article>\n"
        if authed:
            yield ('<p><a class="btn alt" href="/editor/{0}/edit">Edit</a>'
                   '<a class="btn alt" href="/editor">Back to my posts</a></p>').format(pid)
        else:
            yield '<p><a class="btn alt" href="/">&larr; All posts</a></p>'
        yield PAGE_END
    return Response(200, pieces())


def not_found():
    return simple_page(404, "Page not found",
                       '<p>Hmm, there is nothing here.</p>'
                       '<p><a class="btn alt" href="/">&larr; Back to the blog</a></p>')


# ---------------------------------------------------------------------------
# Editor pages
# ---------------------------------------------------------------------------

def auth_required(headers):
    pw = editor_password()
    if check_basic_auth(headers, pw):
        return None
    if not pw:
        body = ('<p>The editor is locked because no <code>EDITOR_PASSWORD</code> '
                'is set in <code>secrets.py</code> on the Pico.</p>')
        return simple_page(503, "Editor locked", body)
    resp = simple_page(401, "Editor login needed",
                       '<p>Please log in with the editor password.</p>'
                       '<p class="small">This password keeps the editor private on our '
                       'home network. It is not real internet security.</p>')
    resp.headers.append(("WWW-Authenticate", 'Basic realm="Kids Blog Editor"'))
    return resp


_MESSAGES = {
    "saved": ("ok", "Saved as a draft. It is not on the home page yet."),
    "published": ("ok", "Published! Everyone on our home Wi-Fi can read it now."),
    "unpublished": ("ok", "Moved back to drafts. It is hidden from the home page."),
    "deleted": ("ok", "The post was deleted."),
}


def _flash_line():
    free = flash_free_bytes("/")
    return ('<p class="small">Free space on the Pico: <strong>{}</strong> &middot; '
            'Posts: <strong>{}</strong> of {} &middot; Each post can be up to {}.</p>'
            ).format(human_bytes(free), STORE.count(), MAX_POSTS,
                     human_bytes(MAX_POST_BYTES))


def editor_home(msg=None):
    posts = STORE.list_posts(include_drafts=True)

    def pieces():
        yield page_start("Editor", editor=True)
        yield "<h1>Editor: my posts</h1>\n"
        if msg in _MESSAGES:
            cls, text = _MESSAGES[msg]
            yield '<div class="{}">{}</div>\n'.format(cls, text)
        yield ('<div class="note"><strong>Draft or published?</strong> A <em>draft</em> '
               'is saved on the Pico but hidden: only you can see it here. '
               '<em>Published</em> means it shows on the home page for everyone on our '
               'home Wi-Fi. Real bloggers write drafts first, check them, then publish.'
               '</div>\n')
        t = theme_entry(current_theme())
        yield ('<p><a class="btn" href="/editor/new">+ Write a new post</a>'
               '<a class="btn alt" href="/editor/theme">&#127912; Theme: {}</a></p>\n'
               ).format(html_escape(t[1] if t else DEFAULT_THEME))
        yield _flash_line()
        if not posts:
            yield '<div class="card"><p>You have no posts yet. Tap "Write a new post"!</p></div>\n'
        for m in posts:
            status = m.get("status", "draft")
            pid = m["id"]
            yield '<div class="card"><strong>{}</strong> {}<br>'.format(
                html_escape(m.get("title") or "(untitled)"), _badge(status))
            meta = _post_meta_line(m)
            if meta:
                yield '<span class="meta">' + meta + "</span><br>"
            yield ('<a class="btn alt" href="/editor/{0}/edit">Edit</a>'
                   '<a class="btn alt" href="/post/{0}">View</a>'
                   '<a class="btn alt" href="/editor/{0}/delete">Delete</a></div>\n'
                   ).format(pid)
        yield ('<p class="small">The editor password only keeps the editor private on '
               'our home network. It is not real internet security, and this blog must '
               'stay on the home network only.</p>')
        yield PAGE_END
    return Response(200, pieces())


PICKER_CSS = """<style>
.themes{display:grid;grid-template-columns:repeat(auto-fill,minmax(9.5rem,1fr));gap:12px}
.swatch{display:block;width:100%;margin:0;padding:0;overflow:hidden;text-align:left;border:3px solid var(--field-line);border-radius:14px;background:var(--card);color:var(--ink)}
.swatch.current{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent)}
.sw-prev{display:flex;align-items:center;gap:8px;height:76px;padding:12px}
.dot{display:inline-block;width:30px;height:30px;border-radius:50%;border:2px solid rgba(128,128,128,.45)}
.sw-name{display:block;padding:8px 12px;font-weight:800}
</style>
"""


def theme_picker(msg=None, error=None):
    active = current_theme()

    def pieces():
        yield page_start("Theme", editor=True)
        yield PICKER_CSS
        yield "<h1>Pick a theme</h1>\n"
        if msg == "theme":
            t = theme_entry(active)
            yield ('<div class="ok">Theme saved: <strong>{}</strong>. '
                   'Everyone who visits the blog sees it now.</div>\n').format(
                       html_escape(t[1] if t else active))
        if error:
            yield '<div class="err">' + html_escape(error) + "</div>\n"
        yield ('<p>Tap a theme to use it for the whole blog. '
               'You can change it again any time.</p>\n')
        yield '<form method="post" action="/editor/theme" class="themes">\n'
        for key, name, _css, sw in THEMES:
            cur = key == active
            # sw[0] is the preview background; the dots are the theme's accent colors
            dots = "".join('<span class="dot" style="background:{}"></span>'.format(c)
                           for c in sw[1:])
            yield ('<button type="submit" name="theme" value="{key}" class="swatch{cls}"{aria}>'
                   '<span class="sw-prev" style="background:{bg}">{dots}</span>'
                   '<span class="sw-name">{name}{tick}</span></button>\n').format(
                       key=key, cls=" current" if cur else "",
                       aria=' aria-pressed="true"' if cur else "",
                       bg=sw[0], dots=dots, name=html_escape(name),
                       tick=" &#10003;" if cur else "")
        yield "</form>\n"
        yield '<p><a class="btn alt" href="/editor">&larr; Back to my posts</a></p>\n'
        yield PAGE_END
    return Response(200, pieces())


MARKUP_HELP = """\
<details class="small"><summary><strong>Formatting tricks</strong></summary>
<ul>
<li>Leave a <strong>blank line</strong> to start a new paragraph.</li>
<li>Start a line with <code># </code> to make a heading.</li>
<li>Put stars around words for <code>*bold*</code>.</li>
<li>Make a link: <code>[words to show](https://example.com)</code></li>
</ul></details>
"""


def editor_form(post=None, errors=None, form=None):
    """New-post form (post=None) or edit form. form = re-submitted values."""
    editing = post is not None
    if form is not None:
        title = form.get("title", "")
        body = form.get("body", "")
        status = form.get("status", "draft")
    elif editing:
        title = post.get("title", "")
        body = post.get("body", "")
        status = post.get("status", "draft")
    else:
        title, body, status = "", "", "draft"
    if status != "published":
        status = "draft"
    action = "/editor/{}/edit".format(post["id"]) if editing else "/editor/new"
    heading = "Edit post" if editing else "Write a new post"

    def pieces():
        yield page_start(heading, editor=True)
        yield "<h1>" + heading + "</h1>\n"
        if errors:
            yield '<div class="err">' + "<br>".join(html_escape(e) for e in errors) + "</div>\n"
        yield '<form method="post" action="' + action + '" accept-charset="utf-8" class="card">'
        yield ('<label for="title">Title</label>'
               '<input type="text" id="title" name="title" maxlength="{}" value="{}">\n'
               ).format(MAX_TITLE_CHARS, html_escape(title))
        yield ('<label for="body">Your story</label>'
               '<textarea id="body" name="body">' + html_escape(body) + "</textarea>\n")
        yield MARKUP_HELP
        yield '<label>Save as...</label>'
        yield ('<label class="choice"><input type="radio" name="status" value="draft"{}>'
               '<strong>Draft</strong>: save it, but keep it hidden for now</label>\n'
               ).format(" checked" if status == "draft" else "")
        yield ('<label class="choice"><input type="radio" name="status" value="published"{}>'
               '<strong>Published</strong>: show it on the home page</label>\n'
               ).format(" checked" if status == "published" else "")
        yield '<p><button type="submit">Save</button>'
        yield '<a class="btn alt" href="/editor">Cancel</a></p>'
        yield "</form>\n"
        yield _flash_line()
        yield PAGE_END
    return Response(200, pieces())


def delete_confirm(post):
    pid = post["id"]
    title = html_escape(post.get("title") or "(untitled)")
    body = ('<p>Do you really want to delete <strong>"{}"</strong>?</p>'
            '<p>This cannot be undone.</p>'
            '<form method="post" action="/editor/{}/delete">'
            '<button class="danger" type="submit">Yes, delete it</button>'
            '<a class="btn alt" href="/editor">No, keep it</a></form>'
            ).format(title, pid)
    return simple_page(200, "Delete post?", body)


def validate_post(form):
    title = form.get("title", "").replace("\r", " ").replace("\n", " ").strip()
    body = form.get("body", "").replace("\r\n", "\n").replace("\r", "\n")
    status = form.get("status", "draft")
    if status != "published":
        status = "draft"
    errors = []
    if not title:
        errors.append("Please give your post a title.")
    if len(title) > MAX_TITLE_CHARS:
        errors.append("The title is too long (max {} characters).".format(MAX_TITLE_CHARS))
    size = utf8_len(title) + utf8_len(body)
    if size > MAX_POST_BYTES:
        errors.append("This post is too big: {} but the limit is {}. Try making it shorter."
                      .format(human_bytes(size), human_bytes(MAX_POST_BYTES)))
    return title, body, status, errors


def _saved_msg(old_status, new_status):
    if new_status == "published":
        return "published"
    if old_status == "published":
        return "unpublished"
    return "saved"


def _parse_id(s):
    if s and len(s) <= 6 and s.isdigit():
        return int(s)
    return None


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

def handle_request(req):
    """Return a Response for a parsed Request."""
    method = req.method
    path = url_decode(req.path, plus_is_space=False)
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/") or "/"
    query = parse_urlencoded(req.query)

    if method not in ("GET", "HEAD", "POST"):
        return simple_page(405, "Not allowed", "<p>That action is not allowed.</p>")

    if path == "/favicon.ico":
        return Response(204)

    if path == "/":
        if method == "POST":
            return simple_page(405, "Not allowed", "<p>That action is not allowed.</p>")
        return home_page()

    if path.startswith("/post/"):
        pid = _parse_id(path[6:])
        if pid is None:
            return not_found()
        if method == "POST":
            return simple_page(405, "Not allowed", "<p>That action is not allowed.</p>")
        authed = check_basic_auth(req.headers, editor_password())
        return post_page(pid, authed)

    if path == "/editor" or path.startswith("/editor/"):
        denied = auth_required(req.headers)
        if denied is not None:
            return denied
        return _editor_route(method, path, query, req)

    return not_found()


def _editor_route(method, path, query, req):
    if path == "/editor":
        if method == "POST":
            return simple_page(405, "Not allowed", "<p>That action is not allowed.</p>")
        return editor_home(query.get("msg"))

    if path == "/editor/theme":
        if method in ("GET", "HEAD"):
            return theme_picker(query.get("msg"))
        form = req.form()
        if form is None:
            return theme_picker(error="Sorry, I couldn't read that form.")
        key = form.get("theme", "")
        if theme_entry(key) is None:
            return theme_picker(error="That theme doesn't exist. Pick one of the cards.")
        try:
            save_theme(key)
        except OSError as e:
            print("settings: save failed:", e)
            return theme_picker(error="Couldn't save the theme. The Pico's storage may be full.")
        return redirect("/editor/theme?msg=theme")

    if path == "/editor/new":
        if method in ("GET", "HEAD"):
            if STORE.count() >= MAX_POSTS:
                return simple_page(200, "Blog is full",
                                   "<p>The blog is full ({} posts). Delete an old post "
                                   "first.</p>".format(MAX_POSTS))
            return editor_form()
        form = req.form()
        if form is None:
            return simple_page(400, "Bad form", "<p>Sorry, I couldn't read that form.</p>")
        title, body, status, errors = validate_post(form)
        if errors:
            return editor_form(None, errors, form)
        try:
            STORE.create(title, body, status)
        except StoreFull as e:
            return editor_form(None, [str(e)], form)
        except OSError as e:
            print("store: save failed:", e)
            return editor_form(None, ["Couldn't save. The Pico's storage may be full."], form)
        gc.collect()
        return redirect("/editor?msg=" + ("published" if status == "published" else "saved"))

    # /editor/<id>/edit or /editor/<id>/delete
    parts = path.split("/")
    if len(parts) == 4 and parts[1] == "editor":
        pid = _parse_id(parts[2])
        action = parts[3]
        if pid is None:
            return not_found()
        post = STORE.get(pid)
        if post is None:
            return not_found()

        if action == "edit":
            if method in ("GET", "HEAD"):
                return editor_form(post)
            form = req.form()
            if form is None:
                return simple_page(400, "Bad form", "<p>Sorry, I couldn't read that form.</p>")
            title, body, status, errors = validate_post(form)
            if errors:
                return editor_form(post, errors, form)
            old_status = post.get("status", "draft")
            try:
                STORE.update(pid, title, body, status)
            except OSError as e:
                print("store: save failed:", e)
                return editor_form(post, ["Couldn't save. The Pico's storage may be full."], form)
            gc.collect()
            return redirect("/editor?msg=" + _saved_msg(old_status, status))

        if action == "delete":
            if method in ("GET", "HEAD"):
                return delete_confirm(post)
            try:
                STORE.delete(pid)
            except OSError as e:
                print("store: delete failed:", e)
                return simple_page(500, "Couldn't delete", "<p>Something went wrong.</p>")
            gc.collect()
            return redirect("/editor?msg=deleted")

    return not_found()


def error_response(status, reason):
    if status == 413:
        msg = ("<p>That post is too big to send. Each post can be up to {}.</p>"
               .format(human_bytes(MAX_POST_BYTES)))
    else:
        msg = "<p>Sorry, something was wrong with that request.</p>"
    return simple_page(status, "{} {}".format(status, reason), msg)
