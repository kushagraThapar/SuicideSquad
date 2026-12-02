"""Evaluate VSTest/MSTest `--filter` expressions against static test records.

Supported grammar (the subset used by the SDK pipelines):
  expr   := term ( ('|' | '&') term )*      with '&' binding tighter than '|'
  term   := '!'? ( '(' expr ')' | cond )
  cond   := Property ( '=' | '!=' | '~' | '!~' ) Value
Properties: TestCategory, FullyQualifiedName, Name, ClassName, Priority.
A bare value without an operator is treated as FullyQualifiedName~value.

Semantics follow MSTest: a multi-valued property (TestCategory) satisfies '='
when any value matches and '!=' when no value matches. Comparison is
case-insensitive. This decides only whether a filter would *select* a test;
whether that job ran, passed or is required is never inferred here.
"""

import re

_TOKEN = re.compile(r'\s*(\(|\)|&|\||!(?![=~])|[^()&|]+)')


class FilterError(ValueError):
    pass


def _tokens(expr):
    pos, out = 0, []
    expr = expr.strip()
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m:
            raise FilterError('cannot tokenize at %d: %r' % (pos, expr[pos:]))
        tok = m.group(1).strip()
        if tok:
            out.append(tok)
        pos = m.end()
    return out


def parse(expr):
    toks = _tokens(expr)
    i = [0]

    def peek():
        return toks[i[0]] if i[0] < len(toks) else None

    def take():
        i[0] += 1
        return toks[i[0] - 1]

    def p_or():
        node = p_and()
        while peek() == '|':
            take()
            node = ('or', node, p_and())
        return node

    def p_and():
        node = p_term()
        while peek() == '&':
            take()
            node = ('and', node, p_term())
        return node

    def p_term():
        t = peek()
        if t is None:
            raise FilterError('unexpected end of filter %r' % expr)
        if t == '!':
            take()
            return ('not', p_term())
        if t == '(':
            take()
            node = p_or()
            if take() != ')':
                raise FilterError('missing ) in %r' % expr)
            return node
        take()
        m = re.match(r'^(\w+)\s*(!=|!~|=|~)\s*(.*)$', t)
        if not m:
            return ('cond', 'FullyQualifiedName', '~', t)
        return ('cond', m.group(1), m.group(2), m.group(3).strip())

    node = p_or()
    if peek() is not None:
        raise FilterError('trailing tokens in %r: %r' % (expr, toks[i[0]:]))
    return node


def _values(test, prop):
    p = prop.lower()
    if p == 'testcategory':
        return list(test.get('categories', []))
    if p == 'fullyqualifiedname':
        return [test.get('fully_qualified_name', '')]
    if p == 'name':
        return [test.get('method', '')]
    if p == 'classname':
        return [test.get('fully_qualified_name', '').rsplit('.', 1)[0]]
    raise FilterError('unsupported filter property %r' % prop)


def evaluate(node, test):
    kind = node[0]
    if kind == 'or':
        return evaluate(node[1], test) or evaluate(node[2], test)
    if kind == 'and':
        return evaluate(node[1], test) and evaluate(node[2], test)
    if kind == 'not':
        return not evaluate(node[1], test)
    _, prop, op, val = node
    vals = [v.lower() for v in _values(test, prop)]
    v = val.lower()
    if op == '=':
        return v in vals
    if op == '!=':
        return v not in vals
    if op == '~':
        return any(v in x for x in vals)
    if op == '!~':
        return not any(v in x for x in vals)
    raise FilterError(op)


def matches(expr, test):
    """True when expr selects test. Empty/None expr selects everything."""
    if not expr or not expr.strip():
        return True
    return evaluate(parse(expr), test)


# ---------------------------------------------------------------------------
# Job selection = project match AND declared filter match AND compiled in the
# job's build. Preprocessor guards use three-valued logic (None = unknown).

_GUARD_TOKEN = re.compile(r'\s*(\(|\)|&&|\|\||!|[A-Za-z_][A-Za-z0-9_]*)')
_NET_OR_GREATER = re.compile(r'NET(\d+)_(\d+)_OR_GREATER\Z')
_NET_EXACT = re.compile(r'NET(\d+)_(\d+)\Z')


def _tfm_version(tfm):
    m = re.match(r'net(\d+)\.(\d+)', tfm)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _symbol(name, job, tfm, known_absent):
    if name in job.get('known_defines', []):
        return True
    ver = _tfm_version(tfm)
    m = _NET_OR_GREATER.match(name)
    if m and ver:
        return ver >= (int(m.group(1)), int(m.group(2)))
    m = _NET_EXACT.match(name)
    if m and ver:
        return ver == (int(m.group(1)), int(m.group(2)))
    if name in known_absent or name in job.get('known_undefined', []):
        return False
    return None


def _guard_value(expr, job, tfm, known_absent):
    expr = expr.split('//', 1)[0]
    toks = [t for t in _GUARD_TOKEN.findall(expr) if t.strip()]
    pos = 0

    def peek():
        return toks[pos] if pos < len(toks) else None

    def take():
        nonlocal pos
        pos += 1
        return toks[pos - 1]

    def p_or():
        v = p_and()
        while peek() == '||':
            take()
            w = p_and()
            v = True if (v is True or w is True) else (None if (v is None or w is None) else False)
        return v

    def p_and():
        v = p_not()
        while peek() == '&&':
            take()
            w = p_not()
            v = False if (v is False or w is False) else (None if (v is None or w is None) else True)
        return v

    def p_not():
        if peek() == '!':
            take()
            v = p_not()
            return None if v is None else not v
        if peek() == '(':
            take()
            v = p_or()
            if peek() == ')':
                take()
            return v
        tok = take() if peek() else None
        return _symbol(tok, job, tfm, known_absent) if tok else None

    try:
        return p_or()
    except IndexError:
        return None


def compiled_in(test, job, known_absent=()):
    """True/False/None: is the test compiled in at least one of the job's TFMs?"""
    guards = test.get('preprocessor_guards') or []
    if not guards:
        return True
    results = []
    for tfm in job.get('target_frameworks', ['net6.0']):
        vals = [_guard_value(g, job, tfm, known_absent) for g in guards]
        if any(v is False for v in vals):
            results.append(False)
        elif all(v is True for v in vals):
            results.append(True)
        else:
            results.append(None)
    if any(r is True for r in results):
        return True
    if all(r is False for r in results):
        return False
    return None


def job_selection(test, job, known_absent=()):
    """'selected' | 'not-selected' | 'unknown' for one test and one job model.

    This is a declared-filter match only: it does not prove the job ran,
    passed, or is required for merge. Jobs with selection_mode
    "manifest-exact" select exactly the tests listed in their manifest
    snapshot (the job's runner fails on missing or extra cases).
    """
    if job.get('selection_mode') == 'manifest-exact':
        listed = {r['test_id'] for r in job['manifest']['tests']}
        return 'selected' if test.get('test_id') in listed and not test.get('ignored') else 'not-selected'
    if test.get('project') != job.get('test_project'):
        return 'not-selected'
    if test.get('ignored'):
        return 'not-selected'
    if not matches(job.get('filter'), test):
        return 'not-selected'
    compiled = compiled_in(test, job, known_absent)
    if compiled is False:
        return 'not-selected'
    return 'selected' if compiled else 'unknown'
