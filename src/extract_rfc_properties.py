#!/usr/bin/env python3
"""
Extract RFC properties (MUST/SHOULD/MAY statements) from RFC text.
"""

import re
import json
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple
import yaml


# RFC 2119 keywords in priority order (multi-word first for matching)
RFC_2119_KEYWORDS = [
    'MUST NOT',
    'REQUIRED NOT',
    'SHALL NOT',
    'SHOULD NOT',
    'NOT RECOMMENDED',
    'MUST',
    'REQUIRED',
    'SHALL',
    'SHOULD',
    'RECOMMENDED',
    'MAY',
    'OPTIONAL'
]

# Normalize to standard levels
KEYWORD_TO_LEVEL = {
    'MUST NOT': 'MUST NOT',
    'REQUIRED NOT': 'MUST NOT',
    'SHALL NOT': 'MUST NOT',
    'MUST': 'MUST',
    'REQUIRED': 'MUST',
    'SHALL': 'MUST',
    'SHOULD NOT': 'SHOULD NOT',
    'NOT RECOMMENDED': 'SHOULD NOT',
    'SHOULD': 'SHOULD',
    'RECOMMENDED': 'SHOULD',
    'MAY': 'MAY',
    'OPTIONAL': 'MAY'
}


def load_config(config_path: Path = Path('config.yaml')) -> dict:
    """Load configuration from YAML file."""
    if not config_path.exists():
        return {
            'paths': {
                'outputs_dir': 'outputs',
                'rfc_txt': 'data/rfc2236.txt'
            }
        }
    
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f) or {}


def parse_section_header(line: str) -> Optional[str]:
    """
    Parse section header from a line.
    Returns section number (e.g., "2.2", "3.1.4") or None.
    """
    # Match patterns like "2.2.  Max Response Time" or "3.  Protocol Description"
    match = re.match(r'^\s*(\d+(?:\.\d+)*)\s*\.?\s+[A-Za-z]', line)
    if match:
        return match.group(1).rstrip('.')
    return None


def find_keyword_in_text(text: str) -> Optional[Tuple[str, str]]:
    """
    Find RFC 2119 keyword in text.
    Returns (keyword, level) or None.
    """
    for keyword in RFC_2119_KEYWORDS:
        if re.search(r'\b' + re.escape(keyword) + r'\b', text):
            return keyword, KEYWORD_TO_LEVEL.get(keyword, keyword)
    return None


def split_into_sentences(text: str) -> List[str]:
    """
    Split text into sentences (rough splitting for MVP).
    """
    # Replace multiple spaces with single space
    text = re.sub(r'\s+', ' ', text)
    
    # Split by sentence terminators followed by space or end
    # Keep the period with the sentence
    parts = re.split(r'([.!?])\s+', text)
    
    sentences = []
    for i in range(0, len(parts) - 1, 2):
        if i + 1 < len(parts):
            sentence = (parts[i] + parts[i + 1]).strip()
            if sentence:
                sentences.append(sentence)
    
    # Handle last part if no terminator
    if len(parts) % 2 == 1 and parts[-1].strip():
        sentences.append(parts[-1].strip())
    
    return sentences


def is_skip_line(line: str) -> bool:
    """Check if line should be skipped (headers, footers, page numbers, etc.)."""
    stripped = line.strip()
    
    # Empty lines
    if not stripped:
        return True
    
    # Page headers like "RFC 2236 ..."
    if re.match(r'^RFC \d+', stripped):
        return True
    
    # Page footers with page numbers
    if re.search(r'\[Page \d+\]', stripped):
        return True
    
    # Author names with "Standards Track" or similar
    if re.search(r'Standards Track', stripped):
        return True
    
    # Month/Year headers
    if re.match(r'^(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}$', stripped):
        return True
    
    # Form feed characters
    if '\f' in line:
        return True
    
    return False


