from dotenv import load_dotenv
from pathlib import Path
import os

# Load backend/.env explicitly
load_dotenv(Path('.') / '.env')

def report(key):
    v = os.getenv(key)
    if not v:
        print(f"{key}: MISSING or empty")
    else:
        print(f"{key}: present, length={len(v)}, prefix={v[:6]!r}")

report('GROQ_API_KEY')
report('OPENAI_API_KEY')
report('GROQ_MODEL')
report('OPENAI_MODEL')
