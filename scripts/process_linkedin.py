# -*- coding: utf-8 -*-
"""
DevMind -- LinkedIn PDF Processor

Reads data/raw/linkedin/Profile.pdf (LinkedIn export), splits the text into
logical sections (About, Experience, Education, Skills, Certifications),
and writes each as a separate markdown file to data/processed/linkedin/.

Usage:
    python scripts/process_linkedin.py
    python scripts/process_linkedin.py --force   # overwrite existing outputs
    python scripts/process_linkedin.py --pdf path/to/other.pdf
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import pdfplumber
from dotenv import load_dotenv
from google import genai
from google.genai import types

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
LINKEDIN_RAW = BASE_DIR / "data" / "raw" / "linkedin"
LINKEDIN_OUT = BASE_DIR / "data" / "processed" / "linkedin"

DEFAULT_PDF = LINKEDIN_RAW / "Profile.pdf"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

SECTION_NAMES = ["about", "experience", "education", "skills", "certifications"]

SPLIT_PROMPT = (
    "You are processing a LinkedIn profile PDF export for a developer portfolio AI system.\n"
    "Return ONLY a valid JSON object with keys matching the sections found in this content:\n"
    "about, experience, education, skills, certifications (only include keys with actual content).\n"
    "Values are markdown-formatted strings. Use \\n for newlines inside JSON string values.\n"
    "No preamble, no code fences, no explanation. Just the raw JSON.\n\n"
    "RAW LINKEDIN TEXT:\n"
    "{raw_text}"
)


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract all text from PDF using pdfplumber."""
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                pages.append(text.strip())
    return "\n\n".join(pages)


SECTION_PROMPT = """\
You are processing one section of a LinkedIn profile PDF for a developer portfolio AI.

Section to extract: "{section}"

Below is the full raw text from the PDF. Extract ONLY the content relevant to the "{section}" section and format it as clean, well-structured Markdown.

Return ONLY the markdown string. No JSON, no preamble, no code fences.

---
RAW LINKEDIN TEXT:
\"\"\"
{raw_text}
\"\"\"
"""


def _extract_response_text(response) -> str | None:
    """Safely extract text from Gemini response."""
    if response.text:
        return response.text.strip()
    if response.candidates:
        for c in response.candidates:
            if c.content and c.content.parts:
                joined = "".join(p.text for p in c.content.parts if p.text).strip()
                if joined:
                    return joined
    return None


def _strip_fences(text: str) -> str:
    """Remove markdown code fences from a string."""
    text = re.sub(r"^```[a-z]*\n?", "", text.strip())
    text = re.sub(r"\n?```$", "", text.strip())
    return text.strip()


def generate_content_with_retry(client: genai.Client, model: str, contents: str, config: types.GenerateContentConfig, retries: int = 4):
    """Generate content with exponential backoff for 503 errors."""
    delay = 10
    for attempt in range(1, retries + 1):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except Exception as e:
            err = str(e)
            is_503 = "503" in err or "UNAVAILABLE" in err or "high demand" in err.lower() or "overloaded" in err.lower()
            if is_503 and attempt < retries:
                print(f"  [503 HIGH DEMAND] Attempt {attempt}/{retries}: Server overloaded. Retrying in {delay}s...")
                time.sleep(delay)
                delay *= 2
            else:
                raise


