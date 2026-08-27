"""
Batch Anomaly Report Generator
Standalone Python version 

Runs batch-anomaly SQL checks against SQL Server archivedb,
renders PDF report, stores in S3, and emails via SES.
"""

import os
import io
import ssl
import html
import json
import boto3
import smtplib
import argparse
from datetime import date, datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from pathlib import Path

# Load environment variables from .env file if it exists
try:
    from dotenv import load_dotenv
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        load_dotenv(env_file)
except ImportError:
    pass

import pyodbc
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

# ========================================================================= #
# Configuration
# ========================================================================= #
class Config:
    """Load configuration from environment or config file"""
    
    # AWS
    REPORT_BUCKET = os.environ.get("REPORT_BUCKET", "batchanamolydetector-292733525266-us-west-2-an")
    REPORT_PREFIX = os.environ.get("REPORT_PREFIX", "reports/batch-anomaly")
    SES_SENDER = os.environ.get("SES_SENDER", "amol.kadu@kortpayments.com")
    DB_SECRET_ID = os.environ.get("DB_SECRET_ID", "batchanamolymonitor/db")
    
    EMAIL_TO = os.environ.get("EMAIL_TO", "amol.kadu@kortpayments.com").split(",")
    #EMAIL_TO = os.environ.get("EMAIL_TO", "amol.kadu@kortpayments.com").split(",")

    # SES SMTP (used instead of the SES API when SMTP creds are provided).
    # These are the SES *SMTP* username/password, NOT your AWS access keys.
    SMTP_HOST = os.environ.get("SMTP_HOST", "email-smtp.us-west-2.amazonaws.com")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
    SMTP_USER = os.environ.get("SMTP_USER", "AKIAZBU3M7HSRECZE76B")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "BM2K7ZkonYeQQxye2qBc7saDhn9osAKFVwBTf3fdXSoB")
    
    # Database (direct connection - override if needed)
    DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.environ.get("DB_PORT", 2303))
    DB_USER = os.environ.get("DB_USER", "svc_app_meritus")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "c4vX5XRfK0R")
    DB_NAME = os.environ.get("DB_NAME", "archivedb")
    DB_TIMEOUT = int(os.environ.get("DB_TIMEOUT", 15))
    DB_ENCRYPTED = os.environ.get("DB_ENCRYPTED", "yes").lower() == "yes"
    
    # Use Secrets Manager?
    USE_SECRETS_MANAGER = os.environ.get("USE_SECRETS_MANAGER", "false").lower() == "true"

    # AWS region (SES/S3 must point at the region where your identities live)
    AWS_REGION = os.environ.get("AWS_REGION", "us-west-2")


# ========================================================================= #
# AWS Clients
# ========================================================================= #
def init_aws_clients():
    """Initialize AWS clients (only if needed)"""
    region = Config.AWS_REGION
    return {
        "s3": boto3.client("s3", region_name=region),
        "ses": boto3.client("ses", region_name=region),
        "secrets": boto3.client("secretsmanager", region_name=region),
    }


# ========================================================================= #
# Database Connection
# ========================================================================= #
def get_db_conn():
    """Connect to SQL Server database"""
    
    if Config.USE_SECRETS_MANAGER:
        # Fetch from Secrets Manager
        secrets = boto3.client("secretsmanager")
        secret = json.loads(
            secrets.get_secret_value(SecretId=Config.DB_SECRET_ID)["SecretString"]
        )
        host = secret["host"]
        port = int(secret.get("port", 2303))
        user = secret["username"]
        password = secret["password"]
        database = secret.get("dbname", "archivedb")
    else:
        # Use environment variables or config defaults
        host = Config.DB_HOST
        port = Config.DB_PORT
        user = Config.DB_USER
        password = Config.DB_PASSWORD
        database = Config.DB_NAME
    
    # Build connection string for pyodbc
    conn_str = (
        f"Driver={{ODBC Driver 17 for SQL Server}};"
        f"Server={host},{port};"
        f"Database={database};"
        f"UID={user};"
        f"PWD={password};"
        f"Encrypt=yes;"
        f"TrustServerCertificate=yes;"
        f"Connection Timeout={Config.DB_TIMEOUT};"
    )
    
    return pyodbc.connect(conn_str)


