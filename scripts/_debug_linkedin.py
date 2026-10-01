import os, pdfplumber, json, re, sys
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
pdf = Path('data/raw/linkedin/Profile.pdf')
pages = []
with pdfplumber.open(pdf) as p:
    for page in p.pages:
        t = page.extract_text()
        if t: pages.append(t.strip())
raw = '\n\n'.join(pages)
print(f"PDF length: {len(raw)} chars")

api_key = os.environ.get('GEMINI_API_KEY_1')
client = genai.Client(api_key=api_key)

prompt = (
    "You are processing a LinkedIn profile PDF.\n"
    "Return ONLY a valid JSON object with keys: about, experience, education, skills.\n"
    "Values are markdown strings. Use literal \\n for newlines in JSON string values.\n"
    "No preamble, no code fences.\n\n"
    "RAW TEXT:\n"
    + raw[:3000]
)

cfg = types.GenerateContentConfig(temperature=0.1, max_output_tokens=8000)
resp = client.models.generate_content(model='gemini-2.5-flash', contents=prompt, config=cfg)
text = resp.text.strip() if resp.text else ''
print('=== RAW RESPONSE (first 800) ===')
print(repr(text[:800]))
print('=== PARSE TEST ===')
# strip fences
clean = re.sub(r'^```[a-z]*\n?', '', text)
clean = re.sub(r'\n?```$', '', clean.strip())
try:
    data = json.loads(clean)
    print('Parsed OK, keys:', list(data.keys()))
    for k, v in data.items():
        print(f'  {k}: {len(v)} chars')
except Exception as e:
    print('Parse failed:', e)
    print('First 300:', repr(clean[:300]))
