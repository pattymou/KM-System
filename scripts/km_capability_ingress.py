#!/usr/bin/env python3
"""Add capability checks to the existing ingress without changing its upstreams.

Writes to a caller-selected candidate file; deployment/validation is separate.
Never use a user-supplied original URI to replace the actual API check.
"""
from pathlib import Path
import argparse
import re


def patch(text):
    marker='    location = /_km_session_check {'
    if marker not in text:raise ValueError('existing session check is required')
    a=text.index(marker);b=text.index('\n    }',a)
    block=text[a:b]
    if 'X-KM-Original-URI' not in block:
        text=text[:b]+'\n      proxy_set_header X-KM-Original-URI $request_uri;'+text[b:]
    paths=['/dev-upload.html','/api/dev-upload/','/da40/api/dev-upload/','/test/api/dev-upload/',
           '/api/export/','/dev-chat-bridge.js','/control-admin.html','/source-credentials.html']
    for path in paths:
        pattern=r'(    location (?:=|\^~) '+re.escape(path)+r' \{)'
        match=re.search(pattern,text)
        if not match:continue  # optional sidecar not installed in every deployment
        end=text.index('}',match.end())
        if 'auth_request /_km_session_check;' not in text[match.end():end]:
            text=text[:match.end()]+'\n      auth_request /_km_session_check;'+text[match.end():]
    # Keep public Control login/binding APIs separate from maintenance APIs.
    if 'location ^~ /_control/api/admin' not in text:
        needle='    location ^~ /_control/api/ {'
        if needle not in text:raise ValueError('existing Control upstream is required')
        a=text.index(needle);b=text.index('\n    }',a)+6
        block=text[a:b].replace('/_control/api/ {','/_control/api/admin/ {',1).replace('km-control-auth:8000/api/;','km-control-auth:8000/api/admin/;',1)
        if 'proxy_pass http://km-control-auth:8000/api/admin/;' not in block:raise ValueError('unexpected Control mapping')
        block=block.replace('{','{\n      auth_request /_km_session_check;',1)
        text=text[:a]+block+'\n'+text[a:]
    if 'location = / {' not in text:
        text=text.replace('    location / {','    location = / { return 302 /hub/; }\n    location = /index.html { return 302 /hub/; }\n    location / {',1)
    return text


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('input');parser.add_argument('output');args=parser.parse_args()
    Path(args.output).write_text(patch(Path(args.input).read_text()))
