#!/usr/bin/env python3
"""Draw an approximate preview of every WinForms form from its *.Designer.cs.

Student code is only read as text: nothing is built or executed.

Usage:
    python winforms_preview.py                     (opens a folder picker)
    python winforms_preview.py <folder> ...        (PNGs next to each form)
    python winforms_preview.py */                  (every folder here)
    python winforms_preview.py <folder> -o <dir>   (all PNGs in one folder)

Requires Pillow:  python -m pip install pillow
"""
import argparse
import base64
import glob
import io
import os
import re
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    from PIL import Image, ImageColor, ImageDraw, ImageFont
except ImportError:
    sys.exit("Pillow is missing. Install it with:  python -m pip install pillow")

SCALE = 2  # pixels per designer pixel, so text stays sharp in the PDF

# Projects are untrusted input: these limits are far above any real form.
MAX_SOURCE = 5_000_000       # bytes in a .cs file
MAX_RESX = 100_000_000       # bytes in a .resx file
MAX_SIDE = 5000              # designer pixels, form or control
MAX_AREA = 8_000_000         # designer pixels, form or control
MAX_IMAGE = 32_000_000       # pixels in one embedded image
MAX_IMAGES = 64_000_000      # pixels in all the embedded images of a form
MAX_PREVIEWS = 120_000_000   # pixels in all the previews of a form (one per tab page)
MAX_TABLE = 40_000           # height of the table in pixels
MAX_DEPTH = 20               # nested containers

# ---------------------------------------------------------------- tokenizer
TOKEN = re.compile(r'''
    (?P<skip>\s+|//[^\n]*|/\*.*?(?:\*/|\Z)|\#[^\n]*)
  | (?P<vstr>(?:\$@|@\$|@)"(?P<vbody>(?:[^"]|"")*)"?)
  | (?P<str>\$?"(?P<body>(?:\\.|[^"\\\n])*)"?)
  | (?P<char>'(?:\\.[0-9a-fA-F]*|[^'\\])')
  | (?P<num>0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[fFdDmMuUlL]*)
  | (?P<id>@?[^\W\d]\w*)
  | (?P<op>\+=|-=|::|=>|.)
''', re.X | re.S)

ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", '"': '"', "'": "'", "\\": "\\"}


def unescape(s):
    def one(m):
        g = m.group(1)
        if g[0] in "uUx" and len(g) > 1:
            n = int(g[1:], 16)
            return chr(n) if n <= sys.maxunicode else "\ufffd"
        return ESCAPES.get(g, g)
    s = re.sub(r"\\(u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|x[0-9a-fA-F]{1,4}|.)", one, s)
    # "\ud83d\ude00" is one character written as two halves
    return s.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def tokenize(text):
    out = []
    for m in TOKEN.finditer(text):
        kind, val = m.lastgroup, m.group()
        if kind == "skip":
            continue
        if kind == "vstr":
            kind, val = "str", m["vbody"].replace('""', '"')
        elif kind == "str":
            val = unescape(m["body"])
        elif kind == "char":
            kind, val = "str", unescape(val[1:-1])
        elif kind == "id":
            val = val.lstrip("@")
        out.append((kind, val))
    return out


# ---------------------------------------------------------------- expressions
class Name(tuple):
    """A dotted name such as button1.Location, without 'this'."""


class New:
    def __init__(self, type_, args, items):
        self.type, self.args, self.items = type_, args, items


class Call:
    def __init__(self, path, args):
        self.path, self.args = path, args


class Flags(list):
    pass


class Parser:
    def __init__(self, toks, strings=None):
        self.t, self.i = toks, 0
        self.strings, self.missing = strings or {}, []  # .resx strings, names not found there

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else ("eof", "")

    def isop(self, v, k=0):
        return self.peek(k) == ("op", v)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expect(self, v):
        if not self.isop(v):
            raise ValueError("expected " + v)
        self.i += 1

    def expr(self):
        v = self.unary()
        while self.isop("|") or self.isop("+") or self.isop("-"):
            op = self.take()[1]
            w = self.unary()
            if isinstance(v, (str, Flags)) and len(v) > (100_000 if isinstance(v, str) else 100):
                raise ValueError("expression too long")
            if op == "|":
                v = Flags((v if isinstance(v, Flags) else [v]) + [w])
            elif isinstance(v, str) or isinstance(w, str):
                v = str(v) + str(w)
            elif isinstance(v, (int, float)) and isinstance(w, (int, float)):
                v = v + w if op == "+" else v - w
        return v

    def is_cast(self):
        k = 1
        while self.peek(k)[0] == "id" or self.peek(k)[1] in (".", "::", "[", "]"):
            k += 1
        after = self.peek(k + 1)
        return k > 1 and self.isop(")", k) and (after[0] in ("id", "num", "str") or after[1] == "(")

    def args(self, close):
        out = []
        while not self.isop(close):
            out.append(self.expr())
            if not self.isop(","):
                break
            self.take()
        self.expect(close)
        return out

    def type_name(self):
        parts = []
        while self.peek()[0] == "id":
            parts.append(self.take()[1])
            if self.isop(".") or self.isop("::"):
                self.take()
            else:
                break
        if self.isop("<"):
            while not self.isop(">") and self.peek()[0] != "eof":
                self.take()
            self.take()
        return parts[-1] if parts else ""

    def unary(self):
        kind, val = self.peek()
        if self.isop("-"):
            self.take()
            v = self.unary()
            return -v if isinstance(v, (int, float)) else v
        if self.isop("("):
            if self.is_cast():
                while self.take() != ("op", ")"):
                    pass
                return self.unary()
            self.take()
            v = self.expr()
            self.expect(")")
            return self.postfix(v)
        if kind == "str":
            self.take()
            return val
        if kind == "num":
            self.take()
            if val.lower().startswith("0x"):
                return int(val, 16)
            n = val.rstrip("fFdDmMuUlL")
            return float(n) if any(c in n for c in ".eE") else int(n)
        if val == "new":
            self.take()
            type_ = self.type_name()
            args, items = [], []
            if self.isop("["):
                while self.take() not in (("op", "]"), ("eof", "")):
                    pass
            if self.isop("("):
                self.take()
                args = self.args(")")
            if self.isop("{"):
                self.take()
                items = self.args("}")
            return self.postfix(New(type_, args, items))
        if kind == "id":
            self.take()
            if val in ("true", "false"):
                return val == "true"
            if val == "null":
                return None
            if val in ("this", "global"):
                if self.isop(".") or self.isop("::"):
                    self.take()
                    return self.unary()
                return Name()
            return self.postfix(Name((val,)))
        raise ValueError("unexpected " + val)

    def postfix(self, v):
        while True:
            if (self.isop(".") or self.isop("::")) and self.peek(1)[0] == "id":
                self.take()
                member = self.take()[1]
                if isinstance(v, Name) and len(v) > 50:
                    raise ValueError("name too long")
                v = Name(v + (member,)) if isinstance(v, Name) else v
            elif self.isop("("):
                self.take()
                args = self.args(")")
                v = Call(v if isinstance(v, Name) else Name(), args)
                if v.path and v.path[-1] == "GetString" and args and isinstance(args[0], str):
                    if args[0] in self.strings:
                        v = self.strings[args[0]]
                    else:
                        self.missing.append(args[0])
            elif self.isop("["):
                self.take()
                self.args("]")
            else:
                return v


