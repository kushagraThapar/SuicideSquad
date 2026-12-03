"""Lightweight, approximate C# scanner for MSTest test discovery.

This is a static source reader, not a compiler or the MSTest discoverer. It
reports what attributes say in source; whether a test compiles, is discovered
or runs in a given configuration is out of scope and stays unknown.
"""

import re

_CONST_RE = re.compile(r'\bconst\s+string\s+(\w+)\s*=\s*"([^"]*)"\s*;')
_NS_RE = re.compile(r'^\s*namespace\s+([\w.]+)\s*(;)?')
_CLASS_RE = re.compile(
    r'\b(?:class|record)\s+(\w+)(?:\s*<[^>]*>)?(?:\s*\([^)]*\))?\s*(?::\s*([^{\n]+))?')
_METHOD_RE = re.compile(r'\b(\w+)\s*(?:<[^>]*>)?\s*\(')
_PP_RE = re.compile(r'^\s*#\s*(if|elif|else|endif)\b(.*)$')


def _skip_comment(text, i):
    n = len(text)
    if text.startswith('//', i):
        j = text.find('\n', i)
        return n if j < 0 else j
    j = text.find('*/', i + 2)
    return n if j < 0 else j + 2


def _skip_char(text, i):
    j, n = i + 1, len(text)
    while j < n and text[j] not in "'\n":
        j += 2 if text[j] == '\\' else 1
    return min(j + 1, n)


def _skip_hole(text, i, close_count):
    """Skip an interpolation hole starting after its opening brace(s)."""
    n, depth = len(text), 0
    while i < n:
        c = text[i]
        if text.startswith('//', i) or text.startswith('/*', i):
            i = _skip_comment(text, i)
            continue
        if c == "'":
            i = _skip_char(text, i)
            continue
        if c == '"' or (c in '@$' and i + 1 < n and text[i + 1] in '"@$'):
            i = _skip_string(text, i)
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            if depth == 0:
                return i + close_count
            depth -= 1
        i += 1
    return n


def _skip_string(text, i):
    """Return the index just past the string literal starting at i."""
    n = len(text)
    j = i
    verbatim = interp = False
    dollars = 0
    while j < n and text[j] in '@$':
        if text[j] == '@':
            verbatim = True
        else:
            interp = True
            dollars += 1
        j += 1
    if not verbatim and text.startswith('"""', j):
        q = 0
        while j < n and text[j] == '"':
            q += 1
            j += 1
        while j < n:
            if interp and text.startswith('{' * dollars, j) and not text.startswith('{' * (dollars + 1), j):
                j = _skip_hole(text, j + dollars, dollars)
                continue
            if text.startswith('"' * q, j):
                return j + q
            j += 1
        return n
    j += 1  # opening quote
    while j < n:
        c = text[j]
        if verbatim:
            if c == '"':
                if j + 1 < n and text[j + 1] == '"':
                    j += 2
                    continue
                return j + 1
        else:
            if c == '\\':
                j += 2
                continue
            if c == '"' or c == '\n':
                return j + 1
        if interp and c == '{':
            if j + 1 < n and text[j + 1] == '{':
                j += 2
                continue
            j = _skip_hole(text, j + 1, 1)
            continue
        j += 1
    return n


def _blank(seg):
    return ''.join('\n' if ch == '\n' else ' ' for ch in seg)


