# BiDi Typesetting Architecture & OpenAI Codex Maintainer Benchmarks

## 1. Zero-Token Local Chromium CDP Typesetting Pipeline

`md-to-pdf-press` eliminates cloud Markdown conversion leaks and fragile TeX BiDi macro setups by compiling GitHub-Flavored Markdown into a self-contained typographic DOM printed directly through a local Chromium instance over the Chrome DevTools Protocol (CDP):

1. **Script-Ratio Direction Classifier (`detect_direction`):**
   - Strips fenced code blocks before counting Arabic (`U+0600..U+08FF`) versus Latin characters, switching document root layout automatically to `dir="rtl"` when Arabic prose reaches `>= 14%`.
2. **BiDi Code, Table & Alert Isolation:**
   - Forces fenced code blocks, inline code spans, and Mermaid SVG containers into isolated `dir="ltr"` blocks so identifiers, brackets, and CLI flags never scramble inside RTL chapters.
   - Supports all five GitHub Alert callouts (`[!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]`, `[!CAUTION]`) in both `light` editorial paper and `dark` screen themes.
3. **Multi-Chapter Merged Book Compiler:**
   - Combines multiple `.md` chapters with an automatic cover page, clickable Table of Contents, and PDF outline bookmarks.

---

## 2. OpenAI Codex Maintainer Review Invariants

| Invariant | Verification Command / Test |
|---|---|
| Fenced code blocks excluded from RTL/LTR prose ratio detection | `tests/test_md_to_pdf_press.py::test_detect_direction_rtl_and_ltr` |
| Cross-platform browser locator works across Windows, macOS, and Linux | `tests/test_v02_extensions.py::test_preflight_rtl_mermaid_and_alerts` |
| Lazy `aiohttp` import so pure-Python AST/preflight tests run without network | `.github/workflows/ci.yml` (`Python 3.10 / 3.11 / 3.12`) |
| Zero external CDN fetches during PDF rendering (100% offline execution) | Enforced via `AGENTS.md` |
