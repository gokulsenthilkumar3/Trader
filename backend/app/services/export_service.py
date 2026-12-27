import csv
from datetime import datetime, timezone
import hashlib
import io
import zipfile
from xml.sax.saxutils import escape


def _csv_safe(v):
    """Neutralise spreadsheet formula injection (cells starting = + - @ tab CR are executed by Excel)."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def generate_csv_bytes(rows: list[dict]) -> bytes:
    if not rows:
        return b"No data\n"
    buf = io.StringIO()
    headers = list(rows[0].keys())
    writer = csv.DictWriter(buf, fieldnames=headers)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_safe(row.get(k, "")) for k in headers})
    return buf.getvalue().encode("utf-8-sig")


def _col_letter(idx: int) -> str:
    res = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def generate_xlsx_bytes(title: str, rows: list[dict]) -> bytes:
    """Build a valid multi-file OpenXML .xlsx spreadsheet purely with stdlib zipfile."""
    sheet_rows_xml: list[str] = []
    if not rows:
        sheet_rows_xml.append(
            f'<row r="1"><c r="A1" t="inlineStr"><is><t>{escape(title)}</t></is></c></row>'
        )
    else:
        headers = list(rows[0].keys())
        header_cells = "".join(
            f'<c r="{_col_letter(c)}1" t="inlineStr"><is><t>{escape(str(h))}</t></is></c>'
            for c, h in enumerate(headers)
        )
        sheet_rows_xml.append(f'<row r="1">{header_cells}</row>')

        for r_idx, row in enumerate(rows[:5000], start=2):
            cells = []
            for c_idx, h in enumerate(headers):
                val = row.get(h, "")
                ref = f"{_col_letter(c_idx)}{r_idx}"
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    cells.append(f'<c r="{ref}"><v>{val}</v></c>')
                else:
                    txt = "" if val is None else str(val)
                    cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(txt)}</t></is></c>')
            sheet_rows_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows_xml)}</sheetData>'
        "</worksheet>"
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )

    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="TradeBridge Export" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )

    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return out.getvalue()


def _pdf_escape(text: str) -> str:
    ascii_safe = text.encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generate_pdf_bytes(title: str, subtitle: str, summary_lines: list[str], rows: list[dict]) -> bytes:
    """Build a valid multi-line Helvetica PDF 1.4 report purely in Python."""
    lines: list[tuple[int, str]] = [(16, title)]
    if subtitle:
        lines.append((10, subtitle))
    lines.append((8, "-" * 92))
    for s in summary_lines[:10]:
        lines.append((10, s[:110]))
    if rows:
        lines.append((8, "-" * 92))
        headers = list(rows[0].keys())[:6]
        lines.append((9, " | ".join(str(h)[:16] for h in headers)))
        for row in rows[:38]:
            vals = [str(row.get(h, ""))[:16] for h in headers]
            lines.append((8, " | ".join(vals)))

    stream_ops = ["BT"]
    y = 755
    for size, txt in lines:
        if y < 45:
            break
        stream_ops.append(f"/F1 {size} Tf 1 0 0 1 40 {y} Tm ({_pdf_escape(txt)}) Tj")
        y -= max(14, size + 5)
    stream_ops.append("ET")
    stream_bytes = "\n".join(stream_ops).encode("latin-1")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("latin-1")
        + stream_bytes
        + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]

    pdf = io.BytesIO()
    pdf.write(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(pdf.tell())
        pdf.write(obj)
    xref_pos = pdf.tell()
    pdf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        pdf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.write(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return pdf.getvalue()


def _ics_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def generate_ics_bytes(title: str, description: str, schedule_label: str, starts: list[datetime] | None = None) -> bytes:
    """An iCalendar file with one 30-minute event per start time (UTC); one event starting now when none are given."""
    now = datetime.now(timezone.utc)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//TradeBridge//Global Trade Intelligence//EN"]
    for start in starts if starts is not None else [now]:
        stamp = f"{start:%Y%m%dT%H%M%SZ}"
        uid = hashlib.sha256(f"{title}|{stamp}".encode()).hexdigest()[:24]
        lines += ["BEGIN:VEVENT", f"UID:{uid}@tradebridge", f"DTSTAMP:{now:%Y%m%dT%H%M%SZ}", f"DTSTART:{stamp}", "DURATION:PT30M",
                  f"SUMMARY:{_ics_text(title)}", f"DESCRIPTION:{_ics_text(f'{description} ({schedule_label})')}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")
