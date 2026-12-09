"""Tests for the Pico W kids' blog (blog.py).

Runs on the MicroPython Unix port (v1.29.0) and on CPython 3:

    micropython tests/test_blog.py
    python3 tests/test_blog.py

MicroPython-only hardware modules (network, machine, rp2, ntptime) are stubbed
so main.py can be imported too.
"""
import os
import sys

# Run from the project folder: the project root is the current directory.
sys.path.insert(0, ".")

IS_MPY = sys.implementation.name == "micropython"

# --- stub hardware modules ---------------------------------------------------
if IS_MPY:
    import sys as _sys
    try:
        import network  # noqa
    except ImportError:
        pass
else:
    import types
    for name in ("network", "machine", "rp2", "ntptime"):
        if name not in sys.modules:
            sys.modules[name] = types.ModuleType(name)

import blog  # noqa: E402

TEST_DIR = "/tmp/kidsblog-test" if not IS_MPY else "kidsblog-test"
SECRETS_DIR = "/tmp/kidsblog-secrets" if not IS_MPY else "kidsblog-secrets"

PASSED = []
FAILED = []


def check(name, cond, detail=""):
    if cond:
        PASSED.append(name)
    else:
        FAILED.append(name)
        print("FAIL:", name, detail)


def rm_tree(path):
    try:
        names = os.listdir(path)
    except OSError:
        return
    for n in names:
        p = path + "/" + n
        try:
            os.remove(p)
        except OSError:
            rm_tree(p)
    try:
        os.rmdir(path)
    except OSError:
        pass


def fresh_store():
    rm_tree(TEST_DIR)
    os.mkdir(TEST_DIR)
    blog.POSTS_DIR = TEST_DIR + "/posts"
    blog.INDEX_FILE = blog.POSTS_DIR + "/index.json"
    blog.TMP_FILE = blog.POSTS_DIR + "/_tmp.json"
    blog.STORE = blog.Store()
    blog.SETTINGS_FILE = TEST_DIR + "/settings.json"
    blog.SETTINGS_TMP = TEST_DIR + "/settings.tmp"
    blog._settings_cache = None
    return blog.STORE


def setup_secrets(editor_pw="kitty"):
    rm_tree(SECRETS_DIR)
    os.mkdir(SECRETS_DIR)
    f = open(SECRETS_DIR + "/secrets.py", "w")
    f.write('WIFI_SSID = "test-network"\nWIFI_PASSWORD = "test-password"\n'
            'EDITOR_PASSWORD = "{}"\n'.format(editor_pw))
    f.close()
    if SECRETS_DIR not in sys.path:
        sys.path.insert(0, SECRETS_DIR)
    if "secrets" in sys.modules:
        del sys.modules["secrets"]


def b64(s):
    import binascii
    # encode without importing base64 (MicroPython unix has binascii only)
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    data = s.encode("utf-8")
    out = ""
    i = 0
    while i < len(data):
        chunk = data[i:i + 3]
        n = len(chunk)
        v = 0
        for c in chunk:
            v = (v << 8) | c
        v <<= 8 * (3 - n)
        chars = [alphabet[(v >> 18) & 63], alphabet[(v >> 12) & 63],
                 alphabet[(v >> 6) & 63], alphabet[v & 63]]
        if n == 1:
            chars[2] = chars[3] = "="
        elif n == 2:
            chars[3] = "="
        out += "".join(chars)
        i += 3
    return out


AUTH = {"authorization": "Basic " + b64("editor:kitty")}


class Sink:
    """Collects what send_response writes; can pretend to send partially."""

    def __init__(self, max_send=None):
        self.data = b""
        self.max_send = max_send

    def send(self, d):
        d = bytes(d)
        if self.max_send is not None and len(d) > self.max_send:
            d = d[:self.max_send]
        self.data += d
        return len(d)