def call_gemini(raw_text: str, api_key: str, model: str = GEMINI_MODEL) -> dict:
    """Send text to Gemini, get back a JSON dict of sections.
    
    Strategy:
    1. Try full JSON approach first (one call, all sections)
    2. If JSON parsing fails, fall back to per-section calls
    """
    client = genai.Client(api_key=api_key)
    truncated = raw_text[:15000]
    prompt = SPLIT_PROMPT.format(raw_text=truncated)

    cfg = types.GenerateContentConfig(
        temperature=0.1,
        max_output_tokens=16000,
    )
    response = generate_content_with_retry(client, model=model, contents=prompt, config=cfg)
    text = _extract_response_text(response)

    if not text:
        raise RuntimeError("Empty response from Gemini")

    # Try JSON parse
    clean = _strip_fences(text)
    try:
        result = json.loads(clean)
        if isinstance(result, dict) and result:
            return result
    except json.JSONDecodeError:
        pass

    # Fallback: try to find JSON object in the text
    json_match = re.search(r'\{[\s\S]*\}', clean)
    if json_match:
        try:
            result = json.loads(json_match.group())
            if isinstance(result, dict) and result:
                print("  [INFO] Used JSON-extraction fallback")
                return result
        except json.JSONDecodeError:
            pass

    # Last resort: call per-section
    print("  [INFO] Full-JSON parse failed, falling back to per-section calls ...")
    sections_data = {}
    for section in SECTION_NAMES:
        sec_prompt = SECTION_PROMPT.format(section=section, raw_text=truncated)
        sec_cfg = types.GenerateContentConfig(temperature=0.1, max_output_tokens=4096)
        sec_response = generate_content_with_retry(client, model=model, contents=sec_prompt, config=sec_cfg)
        sec_text = _extract_response_text(sec_response)
        if sec_text and len(sec_text.strip()) > 20:
            sections_data[section] = _strip_fences(sec_text)
            print(f"    Extracted section: {section} ({len(sec_text)} chars)")
    
    if not sections_data:
        raise RuntimeError("Per-section fallback also failed to extract any content")
    
    return sections_data



def main():
    parser = argparse.ArgumentParser(description="Process LinkedIn PDF into markdown sections")
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF,
                        help=f"Path to LinkedIn PDF (default: {DEFAULT_PDF})")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite existing output files")
    args = parser.parse_args()

    if not args.pdf.exists():
        print(f"[ERROR] LinkedIn PDF not found: {args.pdf}", file=sys.stderr)
        print("  Please export your LinkedIn profile as PDF and place it at:", file=sys.stderr)
        print(f"  {DEFAULT_PDF}", file=sys.stderr)
        sys.exit(1)

    # Load API key
    api_keys = []
    for suffix in ["", "_1", "_2", "_3", "_4", "_5"]:
        key = os.environ.get(f"GEMINI_API_KEY{suffix}")
        if key and key not in api_keys:
            api_keys.append(key)
    if not api_keys:
        print("[ERROR] No GEMINI_API_KEY in .env", file=sys.stderr)
        sys.exit(1)

    LINKEDIN_OUT.mkdir(parents=True, exist_ok=True)

    # Check if already done
    existing = [LINKEDIN_OUT / f"{s}.md" for s in SECTION_NAMES if (LINKEDIN_OUT / f"{s}.md").exists()]
    if existing and not args.force:
        print(f"[LinkedIn] Output files already exist ({len(existing)} sections). Use --force to overwrite.")
        for f in existing:
            print(f"  {f}")
        sys.exit(0)

    print(f"[LinkedIn] Reading PDF: {args.pdf}")
    raw_text = extract_pdf_text(args.pdf)
    print(f"[LinkedIn] Extracted {len(raw_text)} chars from PDF")

    print(f"[LinkedIn] Sending to Gemini ({GEMINI_MODEL}) for structured splitting ...")

    last_err = None
    sections = None
    for key_idx, api_key in enumerate(api_keys):
        try:
            sections = call_gemini(raw_text, api_key)
            print(f"[LinkedIn] Got {len(sections)} section(s) from Gemini")
            break
        except Exception as e:
            print(f"  [WARN] Key {key_idx+1} failed: {e}")
            last_err = e
            time.sleep(2)

    if sections is None:
        print(f"[ERROR] All API keys failed. Last error: {last_err}", file=sys.stderr)
        sys.exit(1)

    # Write each section
    written = []
    for section_name, content in sections.items():
        safe_name = re.sub(r"[^a-z0-9_]", "_", section_name.lower())
        out_path = LINKEDIN_OUT / f"{safe_name}.md"
        out_path.write_text(content, encoding="utf-8")
        written.append(out_path)
        print(f"  Wrote: {out_path.name} ({len(content)} chars)")

    print(f"\n[LinkedIn] Done. {len(written)} file(s) written to {LINKEDIN_OUT}")


if __name__ == "__main__":
    main()