def strip_code(text):
    """Blank out comments and string/char literal contents, preserving line
    structure, so brace and attribute scanning is not confused. Literals keep
    their outer quotes so attribute arguments remain recognisable."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ''
        if c == '/' and nxt in '/*':
            j = _skip_comment(text, i)
            out.append(_blank(text[i:j]))
            i = j
        elif c == '"' or (c in '@$' and nxt in '"@$'):
            j = _skip_string(text, i)
            seg = text[i:j]
            out.append('"' + _blank(seg[2:]) + '"' if len(seg) >= 2 else _blank(seg))
            i = j
        elif c == "'":
            j = _skip_char(text, i)
            out.append(_blank(text[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def collect_consts(text):
    return {m.group(1): m.group(2) for m in _CONST_RE.finditer(text)}


def _split_top(s, sep=','):
    parts, depth, cur = [], 0, []
    for ch in s:
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        if ch == sep and depth == 0:
            parts.append(''.join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append(''.join(cur))
    return [p.strip() for p in parts if p.strip()]


def parse_attributes(raw_block, consts):
    """raw_block: original (unstripped) attribute text such as
    '[TestMethod, TestCategory("Flaky")]'. Returns list of (name, args)."""
    attrs = []
    no_comments = re.sub(r'/\*.*?\*/', '', raw_block, flags=re.S)
    no_comments = re.sub(r'//[^\n]*', '', no_comments)
    for grp in re.findall(r'\[([^\[\]]*(?:\([^)]*\)[^\[\]]*)*)\]', no_comments):
        for a in _split_top(grp):
            m = re.match(r'([\w.]+)\s*(?:\((.*)\))?$', a, re.S)
            if not m:
                continue
            name = m.group(1).split('.')[-1]
            if name.endswith('Attribute'):
                name = name[:-len('Attribute')]
            args = []
            if m.group(2):
                for arg in _split_top(m.group(2)):
                    sm = re.match(r'^"(.*)"$', arg, re.S)
                    if sm:
                        args.append(sm.group(1))
                    else:
                        key = arg.split('.')[-1].strip()
                        args.append(consts.get(arg.strip(), consts.get(key, '?' + arg.strip())))
            attrs.append((name, args))
    return attrs


def _bracket_balance(raw):
    s = strip_code(raw)
    return s.count('[') - s.count(']')


def scan_file(text, consts):
    """Yield class and test-method records with line ranges (1-based)."""
    stripped = strip_code(text)
    raw_lines = text.split('\n')
    lines = stripped.split('\n')
    depth = 0
    namespace = ''
    class_stack = []  # (name, base, depth_at_open, attrs, line)
    pending_attr_raw = []
    pending_line = None
    pp_stack = []
    records = []
    open_method = None  # (record, depth)
    for idx, line in enumerate(lines):
        lineno = idx + 1
        pp = _PP_RE.match(raw_lines[idx])
        if pp:
            kind, cond = pp.group(1), pp.group(2).strip()
            if kind == 'if':
                pp_stack.append(cond)
            elif kind in ('elif', 'else') and pp_stack:
                pp_stack[-1] = ('!(%s)' % pp_stack[-1]) + (' && ' + cond if cond else '')
            elif kind == 'endif' and pp_stack:
                pp_stack.pop()
            continue
        s = line.strip()
        ns = _NS_RE.match(line)
        if ns:
            namespace = ns.group(1)
        if pending_attr_raw and _bracket_balance('\n'.join(pending_attr_raw)) > 0:
            # continuation of a multi-line attribute argument list
            pending_attr_raw.append(raw_lines[idx])
            continue
        if s.startswith('[') and not s.startswith('[]'):
            if pending_line is None:
                pending_line = lineno
            pending_attr_raw.append(raw_lines[idx])
            # attribute followed by declaration on same line: fall through only if ']' then code
            close = line.rfind(']')
            rest = line[close + 1:].strip() if close >= 0 else ''
            if not rest:
                continue
            line_for_decl = rest
        else:
            line_for_decl = s
        if line_for_decl:
            attrs = parse_attributes('\n'.join(pending_attr_raw), consts) if pending_attr_raw else []
            cm = _CLASS_RE.search(line_for_decl)
            if cm and not open_method and re.search(r'\b(class|record)\b', line_for_decl) and '(' not in line_for_decl.split('class')[0]:
                class_stack.append({'name': cm.group(1), 'base': (cm.group(2) or '').strip(),
                                    'depth': depth, 'attrs': attrs, 'line': lineno,
                                    'pp': list(pp_stack)})
                records.append(('class', class_stack[-1]))
            elif attrs and any(a[0] in ('TestMethod', 'DataTestMethod') for a in attrs) and not open_method:
                mm = None
                for m in _METHOD_RE.finditer(line_for_decl):
                    if m.group(1) not in ('Task', 'void', 'async', 'public', 'ValueTask'):
                        mm = m
                        break
                if mm and class_stack:
                    rec = {'method': mm.group(1), 'line': pending_line or lineno, 'decl_line': lineno,
                           'attrs': attrs, 'class': class_stack[-1]['name'],
                           'class_chain': [c['name'] for c in class_stack],
                           'namespace': namespace, 'pp': list(pp_stack)}
                    records.append(('test', rec))
                    open_method = (rec, depth)
            pending_attr_raw = []
            pending_line = None
        for ch in line:
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if open_method and depth == open_method[1]:
                    open_method[0]['end_line'] = lineno
                    open_method = None
                while class_stack and depth == class_stack[-1]['depth'] and ch == '}':
                    class_stack[-1]['end_line'] = lineno
                    class_stack.pop()
                    break
        if open_method and line.rstrip().endswith(';') and depth == open_method[1] and '=>' in line:
            open_method[0]['end_line'] = lineno
            open_method = None
    return records