def request(method, target, headers=None, body=b""):
    h = {"host": "pico"}
    if headers:
        h.update(headers)
    if isinstance(body, str):
        body = body.encode("utf-8")
    if method == "POST" and "content-length" not in h:
        h["content-length"] = str(len(body))
        h.setdefault("content-type", "application/x-www-form-urlencoded")
    raw = "{} {} HTTP/1.1\r\n".format(method, target)
    for k, v in h.items():
        raw += "{}: {}\r\n".format(k, v)
    raw += "\r\n"
    raw = raw.encode("utf-8") + body
    state, req, err = blog.parse_request(raw)
    assert state == blog.COMPLETE, (state, err)
    return req


def call(method, target, headers=None, body=b"", max_send=None):
    req = request(method, target, headers, body)
    resp = blog.handle_request(req)
    sink = Sink(max_send)
    blog.send_response(sink, resp, head_only=(method == "HEAD"))
    head, _, payload = sink.data.partition(b"\r\n\r\n")
    return resp.status, head.decode("utf-8"), payload.decode("utf-8")


def form_body(fields):
    # percent-encode like a browser
    def enc(s):
        out = ""
        for b in s.encode("utf-8"):
            c = chr(b)
            if b < 128 and (c.isalpha() or c.isdigit()):
                out += c
            elif c == " ":
                out += "+"
            else:
                out += "%{:02X}".format(b)
        return out
    return "&".join(enc(k) + "=" + enc(v) for k, v in fields.items())


# ---------------------------------------------------------------------------
# 1. Request parser
# ---------------------------------------------------------------------------

def test_parser():
    st, req, err = blog.parse_request(b"GET / HTTP/1.1\r\nHost: x\r\n")
    check("parser: incomplete headers -> NEED_MORE", st == blog.NEED_MORE)

    st, req, err = blog.parse_request(b"GET /post/3?x=1 HTTP/1.1\r\nHost: pico\r\n\r\n")
    check("parser: simple GET complete", st == blog.COMPLETE and req.method == "GET"
          and req.path == "/post/3" and req.query == "x=1")

    body = b"title=a&body=b"
    raw = (b"POST /editor/new HTTP/1.1\r\nContent-Length: " + str(len(body)).encode()
           + b"\r\nContent-Type: application/x-www-form-urlencoded\r\n\r\n")
    st, req, err = blog.parse_request(raw + body[:5])
    check("parser: body partly received -> NEED_MORE", st == blog.NEED_MORE)
    st, req, err = blog.parse_request(raw + body)
    check("parser: full body -> COMPLETE", st == blog.COMPLETE and req.body == body)

    st, req, err = blog.parse_request(b"GET / HTTP/1.1\nHost: pico\n\n")
    check("parser: bare LF line endings accepted", st == blog.COMPLETE)

    st, req, err = blog.parse_request(b"garbage\r\n\r\n")
    check("parser: garbage -> 400", st == blog.BAD and err[0] == 400)

    st, req, err = blog.parse_request(b"GET / HTTP/1.1\r\nX-Big: " + b"a" * 5000 + b"\r\n\r\n")
    check("parser: huge headers -> 431", st == blog.BAD and err[0] == 431)

    st, req, err = blog.parse_request(b"POST / HTTP/1.1\r\nContent-Length: 999999\r\n\r\n")
    check("parser: huge Content-Length -> 413", st == blog.BAD and err[0] == 413)

    st, req, err = blog.parse_request(b"POST / HTTP/1.1\r\nContent-Length: abc\r\n\r\n")
    check("parser: bad Content-Length -> 400", st == blog.BAD and err[0] == 400)

    st, req, err = blog.parse_request(b"POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n")
    check("parser: chunked -> 501", st == blog.BAD and err[0] == 501)

    st, req, err = blog.parse_request(b"GET http://192.168.1.5/editor HTTP/1.1\r\n\r\n")
    check("parser: absolute-form target", st == blog.COMPLETE and req.target == "/editor")

    st, req, err = blog.parse_request(b"get / HTTP/1.1\r\nauthorization: Basic abc\r\n\r\n")
    check("parser: header names lower-cased, method upper-cased",
          st == blog.COMPLETE and req.method == "GET"
          and req.headers.get("authorization") == "Basic abc")


# ---------------------------------------------------------------------------
# 2. Form decoding
# ---------------------------------------------------------------------------

