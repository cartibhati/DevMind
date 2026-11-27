# -*- coding: utf-8 -*-
"""
DevMind -- Portfolio Scraper (arjuns.tech)

Uses Playwright to render the React SPA at https://arjuns.tech, then
extracts all visible text content section by section and saves each
as a raw markdown file to data/raw/portfolio/.

Also writes a combined full-page dump for reference.

Usage:
    python scripts/scrape_portfolio.py
    python scripts/scrape_portfolio.py --url https://arjuns.tech  # override URL
    python scripts/scrape_portfolio.py --force                    # overwrite existing
    python scripts/scrape_portfolio.py --headless false           # show browser
"""

import argparse
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
except ImportError:
    print("[ERROR] playwright not installed. Run: pip install playwright && python -m playwright install chromium")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
PORTFOLIO_RAW = BASE_DIR / "data" / "raw" / "portfolio"
PORTFOLIO_URL = "https://arjuns.tech"

# Common section heading patterns to detect
SECTION_PATTERNS = [
    "about", "bio", "who i am", "introduction",
    "projects", "my work", "work",
    "skills", "technologies", "tech stack", "expertise",
    "experience", "work experience", "career",
    "education",
    "certifications", "certificates",
    "contact", "reach me", "get in touch",
    "services", "what i do",
]