# ========================================================================= #
# SQL Queries
# ========================================================================= #
MISSING_BATCHES_SQL = """
DECLARE @today DATE = ?;
DECLARE @dow INT = DATEPART(WEEKDAY, @today);

SELECT
    c.tablename,
    c.bin,
    c.source_name,
    c.BankJobServiceTaskID,
    c.[FileName],
    @today AS date_missing
FROM bin_schedule_config c
LEFT JOIN settled_transactions t
    ON c.bin = t.bin
    AND c.source_name = RTRIM(LTRIM(t.source_report_name))
    AND t.report_date = @today
    AND t.tablename != 'Chargebacks'
WHERE c.active = 1
    AND c.tablename != 'Chargebacks'
    AND (
        c.expected_days = 'all'
        OR (c.expected_days = 'weekdays' AND @dow < 6)
        OR (c.expected_days = 'custom'
            AND @dow IN (SELECT value FROM STRING_SPLIT(CAST(c.custom_days AS VARCHAR(MAX)), ',')))
    )
    AND t.bin IS NULL;
"""

SOURCE_GAPS_SQL = """
DECLARE @today DATE = ?;
DECLARE @gap_threshold INT = ?;

WITH source_last_seen AS (
  SELECT
    tablename,
    bin,
    RTRIM(LTRIM(source_report_name)) AS source,
    MAX(report_date) AS last_seen
  FROM settled_transactions
  GROUP BY tablename, bin, RTRIM(LTRIM(source_report_name))
)
SELECT
  s.tablename,
  s.bin,
  s.source,
  s.last_seen,
  t.num_records AS last_num_records,
  DATEDIFF(DAY, s.last_seen, @today) AS gap_days
FROM source_last_seen s
CROSS APPLY (
  SELECT TOP 1 num_records
  FROM settled_transactions
  WHERE RTRIM(LTRIM(source_report_name)) = s.source
    AND bin = s.bin
    AND tablename = s.tablename
    AND report_date = s.last_seen
) t
WHERE DATEDIFF(DAY, s.last_seen, @today) >= @gap_threshold
ORDER BY gap_days DESC;
"""


def check_missing_batches(conn, report_date):
    """Query missing batches for a specific date"""
    cur = conn.cursor()
    cur.execute(MISSING_BATCHES_SQL, (report_date,))
    columns = [d[0] for d in cur.description]
    rows = [dict(zip(columns, row)) for row in cur.fetchall()]
    cur.close()
    return rows


def check_source_gaps(conn, report_date, gap_threshold):
    """Query source gaps as of report date"""
    cur = conn.cursor()
    cur.execute(SOURCE_GAPS_SQL, (report_date, gap_threshold))
    columns = [d[0] for d in cur.description]
    rows = [dict(zip(columns, row)) for row in cur.fetchall()]
    cur.close()
    return rows


# ========================================================================= #
# PDF Generation
# ========================================================================= #
# Columns that are identifiers, not quantities — never thousands-separate these.
RAW_COLUMNS = {"bin"}


def _fmt(v, column=None):
    """Format value for display"""
    if v is None:
        return ""
    if isinstance(v, (date, datetime)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, int):
        # Identifiers (e.g. BIN) render as a plain number with no grouping.
        if column in RAW_COLUMNS:
            return str(v)
        return f"{v:,}"
    return str(v)