def test_forms():
    d = blog.parse_urlencoded(b"title=Hello+World&body=line1%0D%0Aline2")
    check("form: + is space", d.get("title") == "Hello World", d)
    check("form: %0D%0A kept as CRLF (normalised later)", d.get("body") == "line1\r\nline2", d)

    d = blog.parse_urlencoded("title=Caf%C3%A9+%26+cr%C3%A8me&body=%F0%9F%98%80+%2B+1".encode())
    check("form: UTF-8 percent-decoding (é, è, emoji)",
          d.get("title") == "Café & crème" and d.get("body") == "😀 + 1", d)

    d = blog.parse_urlencoded(b"a=%zz&b=%4&c=%")
    check("form: invalid % escapes left as-is",
          d.get("a") == "%zz" and d.get("b") == "%4" and d.get("c") == "%", d)

    d = blog.parse_urlencoded(b"x=%FF%FE")
    check("form: invalid UTF-8 replaced, no crash", "x" in d and "\ufffd" in d["x"], d)

    d = blog.parse_urlencoded(b"flag&k=v=w")
    check("form: key without '=', value containing '='",
          d.get("flag") == "" and d.get("k") == "v=w", d)

    check("path: '+' in path is not a space",
          blog.url_decode("/post/a+b", plus_is_space=False) == "/post/a+b")


# ---------------------------------------------------------------------------
# 3./4. Markup + HTML escaping
# ---------------------------------------------------------------------------

def test_markup():
    check("escape: < > & quotes",
          blog.html_escape('<a href="x">&\'</a>') ==
          "&lt;a href=&quot;x&quot;&gt;&amp;&#39;&lt;/a&gt;")

    h = blog.render_markup("<script>alert(1)</script>")
    check("markup: raw HTML in a post is escaped",
          "<script>" not in h and "&lt;script&gt;" in h, h)

    h = blog.render_markup("# Big heading\n## Small heading")
    check("markup: # -> h2, ## -> h3", "<h2>Big heading</h2>" in h and "<h3>Small heading</h3>" in h, h)

    h = blog.render_markup("para one line 1\nline 2\n\npara two")
    check("markup: blank line = paragraph, newline = <br>",
          h == "<p>para one line 1<br>line 2</p>\n<p>para two</p>\n", repr(h))

    h = blog.render_markup("I *love* cats and 2*3*4")
    check("markup: *bold*", "<strong>love</strong>" in h, h)

    h = blog.render_markup("a * b * c")
    check("markup: spaced stars are literal", "<strong>" not in h, h)

    h = blog.render_markup("See [my site](https://example.com/a?b=1&c=2)")
    check("markup: https link",
          '<a href="https://example.com/a?b=1&amp;c=2" rel="noopener noreferrer">my site</a>' in h, h)

    h = blog.render_markup("[bad](javascript:alert(1))")
    check("markup: javascript: link refused", "<a " not in h and "[bad]" in h, h)

    h = blog.render_markup('[x](https://e.com/"onmouseover="alert(1))')
    check("markup: quote in link URL refused", "<a " not in h, h)

    h = blog.render_markup("unclosed [link](https://e.com and *star")
    check("markup: unclosed markup is literal", "<a " not in h and "<strong>" not in h, h)

    h = blog.render_markup("windows\r\nline\r\n\r\nnext")
    check("markup: CRLF normalised", h == "<p>windows<br>line</p>\n<p>next</p>\n", repr(h))

    h = blog.render_markup("#hashtag no space")
    check("markup: #hashtag is not a heading", "<h" not in h, h)


# ---------------------------------------------------------------------------
# 5. Post store CRUD
# ---------------------------------------------------------------------------