# ---------------------------------------------------------------- form model
class Node:
    def __init__(self, name, type_):
        self.name, self.type = name, type_
        self.props, self.events = {}, []
        self.children, self.items = [], []
        self.parent = None
        self.problem = None  # why it could not be drawn as written

    def add(self, child, bucket="children"):
        """Move child here: like in WinForms, the last container it is added to wins."""
        node, steps = self, 0
        while node is not None:
            if node is child or steps > 500:  # a container cannot end up inside itself
                return
            node, steps = node.parent, steps + 1
        if child.parent is not None:
            for siblings in (child.parent.children, child.parent.items):
                if child in siblings:
                    siblings.remove(child)
        child.parent = self
        getattr(self, bucket).append(child)


def readable(path, limit):
    """False for missing files, pipes and devices; an error for oversized files."""
    path = Path(path)
    if not path.is_file():
        return False
    if path.stat().st_size > limit:
        raise ValueError(f"{path.name} is too large")
    return True


def read_text(path):
    if not readable(path, MAX_SOURCE):
        raise ValueError("not a regular file")
    data = Path(path).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def body_statements(toks):
    """Token lists of the statements inside InitializeComponent()."""
    for i in range(len(toks) - 3):
        if (toks[i] == ("id", "InitializeComponent") and toks[i + 1] == ("op", "(")
                and toks[i + 2] == ("op", ")") and toks[i + 3] == ("op", "{")):
            break
    else:
        return None
    depth, stmts, cur = 0, [], []
    for j, tok in enumerate(toks[i + 4:], i + 5):  # toks[j] is the token after tok
        if tok[0] == "op":
            if tok[1] in "([{":
                depth += 1
            elif tok[1] in ")]}":
                if depth == 0:
                    break
                depth -= 1
                if tok[1] == "}" and depth == 0 and j < len(toks) and (toks[j][0] == "id" or toks[j][1] in "({"):
                    stmts.append(cur + [tok])  # end of a block such as if (...) { ... }
                    cur = []
                    continue
            elif tok[1] == ";" and depth == 0:
                stmts.append(cur)
                cur = []
                continue
        cur.append(tok)
    return stmts


MODIFIERS = {"private", "public", "protected", "internal", "static", "readonly", "volatile", "const", "new"}
BLOCKS = {"if", "else", "for", "foreach", "while", "do", "switch", "using", "try", "catch", "finally", "lock"}
PLAIN_TYPES = {"bool", "byte", "char", "decimal", "double", "float", "int", "long", "object", "short", "string",
               "uint", "ulong", "ushort", "sbyte", "var"}


def declared(toks, j):
    """(type, names) of a declaration such as 'Button a, b = null;' starting at toks[j]."""
    def at(k):
        return toks[k] if k < len(toks) else ("eof", "")

    while at(j)[0] == "id" and at(j + 1) in (("op", "."), ("op", "::")):
        j += 2
    type_, j, names = at(j), j + 1, []
    if at(j) == ("op", "?"):
        j += 1
    while type_[0] == "id" and at(j)[0] == "id":
        names.append(at(j)[1])
        j += 1
        if at(j) == ("op", "="):  # skip the initial value
            depth = 0
            while at(j)[0] != "eof" and (depth or at(j) not in (("op", ","), ("op", ";"))):
                if at(j)[0] == "op":
                    depth += (at(j)[1] in "([{") - (at(j)[1] in ")]}")
                j += 1
        if at(j) == ("op", ";"):
            return type_[1], names
        if at(j) != ("op", ","):
            break
        j += 1
    return "", []


def field_types(toks):
    """name -> type for the control fields declared in the class."""
    fields, depth, classes, pending, prev = {}, 0, [], False, ("op", "")
    for i, tok in enumerate(toks):
        if tok == ("id", "class"):
            pending = True
        elif tok == ("op", "{"):
            depth += 1
            if pending:
                classes.append(depth)
                pending = False
        elif tok == ("op", "}"):
            if classes and classes[-1] == depth:
                classes.pop()
            depth -= 1
        elif tok[0] == "id" and tok[1] not in MODIFIERS:
            member = classes and classes[-1] == depth and prev[0] == "op" and prev[1] in (";", "{", "}", "]")
            if member or (prev[0] == "id" and prev[1] in MODIFIERS):
                type_, names = declared(toks, i)
                if type_ not in PLAIN_TYPES:
                    fields.update((n, type_) for n in names)
        prev = tok
    return fields


def tree_lines(node):
    """Text of a TreeNode and of the nodes below it, indented."""
    return ([text_of(node)] + ["    " + i for i in node.items if isinstance(i, str)])[:500]


def parse_designer(path):
    toks = tokenize(read_text(path))
    stmts = body_statements(toks)
    if stmts is None:
        return None
    cls = next((toks[i + 1][1] for i, t in enumerate(toks[:-1]) if t == ("id", "class")), None)
    form = Node(cls or Path(path).name.split(".")[0], "Form")
    nodes = {n: Node(n, t) for n, t in field_types(toks).items() if n != "components"}
    local = {}  # variables declared inside the method: tree nodes, cell styles, ...
    images, strings, warnings = load_resources(path)

    def lookup(path_):
        """Split a dotted name into (target node, remaining property path)."""
        if path_ and path_[0] in nodes:
            node, rest = nodes[path_[0]], path_[1:]
        elif path_ and path_[0] in local:
            node, rest = local[path_[0]], path_[1:]
        else:
            node, rest = form, path_
        if rest and rest[0] in ("Panel1", "Panel2") and node.type == "SplitContainer":
            panel = next((c for c in node.children if c.name == rest[0]), None)
            if panel is None:
                panel = Node(rest[0], "SplitterPanel")
                node.add(panel)
            node, rest = panel, rest[1:]
        return node, rest

    def ref(v):
        return nodes.get(v[0]) if isinstance(v, Name) and len(v) == 1 else None

    def add_tree_nodes(node, values):
        for v in values:
            if isinstance(v, Name) and len(v) == 1 and v[0] in local:
                node.items += tree_lines(local[v[0]])
            elif isinstance(v, New) and v.type == "TreeNode":
                node.items += tree_lines(tree_node("", v))
            elif isinstance(v, str):
                node.items.append(v)
        del node.items[1000:]

    def tree_node(name, value):
        node = Node(name, "TreeNode")
        if value.args and isinstance(value.args[0], str):
            node.props["Text"] = value.args[0]
        for arg in value.args[1:]:
            if isinstance(arg, New):
                add_tree_nodes(node, arg.items)
        return node

    for toks_ in stmts:
        p = Parser(toks_, strings)
        try:
            if toks_ and toks_[0][0] == "id" and toks_[0][1] in BLOCKS:
                raise ValueError("only plain statements are read")
            # local declarations such as "TreeNode treeNode1 = new TreeNode(...)"
            k = 0
            while p.peek(k)[0] == "id" and p.peek(k + 1)[1] in (".", "::"):
                k += 2
            if p.peek(k)[0] == "id" and p.peek(k + 1)[0] == "id" and p.peek()[1] != "new":
                name = p.peek(k + 1)[1]
                local[name] = Node(name, p.peek(k)[1])
                p.i += k + 2
                if p.isop("=") and ("id", "TreeNode") in toks_:
                    p.take()
                    value = p.expr()
                    if isinstance(value, New) and value.type == "TreeNode":
                        local[name] = tree_node(name, value)
                continue
            lhs = p.expr()
            if p.isop("="):
                p.take()
                value = p.expr()
                if not isinstance(lhs, Name) or not lhs:
                    continue
                if len(lhs) == 1 and lhs[0] in nodes:
                    if isinstance(value, New):
                        nodes[lhs[0]].type = value.type
                    continue
                node, rest = lookup(lhs)
                if rest:
                    node.props[".".join(rest)] = value
            elif p.isop("+="):
                p.take()
                if ("op", "=>") in toks_ or p.peek() == ("id", "delegate"):
                    value = None
                else:
                    value = p.expr()
                if isinstance(value, New) and value.args:
                    value = value.args[0]
                node, rest = lookup(lhs)
                if rest:
                    handler = value[-1] if isinstance(value, Name) and value else "(lambda)"
                    node.events.append((rest[-1], handler))
            elif isinstance(lhs, Call) and lhs.path:
                method, target = lhs.path[-1], lhs.path[:-1]
                if method == "ApplyResources":
                    warnings.append("form is Localizable: properties live in the .resx and are not drawn")
                if method not in ("Add", "AddRange") or not target:
                    continue
                collection = target[-1]
                node, rest = lookup(Name(target[:-1]))
                if rest:
                    continue
                values = lhs.args
                if method == "AddRange" and values and isinstance(values[0], New):
                    values = values[0].items
                elif method == "Add":
                    values = values[:1]
                if collection == "Nodes":
                    add_tree_nodes(node, values)
                    continue
                for v in values:
                    child = ref(v)
                    if collection in ("Controls", "TabPages") and child:
                        node.add(child)
                    elif child:
                        node.add(child, "items")
                    elif isinstance(v, str):
                        node.items.append(v)
        except (ValueError, IndexError, RecursionError):
            warnings.append("skipped a statement: " + " ".join(v for _, v in toks_[:8]))
        warnings += [f"text not found in the .resx: {name}" for name in p.missing]
    return form, nodes, images, warnings


