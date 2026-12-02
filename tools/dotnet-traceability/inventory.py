#!/usr/bin/env python3
"""Generate a static MSTest inventory from a read-only .NET SDK checkout.

Usage:
  python3 tools/dotnet-traceability/inventory.py --sdk PATH [--out FILE] [--summary]

The output records what source attributes say (project, class, method,
categories, Ignore, DataRow count, #if guards). It does not prove that a test
compiles, is discovered, runs, or passes. Parsing is regex based; known
limitations are listed in docs/dotnet/traceability/README.md.
"""

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csharp_scan  # noqa: E402

TEST_ROOTS = ['Microsoft.Azure.Cosmos/tests', 'Microsoft.Azure.Cosmos.Encryption/tests',
              'Microsoft.Azure.Cosmos.Encryption.Custom/tests', 'Microsoft.Azure.Cosmos/FaultInjection/tests']


def _project_of(path, sdk):
    d = os.path.dirname(path)
    while d.startswith(sdk) and d != sdk:
        for f in os.listdir(d):
            if f.endswith('.csproj'):
                return f[:-len('.csproj')], os.path.relpath(os.path.join(d, f), sdk)
        d = os.path.dirname(d)
    return None, None


def sdk_commit(sdk):
    try:
        return subprocess.check_output(['git', '-C', sdk, 'rev-parse', 'HEAD'], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'


def build(sdk):
    sdk = os.path.abspath(sdk)
    files = []
    for root in TEST_ROOTS:
        base = os.path.join(sdk, root)
        for dp, dn, fn in os.walk(base):
            dn[:] = [x for x in dn if x not in ('bin', 'obj')]
            files += [os.path.join(dp, f) for f in fn if f.endswith('.cs')]
    files.sort()
    texts = {}
    consts_by_project = {}
    for f in files:
        with open(f, encoding='utf-8-sig', errors='replace') as h:
            texts[f] = h.read()
        proj, _ = _project_of(f, sdk)
        consts_by_project.setdefault(proj, {}).update(csharp_scan.collect_consts(texts[f]))
    tests = []
    classes = {}
    for f in files:
        proj, csproj = _project_of(f, sdk)
        if proj is None:
            continue
        rel = os.path.relpath(f, sdk)
        consts = dict(consts_by_project.get(proj, {}))
        consts.update(csharp_scan.collect_consts(texts[f]))
        recs = csharp_scan.scan_file(texts[f], consts)
        class_attrs = {}
        for kind, r in recs:
            if kind == 'class':
                cats = [a[1][0] for a in r['attrs'] if a[0] == 'TestCategory' and a[1]]
                ign = any(a[0] == 'Ignore' for a in r['attrs'])
                is_tc = any(a[0] == 'TestClass' for a in r['attrs'])
                class_attrs[r['name']] = (cats, ign)
                if is_tc:
                    key = '%s::%s' % (proj, r['name'])
                    classes.setdefault(key, {'project': proj, 'class': r['name'], 'file': rel,
                                             'line': r['line'], 'categories': cats, 'ignored': ign,
                                             'base': r['base']})
        for kind, r in recs:
            if kind != 'test':
                continue
            mcats = [a[1][0] for a in r['attrs'] if a[0] == 'TestCategory' and a[1]]
            ccats, cign = [], False
            for cname in r['class_chain']:
                c = class_attrs.get(cname, ([], False))
                ccats += c[0]
                cign = cign or c[1]
            mign = any(a[0] == 'Ignore' for a in r['attrs'])
            data_rows = sum(1 for a in r['attrs'] if a[0] == 'DataRow')
            dyn = any(a[0] == 'DynamicData' for a in r['attrs'])
            ns = r['namespace']
            fqn_class = '.'.join([x for x in [ns] + r['class_chain'] if x])
            tests.append({
                'test_id': '%s::%s.%s' % (proj, fqn_class, r['method']),
                'project': proj, 'csproj': csproj, 'namespace': ns,
                'class': '+'.join(r['class_chain']), 'method': r['method'],
                'fully_qualified_name': '%s.%s' % (fqn_class, r['method']),
                'file': rel, 'line': r['line'], 'end_line': r.get('end_line'),
                'categories': sorted(set(ccats + mcats)),
                'method_categories': sorted(set(mcats)), 'class_categories': sorted(set(ccats)),
                'ignored': bool(mign or cign), 'data_rows': data_rows, 'dynamic_data': dyn,
                'preprocessor_guards': r['pp'],
                'unresolved_category_args': [c for c in ccats + mcats if c.startswith('?')],
            })
    seen = {}
    for t in tests:
        seen[t['test_id']] = seen.get(t['test_id'], 0) + 1
    for t in tests:
        t['duplicate_id_count'] = seen[t['test_id']]
    return {
        'kind': 'dotnet-test-inventory', 'generator': 'tools/dotnet-traceability/inventory.py',
        'sdk_repository': 'Azure/azure-cosmos-dotnet-v3', 'sdk_commit': sdk_commit(sdk),
        'evidence_note': 'Static source scan. Presence here does not prove compilation, '
                         'discovery, execution or passing.',
        'test_roots': TEST_ROOTS, 'file_count': len(files), 'test_count': len(tests),
        'tests': tests, 'test_classes': sorted(classes.values(), key=lambda c: (c['project'], c['class'])),
    }


def summarize(inv):
    by_proj, cats = {}, {}
    for t in inv['tests']:
        by_proj[t['project']] = by_proj.get(t['project'], 0) + 1
        for c in t['categories']:
            cats[c] = cats.get(c, 0) + 1
    return {'sdk_commit': inv['sdk_commit'], 'files': inv['file_count'], 'tests': inv['test_count'],
            'ignored': sum(t['ignored'] for t in inv['tests']),
            'unresolved_category_args': sum(bool(t['unresolved_category_args']) for t in inv['tests']),
            'duplicate_ids': sum(t['duplicate_id_count'] > 1 for t in inv['tests']),
            'by_project': dict(sorted(by_proj.items())),
            'by_category': dict(sorted(cats.items(), key=lambda x: -x[1]))}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--sdk', required=True, help='path to a read-only azure-cosmos-dotnet-v3 checkout')
    ap.add_argument('--out', help='write full inventory JSON here (keep outside the repo or gitignored)')
    ap.add_argument('--summary', action='store_true', help='print summary counts')
    args = ap.parse_args()
    inv = build(args.sdk)
    if args.out:
        with open(args.out, 'w') as h:
            json.dump(inv, h, indent=1, sort_keys=True)
    if args.summary or not args.out:
        print(json.dumps(summarize(inv), indent=2))


if __name__ == '__main__':
    main()