def _table(rows, columns, header_labels, col_widths=None, right_align=None):
    """Build reportlab Table from list of dicts.

    col_widths   : optional list of fixed column widths (in inches). Fixing the
                   widths stops ReportLab from squeezing columns — long values
                   wrap onto extra lines (taller rows) instead of breaking a
                   number like 328600 into "32860 / 0".
    right_align  : optional set of column keys to right-align (numeric columns).
    """
    styles = getSampleStyleSheet()
    if not rows:
        empty_style = ParagraphStyle(
            "empty", parent=styles["Italic"],
            textColor=colors.HexColor("#059669"), fontSize=10,
        )
        return Paragraph("✓ No rows returned — no anomalies detected.", empty_style)

    right_align = right_align or set()

    cell_style = ParagraphStyle(
        "cell", parent=styles["Normal"], fontSize=9, leading=13,
        fontName="Helvetica",
        textColor=colors.HexColor("#1f2937"), wordWrap="CJK",
    )
    cell_style_right = ParagraphStyle(
        "cell_r", parent=cell_style, alignment=2,  # TA_RIGHT
    )
    header_style = ParagraphStyle(
        "hcell", parent=styles["Normal"], fontSize=8.5, leading=11,
        textColor=colors.white, fontName="Helvetica-Bold",
    )

    data = [[Paragraph(str(h).upper(), header_style) for h in header_labels]]
    for r in rows:
        data.append([
            Paragraph(_fmt(r.get(c), c),
                      cell_style_right if c in right_align else cell_style)
            for c in columns
        ])

    widths = [w * inch for w in col_widths] if col_widths else None
    tbl = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")

    style = [
        # Header band
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        # Body — soft zebra striping, generous vertical rhythm
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f7fa")]),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, colors.HexColor("#e8ebef")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 1), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 8),
        # Outer frame only — no interior verticals for a cleaner, airier look
        ("LINEBELOW", (0, -1), (-1, -1), 1, colors.HexColor("#111827")),
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.HexColor("#111827")),
    ]
    # Right-align the header cells of numeric columns to match the body.
    for i, c in enumerate(columns):
        if c in right_align:
            style.append(("ALIGN", (i, 0), (i, 0), "RIGHT"))
    tbl.setStyle(TableStyle(style))
    return tbl


def _section_heading(title, count, title_style):
    """Section title with a count badge to its right.

    Green badge when the count is zero (all clear), red when anomalies exist.
    """
    if count > 0:
        badge_bg, badge_fg = colors.HexColor("#fee2e2"), colors.HexColor("#b91c1c")
    else:
        badge_bg, badge_fg = colors.HexColor("#dcfce7"), colors.HexColor("#047857")

    badge_style = ParagraphStyle(
        "badge", fontName="Helvetica-Bold", fontSize=9,
        textColor=badge_fg, alignment=1, leading=11,
    )
    badge = Paragraph(f"{count} found", badge_style)

    row = Table(
        [[Paragraph(title, title_style), badge]],
        colWidths=[8.7 * inch, 1.3 * inch],
    )
    row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (0, 0), 10),
        ("TOPPADDING", (0, 0), (0, 0), 2),
        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
        ("BACKGROUND", (1, 0), (1, 0), badge_bg),
        ("TOPPADDING", (1, 0), (1, 0), 5),
        ("BOTTOMPADDING", (1, 0), (1, 0), 5),
        ("LEFTPADDING", (1, 0), (1, 0), 6),
        ("RIGHTPADDING", (1, 0), (1, 0), 6),
        # Accent tick to the left of the title
        ("LINEBEFORE", (0, 0), (0, 0), 3, colors.HexColor("#3b82f6")),
    ]))
    return row