# ---------------------------------------------------------------- resources
# No EPS (Pillow would run Ghostscript on it) and no other exotic formats.
IMAGE_FORMATS = ("PNG", "JPEG", "GIF", "BMP", "ICO", "TIFF")


def load_resources(designer):
    """Images and strings in the form's .resx, keyed like 'pictureBox1.Image'."""
    resx = Path(str(designer)[:-len(".Designer.cs")] + ".resx")
    images, strings, warnings, pixels = {}, {}, [], 0
    try:
        if not readable(resx, MAX_RESX):
            return images, strings, warnings
        for data in ET.parse(resx).getroot().iter("data"):
            name = data.get("name")
            if "bytearray" not in data.get("mimetype", ""):
                if not data.get("mimetype") and not data.get("type"):
                    strings[name] = data.findtext("value", "")
                continue
            try:
                raw = base64.b64decode(data.findtext("value", ""))
                image = Image.open(io.BytesIO(raw), formats=IMAGE_FORMATS)
                size = image.width * image.height
                if size > MAX_IMAGE or pixels + size > MAX_IMAGES:
                    warnings.append(f"image too large, not drawn: {name}")
                    continue
                images[name] = image.convert("RGBA")
                pixels += size
            except Exception:
                pass  # icon streams and other non-image blobs
    except (ET.ParseError, ValueError, LookupError, OSError) as exc:
        warnings.append(f".resx not read: {exc}")
    return images, strings, warnings


# ---------------------------------------------------------------- value helpers
SYSTEM_COLORS = {  # Windows 10/11 default theme
    "activeborder": "#b4b4b4", "activecaption": "#99b4d1", "activecaptiontext": "#000000",
    "appworkspace": "#ababab", "buttonface": "#f0f0f0", "buttonhighlight": "#ffffff",
    "buttonshadow": "#a0a0a0", "control": "#f0f0f0", "controldark": "#a0a0a0",
    "controldarkdark": "#696969", "controllight": "#e3e3e3", "controllightlight": "#ffffff",
    "controltext": "#000000", "desktop": "#000000", "gradientactivecaption": "#b9d1ea",
    "gradientinactivecaption": "#d7e4f2", "graytext": "#6d6d6d", "highlight": "#0078d7",
    "highlighttext": "#ffffff", "hottrack": "#0066cc", "inactiveborder": "#f4f7fc",
    "inactivecaption": "#bfcddb", "inactivecaptiontext": "#000000", "info": "#ffffe1",
    "infotext": "#000000", "menu": "#f0f0f0", "menubar": "#f0f0f0", "menuhighlight": "#3399ff",
    "menutext": "#000000", "scrollbar": "#c8c8c8", "window": "#ffffff", "windowframe": "#646464",
    "windowtext": "#000000",
}


def color(v, default):
    try:
        if isinstance(v, Call) and v.path[-1] == "FromArgb":
            nums = [int(a) for a in v.args if isinstance(a, (int, float))]
            if len(v.args) in (2, 4) and nums and nums[0] == 0:  # fully transparent
                return default
            if len(v.args) == 2 and len(nums) == 1:  # (alpha, color): alpha is ignored
                return color(v.args[1], default)
            if len(nums) == 1:
                n = nums[0] & 0xFFFFFF
                return (n >> 16, n >> 8 & 255, n & 255)
            return tuple(min(max(n, 0), 255) for n in nums[-3:]) if len(nums) >= 3 else default
        if isinstance(v, Call) and v.path[-1] == "FromName":
            v = Name((v.args[0],))
        if isinstance(v, Name):
            name = v[-1].lower()
            if name == "transparent":
                return default
            if "SystemColors" in v:
                return ImageColor.getrgb(SYSTEM_COLORS[name])
            return ImageColor.getrgb(name)
    except (KeyError, ValueError, IndexError, TypeError, OverflowError):
        pass
    return default


def number(v, default=0):
    """An int in the range WinForms accepts for coordinates, or the default."""
    if isinstance(v, (int, float)) and v == v:
        return int(min(max(v, -32768), 32767))
    return default


def limit(w, h):
    """Cap a size, so that a bogus one cannot use up the memory."""
    w, h = min(w, MAX_SIDE), min(h, MAX_SIDE)
    return (w, MAX_AREA // w) if w > 0 and w * h > MAX_AREA else (w, h)


def pair(v, default):
    """Point / Size."""
    if isinstance(v, New):
        n = [a for a in v.args if isinstance(a, (int, float))]
        if len(n) == 2:
            return number(n[0]), number(n[1])
    return default


def member(v, default=""):
    """Last part of an enum value: ContentAlignment.MiddleCenter -> MiddleCenter."""
    return v[-1] if isinstance(v, Name) and v else default


def text_of(node, default=""):
    v = node.props.get("Text", default)
    return v if isinstance(v, str) else default


# ---------------------------------------------------------------- fonts
FONT_FILES = {  # family -> (regular, bold, italic, bold italic)
    "microsoft sans serif": ("micross.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "segoe ui": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"),
    "courier new": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    "times new roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "tahoma": ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf", "tahomabd.ttf"),
    "comic sans ms": ("comic.ttf", "comicbd.ttf", "comici.ttf", "comicz.ttf"),
}
# tried in order when the requested family is not installed (Windows, macOS, Linux names)
FALLBACKS = (
    ("segoeui.ttf", "arial.ttf", "dejavusans.ttf", "liberationsans-regular.ttf", "helvetica.ttc"),
    ("segoeuib.ttf", "arialbd.ttf", "arial bold.ttf", "dejavusans-bold.ttf", "liberationsans-bold.ttf"),
    ("segoeuii.ttf", "ariali.ttf", "arial italic.ttf", "dejavusans-oblique.ttf", "liberationsans-italic.ttf"),
    ("segoeuiz.ttf", "arialbi.ttf", "arial bold italic.ttf", "dejavusans-boldoblique.ttf",
     "liberationsans-bolditalic.ttf"),
)
_font_cache = {}
_font_paths = None
basic_font_only = False  # True when no system font could be loaded