def test_store():
    st = fresh_store()
    check("store: empty at start", st.count() == 0)

    a = st.create("First", "hello", "draft")
    b = st.create("Second", "world", "published")
    c = st.create("Third", "!", "published")
    check("store: ids increase", (a, b, c) == (1, 2, 3), (a, b, c))

    pub = [m["id"] for m in st.list_posts()]
    check("store: public list = published only, newest first", pub == [3, 2], pub)
    allp = [m["id"] for m in st.list_posts(include_drafts=True)]
    check("store: editor list = all, newest first", allp == [3, 2, 1], allp)

    p = st.get(1)
    check("store: read back", p["title"] == "First" and p["body"] == "hello"
          and p["status"] == "draft")

    st.update(1, "First edited", "hello!", "published")
    p = st.get(1)
    check("store: update", p["title"] == "First edited" and p["status"] == "published")
    check("store: index updated after edit",
          [m["title"] for m in st.list_posts() if m["id"] == 1] == ["First edited"])

    check("store: delete", st.delete(2) is True and st.get(2) is None)
    check("store: delete missing -> False", st.delete(99) is False)
    d = st.create("Fourth", "", "draft")
    check("store: deleted ids are not reused", d == 4, d)

    names = sorted(os.listdir(blog.POSTS_DIR))
    check("store: files on flash", names == ["0001.json", "0003.json", "0004.json", "index.json"],
          names)

    # Simulate a reboot with a lost/corrupt index: it must be rebuilt.
    os.remove(blog.INDEX_FILE)
    blog.STORE = blog.Store()
    ids = [m["id"] for m in blog.STORE.list_posts(include_drafts=True)]
    check("store: index rebuilt when missing", ids == [4, 3, 1], ids)

    f = open(blog.INDEX_FILE, "w")
    f.write("{not json")
    f.close()
    blog.STORE = blog.Store()
    check("store: corrupt index rebuilt", blog.STORE.count() == 3)

    # Index that disagrees with files (e.g. power loss between writes)
    f = open(blog.INDEX_FILE, "w")
    f.write('{"next_id": 9, "posts": [{"id": 77, "title": "ghost"}]}')
    f.close()
    blog.STORE = blog.Store()
    ids = [m["id"] for m in blog.STORE.list_posts(include_drafts=True)]
    check("store: stale index rebuilt from files", ids == [4, 3, 1], ids)
    e = blog.STORE.create("Fifth", "", "draft")
    check("store: next_id kept from old index (no id reuse)", e == 9, e)

    # Unicode round trip
    u = blog.STORE.create("Café 😀", "naïve – dash", "published")
    p = blog.STORE.get(u)
    check("store: unicode round trip", p["title"] == "Café 😀" and p["body"] == "naïve – dash")

    # Max posts
    old_max = blog.MAX_POSTS
    blog.MAX_POSTS = blog.STORE.count()
    try:
        blog.STORE.create("Too many", "", "draft")
        check("store: MAX_POSTS enforced", False)
    except blog.StoreFull:
        check("store: MAX_POSTS enforced", True)
    blog.MAX_POSTS = old_max


# ---------------------------------------------------------------------------
# 6. Auth + routes (end to end through handle_request)
# ---------------------------------------------------------------------------

