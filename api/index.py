"""Vercel Python serverless entrypoint.

Vercel's Python runtime imports this module and serves the WSGI callable named
``app``. Every request (including static assets served by WhiteNoise) is routed
here by vercel.json.

Static files are collected into ``staticfiles/`` before deployment (see
docs/production.md). A Vercel function's filesystem is read-only apart from
``/tmp``, so when the collected directory was not uploaded we build it once per
instance into ``/tmp`` instead of failing every ``{% static %}`` tag.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

RUNTIME_STATIC_ROOT = "/tmp/linkvora-static"
_NEEDS_STATIC = (
    os.environ.get("VERCEL")
    and not os.environ.get("STATIC_ROOT")
    and not (BASE_DIR / "staticfiles" / "staticfiles.json").exists()
)
if _NEEDS_STATIC:
    os.environ["STATIC_ROOT"] = RUNTIME_STATIC_ROOT

import django  # noqa: E402

django.setup()

if _NEEDS_STATIC:
    from django.core.management import call_command

    call_command("collectstatic", interactive=False, verbosity=0)

from config.wsgi import application as app  # noqa: E402
