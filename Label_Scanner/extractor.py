"""
Extracts mandatory Legal Metrology (P34) declarations from a product label
photo using Gemini vision, and appends the result as a row in a CSV report.

Font size is intentionally excluded here — that's handled separately by
measure_font_size.py using the ArUco marker + OCR pipeline, since it needs
real pixel measurement rather than LLM visual estimation.

Setup:
    pip install google-genai pillow

    Set your API key as an environment variable (don't hardcode it):
        export GEMINI_API_KEY="your-real-key-here"

Usage:
    python extract_declarations.py path/to/label.jpg
"""

import csv
import json
import os
from dotenv import load_dotenv
import sys
from datetime import datetime

import PIL.Image
from google import genai

load_dotenv()
API_KEY = os.environ.get('GEMINI_API_KEY')
if not API_KEY:
    raise EnvironmentError(
        "Set GEMINI_API_KEY as an environment variable before running this script."
    )

client = genai.Client(api_key=API_KEY)

# Same directory as this script — keeps font-size CSV and this CSV together
OUTPUT_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p34_compliance_report.csv")

FIELDNAMES = [
    "image_filename",
    "timestamp",
    "product_name",
    "manufacturer_details",
    "net_quantity",
    "mfg_pack_date",
    "expiry_date",
    "mrp",
    "consumer_care_details",
    "spacing_compliant",
    "language_visibility_compliant",
    "placement_compliant",
    "dimensions_declared",
    "color_contrast_compliant",
]

PROMPT = """
Analyze this packaged commodity label for compliance under the Legal Metrology
(Packaged Commodities) Rules & Cosmetics Rules (P34).

Extract and evaluate the following declarations. Return ONLY valid JSON
(no markdown, no code fences, no extra text) with exactly these keys:

{
  "product_name": "generic/common name of the commodity",
  "manufacturer_details": "name, complete address, PIN code of manufacturer/packer/importer",
  "net_quantity": "exact net weight/volume in standard units (g, kg, ml, L, N)",
  "mfg_pack_date": "month and year of manufacture/packing/import",
  "expiry_date": "expiry or best-before date if applicable, else empty string",
  "mrp": "Maximum Retail Price inclusive of all taxes, exact text as printed",
  "consumer_care_details": "phone number, email, address for consumer complaints",
  "spacing_compliant": 0 or 1,
  "language_visibility_compliant": 0 or 1,
  "placement_compliant": 0 or 1,
  "dimensions_declared": 0 or 1,
  "color_contrast_compliant": 0 or 1
}

Rules for the boolean fields:
- spacing_compliant: net quantity has free space around it (>= numeral height above/below, >= 2x numeral height left/right)
- language_visibility_compliant: legible, prominent, in English or Hindi (Devnagari)
- placement_compliant: all required declarations appear on the principal display panel
- dimensions_declared: 1 only if dimensions are relevant for this product type (e.g. bedsheets, napkins) AND present; else 1 if not applicable
- color_contrast_compliant: net quantity and MRP numerals contrast clearly against background

If a field cannot be determined from the image, use an empty string "" for text fields
or 0 for boolean fields — never omit a key.
"""


def extract_declarations(image_path: str) -> dict:
    img = PIL.Image.open(image_path)

    print(f"Asking Gemini to inspect: {image_path} ...")
    response = client.models.generate_content(
        model="gemini-2.5-flash-lite", contents=[PROMPT, img]
    )

    raw_text = response.text.strip()
    # Defensive cleanup in case the model wraps output in code fences anyway
    if raw_text.startswith("```"):
        raw_text = raw_text.strip("`")
        raw_text = raw_text.replace("json\n", "", 1).strip()

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Gemini did not return valid JSON. Raw response was:\n{raw_text}"
        ) from e

    return data


def save_to_csv(image_path: str, data: dict, output_csv: str = OUTPUT_CSV):
    row = {
        "image_filename": os.path.basename(image_path),
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        **{key: data.get(key, "") for key in FIELDNAMES if key not in ("image_filename", "timestamp")},
    }

    file_exists = os.path.isfile(output_csv)
    with open(output_csv, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)

    print(f"Saved row for '{row['image_filename']}' to {output_csv}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python extract_declarations.py <image_path>")
        sys.exit(1)

    image_path = sys.argv[1]
    result = extract_declarations(image_path)
    save_to_csv(image_path, result)

    print("\nExtracted data:")
    for k, v in result.items():
        print(f"  {k}: {v}")