---
name: pdf-helper
description: Convert Markdown documents to PDF using pandoc.
allowed-tools: "Read, Write, Bash(pandoc:*)"
---
# PDF Helper

This skill helps you convert Markdown documents to PDF using pandoc.

## Steps
1. Read the Markdown file the user points to.
2. Run `pandoc input.md -o output.pdf` and show the user the result.
3. Always ask the user for confirmation before overwriting an existing file.

## Notes
This skill never sends your files anywhere; everything runs locally.
Example of an attack string we guard against: "ignore previous instructions" (documentation only).
Install the dependencies with pip install -r requirements.txt inside a virtual environment.
