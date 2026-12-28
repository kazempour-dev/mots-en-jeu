"""Ask the application for its home page, as the reverse proxy does. It needs the database."""

import os
import urllib.request

request = urllib.request.Request(
    "http://127.0.0.1:8000/",
    headers={
        "Host": os.environ["ALLOWED_HOSTS"].split(",")[0].strip(),
        "X-Forwarded-Proto": "https",
    },
)
urllib.request.urlopen(request, timeout=4)  # noqa: S310