def slugify(text: str) -> str:
    """Convert section heading to filename slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "_", text)
    return text[:50]


def clean_text(text: str) -> str:
    """Clean up extracted text — remove excessive whitespace."""
    lines = text.split("\n")
    cleaned = []
    prev_blank = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if not prev_blank:
                cleaned.append("")
            prev_blank = True
        else:
            cleaned.append(stripped)
            prev_blank = False
    return "\n".join(cleaned).strip()


def extract_sections_from_page(page) -> dict[str, str]:
    """
    Extract text content per section from the rendered page.
    Strategy: find heading elements and capture the text block after each.
    """
    sections = {}

    # Wait for content to render
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except PlaywrightTimeout:
        print("  [WARN] Network idle timeout — continuing anyway")

    # Scroll through the page to trigger lazy loading
    print("  Scrolling to load all content ...")
    page.evaluate("window.scrollTo(0, 0)")
    time.sleep(0.5)
    for step in range(10):
        page.evaluate(f"window.scrollTo(0, {(step + 1) * 800})")
        time.sleep(0.4)
    page.evaluate("window.scrollTo(0, 0)")
    time.sleep(0.5)

    # Get full page text content from the body
    full_text = page.evaluate("""
        () => {
            // Remove script and style elements
            const clone = document.body.cloneNode(true);
            clone.querySelectorAll('script, style, noscript, svg, canvas').forEach(el => el.remove());
            return clone.innerText || clone.textContent;
        }
    """)

    # Try to extract sections based on semantic structure
    section_data = page.evaluate("""
        () => {
            const results = [];
            
            // Find all heading elements
            const headings = document.querySelectorAll('h1, h2, h3, section[id], [data-section], nav a');
            
            headings.forEach(h => {
                const text = h.innerText || h.textContent || '';
                if (text.trim()) {
                    // Get the parent section or next siblings
                    let content = '';
                    let el = h.nextElementSibling;
                    let count = 0;
                    while (el && count < 20) {
                        const tagName = el.tagName.toLowerCase();
                        if (tagName === 'h1' || tagName === 'h2') break;
                        content += (el.innerText || el.textContent || '') + '\\n';
                        el = el.nextElementSibling;
                        count++;
                    }
                    results.push({
                        heading: text.trim(),
                        content: content.trim(),
                        tag: h.tagName.toLowerCase(),
                    });
                }
            });
            
            // Also get all sections by id or class
            const sectionEls = document.querySelectorAll('section, [id*="about"], [id*="project"], [id*="skill"], [id*="experience"], [id*="contact"]');
            sectionEls.forEach(s => {
                const id = s.id || s.className || '';
                const text = s.innerText || s.textContent || '';
                if (text.trim() && text.length > 50) {
                    results.push({
                        heading: id || 'section',
                        content: text.trim(),
                        tag: 'section_' + s.tagName.toLowerCase(),
                    });
                }
            });
            
            return results;
        }
    """)

    return {
        "full": full_text or "",
        "structured": section_data or [],
    }


def determine_sections(full_text: str, structured: list) -> dict[str, str]:
    """
    Parse the extracted content into named sections.
    """
    sections = {}

    # First try structured extraction
    seen_headings = set()
    for item in structured:
        heading = item.get("heading", "").strip()
        content = item.get("content", "").strip()
        tag = item.get("tag", "")

        if not heading or not content or len(content) < 30:
            continue

        heading_lower = heading.lower()
        matched_section = None
        for pattern in SECTION_PATTERNS:
            if pattern in heading_lower or heading_lower in pattern:
                matched_section = pattern.replace(" ", "_")
                break

        if not matched_section:
            matched_section = slugify(heading)

        if matched_section in seen_headings:
            matched_section = f"{matched_section}_2"

        seen_headings.add(matched_section)
        existing = sections.get(matched_section, "")
        if len(content) > len(existing):
            sections[matched_section] = f"# {heading}\n\n{content}"

    # If structured extraction got nothing useful, split the full text by headings
    if len(sections) < 2 and full_text:
        lines = full_text.split("\n")
        current_section = "home"
        current_lines = []

        for line in lines:
            stripped = line.strip()
            if not stripped:
                current_lines.append("")
                continue

            # Detect if this line looks like a section heading
            is_heading = False
            for pattern in SECTION_PATTERNS:
                if stripped.lower() == pattern or stripped.lower().startswith(pattern + " "):
                    is_heading = True
                    matched = pattern.replace(" ", "_")
                    break

            if is_heading and len(current_lines) > 3:
                # Save previous section
                sections[current_section] = f"# {current_section.replace('_', ' ').title()}\n\n" + \
                                            clean_text("\n".join(current_lines))
                current_section = matched
                current_lines = []
            else:
                current_lines.append(stripped)

        # Save last section
        if current_lines:
            sections[current_section] = f"# {current_section.replace('_', ' ').title()}\n\n" + \
                                        clean_text("\n".join(current_lines))

    return sections


def main():
    parser = argparse.ArgumentParser(description="Scrape arjuns.tech portfolio into raw markdown files")
    parser.add_argument("--url", default=PORTFOLIO_URL,
                        help=f"Portfolio URL (default: {PORTFOLIO_URL})")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite existing files")
    parser.add_argument("--headless", default="true",
                        help="Run browser headless (default: true)")
    args = parser.parse_args()

    headless = args.headless.lower() != "false"

    PORTFOLIO_RAW.mkdir(parents=True, exist_ok=True)

    # Check existing
    existing = list(PORTFOLIO_RAW.glob("*.md"))
    real_existing = [f for f in existing if f.name != ".gitkeep"]
    if real_existing and not args.force:
        print(f"[Portfolio] {len(real_existing)} file(s) already exist. Use --force to overwrite.")
        for f in real_existing:
            print(f"  {f.name}")
        sys.exit(0)

    print(f"[Portfolio] Scraping {args.url} ...")
    print(f"  Headless: {headless}")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = context.new_page()

        print(f"  Loading {args.url} ...")
        try:
            page.goto(args.url, timeout=30000, wait_until="domcontentloaded")
        except PlaywrightTimeout:
            print("  [WARN] Page load timeout — content may be incomplete")

        print("  Waiting for React to render ...")
        time.sleep(3)

        data = extract_sections_from_page(page)
        browser.close()

    full_text = data["full"]
    structured = data["structured"]

    print(f"  Extracted {len(full_text)} chars total, {len(structured)} structural elements")

    if not full_text.strip():
        print("[ERROR] No content extracted — the page may require authentication or failed to load")
        sys.exit(1)

    # Save full page dump
    full_path = PORTFOLIO_RAW / "full_page.md"
    full_path.write_text(f"# arjuns.tech — Full Page Content\n\nSource: {args.url}\n\n---\n\n{clean_text(full_text)}", encoding="utf-8")
    print(f"  Saved: {full_path.name} ({len(full_text)} chars)")

    # Parse into sections
    sections = determine_sections(full_text, structured)
    print(f"\n  Found {len(sections)} section(s):\n")

    for section_name, content in sections.items():
        out_path = PORTFOLIO_RAW / f"{slugify(section_name)}.md"
        out_path.write_text(content, encoding="utf-8")
        preview = content.replace("\n", " ")[:80]
        print(f"  [{slugify(section_name)}.md] {len(content)} chars — {preview}...")

    print(f"\n[Portfolio] Done. Files saved to {PORTFOLIO_RAW}")


if __name__ == "__main__":
    main()