def font_paths():
    """lower-case file name -> full path, for every installed font."""
    global _font_paths
    if _font_paths is None:
        windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
        local = os.environ.get("LOCALAPPDATA")
        folders = [os.path.join(windir, "Fonts"), "/mnt/c/Windows/Fonts", "/Library/Fonts",
                   "/System/Library/Fonts", "~/Library/Fonts", "/usr/share/fonts",
                   "/usr/local/share/fonts", "~/.fonts"]
        if local:
            folders.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
        _font_paths = {}
        for folder in folders:
            for base, _, files in os.walk(os.path.expanduser(folder)):
                for name in files:
                    _font_paths.setdefault(name.lower(), os.path.join(base, name))
    return _font_paths


def load_font(family, points, bold=False, italic=False):
    global basic_font_only
    px = max(6, round(min(points, 400) * 96 / 72 * SCALE))
    key = (family.lower(), px, bold, italic)
    if key not in _font_cache:
        idx = bold + 2 * italic
        names = [FONT_FILES[family.lower()][idx]] if family.lower() in FONT_FILES else []
        for name in names + list(FALLBACKS[idx]) + list(FALLBACKS[0]):
            try:
                _font_cache[key] = ImageFont.truetype(font_paths().get(name, name), px)
                break
            except OSError:
                continue
        else:
            basic_font_only = True
            _font_cache[key] = ImageFont.load_default(px)
    return _font_cache[key]


def clean(s):
    """Pillow's built-in font has no accented letters, so spell them in plain ASCII."""
    if not basic_font_only:
        return s
    s = s.translate(str.maketrans("—–’‘“”«»•→", "--''\"\"\"\"*>"))
    s = re.sub("([àèéìòù])(?!\\w)", lambda m: unicodedata.normalize("NFD", m[1])[0] + "'", s)
    return unicodedata.normalize("NFKD", s).encode("ascii", "replace").decode()


def font_spec(node, default):
    v = node.props.get("Font")
    if isinstance(v, New) and len(v.args) >= 2:
        family, size = v.args[0], v.args[1]
        if isinstance(family, str) and isinstance(size, (int, float)):
            style = v.args[2] if len(v.args) > 2 else None
            styles = [member(s) for s in (style if isinstance(style, Flags) else [style])]
            return family, size, "Bold" in styles, "Italic" in styles
    return default


