#!/usr/bin/env python3
"""Static check: lowercase names that are CALLED in the app shell but never DEFINED.

This is the check that would have caught the missing download panel: dlAsk() was
called twice and defined nowhere, so pressing the mic threw before the engine
started. A syntax check cannot see this — the file is valid JavaScript.

Usage: check_undefined.py index.html [index.html ...]
"""
import re, sys

SHELL_RE = re.compile(r'<script id="rattil-shell">(.*?)</script>', re.S)

DEF_PATTERNS = [
    re.compile(r'function\s+([A-Za-z_$][\w$]*)\s*\('),
    re.compile(r'\bvar\s+([A-Za-z_$][\w$]*)\s*='),
    re.compile(r'\blet\s+([A-Za-z_$][\w$]*)\s*='),
    re.compile(r'\bconst\s+([A-Za-z_$][\w$]*)\s*='),
    re.compile(r'([A-Za-z_$][\w$]*)\s*:\s*function'),
    re.compile(r'([A-Za-z_$][\w$]*)\s*=\s*function'),
]
CALL_RE = re.compile(r'(?<![\w$.])([a-z_$][\w$]*)\s*\(')

KEYWORDS = {
    'if', 'for', 'while', 'switch', 'catch', 'function', 'return', 'typeof', 'new',
    'delete', 'void', 'in', 'of', 'do', 'else', 'try', 'finally', 'throw', 'case',
    'break', 'continue', 'var', 'let', 'const', 'this', 'super', 'await', 'async',
    'yield', 'with', 'instanceof', 'default', 'class', 'extends', 'export', 'import',
}

BROWSER = {
    'alert', 'atob', 'btoa', 'blur', 'cancelAnimationFrame', 'clearInterval', 'clearTimeout',
    'confirm', 'decodeURI', 'decodeURIComponent', 'dispatchEvent', 'encodeURI', 'encodeURIComponent',
    'fetch', 'focus', 'getComputedStyle', 'getSelection', 'matchMedia', 'open', 'parseFloat',
    'parseInt', 'postMessage', 'print', 'prompt', 'queueMicrotask', 'requestAnimationFrame',
    'requestIdleCallback', 'scroll', 'scrollBy', 'scrollTo', 'setInterval', 'setTimeout',
    'structuredClone', 'isNaN', 'isFinite', 'eval', 'escape', 'unescape', 'stringify', 'parse',
    'define', 'require', 'importScripts', 'createImageBitmap', 'reportError',
}


def shell_of(path):
    s = open(path, encoding='utf-8', errors='replace').read()
    m = SHELL_RE.search(s)
    return m.group(1) if m else s


def analyse(path):
    js = shell_of(path)
    defs = set()
    for p in DEF_PATTERNS:
        defs.update(p.findall(js))
    calls = {}
    for m in CALL_RE.finditer(js):
        n = m.group(1)
        if n in KEYWORDS:
            continue
        calls[n] = calls.get(n, 0) + 1
    undefined = sorted(n for n in calls if n not in defs and n not in BROWSER)
    return undefined, calls


if __name__ == '__main__':
    for path in sys.argv[1:]:
        und, calls = analyse(path)
        print('== %s' % path)
        print('   called-but-undefined: %s' % (', '.join(und) if und else '(none)'))
        for n in und:
            print('      %-22s %d call(s)' % (n, calls[n]))
