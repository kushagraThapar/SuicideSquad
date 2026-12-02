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
