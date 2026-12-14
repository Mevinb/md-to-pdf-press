import json
from md_to_pdf_press import __version__
from md_to_pdf_press.cli import main as cli_main


def test_cli_info_json(capsys):
    rc = cli_main(["--info-json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["package"] == "md-to-pdf-press"
    assert payload["version"] == __version__

from md_to_pdf_press.engine import ConvertOptions, detect_direction, extract_first_title


def test_detect_direction_rtl_and_ltr():
    ar_md = "# تقرير تقني\nهذا النص مكتوب باللغة العربية مع كود برمجي:\n```python\nprint('hello world from python code block')\n```"
    en_md = "# Architecture Overview\nThis technical specification is written primarily in English."
    assert detect_direction(ar_md, "auto") == "rtl"
    assert detect_direction(en_md, "auto") == "ltr"
    assert detect_direction(en_md, "rtl") == "rtl"


def test_extract_first_title_and_options():
    md = "\n## Intro\n# النظام الأساسي\nتفاصيل"
    assert extract_first_title(md, "Fallback") == "النظام الأساسي"
    opts = ConvertOptions(theme="dark", orientation="landscape", include_toc=True)
    assert opts.theme == "dark"
    assert opts.include_toc is True
