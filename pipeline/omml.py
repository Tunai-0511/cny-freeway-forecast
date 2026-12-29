"""把 LaTeX 的一小部分轉成 Word 的方程式（OMML），報告的算式用。

會的寫法：a_{…}、a^{…}、a_{…}^{…}、\\frac{…}{…}、\\sqrt{…}、\\hat{…}、\\bar{…}、\\text{中文}、\\sum_{…}^{…}、\\min_{…}、\\left( … \\right)、希臘字母與常用符號。
看不懂的指令直接丟出錯誤，不會默默印成亂碼。
"""
import re
from xml.sax.saxutils import escape

from docx.oxml import parse_xml

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
SYM = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "eta": "η", "lambda": "λ", "mu": "μ", "pi": "π", "sigma": "σ", "Delta": "Δ", "Phi": "Φ",
       "le": "≤", "ge": "≥", "ne": "≠", "approx": "≈", "times": "×", "cdot": "·", "div": "÷", "pm": "±", "in": "∈", "to": "→", "infty": "∞", "ldots": "…", "odot": "⊙",
       "quad": "\u2003", ",": "\u2009", "{": "{", "}": "}", "|": "‖", "%": "%"}
FUNC = ("ln", "exp", "log", "sin", "cos", "tanh", "median", "argmin", "argmax", "ReLU")
TOK = re.compile(r"\\left\s*\\?[(\[{|]|\\right\s*\\?[)\]}|]|\\[A-Za-z]+|\\.|[{}^_]|\s+|[^\\{}^_\s]")


def _run(text, plain=False):
    sty = '<m:rPr><m:nor/></m:rPr>' if plain == "text" else '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ""
    return (f'<m:r>{sty}<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math" w:eastAsia="標楷體"/></w:rPr>'
            f'<m:t xml:space="preserve">{escape(text)}</m:t></m:r>')


class _P:
    def __init__(self, s):
        self.t, self.i = TOK.findall(s), 0

    def peek(self):
        while self.i < len(self.t) and self.t[self.i].isspace():
            self.i += 1
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self):
        k = self.peek()
        self.i += 1
        return k

    def group(self):
        if self.peek() != "{":
            return self.atom()
        self.next()
        out = self.seq("}")
        self.next()
        return out

    def raw(self):
        """\\text{…}：裡面照原字（含空格）。"""
        assert self.next() == "{"
        out = []
        while self.t[self.i] != "}":
            out.append(self.t[self.i])
            self.i += 1
        self.i += 1
        return "".join(out)

    def seq(self, stop=None):
        out = []
        while (k := self.peek()) is not None and k != stop and not (stop == "right" and k.startswith("\\right")):
            out.append(self.scripted())
        return "".join(out)

    def scripted(self):
        k = self.peek()
        if k in ("\\sum", "\\min", "\\max"):
            self.next()
            lo = hi = ""
            while self.peek() in ("_", "^"):
                if self.next() == "_":
                    lo = self.group()
                else:
                    hi = self.group()
            if k != "\\sum":
                return f'<m:func><m:fName><m:limLow><m:e>{_run(k[1:], True)}</m:e><m:lim>{lo}</m:lim></m:limLow></m:fName><m:e>{self.scripted()}</m:e></m:func>'
            hide = "" if hi else '<m:supHide m:val="1"/>'
            return (f'<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/>{hide}</m:naryPr>'
                    f'<m:sub>{lo}</m:sub><m:sup>{hi}</m:sup><m:e>{self.scripted()}</m:e></m:nary>')
        base, sub, sup = self.atom(), None, None
        while self.peek() in ("_", "^"):
            if self.next() == "_":
                sub = self.group()
            else:
                sup = self.group()
        if sub is not None and sup is not None:
            return f'<m:sSubSup><m:e>{base}</m:e><m:sub>{sub}</m:sub><m:sup>{sup}</m:sup></m:sSubSup>'
        if sub is not None:
            return f'<m:sSub><m:e>{base}</m:e><m:sub>{sub}</m:sub></m:sSub>'
        if sup is not None:
            return f'<m:sSup><m:e>{base}</m:e><m:sup>{sup}</m:sup></m:sSup>'
        return base

    def atom(self):
        k = self.next()
        if k is None:
            raise ValueError("算式少了一段")
        if k == "{":
            out = self.seq("}")
            self.next()
            return out
        if k == "\\frac":
            a, b = self.group(), self.group()
            return f'<m:f><m:num>{a}</m:num><m:den>{b}</m:den></m:f>'
        if k == "\\sqrt":
            return f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{self.group()}</m:e></m:rad>'
        if k in ("\\hat", "\\bar"):
            chr_ = "\u0302" if k == "\\hat" else "\u0305"
            return f'<m:acc><m:accPr><m:chr m:val="{chr_}"/></m:accPr><m:e>{self.group()}</m:e></m:acc>'
        if k == "\\text":
            return _run(self.raw(), "text")
        if k.startswith("\\left"):
            end = {"(": ")", "[": "]", "{": "}", "|": "|"}[k[-1]]
            inner = self.seq("right")
            close = self.next()
            assert close and close.startswith("\\right"), "\\left 沒有對應的 \\right"
            end = close[-1] if close[-1] in ")]}|" else end
            return (f'<m:d><m:dPr><m:begChr m:val="{escape(k[-1])}"/><m:endChr m:val="{end}"/></m:dPr><m:e>{inner}</m:e></m:d>')
        if k.startswith("\\"):
            name = k[1:]
            if name in SYM:
                return _run(SYM[name], True)
            if name in FUNC:
                return _run(name, True) + _run("\u2009", True)
            raise ValueError(f"算式裡有不認得的指令 {k}")
        return _run(k, plain=not k.isalpha())


def omml(tex):
    p = _P(tex)
    body = p.seq()
    if p.peek() is not None:
        raise ValueError(f"算式沒有讀完：{tex!r} 停在第 {p.i} 個符號")
    return parse_xml(f'<m:oMathPara xmlns:m="{M}" xmlns:w="{W}"><m:oMathParaPr><m:jc m:val="center"/></m:oMathParaPr><m:oMath>{body}</m:oMath></m:oMathPara>')
