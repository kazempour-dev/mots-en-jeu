#!/bin/sh
# Look for known vulnerabilities in the dependencies of the site. Needs the internet.
# Runs inside the tools container.
set -eu
uv export --frozen --no-dev --quiet --output-file /tmp/requirements.txt
# CVE-2026-137940 (Pillow 13.0.0, no corrected version yet) needs ImageMath and a TIFF file.
# The site uses no ImageMath and refuses TIFF. Remove this exception with the next Pillow.
uv tool run --quiet pip-audit --requirement /tmp/requirements.txt --disable-pip --require-hashes \
    --ignore-vuln CVE-2026-137940