# ---------------------------------------------------------------- drawing
class Canvas:
    """ImageDraw wrapper working in designer pixels."""

    def __init__(self, w, h, bg, zoom=1):
        self.img = Image.new("RGB", (max(1, w) * SCALE, max(1, h) * SCALE), bg)
        self.d = ImageDraw.Draw(self.img)
        self.depth = 0  # containers being drawn
        self.zoom = zoom  # display scaling the form was designed at

    def font(self, family, points, bold=False, italic=False):
        return load_font(family, points * self.zoom, bold, italic)

    def rect(self, x, y, w, h, fill=None, outline=None, width=1, radius=0):
        if w <= 0 or h <= 0:
            return
        box = [x * SCALE, y * SCALE, (x + w) * SCALE - 1, (y + h) * SCALE - 1]
        self.d.rounded_rectangle(box, radius * SCALE, fill, outline, width * SCALE)

    def line(self, x1, y1, x2, y2, fill, width=1):
        self.d.line([x1 * SCALE, y1 * SCALE, x2 * SCALE, y2 * SCALE], fill, width * SCALE)

    def poly(self, points, fill):
        self.d.polygon([(x * SCALE, y * SCALE) for x, y in points], fill)

    def ellipse(self, x, y, w, h, fill=None, outline=None):
        self.d.ellipse([x * SCALE, y * SCALE, (x + w) * SCALE, (y + h) * SCALE], fill, outline, SCALE)

    def measure(self, s, font):
        lines = [t[:1000] for t in clean(s).split("\n")[:500]]
        return (int(max(self.d.textlength(t, font) for t in lines) / SCALE) + 1,
                int(len(lines) * sum(font.getmetrics()) / SCALE) + 1)

    def text(self, x, y, w, h, s, font, fill, align="MiddleLeft"):
        """Draw text aligned in a box, clipped to it like a real control."""
        if not s or w <= 0 or h <= 0:
            return
        layer = Image.new("L", (w * SCALE, h * SCALE), 0)
        d = ImageDraw.Draw(layer)
        line_h = sum(font.getmetrics())
        lines = []
        for para in clean(s[:20_000]).replace("\r", "").split("\n"):
            if h * SCALE < 2 * line_h:  # no room to wrap
                lines.append(para[:1000])
                continue
            cur = ""
            for word in para.split(" "):
                trial = (cur + " " + word) if cur else word
                if cur and d.textlength(trial, font) > w * SCALE:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            lines.append(cur)
        total = line_h * len(lines)
        ty = 0 if "Top" in align else (h * SCALE - total) if "Bottom" in align else (h * SCALE - total) / 2
        for line in lines:
            tw = d.textlength(line, font)
            tx = w * SCALE - tw if "Right" in align else (w * SCALE - tw) / 2 if "Center" in align else 0
            d.text((tx, ty), line, 255, font)
            ty += line_h
        self.img.paste(fill, (x * SCALE, y * SCALE), layer)

    def picture(self, x, y, w, h, image, mode):
        if w <= 0 or h <= 0:
            return
        bw, bh = w * SCALE, h * SCALE
        if mode in ("StretchImage", "Stretch"):
            image = image.resize((bw, bh))
            pos = (0, 0)
        elif mode == "Zoom":
            r = min(bw / image.width, bh / image.height)
            image = image.resize((max(1, int(image.width * r)), max(1, int(image.height * r))))
            pos = ((bw - image.width) // 2, (bh - image.height) // 2)
        else:
            center = mode in ("CenterImage", "Center")
            # crop to the visible part before enlarging
            vw, vh = min(image.width, w), min(image.height, h)
            left, top = ((image.width - vw) // 2, (image.height - vh) // 2) if center else (0, 0)
            image = image.crop((left, top, left + vw, top + vh)).resize((vw * SCALE, vh * SCALE))
            pos = ((bw - vw * SCALE) // 2, (bh - vh * SCALE) // 2) if center else (0, 0)
        layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        layer.paste(image, pos)
        self.img.paste(layer, (x * SCALE, y * SCALE), layer)


DEFAULT_SIZE = {
    "Button": (75, 23), "TextBox": (100, 23), "ComboBox": (121, 23), "ListBox": (120, 96),
    "Panel": (200, 100), "GroupBox": (200, 100), "PictureBox": (100, 50), "CheckBox": (80, 19),
    "RadioButton": (94, 19), "NumericUpDown": (120, 23), "DataGridView": (240, 150),
    "ProgressBar": (100, 23), "TabControl": (200, 100), "DateTimePicker": (200, 23),
}
NON_VISUAL = ("Timer", "Dialog", "ImageList", "ToolTip", "BindingSource", "BackgroundWorker",
              "ErrorProvider", "NotifyIcon", "ContextMenuStrip", "SerialPort", "PrintDocument",
              "FileSystemWatcher", "Process", "DataSet", "HelpProvider", "EventLog")
WHITE_BG = ("TextBox", "RichTextBox", "MaskedTextBox", "ComboBox", "ListBox", "CheckedListBox",
            "NumericUpDown", "DomainUpDown", "DateTimePicker", "ListView", "TreeView", "MonthCalendar")


def is_visual(node):
    if node.type.startswith("DataGridView") and node.type != "DataGridView":
        return False
    return not any(node.type.endswith(s) for s in NON_VISUAL)


def size_of(c, node, font):
    if "Size" in node.props:
        w, h = pair(node.props["Size"], (100, 23))
        if node.props.get("AutoSize") is True and node.type in ("Label", "LinkLabel"):
            tw, th = c.measure(text_of(node) or " ", font)  # our font may be wider than Windows'
            w, h = max(w, tw), max(h, th)
        return w, h
    if node.type in ("Label", "LinkLabel", "CheckBox", "RadioButton"):
        w, h = c.measure(text_of(node) or " ", font)
        return (w + (20 if node.type in ("CheckBox", "RadioButton") else 6), h)
    return DEFAULT_SIZE.get(node.type, (100, 23))


def draw_control(c, node, x, y, w, h, inherited, bg, ink, images, tabs):
    """inherited, bg and ink are the parent's font, background and text color."""
    spec = font_spec(node, inherited)
    font = c.font(*spec)
    p, t = node.props, node.type
    own_bg = color(p.get("BackColor"), (255, 255, 255) if t in WHITE_BG else bg)
    own_fg = fg = color(p.get("ForeColor"), (0, 0, 0) if t in WHITE_BG else ink)
    if p.get("Enabled") is False:
        fg = (130, 130, 130)
    text = text_of(node)
    border = (122, 122, 122)
    image = images.get(f"{node.name}.Image")
    background = images.get(f"{node.name}.BackgroundImage")
    custom_bg = "BackColor" in p

    def backdrop(fill):
        c.rect(x, y, w, h, fill=fill)
        if background:
            c.picture(x, y, w, h, background, member(p.get("BackgroundImageLayout"), "Tile"))

    def arrow(ax, ay, down=True):
        d = 3 if down else -3
        c.poly([(ax - 4, ay - d / 2), (ax + 4, ay - d / 2), (ax, ay + d)], (60, 60, 60))

    if t == "Button":
        flat = member(p.get("FlatStyle")) in ("Flat", "Popup")
        c.rect(x, y, w, h, fill=own_bg if custom_bg else (225, 225, 225), outline=(150, 150, 150),
               radius=0 if flat else 3)
        if background:
            c.picture(x, y, w, h, background, member(p.get("BackgroundImageLayout"), "Tile"))
        if image:
            c.picture(x + 2, y + 2, w - 4, h - 4, image, "CenterImage")
        c.text(x + 3, y + 1, w - 6, h - 2, text.replace("&", ""), font, fg,
               member(p.get("TextAlign"), "MiddleCenter"))
    elif t in ("Label", "LinkLabel"):
        if custom_bg:
            c.rect(x, y, w, h, fill=own_bg)
        if member(p.get("BorderStyle")) not in ("", "None"):
            c.rect(x, y, w, h, outline=border)
        if image:
            c.picture(x, y, w, h, image, "CenterImage")
        c.text(x, y, w, h, text, font, (0, 102, 204) if t == "LinkLabel" else fg,
               member(p.get("TextAlign"), "TopLeft"))
    elif t in ("TextBox", "RichTextBox", "MaskedTextBox"):
        c.rect(x, y, w, h, fill=own_bg, outline=border)
        multi = p.get("Multiline") is True or t == "RichTextBox"
        shown, shade = text, fg
        if not shown and isinstance(p.get("PlaceholderText"), str):
            shown, shade = p["PlaceholderText"], (130, 130, 130)
        if p.get("PasswordChar") or p.get("UseSystemPasswordChar") is True:
            shown = "*" * len(shown)
        h_align = member(p.get("TextAlign"), "Left")
        c.text(x + 3, y + 2, w - 6, h - 4, shown, font, shade, ("Top" if multi else "Middle") + h_align)
    elif t in ("CheckBox", "RadioButton"):
        if custom_bg:
            c.rect(x, y, w, h, fill=own_bg)
        cy = y + h // 2 - 6
        if t == "CheckBox":
            c.rect(x, cy, 13, 13, fill=(255, 255, 255), outline=(60, 60, 60))
            if p.get("Checked") is True:
                c.line(x + 3, cy + 6, x + 5, cy + 9, (0, 0, 0), 2)
                c.line(x + 5, cy + 9, x + 10, cy + 3, (0, 0, 0), 2)
        else:
            c.ellipse(x, cy, 12, 12, fill=(255, 255, 255), outline=(60, 60, 60))
            if p.get("Checked") is True:
                c.ellipse(x + 3, cy + 3, 6, 6, fill=(0, 0, 0))
        c.text(x + 17, y, w - 17, h, text.replace("&", ""), font, fg)
    elif t in ("ComboBox", "DateTimePicker", "NumericUpDown", "DomainUpDown"):
        c.rect(x, y, w, h, fill=own_bg, outline=border)
        if t == "NumericUpDown":
            v = p.get("Value")
            if isinstance(v, New) and v.args and isinstance(v.args[0], New):
                v = v.args[0].items[0] if v.args[0].items else 0  # decimal(new int[] {..})
            shown = str(v if isinstance(v, (int, float)) else 0)
            arrow(x + w - 9, y + h // 2 - 5, False)
            arrow(x + w - 9, y + h // 2 + 5)
        else:
            shown = text or ("dd/mm/yyyy" if t == "DateTimePicker" else "")
            arrow(x + w - 10, y + h // 2)
        c.text(x + 3, y, w - 22, h, shown, font, fg)
    elif t in ("ListBox", "CheckedListBox", "TreeView", "ListView"):
        c.rect(x, y, w, h, fill=own_bg, outline=border)
        row = c.measure("Ag", font)[1] + 1
        columns = [i for i in node.items if isinstance(i, Node)]
        if columns:
            cx = x + 1
            for col in columns:
                cw = min(number(col.props.get("Width"), 60), x + w - 1 - cx)
                c.rect(cx, y + 1, cw, row + 4, fill=(240, 240, 240), outline=(200, 200, 200))
                c.text(cx + 3, y + 1, cw - 6, row + 4, text_of(col), font, fg)
                cx += max(cw, 0)
        for n, item in enumerate(i for i in node.items if isinstance(i, str)):
            if (n + 1) * row > h - 4:
                break
            off = 0
            if t == "CheckedListBox":
                c.rect(x + 3, y + 4 + n * row, 11, 11, outline=(60, 60, 60))
                off = 15
            elif t == "TreeView":
                off = 4 * (len(item) - len(item.lstrip()))
            c.text(x + 3 + off, y + 2 + n * row, w - 6 - off, row, item, font, fg)
        if not node.items:
            c.text(x + 3, y + 2, w - 6, row, f"({node.name})", font, (150, 150, 150))
    elif t == "DataGridView":
        backdrop(color(p.get("BackgroundColor"), (171, 171, 171)))
        c.rect(x, y, w, h, outline=border)
        head = round(22 * c.zoom)
        c.rect(x + 1, y + 1, w - 2, head, fill=(245, 245, 245), outline=(200, 200, 200))
        cx = x + 1 + (0 if p.get("RowHeadersVisible") is False else 41)
        for col in (i for i in node.items if isinstance(i, Node)):
            cw = min(number(col.props.get("Width"), 100), x + w - 1 - cx)
            if cw <= 0:
                break
            c.rect(cx, y + 1, cw, head, outline=(200, 200, 200))
            header = col.props.get("HeaderText", "")
            c.text(cx + 3, y + 1, cw - 6, head, str(header), font, (0, 0, 0))
            cx += cw
    elif t == "PictureBox":
        backdrop(own_bg)
        if image:
            c.picture(x, y, w, h, image, member(p.get("SizeMode"), "Normal"))
        if custom_bg is False and not image and not background:
            c.rect(x, y, w, h, outline=(150, 150, 150))
            missing = "[image]" if "Image" in p or "BackgroundImage" in p else f"({node.name})"
            c.text(x, y, w, h, missing, font, (130, 130, 130), "MiddleCenter")
        elif member(p.get("BorderStyle")) not in ("", "None"):
            c.rect(x, y, w, h, outline=border)
    elif t == "GroupBox":
        backdrop(own_bg)
        th = c.measure("Ag", font)[1]
        c.rect(x, y + th // 2, w, h - th // 2, outline=(200, 200, 200))
        if text:
            tw = c.measure(text, font)[0]
            c.rect(x + 7, y, tw + 4, th, fill=own_bg)
            c.text(x + 9, y, tw + 2, th, text, font, fg)
    elif t == "ProgressBar":
        c.rect(x, y, w, h, fill=(230, 230, 230), outline=(188, 188, 188))
        value, top = p.get("Value", 0), p.get("Maximum", 100)
        if isinstance(value, int) and isinstance(top, int) and top > 0:
            c.rect(x + 1, y + 1, int((w - 2) * min(value / top, 1)), h - 2, fill=(6, 176, 37))
    elif t == "TrackBar":
        c.rect(x + 8, y + 12, w - 16, 4, fill=(231, 234, 234), outline=(200, 200, 200))
        lo, hi, v = p.get("Minimum", 0), p.get("Maximum", 10), p.get("Value", 0)
        frac = (v - lo) / (hi - lo) if all(isinstance(n, int) for n in (lo, hi, v)) and hi > lo else 0
        c.rect(x + 8 + int((w - 24) * min(max(frac, 0), 1)), y + 4, 8, 20, fill=(0, 122, 217))
    elif t in ("HScrollBar", "VScrollBar"):
        c.rect(x, y, w, h, fill=(240, 240, 240), outline=(200, 200, 200))
    elif t in ("MenuStrip", "ToolStrip", "StatusStrip"):
        c.rect(x, y, w, h, fill=own_bg)
        c.line(x, y + h - 1, x + w, y + h - 1, (210, 210, 210))
        cx = x + 4
        for item in (i for i in node.items if isinstance(i, Node)):
            ispec = font_spec(item, spec)
            ifont = c.font(*ispec)
            label = text_of(item).replace("&", "")
            if item.type == "ToolStripSeparator":
                c.line(cx + 2, y + 4, cx + 2, y + h - 4, (180, 180, 180))
                cx += 7
                continue
            iw = max(c.measure(label, ifont)[0] + 12, 22)
            if "Image" in item.props and t == "ToolStrip":
                pic = images.get(f"{item.name}.Image")
                if pic:
                    c.picture(cx, y + 3, 18, h - 6, pic, "Zoom")
                else:
                    c.rect(cx + 2, y + 4, h - 8, h - 8, outline=(130, 130, 130))
                iw = h
            else:
                if item.type in ("ToolStripButton", "ToolStripTextBox", "ToolStripComboBox"):
                    iw = max(iw, pair(item.props.get("Size"), (iw, 0))[0])
                    c.rect(cx, y + 2, iw, h - 4, outline=(180, 180, 180))
                c.text(cx + 5, y, iw - 8, h, label, ifont, color(item.props.get("ForeColor"), fg))
            cx += iw
    elif t == "TabControl":
        pages = tab_pages(node)
        c.rect(x, y, w, h, fill=(255, 255, 255), outline=(200, 200, 200))
        cx, head = x + 2, round(20 * c.zoom)
        selected = tabs.get(node.name, 0)
        for n, page in enumerate(pages):
            label = text_of(page) or page.name
            tw = c.measure(label, font)[0] + 14
            c.rect(cx, y + 2, tw, head, fill=(255, 255, 255) if n == selected else (230, 230, 230),
                   outline=(190, 190, 190))
            c.text(cx, y + 2, tw, head, label, font, fg, "MiddleCenter")
            cx += tw
        if pages:
            page = pages[min(selected, len(pages) - 1)]
            draw_control(c, page, x + 4, y + head + 3, w - 8, h - head - 7, spec, (255, 255, 255), own_fg, images, tabs)
        return
    elif t == "SplitContainer":
        backdrop(own_bg)
        horizontal = member(p.get("Orientation")) == "Horizontal"
        dist = number(p.get("SplitterDistance"), (h if horizontal else w) // 2)
        sw = number(p.get("SplitterWidth"), 4)
        for panel in node.children:
            first = panel.name == "Panel1"
            if horizontal:
                box = (x, y, w, dist) if first else (x, y + dist + sw, w, h - dist - sw)
            else:
                box = (x, y, dist, h) if first else (x + dist + sw, y, w - dist - sw, h)
            draw_control(c, panel, *box, spec, own_bg, own_fg, images, tabs)
        return
    elif t == "SplitterPanel":
        backdrop(own_bg)
        c.rect(x, y, w, h, outline=(200, 200, 200))
    elif t in ("Panel", "FlowLayoutPanel", "TableLayoutPanel", "TabPage"):
        backdrop(own_bg)
        if member(p.get("BorderStyle")) not in ("", "None"):
            c.rect(x, y, w, h, outline=border)
        elif not custom_bg and not background and t != "TabPage":
            c.rect(x, y, w, h, outline=(205, 205, 205))  # faint guide, as in the designer
    else:  # custom or unsupported control
        c.rect(x, y, w, h, fill=own_bg, outline=(120, 120, 200))
        c.text(x, y, w, h, f"{node.name} ({t})", font, (80, 80, 160), "MiddleCenter")

    paint_children(c, node, x, y, w, h, spec, own_bg, own_fg, images, tabs)


def paint_children(c, parent, x, y, w, h, spec, bg, ink, images, tabs):
    """Children are clipped to their parent. The first one added is on top."""
    visual = [n for n in parent.children if is_visual(n)]
    if not visual or w <= 0 or h <= 0:
        return
    if c.depth >= MAX_DEPTH:
        parent.problem = "too many nested containers"
        return
    box = (x * SCALE, y * SCALE, (x + w) * SCALE, (y + h) * SCALE)
    before = c.img.copy()
    c.depth += 1
    for node in reversed(visual):
        try:
            cx, cy = pair(node.props.get("Location"), (0, 0))
            cw, ch = limit(*size_of(c, node, c.font(*font_spec(node, spec))))
            draw_control(c, node, x + cx, y + cy, cw, ch, spec, bg, ink, images, tabs)
        except Exception as exc:  # one odd control must not lose the whole form
            node.problem = f"{type(exc).__name__}: {exc}"
    c.depth -= 1
    inside = c.img.crop(box)
    c.img.paste(before)
    c.img.paste(inside, box[:2])


SEGOE = ("Segoe UI", 9, False, False)  # default font since .NET Core 3.0
SANS = ("Microsoft Sans Serif", 8.25, False, False)  # .NET Framework default
# AutoScaleDimensions of a form with a default font -> (font, display scaling)
DESIGNED_AT = {
    (6, 13): (SANS, 1), (8, 16): (SANS, 1.25), (9, 20): (SANS, 1.5), (12, 25): (SANS, 2),
    (7, 15): (SEGOE, 1), (8, 20): (SEGOE, 1.25), (10, 25): (SEGOE, 1.5), (13, 32): (SEGOE, 2),
}


def base_font(form):
    """Font of the form and display scaling it was designed at (1 when not recognizable)."""
    dims = form.props.get("AutoScaleDimensions")
    dims = tuple(dims.args) if isinstance(dims, New) else ()
    if len(dims) != 2 or not all(isinstance(n, (int, float)) for n in dims):
        return font_spec(form, SEGOE), 1
    if member(form.props.get("AutoScaleMode")) == "Dpi":
        zoom = dims[0] / 96
        return font_spec(form, SEGOE), zoom if zoom in (1.25, 1.5, 1.75, 2) else 1
    default, zoom = DESIGNED_AT.get(dims, (SEGOE, 1))
    spec = font_spec(form, default)
    return spec, zoom if spec == default else 1  # another font changes the dimensions too


def render_form(form, images, tabs):
    spec, zoom = base_font(form)
    w, h = pair(form.props.get("ClientSize"), pair(form.props.get("Size"), (800, 450)))
    if limit(w, h) != (w, h):
        form.problem = f"size {w}x{h} reduced"
        w, h = limit(w, h)
    bg = color(form.props.get("BackColor"), (240, 240, 240))
    body = Canvas(w, h, bg, zoom)
    if f"$this.BackgroundImage" in images:
        body.picture(0, 0, w, h, images["$this.BackgroundImage"],
                     member(form.props.get("BackgroundImageLayout"), "Tile"))
    paint_children(body, form, 0, 0, w, h, spec, bg, color(form.props.get("ForeColor"), (0, 0, 0)), images, tabs)
    if form.type == "UserControl" or member(form.props.get("FormBorderStyle")) == "None":
        frame = Canvas(w + 2, h + 2, (120, 120, 120))
        frame.img.paste(body.img, (SCALE, SCALE))
        return frame
    bar = 30
    win = Canvas(w + 2, h + bar + 1, (120, 120, 120))
    win.rect(1, 1, w, bar - 1, fill=(255, 255, 255))
    title = load_font("Segoe UI", 9)
    win.text(9, 1, w - 100, bar - 1, text_of(form), title, (0, 0, 0))
    if w >= 120:  # minimise, maximise, close: drawn, so no special characters needed
        ink, mid = (0, 0, 0), bar // 2
        win.line(w - 86, mid, w - 76, mid, ink)
        win.rect(w - 54, mid - 5, 10, 10, outline=ink)
        win.line(w - 22, mid - 5, w - 12, mid + 5, ink)
        win.line(w - 22, mid + 5, w - 12, mid - 5, ink)
    win.img.paste(body.img, (SCALE, bar * SCALE))
    return win


# ---------------------------------------------------------------- table
QUIET = {"Name", "Text", "Location", "Size", "TabIndex", "TabStop", "UseVisualStyleBackColor",
         "AutoScaleDimensions", "AutoScaleMode", "ClientSize", "UseCompatibleStateImageBehavior",
         "FormattingEnabled", "components", "ColumnHeadersHeightSizeMode", "PerformLayout", "ImageScalingSize"}


def describe(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return f'"{v}"'
    if isinstance(v, (int, float)):
        return f"{v:g}"
    if isinstance(v, Flags):
        return " | ".join(describe(i) for i in v)
    if isinstance(v, Name):
        return v[-1] if v else "this"
    if isinstance(v, New):
        if v.type == "Font" and len(v.args) >= 2:
            extra = f", {describe(v.args[2])}" if len(v.args) > 2 and isinstance(v.args[2], (Name, Flags)) else ""
            return f"{v.args[0]} {describe(v.args[1])}pt{extra}"
        if v.type.lower() == "decimal" and v.args and isinstance(v.args[0], New) and v.args[0].items:
            return describe(v.args[0].items[0])
        return f"({', '.join(describe(a) for a in v.args)})" if v.args else v.type
    if isinstance(v, Call) and v.path:
        if v.path[-1] == "GetObject":
            return "(resource)"
        return f"{v.path[-1]}({', '.join(describe(a) for a in v.args)})"
    return "null" if v is None else "?"


def table_rows(form, nodes):
    rows, seen = [], set()

    def position(n):
        x, y = pair(n.props.get("Location"), (0, 0))
        return y, x

    def walk(node, depth):
        seen.add(node.name)
        props = [f"{k}={describe(v)}" for k, v in node.props.items() if k not in QUIET]
        strings = [i for i in node.items if isinstance(i, str)]
        if strings:
            props.append("Items=[" + ", ".join(i.strip() if node.type == "TreeView" else i for i in strings) + "]")
        if "HeaderText" in node.props:
            props = [p for p in props if not p.startswith("Width=")]
        text = node.props.get("Text")
        rows.append((depth, [node.name, node.type, text if isinstance(text, str) else "",
                             "; ".join(props), "\n".join(f"{e} -> {h}" for e, h in node.events)]))
        for child in sorted(node.children, key=position) + [i for i in node.items if isinstance(i, Node)]:
            walk(child, depth + 1)

    walk(form, 0)
    for node in nodes.values():  # non-visual components and anything never added to a container
        if node.name not in seen and node.parent is None:
            walk(node, 1)
    return rows


def draw_table(rows, width):
    font, bold = load_font("Segoe UI", 8), load_font("Segoe UI", 8, True)
    heads = ["Name", "Type", "Text", "Properties set", "Events"]
    shares = [0.17, 0.14, 0.14, 0.33, 0.22]
    widths = [int(width * s) for s in shares]
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    line_h = sum(font.getmetrics())

    def wrap(s, w, f):
        out = []
        for para in clean(s).split("\n"):
            cur = ""
            for word in re.split(r"(?<=[ _>])", para):
                if probe.textlength(cur + word, f) <= w:
                    cur += word
                    continue
                if cur:
                    out.append(cur)
                cur = ""
                for ch in word:  # a single word longer than the column
                    if cur and probe.textlength(cur + ch, f) > w:
                        out.append(cur)
                        cur = ""
                    cur += ch
            out.append(cur)
        return out

    laid, total = [], 0
    for n, (depth, cells) in enumerate([(0, heads)] + rows):
        f = bold if n == 0 else font
        wrapped = []
        for i, cell in enumerate(cells):
            indent = min(depth, 10) * 8 * SCALE if i == 0 else 0
            wrapped.append((indent, wrap(cell[:5000], widths[i] * SCALE - indent - 8 * SCALE, f)[:200]))
        laid.append((f, wrapped, max(len(w) for _, w in wrapped) * line_h + 4 * SCALE))
        total += laid[-1][2]
        if total > MAX_TABLE and n < len(rows):
            laid.append((font, [(0, ["..."])] * len(heads), line_h + 4 * SCALE))
            break
    img = Image.new("RGB", (sum(widths) * SCALE + 1, sum(h for *_, h in laid) + 1), "white")
    d = ImageDraw.Draw(img)
    y = 0
    for n, (f, wrapped, h) in enumerate(laid):
        x = 0
        for i, (indent, lines) in enumerate(wrapped):
            d.rectangle([x, y, x + widths[i] * SCALE, y + h],
                        fill=(225, 232, 240) if n == 0 else "white", outline=(170, 170, 170))
            for k, line in enumerate(lines):
                d.text((x + 4 * SCALE + indent, y + 2 * SCALE + k * line_h), line, (0, 0, 0), f)
            x += widths[i] * SCALE
        y += h
    return img


def tab_pages(node):
    return [n for n in node.children if n.type == "TabPage"]


def open_tabs(node, form):
    """Tabs to select so that node is visible, or None if it is not on the form."""
    tabs, seen = {}, set()
    while node.parent is not None and node.name not in seen:
        seen.add(node.name)
        if node.type == "TabPage" and node.parent.type == "TabControl":
            tabs[node.parent.name] = tab_pages(node.parent).index(node)
        node = node.parent
    return tabs if node is form else None


def compose(form, nodes, images, title):
    parts = [("", render_form(form, images, {}).img)]
    room = MAX_PREVIEWS // (parts[0][1].width * parts[0][1].height)
    for node in nodes.values():  # one extra preview for every hidden tab page
        outer = open_tabs(node, form) if node.type == "TabControl" else None
        if outer is None:
            continue
        for i, page in enumerate(tab_pages(node)[1:], 1):
            if len(parts) > room:
                form.problem = "too many tab pages, some have no preview"
                break
            label = f'{node.name}: tab "{text_of(page) or page.name}"'
            parts.append((label, render_form(form, images, {**outer, node.name: i}).img))
    tray = [n for n in nodes.values() if not is_visual(n) and not n.type.startswith("DataGridView")]
    width = max([900] + [img.width // SCALE for _, img in parts])
    table = draw_table(table_rows(form, nodes), width)
    margin, head, label_h = 16 * SCALE, 30 * SCALE, 22 * SCALE
    height = (margin * 2 + head + sum(img.height + margin + (label_h if lab else 0) for lab, img in parts)
              + (label_h if tray else 0) + table.height)
    page = Image.new("RGB", (width * SCALE + 2 * margin, height), "white")
    d = ImageDraw.Draw(page)
    d.text((margin, margin), clean(title), (0, 0, 0), load_font("Segoe UI", 13, True))
    small = load_font("Segoe UI", 9)
    y = margin + head
    for label, img in parts:
        if label:
            d.text((margin, y), clean(label), (60, 60, 60), small)
            y += label_h
        page.paste(img, (margin, y))
        y += img.height + margin
    if tray:
        d.text((margin, y), clean("Non-visual components: " + ", ".join(f"{n.name} ({n.type})" for n in tray)),
               (60, 60, 60), small)
        y += label_h
    page.paste(table, (margin, y))
    return page


# ---------------------------------------------------------------- main
def find_designers(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d.lower() not in ("bin", "obj", ".git", ".vs", "packages"))
        for name in sorted(files):
            if name.lower().endswith(".designer.cs") and Path(folder, name).is_file():  # not a pipe
                yield Path(folder, name)


def process(designer):
    parsed = parse_designer(designer)
    if parsed is None:  # Resources.Designer.cs, Settings.Designer.cs, ...
        return None
    form, nodes, images, warnings = parsed
    name = designer.name[:-len(".Designer.cs")]
    code = Path(str(designer)[:-len(".Designer.cs")] + ".cs")
    if readable(code, MAX_SOURCE) and re.search(r"class\s+\w+\s*:\s*[\w.]*UserControl\b", read_text(code)):
        form.type = "UserControl"
    page = compose(form, nodes, images, f"{name}  -  approximate preview")
    for node in [form, *nodes.values()]:
        for n in [node] + [c for c in node.children if c.type == "SplitterPanel"]:
            if n.problem:
                warnings.append(f"{n.name}: {n.problem}")
    return name, page, list(dict.fromkeys(warnings))


def save_png(page, out):
    """Write a new file, so a link planted in the project is replaced, not followed."""
    data = io.BytesIO()
    page.save(data, "PNG")
    out.unlink(missing_ok=True)
    with open(out, "xb") as f:
        f.write(data.getbuffer())


def pick_folder():
    """GNOME dialog on Linux, else tkinter, else a prompt. Empty if cancelled."""
    title = "WinForms project folder"
    if sys.platform.startswith("linux") and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        try:
            done = subprocess.run(["zenity", "--file-selection", "--directory", f"--title={title}"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if done.returncode == 0:
                return os.fsdecode(done.stdout).rstrip("\n")
            if done.returncode == 1 and b"display" not in done.stderr.lower():  # cancelled
                return ""
        except OSError:
            pass  # zenity is not installed
    try:
        import tkinter
        from tkinter import filedialog
        tkinter.Tk().withdraw()
        return filedialog.askdirectory(title=title) or ""  # may be () when cancelled
    except Exception:
        return input("Project folder: ").strip().strip('"')


def main():
    ap = argparse.ArgumentParser(description="Draw WinForms previews from *.Designer.cs files.")
    ap.add_argument("folders", nargs="*", help="projects (or folders of projects); wildcards allowed")
    ap.add_argument("-o", "--output", help="write every PNG into this folder")
    args = ap.parse_args()
    roots = []
    for arg in args.folders or [pick_folder()]:
        # Windows shells pass */ through unexpanded, so expand it here
        matches = [arg] if os.path.isdir(arg) else sorted(m for m in glob.glob(arg) if os.path.isdir(m))
        if not matches:
            print(f"warning: no folder matches '{arg}'")
        roots += matches
    if not roots:
        sys.exit("No folder to scan.")
    designers = {}  # resolved path -> path, so overlapping folders are not drawn twice
    for root in roots:
        for designer in find_designers(root):
            designers.setdefault(designer.resolve(), designer)
    done, failed, used = 0, 0, set()
    for designer in designers.values():
        try:
            result = process(designer)
            if result is None:
                continue
            name, page, warnings = result
            out_dir = Path(args.output) if args.output else designer.parent
            out_dir.mkdir(parents=True, exist_ok=True)
            out, n = out_dir / f"0_{name}.png", 2
            while out in used:  # two projects with a Form1, written to one folder
                out, n = out_dir / f"0_{name}_{n}.png", n + 1
            used.add(out)
            save_png(page, out)
            done += 1
            print(f"{designer}  ->  {out}")
            for w in warnings:
                print("    warning: " + "".join(ch if ch.isprintable() else "?" for ch in w))
        except Exception as exc:  # one broken form must not stop the others
            failed += 1
            print(f"ERROR {designer}: {type(exc).__name__}: {exc}")
    print(f"{done} preview(s) written, {failed} failed.")
    if basic_font_only:
        print("warning: no system font found, used a basic one (accents are simplified).")
    elif _font_cache:
        print("font:", getattr(next(iter(_font_cache.values())), "path", "?"))
    if not args.folders:
        input("Press Enter to close.")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