def build_pdf(as_of_date, date_range, missing_rows, gap_rows, gap_threshold):
    """Generate PDF report"""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(letter),
        leftMargin=0.5 * inch, rightMargin=0.5 * inch,
        topMargin=0.5 * inch, bottomMargin=0.5 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "t", parent=styles["Title"], fontSize=24, fontName="Helvetica-Bold",
        textColor=colors.white, alignment=0, spaceAfter=0, leading=28,
    )
    subtitle_style = ParagraphStyle(
        "sub", parent=styles["Normal"], fontSize=10,
        textColor=colors.HexColor("#c7ced8"), leading=14,
    )
    h2 = ParagraphStyle(
        "h2", parent=styles["Heading2"], fontSize=14, fontName="Helvetica-Bold",
        textColor=colors.HexColor("#111827"), spaceBefore=0, spaceAfter=0, leading=17,
    )

    if len(date_range) > 1:
        span = f"{date_range[0]:%Y-%m-%d} → {date_range[-1]:%Y-%m-%d} ({len(date_range)} days)"
    else:
        span = f"{as_of_date:%B %d, %Y}"

    story = []

    # --- Header banner: dark card holding title + meta line ---
    banner_inner = Table(
        [[Paragraph("Batch Settlement Anomaly Report", title_style)],
         [Paragraph(
             f"Report window: {span} &nbsp;&nbsp;&middot;&nbsp;&nbsp; Database: archivedb "
             f"&nbsp;&nbsp;&middot;&nbsp;&nbsp; Generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC",
             subtitle_style)]],
        colWidths=[10 * inch],
    )
    banner_inner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#111827")),
        ("LEFTPADDING", (0, 0), (-1, -1), 20),
        ("RIGHTPADDING", (0, 0), (-1, -1), 20),
        ("TOPPADDING", (0, 0), (0, 0), 18),
        ("BOTTOMPADDING", (0, 0), (0, 0), 4),
        ("TOPPADDING", (0, 1), (0, 1), 0),
        ("BOTTOMPADDING", (0, 1), (0, 1), 18),
        ("LINEBELOW", (0, -1), (-1, -1), 3, colors.HexColor("#3b82f6")),
    ]))
    story.append(banner_inner)
    story.append(Spacer(1, 24))

    # Missing batches section
    story.append(_section_heading("Missing Batches", len(missing_rows), h2))
    story.append(Spacer(1, 8))
    story.append(_table(
        missing_rows,
        columns=["tablename", "bin", "source_name", "BankJobServiceTaskID","date_missing"],
        header_labels=["Table", "BIN", "Source","Job Details","Date Missing"],
        # Equal-width columns spanning the ~10" landscape usable width.
        col_widths=[2.0, 2.0, 2.0, 2.0, 2.0],
    ))
    story.append(Spacer(1, 28))

    # Source gaps section
    story.append(_section_heading(
        f"Source Gaps  ·  ≥ {gap_threshold} days silent", len(gap_rows), h2))
    story.append(Spacer(1, 8))
    story.append(_table(
        gap_rows,
        columns=["tablename", "bin", "source", "last_seen", "last_num_records", "gap_days"],
        header_labels=["Table", "BIN", "Source", "Last Seen", "Last # Records", "Gap (days)"],
        # Equal-width columns spanning the ~10" landscape usable width.
        col_widths=[1.6667, 1.6667, 1.6667, 1.6667, 1.6667, 1.6667],
        right_align={"last_num_records", "gap_days"},
    ))

    doc.build(story)
    buf.seek(0)
    return buf.read()


def _html_table(rows, columns, header_labels, right_align=None):
    """Render a list of dict rows as an HTML table."""
    right_align = right_align or set()
    if not rows:
        return '<p class="empty">✓ No rows returned — no anomalies detected.</p>'

    head = "".join(f"<th>{lbl}</th>" for lbl in header_labels)
    body = []
    for row in rows:
        cells = []
        for col in columns:
            align = ' class="num"' if col in right_align else ""
            cells.append(f"<td{align}>{html.escape(_fmt(row.get(col), col))}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")

    return (
        "<table><thead><tr>" + head + "</tr></thead>"
        "<tbody>" + "".join(body) + "</tbody></table>"
    )