def test_routes():
    setup_secrets("kitty")
    fresh_store()

    st, head, body = call("GET", "/")
    check("route: home 200", st == 200 and "No posts yet" in body)
    check("route: Connection: close", "Connection: close" in head)
    check("route: LAN-only footer", "not on the internet" in body)

    st, head, body = call("GET", "/editor")
    check("auth: editor without password -> 401", st == 401, st)
    check("auth: 401 sends WWW-Authenticate Basic", 'WWW-Authenticate: Basic realm="Kids Blog Editor"' in head)

    bad = {"authorization": "Basic " + b64("editor:wrong")}
    st, head, body = call("GET", "/editor", bad)
    check("auth: wrong password -> 401", st == 401)

    st, head, body = call("GET", "/editor", {"authorization": "Basic !!!notbase64"})
    check("auth: malformed header -> 401", st == 401)

    st, head, body = call("GET", "/editor", {"authorization": "Bearer abc"})
    check("auth: non-Basic scheme -> 401", st == 401)

    st, head, body = call("POST", "/editor/new", bad,
                          form_body({"title": "sneaky", "body": "x", "status": "published"}))
    check("auth: POST new without valid password -> 401, nothing saved",
          st == 401 and blog.STORE.count() == 0)

    st, head, body = call("GET", "/editor", AUTH)
    check("auth: correct password -> editor 200", st == 200 and "Editor: my posts" in body)
    check("editor: shows free flash space", "Free space on the Pico" in body)
    check("editor: explains draft vs published", "Draft or published?" in body)
    check("editor: LAN note on page", "not real internet security" in body)

    # Create a draft via form POST with UTF-8 + plus signs
    data = form_body({"title": "Café + cats", "body": "# Day 1\n\nI *love* cats.\n\n<script>alert(1)</script>",
                      "status": "draft"})
    st, head, body = call("POST", "/editor/new", AUTH, data)
    check("editor: new draft -> 303 to editor", st == 303 and "Location: /editor?msg=saved" in head,
          (st, head))
    posts = blog.STORE.list_posts(include_drafts=True)
    pid = posts[0]["id"]
    p = blog.STORE.get(pid)
    check("editor: stored decoded title", p["title"] == "Café + cats", p["title"])
    check("editor: stored as draft", p["status"] == "draft")

    st, head, body = call("GET", "/")
    check("public: draft not on home page", "Caf" not in body)

    st, head, body = call("GET", "/post/{}".format(pid))
    check("public: draft post URL -> 404 without password", st == 404)

    st, head, body = call("GET", "/post/{}".format(pid), AUTH)
    check("editor: draft preview with password", st == 200 and "Draft preview" in body
          and "<h2>Day 1</h2>" in body and "<strong>love</strong>" in body)
    check("post: script tag escaped", "<script>" not in body and "&lt;script&gt;" in body)

    # Publish it by editing
    data = form_body({"title": "Café + cats", "body": p["body"], "status": "published"})
    st, head, body = call("POST", "/editor/{}/edit".format(pid), AUTH, data)
    check("editor: publish -> 303 msg=published",
          st == 303 and "Location: /editor?msg=published" in head, head)

    st, head, body = call("GET", "/")
    check("public: published post on home page", "Caf&#233; + cats" in body or "Café + cats" in body, body[-600:])

    st, head, body = call("GET", "/post/{}".format(pid))
    check("public: published post readable", st == 200 and "I <strong>love</strong> cats." in body)

    st, head, body = call("GET", "/editor?msg=published", AUTH)
    check("editor: flash message shown", "Published! Everyone" in body)

    # Validation
    st, head, body = call("POST", "/editor/new", AUTH, form_body({"title": "  ", "body": "x"}))
    check("editor: empty title rejected", st == 200 and "Please give your post a title." in body)

    big = "a" * (blog.MAX_POST_BYTES + 10)
    st, head, body = call("POST", "/editor/new", AUTH, form_body({"title": "big", "body": big}))
    check("editor: post over 8 KB rejected", "too big" in body)

    xss = form_body({"title": '<img src=x onerror=alert(1)>', "body": "ok", "status": "published"})
    st, head, body = call("POST", "/editor/new", AUTH, xss)
    st, head, body = call("GET", "/")
    check("public: title HTML escaped on home page",
          "<img" not in body and "&lt;img src=x onerror=alert(1)&gt;" in body)

    # Delete: confirmation step then delete
    st, head, body = call("GET", "/editor/{}/delete".format(pid), AUTH)
    check("delete: GET shows confirmation", st == 200 and "Do you really want to delete" in body
          and 'action="/editor/{}/delete"'.format(pid) in body)
    check("delete: GET does not delete", blog.STORE.get(pid) is not None)
    st, head, body = call("GET", "/editor/{}/delete".format(pid))
    check("delete: confirmation needs password", st == 401)

    st, head, body = call("POST", "/editor/{}/delete".format(pid), AUTH, b"")
    check("delete: POST deletes -> 303", st == 303 and "msg=deleted" in head
          and blog.STORE.get(pid) is None)

    st, head, body = call("GET", "/post/{}".format(pid))
    check("public: deleted post -> 404", st == 404)

    st, head, body = call("GET", "/nope")
    check("route: unknown -> 404", st == 404)
    st, head, body = call("PUT", "/")
    check("route: PUT -> 405", st == 405)
    st, head, body = call("GET", "/favicon.ico")
    check("route: favicon -> 204", st == 204)

    st, head, body = call("HEAD", "/")
    check("route: HEAD home has no body", st == 200 and body == "")

    st, head, body = call("GET", "/editor/")
    check("route: trailing slash on /editor/ still needs auth", st == 401)

    # Partial socket sends
    st, head, body = call("GET", "/", max_send=7)
    check("send: partial sends reassembled", st == 200 and body.rstrip().endswith("</html>"))

    # No editor password configured -> locked
    setup_secrets("")
    st, head, body = call("GET", "/editor", AUTH)
    check("auth: empty EDITOR_PASSWORD locks the editor", st == 503, st)
    setup_secrets("kitty")


