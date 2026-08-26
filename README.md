# Legal Metrology Compliance Checker

**Smart India Hackathon 2026**

## Problem Statement
Manual inspection of packaged commodity labels for compliance with the Legal Metrology (Packaged Commodities) Rules, 2011 is slow and resource-intensive. This project automates detection of mandatory declarations (MRP, net quantity, manufacturer details, date of packing, etc.) from product label images and flags violations.

## What It Does
- Scans packaged commodity label images
- Classifies product category (edible / electronic / cosmetic)
- Extracts and validates mandatory declarations
- Checks font size and readability compliance
- Generates compliance/violation reports

## Tech Stack
- **Vision/OCR**: CLIP (product classification), PaddleOCR / EasyOCR (text extraction)
- **Processing**: Python, OpenCV
- **Backend/DB**: *(TBD)*
- **Frontend**: *(TBD)*

## Current Status
- [x] Product category classifier (CLIP-based, zero-shot)
- [ ] OCR + declaration extraction
- [ ] Font size / placement analysis
- [ ] Rule-based compliance engine
- [ ] Dashboard & reporting

## Prototype Scope
Initial testing on 10 product categories covering flexible pouches, rigid bottles, tubes, sachets, and cartons to stress-test packaging variety.

## Team
1. AVNI
2. SWASTIKA
3. VARUN
4. AMOGH
5. SOUHARDAYA MAJUMDAR
6. AKASH
