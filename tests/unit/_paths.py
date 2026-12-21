"""Put every skill's scripts folder on sys.path so tests can import them."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
SKILLS = os.path.join(ROOT, "skills")
for name in sorted(os.listdir(SKILLS)):
    scripts = os.path.join(SKILLS, name, "scripts")
    if os.path.isdir(scripts) and scripts not in sys.path:
        sys.path.insert(0, scripts)


def fixture(*parts):
    return os.path.join(FIXTURES, *parts)
