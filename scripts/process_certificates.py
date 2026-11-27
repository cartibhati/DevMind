# -*- coding: utf-8 -*-
"""
DevMind -- Certificate Processor

Reads every PDF (and image) in data/raw/certificates/, extracts text via
pdfplumber (+ pytesseract OCR fallback for image-based PDFs), then uses
Gemini to produce a structured markdown summary at data/processed/certificates/.

Summary format per certificate:
  # <Certification Name>
  **Issuing Organization:** <org>
  **Date Earned:** <date or "Not specified">
  **Description:** <one-line description of what it covers>

Usage:
    python scripts/process_certificates.py
    python scripts/process_certificates.py --force        # re-process existing
    python scripts/process_certificates.py --only "AI Fluency.pdf"
"""

import argparse
import base64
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
CERTS_RAW = BASE_DIR / "data" / "raw" / "certificates"
CERTS_OUT = BASE_DIR / "data" / "processed" / "certificates"

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
MODEL_CHAIN = [GEMINI_MODEL] + [m for m in ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash"] if m != GEMINI_MODEL]
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}

CERT_PROMPT = (
    "You are processing a professional certificate for a developer portfolio AI.\n"
    "Extract the following from the certificate text and return ONLY this markdown — no preamble, no fences:\n\n"
    "# <Full certification name>\n\n"
    "**Issuing Organization:** <organization name>\n"
    "**Date Earned:** <date in YYYY-MM-DD or Month YYYY format, or 'Not specified'>\n"
    "**Description:** <one sentence describing what this certification covers or proves>\n\n"
    "---\n"
    "Certificate filename: {filename}\n"
    "Raw text:\n"
    "{raw_text}"
)


def extract_pdf_text(pdf_path: Path) -> str:
    """Extract text from PDF. Returns empty string if image-only PDF."""
    pages = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text and text.strip():
                    pages.append(text.strip())
    except Exception as e:
        print(f"    [WARN] pdfplumber error: {e}")
    return "\n\n".join(pages)


def extract_image_text_via_gemini(file_path: Path, api_key: str, model: str = GEMINI_MODEL, retries: int = 4) -> str:
    """For image files or image-only PDFs, use Gemini vision to extract text."""
    client = genai.Client(api_key=api_key)
    
    # Read as bytes and encode
    file_bytes = file_path.read_bytes()
    
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        mime_type = "application/pdf"
    elif suffix in (".jpg", ".jpeg"):
        mime_type = "image/jpeg"
    elif suffix == ".png":
        mime_type = "image/png"
    elif suffix == ".webp":
        mime_type = "image/webp"
    else:
        mime_type = "image/png"

    delay = 10
    for attempt in range(1, retries + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[
                    types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                    "Extract ALL visible text from this certificate image/document. Return the raw text only, no formatting."
                ],
                config=types.GenerateContentConfig(temperature=0.1, max_output_tokens=2048),
            )
            if response.text:
                return response.text.strip()
            break
        except Exception as e:
            err = str(e)
            is_503 = "503" in err or "UNAVAILABLE" in err or "high demand" in err.lower() or "overloaded" in err.lower()
            if is_503 and attempt < retries:
                print(f"          [503 HIGH DEMAND] Vision extraction overload. Retrying in {delay}s...")
                time.sleep(delay)
                delay *= 2
            else:
                print(f"    [WARN] Gemini vision extraction failed: {e}")
                break
    return ""


def _extract_text(response) -> str | None:
    """Safely pull text from Gemini response."""
    if response.text:
        return response.text.strip()
    if response.candidates:
        for c in response.candidates:
            if c.content and c.content.parts:
                joined = "".join(p.text for p in c.content.parts if p.text).strip()
                if joined:
                    return joined
    return None


def call_gemini_for_summary(raw_text: str, filename: str, api_key: str, model: str, retries: int = 4) -> dict:
    """Send certificate text to Gemini; parse markdown response into dict."""
    client = genai.Client(api_key=api_key)
    prompt = CERT_PROMPT.format(
        filename=filename,
        raw_text=raw_text[:8000],
    )
    cfg = types.GenerateContentConfig(temperature=0.1, max_output_tokens=512)

    delay = 10
    text = None
    for attempt in range(1, retries + 1):
        try:
            response = client.models.generate_content(model=model, contents=prompt, config=cfg)
            text = _extract_text(response)
            if not text:
                raise RuntimeError("Empty Gemini response")
            break
        except Exception as e:
            err = str(e)
            is_503 = "503" in err or "UNAVAILABLE" in err or "high demand" in err.lower() or "overloaded" in err.lower()
            if is_503 and attempt < retries:
                print(f"          [503 HIGH DEMAND] Attempt {attempt}/{retries}: Server overloaded. Retrying in {delay}s...")
                time.sleep(delay)
                delay *= 2
            else:
                raise

    if not text:
        raise RuntimeError("Empty Gemini response")


    # Strip code fences
    text = re.sub(r"^```[a-z]*\n?", "", text.strip())
    text = re.sub(r"\n?```$", "", text.strip())

    # Parse the returned markdown directly
    # Expected format:
    #   # <name>
    #   **Issuing Organization:** <org>
    #   **Date Earned:** <date>
    #   **Description:** <desc>
    name_m = re.search(r"^#\s+(.+)", text, re.MULTILINE)
    org_m  = re.search(r"\*\*Issuing Organization:\*\*\s*(.+)", text)
    date_m = re.search(r"\*\*Date Earned:\*\*\s*(.+)", text)
    desc_m = re.search(r"\*\*Description:\*\*\s*(.+)", text)

    name = name_m.group(1).strip() if name_m else filename
    org  = org_m.group(1).strip()  if org_m  else "Unknown"
    date = date_m.group(1).strip() if date_m else "Not specified"
    desc = desc_m.group(1).strip() if desc_m else "No description available"

    return {"name": name, "org": org, "date": date, "description": desc}


