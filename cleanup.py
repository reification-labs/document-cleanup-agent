#!/usr/bin/env python3
"""
Document Cleanup Agent - MVP
Turn messy documents into clean, structured output.
"""

import argparse
import json
import sys
from pathlib import Path

try:
    from google import genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

# Optional format support
try:
    import fitz  # PyMuPDF
    HAS_PDF = True
except ImportError:
    HAS_PDF = False

try:
    from docx import Document
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False


def extract_text(file_path: Path) -> str:
    """Extract text from various file formats."""
    suffix = file_path.suffix.lower()
    
    if suffix in ('.txt', '.md'):
        return file_path.read_text()
    
    elif suffix == '.pdf' and HAS_PDF:
        doc = fitz.open(file_path)
        text = ""
        for page in doc:
            text += page.get_text()
        return text
    
    elif suffix == '.docx' and HAS_DOCX:
        doc = Document(file_path)
        return "\n".join(p.text for p in doc.paragraphs)
    
    elif suffix in ('.html', '.htm') and HAS_BS4:
        html = file_path.read_text()
        soup = BeautifulSoup(html, 'html.parser')
        for tag in soup(['script', 'style']):
            tag.decompose()
        return soup.get_text(separator='\n', strip=True)
    
    else:
        # Fallback: try reading as text
        return file_path.read_text()


def cleanup_with_gemini(text: str, output_format: str = "markdown") -> str:
    """Clean up document using Gemini API."""
    if not HAS_GENAI:
        return fallback_cleanup(text)
    
    import os
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print("Warning: No GEMINI_API_KEY found, using fallback cleanup", file=sys.stderr)
        return fallback_cleanup(text)
    
    client = genai.Client(api_key=api_key)
    
    if output_format == "json":
        format_instruction = """Output as JSON with this structure:
{
  "title": "Document title if identifiable",
  "type": "meeting_notes|contract|research|email|other",
  "summary": "1-2 sentence summary",
  "sections": [
    {"heading": "Section name", "content": "Section content"}
  ],
  "metadata": {
    "dates": ["any dates mentioned"],
    "people": ["names mentioned"],
    "action_items": ["tasks or follow-ups"],
    "key_decisions": ["decisions made"]
  }
}"""
    else:
        format_instruction = """Output as clean Markdown with:
- Clear heading hierarchy (# ## ###)
- Properly formatted lists
- Consistent spacing
- Any dates, names, or action items highlighted
- A brief summary at the top if the document is long"""

    prompt = f"""Clean up and structure this messy document.

{format_instruction}

---
DOCUMENT:
{text[:20000]}
---

Focus on:
1. Fix formatting inconsistencies
2. Organize into logical sections
3. Preserve all important information
4. Make it scannable and professional"""

    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt
    )
    return response.text


def fallback_cleanup(text: str) -> str:
    """Basic cleanup without AI - just formatting fixes."""
    lines = text.split('\n')
    cleaned = []
    prev_empty = False
    
    for line in lines:
        line = line.rstrip()
        
        # Collapse multiple empty lines
        if not line:
            if not prev_empty:
                cleaned.append('')
                prev_empty = True
            continue
        prev_empty = False
        
        # Basic bullet normalization
        if line.lstrip().startswith(('-', '*', '•', '–', '—')):
            indent = len(line) - len(line.lstrip())
            content = line.lstrip()[1:].lstrip()
            line = ' ' * indent + '- ' + content
        
        cleaned.append(line)
    
    result = '\n'.join(cleaned).strip()
    return f"""## Cleaned Document

*Note: Install google-genai and set GEMINI_API_KEY for AI-powered cleanup*

---

{result}
"""


def main():
    parser = argparse.ArgumentParser(description="Clean up messy documents")
    parser.add_argument("--file", "-f", help="Path to document file")
    parser.add_argument("--format", "-o", choices=["markdown", "json"], 
                        default="markdown", help="Output format")
    args = parser.parse_args()
    
    # Read input
    if args.file:
        file_path = Path(args.file)
        if not file_path.exists():
            print(f"Error: File not found: {args.file}", file=sys.stderr)
            sys.exit(1)
        text = extract_text(file_path)
    else:
        text = sys.stdin.read()
    
    if not text.strip():
        print("Error: No content provided", file=sys.stderr)
        sys.exit(1)
    
    # Clean up
    result = cleanup_with_gemini(text, args.format)
    
    # Validate JSON if requested
    if args.format == "json":
        # Try to extract JSON from response (Gemini sometimes wraps in markdown)
        if "```json" in result:
            result = result.split("```json")[1].split("```")[0].strip()
        elif "```" in result:
            result = result.split("```")[1].split("```")[0].strip()
        
        try:
            parsed = json.loads(result)
            result = json.dumps(parsed, indent=2)
        except json.JSONDecodeError:
            print("Warning: Could not parse as valid JSON", file=sys.stderr)
    
    print(result)


if __name__ == "__main__":
    main()