def process_paragraph(paragraph_lines: List[Tuple[int, str]], 
                      section: str, 
                      rfc_number: str,
                      properties: List[Dict],
                      property_counter: Dict[str, int]):
    """
    Process a paragraph and extract properties.
    """
    if not paragraph_lines:
        return
    
    # Combine lines into full text
    full_text = ' '.join(line.strip() for _, line in paragraph_lines)
    
    # Check if paragraph contains any RFC 2119 keywords
    if not find_keyword_in_text(full_text):
        return
    
    # Split into sentences
    sentences = split_into_sentences(full_text)
    
    for sentence in sentences:
        # Check if this sentence contains a keyword
        sent_keyword_result = find_keyword_in_text(sentence)
        if not sent_keyword_result:
            continue
        
        sent_keyword, sent_level = sent_keyword_result
        
        # Generate property ID
        if section not in property_counter:
            property_counter[section] = 0
        property_counter[section] += 1
        prop_id = f"rfc{rfc_number}:{section}:{property_counter[section]}"
        
        # Find line range for this sentence in the paragraph
        line_start = paragraph_lines[0][0]
        line_end = paragraph_lines[-1][0]
        
        properties.append({
            'id': prop_id,
            'rfc': rfc_number,
            'section': section,
            'level': sent_level,
            'text': sentence.strip(),
            'source': {
                'line_start': line_start,
                'line_end': line_end
            }
        })


def extract_properties(rfc_txt_path: Path, rfc_number: str = "2236") -> Dict:
    """
    Extract properties from RFC text file.
    """
    if not rfc_txt_path.exists():
        print(f"Error: RFC file not found: {rfc_txt_path}", file=sys.stderr)
        sys.exit(1)
    
    print(f"Reading RFC from: {rfc_txt_path}")
    
    with open(rfc_txt_path, 'r', encoding='utf-8', errors='replace') as f:
        lines = f.readlines()
    
    properties = []
    current_section = "unknown"
    property_counter = {}  # section -> counter
    
    # Process line by line, accumulating paragraphs
    paragraph_lines = []
    
    for line_num, line in enumerate(lines, start=1):
        # Check for section header
        section = parse_section_header(line)
        if section:
            # Process accumulated paragraph before changing section
            if paragraph_lines:
                process_paragraph(
                    paragraph_lines, current_section, rfc_number, 
                    properties, property_counter
                )
                paragraph_lines = []
            
            current_section = section
            continue
        
        # Skip page headers, footers, and empty lines
        if is_skip_line(line):
            # Process accumulated paragraph
            if paragraph_lines:
                process_paragraph(
                    paragraph_lines, current_section, rfc_number, 
                    properties, property_counter
                )
                paragraph_lines = []
            continue
        
        # Accumulate paragraph lines
        paragraph_lines.append((line_num, line))
    
    # Process final paragraph
    if paragraph_lines:
        process_paragraph(
            paragraph_lines, current_section, rfc_number, 
            properties, property_counter
        )
    
    # Calculate stats
    level_counts = {}
    for prop in properties:
        level = prop['level']
        level_counts[level] = level_counts.get(level, 0) + 1
    
    return {
        'rfc': rfc_number,
        'source': str(rfc_txt_path),
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'properties': properties,
        'stats': {
            'count': len(properties),
            'levels': level_counts
        }
    }


def main():
    """Main entry point."""
    # Load config
    config = load_config()
    
    # Get paths from config
    paths = config.get('paths', {})
    outputs_dir = Path(paths.get('outputs_dir', 'outputs'))
    rfc_txt = Path(paths.get('rfc_txt', 'data/rfc2236.txt'))
    
    # Extract RFC number from filename
    rfc_match = re.search(r'rfc(\d+)', rfc_txt.name)
    rfc_number = rfc_match.group(1) if rfc_match else "2236"
    
    # Extract properties
    result = extract_properties(rfc_txt, rfc_number)
    
    # Ensure output directory exists
    outputs_dir.mkdir(parents=True, exist_ok=True)
    
    # Write output
    output_path = outputs_dir / 'properties.json'
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    
    # Print summary
    print(f"\nExtraction complete!")
    print(f"Output written to: {output_path}")
    print(f"\nStatistics:")
    print(f"  Total properties: {result['stats']['count']}")
    print(f"  By level:")
    for level, count in sorted(result['stats']['levels'].items()):
        print(f"    {level}: {count}")


if __name__ == '__main__':
    main()