def build_html(as_of_date, date_range, missing_rows, gap_rows, gap_threshold):
    """Generate the report as a standalone HTML document."""
    if len(date_range) > 1:
        span = f"{date_range[0]:%Y-%m-%d} → {date_range[-1]:%Y-%m-%d} ({len(date_range)} days)"
    else:
        span = f"{as_of_date:%B %d, %Y}"

    def badge(count):
        cls = "badge-red" if count > 0 else "badge-green"
        return f'<span class="badge {cls}">{count} found</span>'

    missing_table = _html_table(
        missing_rows,
        columns=["tablename", "bin", "source_name", "BankJobServiceTaskID", "date_missing"],
        header_labels=["Table", "BIN", "Source", "Job Details", "Date Missing"],
    )
    gap_table = _html_table(
        gap_rows,
        columns=["tablename", "bin", "source", "last_seen", "last_num_records", "gap_days"],
        header_labels=["Table", "BIN", "Source", "Last Seen", "Last # Records", "Gap (days)"],
        right_align={"last_num_records", "gap_days"},
    )

    generated = f"{datetime.utcnow():%Y-%m-%d %H:%M} UTC"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Anomaly Detector</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
         background: #f3f4f6; color: #111827; }}
  .wrap {{ max-width: 1100px; margin: 24px auto; padding: 0 16px; }}
  .banner {{ background: #111827; color: #fff; border-bottom: 3px solid #3b82f6;
            border-radius: 8px 8px 0 0; padding: 20px 24px; }}
  .banner h1 {{ margin: 0 0 6px; font-size: 26px; }}
  .banner .meta {{ color: #c7ced8; font-size: 13px; }}
  section {{ background: #fff; padding: 20px 24px; border: 1px solid #e5e7eb; border-top: none; }}
  section:last-child {{ border-radius: 0 0 8px 8px; }}
  .sec-head {{ display: flex; align-items: center; gap: 12px; border-left: 3px solid #3b82f6;
             padding-left: 10px; margin-bottom: 12px; }}
  .sec-head h2 {{ margin: 0; font-size: 16px; }}
  .badge {{ font-size: 12px; font-weight: 700; padding: 4px 8px; border-radius: 4px; }}
  .badge-red {{ background: #fee2e2; color: #b91c1c; }}
  .badge-green {{ background: #dcfce7; color: #047857; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #e5e7eb; }}
  th {{ background: #f9fafb; font-weight: 600; color: #374151; }}
  td.num, th.num {{ text-align: right; }}
  tbody tr:hover {{ background: #f9fafb; }}
  .empty {{ color: #059669; font-style: italic; margin: 4px 0; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="banner">
    <h1>Anomaly Detector</h1>
    <div class="meta">Report window: {span} &nbsp;&middot;&nbsp; Database: archivedb &nbsp;&middot;&nbsp; Generated {generated}</div>
  </div>
  <section>
    <div class="sec-head"><h2>Missing Batches</h2>{badge(len(missing_rows))}</div>
    {missing_table}
  </section>
  <section>
    <div class="sec-head"><h2>Source Gaps &middot; ≥ {gap_threshold} days silent</h2>{badge(len(gap_rows))}</div>
    {gap_table}
  </section>
</div>
</body>
</html>"""


# ========================================================================= #
# S3 + SES
# ========================================================================= #
def upload_to_s3(s3_client, pdf_bytes, as_of_date):
    """Upload PDF to S3"""
    key = f"{Config.REPORT_PREFIX}/{as_of_date:%Y}/{as_of_date:%m}/batch_anomaly_report_{as_of_date:%Y-%m-%d}.pdf"
    s3_client.put_object(
        Bucket=Config.REPORT_BUCKET,
        Key=key,
        Body=pdf_bytes,
        ContentType="application/pdf"
    )
    print(f"✓ Uploaded to S3: s3://{Config.REPORT_BUCKET}/{key}")
    return key


def _build_email_bodies(as_of_date, missing_count, gap_count, s3_key):
    """Return (plain_text, html) bodies for the email"""
    archive = f"s3://{Config.REPORT_BUCKET}/{s3_key}"

    text = (
        f"Batch settlement anomaly report for {as_of_date:%Y-%m-%d}.\n\n"
        f"  Missing batches : {missing_count}\n"
        f"  Source gaps     : {gap_count}\n\n"
        f"Full report attached (PDF). Archived at:\n"
        f"  {archive}\n"
    )

    # A clean summary: red accent if anything anomalous, green if all clear.
    total = missing_count + gap_count
    if total > 0:
        status_color, status_bg, status_text = "#b91c1c", "#fef2f2", "Anomalies detected"
    else:
        status_color, status_bg, status_text = "#047857", "#ecfdf5", "All clear"

    def stat_card(label, value, highlight):
        color = "#b91c1c" if (highlight and value > 0) else "#111827"
        return f"""
          <td style="padding:0 8px;" width="50%">
            <div style="border:1px solid #e5e7eb; border-radius:8px; padding:16px 18px; background:#ffffff;">
              <div style="font-size:12px; letter-spacing:.04em; text-transform:uppercase; color:#6b7280;">{label}</div>
              <div style="font-size:30px; font-weight:700; color:{color}; margin-top:4px;">{value}</div>
            </div>
          </td>"""

    html = f"""\
<!doctype html>
<html>
<body style="margin:0; padding:0; background:#f3f4f6; font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6; padding:24px 0;">
    <tr><td align="center">
      <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:600px; max-width:600px; background:#ffffff; border-radius:12px; overflow:hidden; box-shadow:0 1px 3px rgba(0,0,0,.08);">
        <!-- Header -->
        <tr><td style="background:#1f2937; padding:24px 28px;">
          <div style="color:#ffffff; font-size:19px; font-weight:700;">Batch Settlement Anomaly Report</div>
          <div style="color:#9ca3af; font-size:13px; margin-top:4px;">{as_of_date:%A, %B %d, %Y} &nbsp;&middot;&nbsp; Database: archivedb</div>
        </td></tr>
        <!-- Status pill -->
        <tr><td style="padding:20px 28px 8px 28px;">
          <span style="display:inline-block; background:{status_bg}; color:{status_color}; font-size:13px; font-weight:600; padding:6px 12px; border-radius:999px;">{status_text}</span>
        </td></tr>
        <!-- Stat cards -->
        <tr><td style="padding:8px 20px 4px 20px;">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
            {stat_card("Missing Batches", missing_count, True)}
            {stat_card("Source Gaps", gap_count, True)}
          </tr></table>
        </td></tr>
        <!-- Body copy -->
        <tr><td style="padding:16px 28px 4px 28px; color:#374151; font-size:14px; line-height:1.6;">
          The full breakdown is attached as a PDF. A copy has been archived to S3:
          <div style="margin-top:8px; font-family:Consolas,Menlo,monospace; font-size:12px; color:#6b7280; word-break:break-all;">{archive}</div>
        </td></tr>
        <!-- Footer -->
        <tr><td style="padding:20px 28px 24px 28px;">
          <hr style="border:none; border-top:1px solid #e5e7eb; margin:0 0 12px 0;">
          <div style="color:#9ca3af; font-size:12px;">Generated automatically on {datetime.utcnow():%Y-%m-%d %H:%M} UTC &middot; Batch Anomaly Detector</div>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""

    return text, html


def _build_email_message(pdf_bytes, as_of_date, recipients, missing_count, gap_count, s3_key):
    """Build the MIME message with an HTML+text body and the PDF attachment"""
    subject = f"Batch Anomaly Report {as_of_date:%Y-%m-%d} — {missing_count} missing, {gap_count} gaps"
    text_body, html_body = _build_email_bodies(
        as_of_date, missing_count, gap_count, s3_key)

    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = Config.SES_SENDER
    msg["To"] = ", ".join(recipients)

    # multipart/alternative: clients pick HTML, fall back to plain text.
    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(text_body, "plain"))
    alt.attach(MIMEText(html_body, "html"))
    msg.attach(alt)

    attachment = MIMEApplication(pdf_bytes, _subtype="pdf")
    attachment.add_header(
        "Content-Disposition", "attachment",
        filename=f"batch_anomaly_report_{as_of_date:%Y-%m-%d}.pdf",
    )
    msg.attach(attachment)
    return msg


def send_email(ses_client, pdf_bytes, as_of_date, recipients, missing_count, gap_count, s3_key):
    """
    Send email with the PDF attached.

    Uses SES SMTP (STARTTLS on port 587) when SMTP_USER/SMTP_PASSWORD are set;
    otherwise falls back to the SES API via the provided boto3 client.
    """
    msg = _build_email_message(
        pdf_bytes, as_of_date, recipients, missing_count, gap_count, s3_key)

    # --- Preferred path: SES SMTP (mirrors the PowerShell Send-MailMessage setup) ---
    if Config.SMTP_USER and Config.SMTP_PASSWORD:
        try:
            context = ssl.create_default_context()
            with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=30) as server:
                server.ehlo()
                server.starttls(context=context)  # TLS 1.2/1.3 negotiated by the OS
                server.ehlo()
                server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
                server.sendmail(Config.SES_SENDER, recipients, msg.as_string())
        except Exception as e:
            print(f"✗ SMTP send FAILED to {', '.join(recipients)}")
            print(f"   From   : {Config.SES_SENDER}")
            print(f"   Server : {Config.SMTP_HOST}:{Config.SMTP_PORT}")
            print(f"   Error  : {e}")
            print("   Common causes: wrong SES SMTP username/password (these are NOT AWS "
                  "access keys), SES sandbox (verify each recipient), or unverified sender.")
            raise

        print(f"✓ Email sent via SMTP → {', '.join(recipients)}")
        print("   Note: 'sent' ≠ 'delivered'. If not in inbox, check spam and SES sending stats.")
        return

    # --- Fallback path: SES API ---
    try:
        resp = ses_client.send_raw_email(
            Source=Config.SES_SENDER,
            Destinations=recipients,
            RawMessage={"Data": msg.as_string()},
        )
    except Exception as e:
        print(f"✗ SES send FAILED to {', '.join(recipients)}")
        print(f"   From   : {Config.SES_SENDER}")
        print(f"   Region : {Config.AWS_REGION}")
        print(f"   Error  : {e}")
        print("   Common causes: SES sandbox (verify each recipient in SES console), "
              "unverified sender identity, or wrong AWS_REGION.")
        raise

    msg_id = resp.get("MessageId", "?")
    print(f"✓ Email accepted by SES (MessageId={msg_id}) → {', '.join(recipients)}")
    print("   Note: 'accepted' ≠ 'delivered'. If not in inbox, check spam and SES sending stats.")


# ========================================================================= #
# Main
# ========================================================================= #
def _parse_date(s):
    """Parse date string YYYY-MM-DD"""
    return datetime.strptime(s, "%Y-%m-%d").date()


def resolve_period(period):
    """
    Resolve a --period value into (as_of_date, range_days).

    Accepts:
        "today"                -> today, 1 day
        "yesterday"            -> yesterday, 1 day
        "7d" / "last7" / "7"   -> today, last 7 days
        "30d" / "last30" / "30"-> today, last 30 days
        "YYYY-MM-DD"           -> that specific day, 1 day
    """
    p = str(period).strip().lower()

    if p in ("today",):
        return datetime.utcnow().date(), 1
    if p in ("yesterday",):
        return datetime.utcnow().date() - timedelta(days=1), 1

    # last N days: accept "7d", "last7", "last-7", or plain "7"
    digits = p.replace("last", "").lstrip("-").replace("d", "").strip()
    if digits.isdigit():
        n = int(digits)
        if n < 1:
            raise ValueError(f"Period days must be >= 1, got: {period}")
        return datetime.utcnow().date(), n

    # otherwise treat as a specific date
    return _parse_date(p), 1


def run_report(as_of_date=None, range_days=1, gap_threshold_days=10, 
               email_to=None, skip_email=False, save_pdf=None):
    """
    Run the batch anomaly report
    
    Args:
        as_of_date: Report date (default: yesterday)
        range_days: Number of days to check for missing batches
        gap_threshold_days: Days threshold for source gap alerts
        email_to: List of email recipients
        skip_email: If True, skip sending email but generate PDF
        save_pdf: If provided, save PDF to this local path instead of S3
    """
    
    # Set defaults
    if as_of_date is None:
        as_of_date = datetime.utcnow().date() - timedelta(days=1)
    elif isinstance(as_of_date, str):
        as_of_date = _parse_date(as_of_date)
    
    if email_to is None:
        email_to = [a.strip() for a in Config.EMAIL_TO if a.strip()]
    
    if not email_to and not skip_email:
        raise ValueError("No email recipients. Set EMAIL_TO env var or use --skip-email")
    
    print(f"🔍 Running batch anomaly report for {as_of_date}")
    print(f"   Range: {range_days} days | Gap threshold: {gap_threshold_days} days")
    
    # Build date range
    date_range = [as_of_date - timedelta(days=i) for i in range(range_days - 1, -1, -1)]
    
    # Query database
    conn = get_db_conn()
    try:
        print("📊 Querying database...")
        missing_rows = []
        for d in date_range:
            missing_rows.extend(check_missing_batches(conn, d))
        gap_rows = check_source_gaps(conn, as_of_date, gap_threshold_days)
    finally:
        conn.close()
    
    print(f"   Found {len(missing_rows)} missing batches, {len(gap_rows)} source gaps")
    
    # Generate HTML report (index.html)
    print("📄 Generating HTML...")
    html_doc = build_html(as_of_date, date_range, missing_rows, gap_rows, gap_threshold_days)
    html_path = Path(__file__).parent / "index.html"
    html_path.write_text(html_doc, encoding="utf-8")
    print(f"✓ Saved HTML to: {html_path}")

    # Generate PDF
    print("📄 Generating PDF...")
    pdf_bytes = build_pdf(as_of_date, date_range, missing_rows, gap_rows, gap_threshold_days)
    
    # Save or upload
    if save_pdf:
        with open(save_pdf, "wb") as f:
            f.write(pdf_bytes)
        print(f"✓ Saved PDF to: {save_pdf}")
    else:
        aws_clients = init_aws_clients()
        s3_key = upload_to_s3(aws_clients["s3"], pdf_bytes, as_of_date)
    
    # Send email
    if not skip_email:
        # SMTP path needs no AWS client; only build one for the SES-API fallback.
        ses_client = None
        if not (Config.SMTP_USER and Config.SMTP_PASSWORD):
            ses_client = init_aws_clients()["ses"]
        send_email(
            ses_client,
            pdf_bytes,
            as_of_date,
            email_to,
            len(missing_rows),
            len(gap_rows),
            s3_key if not save_pdf else "local_file",
        )
    
    print(f"✅ Report complete!")
    return {
        "as_of_date": str(as_of_date),
        "range_days": range_days,
        "missing_batches": len(missing_rows),
        "source_gaps": len(gap_rows),
        "recipients": email_to,
    }


# ========================================================================= #
# CLI
# ========================================================================= #
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Batch Anomaly Report Generator")
    parser.add_argument("--period", default=None,
                        help="Convenience shortcut: today | yesterday | 7d | 30d | YYYY-MM-DD. "
                             "Overrides --date/--range-days when set.")
    parser.add_argument("--date", default=None, help="Report date (YYYY-MM-DD), default: yesterday")
    parser.add_argument("--range-days", type=int, default=1, help="Number of days to check (default: 1)")
    parser.add_argument("--gap-threshold", type=int, default=10, help="Gap threshold in days (default: 10)")
    parser.add_argument("--email-to", nargs="+", default=None, help="Email recipients")
    parser.add_argument("--skip-email", action="store_true", help="Skip sending email")
    parser.add_argument("--save-pdf", default=None, help="Save PDF locally instead of S3")
    
    args = parser.parse_args()

    # --period is a convenience shortcut that resolves to a date + range
    as_of_date = args.date
    range_days = args.range_days
    if args.period:
        as_of_date, range_days = resolve_period(args.period)

    result = run_report(
        as_of_date=as_of_date,
        range_days=range_days,
        gap_threshold_days=args.gap_threshold,
        email_to=args.email_to,
        skip_email=args.skip_email,
        save_pdf=args.save_pdf,
    )
    
    print("\nResult:")
    print(json.dumps(result, indent=2))