def test_dates():
    def ts(y, m, d, hh=0, mm=0):
        return blog._days_from_civil(y, m, d) * 86400 + hh * 3600 + mm * 60
    cases = [
        ((2026, 3, 8, 6, 59), -5), ((2026, 3, 8, 7, 0), -4),
        ((2026, 11, 1, 5, 59), -4), ((2026, 11, 1, 6, 0), -5),
        ((2027, 3, 14, 7, 0), -4), ((2025, 11, 2, 6, 0), -5),
    ]
    ok = True
    for (y, m, d, hh, mm), want in cases:
        got = blog.eastern_offset_s(ts(y, m, d, hh, mm)) // 3600
        if got != want:
            ok = False
            print("   DST mismatch", (y, m, d, hh, mm), got, want)
    check("dates: US Eastern DST boundaries (2025-2027)", ok)
    check("dates: unknown time -> no date", blog.format_date(0) == "")
    s = blog.format_date(ts(2026, 12, 7, 23, 5))
    check("dates: formatted in Eastern", s == "Dec 7, 2026 6:05 PM", s)


# ---------------------------------------------------------------------------
# 7. Themes + blog title
# ---------------------------------------------------------------------------

def _write(path, text):
    f = open(path, "w")
    f.write(text)
    f.close()


def _reload_settings():
    blog._settings_cache = None


