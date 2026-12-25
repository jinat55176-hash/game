#!/usr/bin/env python3
"""Bundle the game into one standalone HTML file (NOVA-STRIKE.html).

Inlines css/style.css (with the woff2 fonts as base64 data URIs) and
dist/bundle.js, so the result runs from file:// with no server.

Usage: npx esbuild src/main.js --bundle --minify --outfile=dist/bundle.js --format=iife
       python3 tools/build-single.py
"""
import base64, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

html = open('index.html').read()
css = open('css/style.css').read()
bundle = open('dist/bundle.js').read()


def inline_font(m):
    path = os.path.join('fonts', os.path.basename(m.group(1)))
    if not os.path.exists(path):
        print('missing font:', path)
        return m.group(0)
    b64 = base64.b64encode(open(path, 'rb').read()).decode()
    return "url('data:font/woff2;base64,%s')" % b64


css = re.sub(r"url\('\.\./fonts/([^']+)'\)", inline_font, css)
bundle = bundle.replace('</script', '<\\/script')

out = html.replace('<link rel="stylesheet" href="css/style.css">', '<style>\n' + css + '\n</style>')
out = out.replace('<script src="dist/bundle.js"></script>', '<script>\n' + bundle + '\n</script>')
assert 'dist/bundle.js' not in out and 'css/style.css' not in out
open('NOVA-STRIKE.html', 'w').write(out)
print('wrote NOVA-STRIKE.html (%.2f MB)' % (len(out) / 1048576))