def safe_filename(name: str) -> str:
    """Convert cert name to safe filename."""
    return re.sub(r"[^\w\- ]", "", name).strip().replace(" ", "_")[:60]


def main():
    parser = argparse.ArgumentParser(description="Process certificates into markdown summaries")
    parser.add_argument("--force", action="store_true",
                        help="Re-process already-done certificates")
    parser.add_argument("--only", nargs="+", metavar="FILE",
                        help="Only process these specific filenames")
    args = parser.parse_args()

    # Load API keys
    api_keys = []
    for suffix in ["", "_1", "_2", "_3", "_4", "_5"]:
        key = os.environ.get(f"GEMINI_API_KEY{suffix}")
        if key and key not in api_keys:
            api_keys.append(key)
    if not api_keys:
        print("[ERROR] No GEMINI_API_KEY in .env", file=sys.stderr)
        sys.exit(1)

    CERTS_OUT.mkdir(parents=True, exist_ok=True)

    # Gather input files (PDFs + images)
    all_exts = {".pdf"} | IMAGE_EXTS
    cert_files = sorted([
        f for f in CERTS_RAW.iterdir()
        if f.suffix.lower() in all_exts and f.name != ".gitkeep"
    ])

    if args.only:
        cert_files = [f for f in cert_files if f.name in args.only]

    if not cert_files:
        print("[Certificates] No certificate files found in", CERTS_RAW)
        print("  Add PDF or image files to that directory and re-run.")
        sys.exit(0)

    print(f"[Certificates] Found {len(cert_files)} file(s) to process\n")

    done = skipped = failed = 0

    for i, cert_path in enumerate(cert_files, 1):
        stem = cert_path.stem
        out_path = CERTS_OUT / f"{safe_filename(stem)}.md"
        prefix = f"  [{i:>2}/{len(cert_files)}] {cert_path.name[:55]}"

        if out_path.exists() and out_path.stat().st_size > 0 and not args.force:
            print(f"{prefix} -- already done, skipping")
            skipped += 1
            continue


        # Step 1: Extract text
        print(f"{prefix} -- extracting text ...")
        raw_text = ""
        if cert_path.suffix.lower() == ".pdf":
            raw_text = extract_pdf_text(cert_path)

        # If no text extracted (image-based PDF or image file), use Gemini vision
        if len(raw_text.strip()) < 30:
            print(f"          [OCR] Text-poor, using Gemini vision ...")
            api_key = api_keys[0]
            raw_text = extract_image_text_via_gemini(cert_path, api_key)

        if not raw_text.strip():
            print(f"          [WARN] Could not extract any text, skipping")
            failed += 1
            continue

        # Step 2: Summarize — try every model × key combination
        # 429 = wait + retry same key; 404 = skip key (not model); other = skip key
        print(f"          [Gemini] Generating summary ...")
        summary = None
        outer_break = False
        for model in MODEL_CHAIN:
            if outer_break:
                break
            for key_idx, api_key in enumerate(api_keys):
                try:
                    summary = call_gemini_for_summary(raw_text, cert_path.name, api_key, model)
                    print(f"          [{model}] OK")
                    outer_break = True
                    break
                except Exception as e:
                    err = str(e)
                    is_quota = "429" in err or "RESOURCE_EXHAUSTED" in err or "quota" in err.lower()
                    is_404   = "404" in err or "NOT_FOUND" in err
                    if is_quota:
                        print(f"          [QUOTA] {model}/key{key_idx+1} — waiting 25s ...")
                        time.sleep(25)  # wait for per-minute quota window reset
                        continue      # retry this same key after wait
                    if is_404:
                        print(f"          [404] {model}/key{key_idx+1} — skipping key")
                        continue      # skip this key, try next key for same model
                    print(f"          [ERROR] {model}/key{key_idx+1}: {e}")
                    continue  # try next key
            else:
                print(f"          [EXHAUSTED] All keys failed for {model}, trying next model")

        if not summary:
            print(f"          [FAILED] Could not generate summary")
            failed += 1
            continue

        # Step 3: Write markdown
        md = f"# {summary['name']}\n\n**Issuing Organization:** {summary['org']}\n**Date Earned:** {summary['date']}\n**Description:** {summary['description']}\n"
        out_path.write_text(md, encoding="utf-8")
        print(f"          -> {out_path.name}")
        print(f"             {summary['name']} | {summary['org']} | {summary['date']}")
        done += 1

        time.sleep(1.5)  # gentle rate limiting

    print(f"""
[Certificates] Done.
  Processed : {done}
  Skipped   : {skipped}
  Failed    : {failed}
  Output    : {CERTS_OUT}
""")


if __name__ == "__main__":
    main()