def test_themes():
    setup_secrets("kitty")
    fresh_store()

    keys = blog.theme_keys()
    check("themes: six themes defined", keys == ["sunny", "ocean", "forest", "galaxy", "candy", "rainbow"], keys)
    check("themes: default is sunny", blog.DEFAULT_THEME == "sunny")

    # missing file -> default
    check("themes: missing settings -> default", blog.current_theme() == "sunny")

    # save + load
    check("themes: save ocean", blog.save_theme("ocean") is True)
    _reload_settings()
    check("themes: ocean loaded after reload", blog.current_theme() == "ocean")
    names = sorted(os.listdir(TEST_DIR))
    check("themes: settings.json written, temp file gone",
          "settings.json" in names and "settings.tmp" not in names, names)

    # corrupt file -> default
    _write(blog.SETTINGS_FILE, "{not json")
    _reload_settings()
    check("themes: corrupt settings -> default", blog.current_theme() == "sunny")

    # unknown theme name -> default
    _write(blog.SETTINGS_FILE, '{"theme": "disco"}')
    _reload_settings()
    check("themes: unknown theme name -> default", blog.current_theme() == "sunny")

    # wrong type
    _write(blog.SETTINGS_FILE, '["ocean"]')
    _reload_settings()
    check("themes: settings that isn't an object -> default", blog.current_theme() == "sunny")

    # invalid save refused
    blog.save_theme("forest")
    check("themes: saving unknown theme refused", blog.save_theme("disco") is False)
    _reload_settings()
    check("themes: refused save keeps previous theme", blog.current_theme() == "forest")

    # only active theme's CSS is sent
    blog.save_theme("galaxy")
    st, head, body = call("GET", "/")
    check("themes: public home uses saved theme", "--bg:#1d1533" in body)
    check("themes: other themes not sent", "--bg:#e8f6fb" not in body and "--bg:#eef7ec" not in body
          and "linear-gradient(90deg,#ffd6e8" not in body)
    blog.save_theme("sunny")
    st, head, body = call("GET", "/")
    check("themes: sunny sends no overrides", "--bg:#1d1533" not in body and "--bg:#fff8ef" in body)

    # picker auth
    st, head, body = call("GET", "/editor/theme")
    check("picker: GET without password -> 401", st == 401, st)
    st, head, body = call("POST", "/editor/theme", None, "theme=ocean")
    _reload_settings()
    check("picker: POST without password -> 401, nothing saved",
          st == 401 and blog.current_theme() == "sunny", (st, blog.current_theme()))
    st, head, body = call("GET", "/editor/theme", AUTH)
    check("picker: GET with password -> 200", st == 200 and "Pick a theme" in body)
    n_cards = body.count('class="swatch')
    check("picker: one swatch card per theme", n_cards == len(keys), n_cards)
    for k in keys:
        if 'name="theme" value="{}"'.format(k) not in body:
            check("picker: card for " + k, False)
            break
    else:
        check("picker: card for every theme", True)

    # choose via POST
    st, head, body = call("POST", "/editor/theme", AUTH, "theme=candy")
    check("picker: POST candy -> 303", st == 303 and "Location: /editor/theme?msg=theme" in head, (st, head))
    _reload_settings()
    check("picker: candy saved to flash", blog.current_theme() == "candy")
    st, head, body = call("GET", "/")
    check("picker: public home shows candy", "--accent:#a0346b" in body)
    st, head, body = call("GET", "/editor/theme?msg=theme", AUTH)
    check("picker: saved message shown", "Theme saved: <strong>Candy</strong>" in body)
    check("picker: current card marked", 'value="candy" class="swatch current"' in body)

    st, head, body = call("POST", "/editor/theme", AUTH, "theme=%3Cscript%3E")
    _reload_settings()
    check("picker: bogus theme -> error, unchanged",
          "That theme doesn" in body and blog.current_theme() == "candy" and "<script>" not in body)

    st, head, body = call("GET", "/editor", AUTH)
    check("editor home: links to theme picker", 'href="/editor/theme"' in body and "Theme: Candy" in body)
    blog.save_theme("sunny")


def test_title_escaping():
    setup_secrets("kitty")
    fresh_store()
    old = blog.BLOG_TITLE
    check("title: default is My Blog", old == "My Blog", old)
    check("title: secrets without BLOG_TITLE uses the default",
          blog.blog_title() == "My Blog")
    blog.BLOG_TITLE = "Sam's Blog"
    for path, hdr in (("/", None), ("/editor", AUTH)):
        st, head, body = call("GET", path, hdr)
        check("title: {} shows Sam&#39;s Blog".format(path), "Sam&#39;s Blog" in body)
        check("title: {} has no raw apostrophe in title".format(path),
              "Sam's Blog" not in body)
    st, head, body = call("GET", "/")
    check("title: <title> escaped", "<title>Sam&#39;s Blog</title>" in body)
    check("title: welcome heading escaped", "Welcome to Sam&#39;s Blog!" in body)
    blog.BLOG_TITLE = '"><script>alert(1)</script>'
    st, head, body = call("GET", "/")
    check("title: injected HTML in title escaped", "<script>" not in body)
    blog.BLOG_TITLE = old
    # A non-empty secrets.BLOG_TITLE wins over the module default.
    f = open(SECRETS_DIR + "/secrets.py", "a")
    f.write('BLOG_TITLE = "Harbor Notes"\n')
    f.close()
    if "secrets" in sys.modules:
        del sys.modules["secrets"]
    check("title: secrets.BLOG_TITLE overrides the default",
          blog.blog_title() == "Harbor Notes")


def main():
    test_parser()
    test_forms()
    test_markup()
    test_store()
    test_routes()
    test_dates()
    test_themes()
    test_title_escaping()
    print()
    print("{} ({}) : {} passed, {} failed".format(
        "MicroPython" if IS_MPY else "CPython",
        ".".join(str(x) for x in sys.implementation.version[:3]),
        len(PASSED), len(FAILED)))
    if FAILED:
        print("failed:", FAILED)
        sys.exit(1)


main()
