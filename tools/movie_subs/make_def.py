#!/usr/bin/env python3
"""Write the stand-in's module-definition file: every name of avcodec62_exports.txt is exported, the ones
avcodec_shim.cpp defines (EXPORT ...) as they are, the rest forwarded to the official DLL kept as avcodec-62-orig.dll.

    make_def.py OUT.def

A forwarder names a module before the first dot, so the official file's name has no dot of its own (an earlier
pack kept it as avcodec-62.orig.dll, which a forwarder cannot name)."""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG_MODULE = 'avcodec-62-orig'
names = [l.strip() for l in open(os.path.join(HERE, 'avcodec62_exports.txt'), encoding='utf-8')
         if l.strip() and not l.startswith('#')]
own = set(re.findall(r'^EXPORT [^(]*?\b(\w+)\(', open(os.path.join(HERE, 'avcodec_shim.cpp'), encoding='utf-8').read(),
                     re.M))
missing = own - set(names)
if missing:
    raise SystemExit('defined but not in the list: %s' % sorted(missing))
lines = ['LIBRARY avcodec-62', 'EXPORTS']
lines += ['  %s' % n if n in own else '  %s = %s.%s' % (n, ORIG_MODULE, n) for n in names]
open(sys.argv[1], 'w', encoding='ascii', newline='\n').write('\n'.join(lines) + '\n')
print('%d exports: %d own, %d forwarded' % (len(names), len(own), len(names) - len(own)))
