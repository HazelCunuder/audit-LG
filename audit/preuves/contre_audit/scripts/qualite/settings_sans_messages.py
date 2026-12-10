from config.settings_test import *  # noqa
INSTALLED_APPS = [a for a in INSTALLED_APPS if a != "django.contrib.messages"]
MIDDLEWARE = [m for m in MIDDLEWARE if "messages" not in m]
for t in TEMPLATES:
    t["OPTIONS"]["context_processors"] = [c for c in t["OPTIONS"]["context_processors"] if "messages" not in c]
