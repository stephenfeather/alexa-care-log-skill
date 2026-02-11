"""PDF report generation and S3 upload service."""

import io
import os
import json
import logging
from datetime import datetime, timezone
from typing import Optional
from collections import defaultdict

import boto3
from botocore.exceptions import ClientError
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.widgets.markers import makeMarker

from models.entry import Entry, EntryType, VitalType
from models.person import Person
from utils.responses import DISCLAIMERS

logger = logging.getLogger(__name__)


class ReportService:
    """Service for generating PDF reports and uploading to S3."""

    SIGNED_URL_EXPIRY = 86400  # 24 hours in seconds

    def __init__(
        self,
        bucket_name: Optional[str] = None,
        s3_client=None,
    ):
        """
        Initialize the report service.

        Args:
            bucket_name: S3 bucket name (default from env)
            s3_client: Optional boto3 S3 client (for testing)
        """
        self.s3 = s3_client or boto3.client("s3")
        self.bucket_name = bucket_name or os.environ.get(
            "REPORTS_BUCKET", "care-log-reports-dev"
        )

    def generate_report(
        self,
        entries: list[Entry],
        persons: list[Person],
        start_date: datetime,
        end_date: datetime,
        household_id: str,
    ) -> bytes:
        """
        Generate a PDF report for the given entries.

        Args:
            entries: List of log entries to include
            persons: List of household members
            start_date: Report period start
            end_date: Report period end
            household_id: Household identifier (for filename)

        Returns:
            PDF file as bytes
        """
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=0.75 * inch,
            leftMargin=0.75 * inch,
            topMargin=0.75 * inch,
            bottomMargin=0.75 * inch,
        )

        styles = getSampleStyleSheet()
        story = []

        # Title
        title_style = ParagraphStyle(
            "Title",
            parent=styles["Heading1"],
            fontSize=24,
            spaceAfter=12,
            textColor=colors.HexColor("#2c3e50"),
        )
        story.append(Paragraph("Care Log Report", title_style))

        # Date range
        date_format = "%B %d, %Y"
        date_range = f"{start_date.strftime(date_format)} - {end_date.strftime(date_format)}"
        story.append(Paragraph(f"<b>Period:</b> {date_range}", styles["Normal"]))
        story.append(
            Paragraph(
                f"<b>Generated:</b> {datetime.now(timezone.utc).strftime('%B %d, %Y at %I:%M %p')} UTC",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 0.25 * inch))

        # Summary section
        story.append(Paragraph("Summary", styles["Heading2"]))
        summary_data = self._generate_summary(entries, persons)
        summary_table = Table(
            summary_data,
            colWidths=[2.5 * inch, 4 * inch],
        )
        summary_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#ecf0f1")),
                    ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#2c3e50")),
                    ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#bdc3c7")),
                ]
            )
        )
        story.append(summary_table)
        story.append(Spacer(1, 0.25 * inch))

        # Group entries by person
        entries_by_person = defaultdict(list)
        for entry in entries:
            entries_by_person[entry.person_name].append(entry)

        # Generate sections for each person
        for person_name in sorted(entries_by_person.keys()):
            person_entries = entries_by_person[person_name]
            story.append(PageBreak())
            story.append(Paragraph(f"Entries for {person_name}", styles["Heading2"]))

            # Vitals section
            vitals = [e for e in person_entries if e.entry_type == EntryType.VITAL]
            if vitals:
                story.append(Paragraph("Vital Signs", styles["Heading3"]))
                vitals_table = self._create_vitals_table(vitals)
                story.append(vitals_table)
                story.append(Spacer(1, 0.15 * inch))

                # Add chart if enough data points
                bp_entries = [
                    e for e in vitals
                    if e.vital_data and e.vital_data.vital_type == VitalType.BLOOD_PRESSURE
                ]
                if len(bp_entries) >= 3:
                    chart = self._create_bp_chart(bp_entries)
                    if chart:
                        story.append(chart)
                        story.append(Spacer(1, 0.15 * inch))

            # Activities section
            activities = [e for e in person_entries if e.entry_type == EntryType.ACTIVITY]
            if activities:
                story.append(Paragraph("Activities", styles["Heading3"]))
                activities_table = self._create_activities_table(activities)
                story.append(activities_table)
                story.append(Spacer(1, 0.15 * inch))

            # Symptoms section
            symptoms = [e for e in person_entries if e.entry_type == EntryType.SYMPTOM]
            if symptoms:
                story.append(Paragraph("Symptoms & Observations", styles["Heading3"]))
                symptoms_table = self._create_symptoms_table(symptoms)
                story.append(symptoms_table)
                story.append(Spacer(1, 0.15 * inch))

            # Seizures section
            seizures = [e for e in person_entries if e.entry_type == EntryType.SEIZURE]
            if seizures:
                story.append(Paragraph("Seizure Events", styles["Heading3"]))
                seizures_table = self._create_seizures_table(seizures)
                story.append(seizures_table)
                story.append(Spacer(1, 0.15 * inch))

        # Disclaimer footer
        story.append(Spacer(1, 0.5 * inch))
        disclaimer_style = ParagraphStyle(
            "Disclaimer",
            parent=styles["Normal"],
            fontSize=8,
            textColor=colors.gray,
            borderColor=colors.gray,
            borderWidth=0.5,
            borderPadding=8,
        )
        story.append(Paragraph(DISCLAIMERS.REPORT_FOOTER, disclaimer_style))

        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()

    def _generate_summary(
        self, entries: list[Entry], persons: list[Person]
    ) -> list[list[str]]:
        """Generate summary data for the report."""
        total_entries = len(entries)
        persons_count = len(set(e.person_name for e in entries))

        vitals_count = len([e for e in entries if e.entry_type == EntryType.VITAL])
        activities_count = len([e for e in entries if e.entry_type == EntryType.ACTIVITY])
        symptoms_count = len([e for e in entries if e.entry_type == EntryType.SYMPTOM])
        seizures_count = len([e for e in entries if e.entry_type == EntryType.SEIZURE])

        return [
            ["Total Entries", str(total_entries)],
            ["People Tracked", str(persons_count)],
            ["Vital Sign Readings", str(vitals_count)],
            ["Activities Logged", str(activities_count)],
            ["Symptoms/Observations", str(symptoms_count)],
            ["Seizure Events", str(seizures_count)],
        ]

    def _create_vitals_table(self, vitals: list[Entry]) -> Table:
        """Create a table of vital sign entries."""
        headers = ["Date/Time", "Type", "Value"]
        data = [headers]

        for entry in sorted(vitals, key=lambda e: e.parsed_timestamp):
            time_str = entry.parsed_timestamp.strftime("%m/%d %I:%M %p")
            value_str = self._format_vital_value(entry)
            vital_type = entry.vital_data.vital_type.value if entry.vital_data else ""
            data.append([time_str, vital_type.replace("_", " ").title(), value_str])

        table = Table(data, colWidths=[1.5 * inch, 1.5 * inch, 3.5 * inch])
        table.setStyle(self._get_table_style())
        return table

    def _format_vital_value(self, entry: Entry) -> str:
        """Format vital data for display."""
        if not entry.vital_data:
            return ""

        vd = entry.vital_data
        if vd.vital_type == VitalType.BLOOD_PRESSURE:
            result = f"{vd.systolic}/{vd.diastolic} mmHg"
            if vd.heart_rate:
                result += f", pulse {vd.heart_rate}"
            return result
        elif vd.vital_type == VitalType.TEMPERATURE:
            unit = "°F" if vd.temperature_unit == "F" else "°C"
            return f"{vd.temperature}{unit}"
        elif vd.vital_type == VitalType.SPO2:
            result = f"{vd.spo2}%"
            if vd.supplemental_oxygen:
                result += f" ({vd.supplemental_oxygen})"
            return result
        elif vd.vital_type == VitalType.HEART_RATE:
            return f"{vd.heart_rate} bpm"
        return ""

    def _create_activities_table(self, activities: list[Entry]) -> Table:
        """Create a table of activity entries."""
        headers = ["Date/Time", "Activity", "Notes"]
        data = [headers]

        for entry in sorted(activities, key=lambda e: e.parsed_timestamp):
            time_str = entry.parsed_timestamp.strftime("%m/%d %I:%M %p")
            activity = entry.activity_type.value if entry.activity_type else "other"
            notes = entry.activity_notes or entry.raw_utterance[:50]
            data.append([time_str, activity.title(), notes])

        table = Table(data, colWidths=[1.5 * inch, 1.5 * inch, 3.5 * inch])
        table.setStyle(self._get_table_style())
        return table

    def _create_symptoms_table(self, symptoms: list[Entry]) -> Table:
        """Create a table of symptom entries."""
        headers = ["Date/Time", "Description", "Keywords"]
        data = [headers]

        for entry in sorted(symptoms, key=lambda e: e.parsed_timestamp):
            time_str = entry.parsed_timestamp.strftime("%m/%d %I:%M %p")
            description = entry.symptom_text or entry.raw_utterance
            keywords = ", ".join(entry.keywords) if entry.keywords else "-"
            data.append([time_str, description[:60], keywords])

        table = Table(data, colWidths=[1.5 * inch, 3 * inch, 2 * inch])
        table.setStyle(self._get_table_style())
        return table

    def _create_seizures_table(self, seizures: list[Entry]) -> Table:
        """Create a table of seizure entries."""
        headers = ["Date/Time", "Duration", "Severity", "Notes"]
        data = [headers]

        for entry in sorted(seizures, key=lambda e: e.parsed_timestamp):
            time_str = entry.parsed_timestamp.strftime("%m/%d %I:%M %p")
            duration = "-"
            severity = "-"
            notes = entry.raw_utterance[:40]

            if entry.seizure_data:
                if entry.seizure_data.duration_minutes:
                    duration = f"{entry.seizure_data.duration_minutes} min"
                if entry.seizure_data.severity:
                    severity = f"{entry.seizure_data.severity}/5"
                if entry.seizure_data.notes:
                    notes = entry.seizure_data.notes[:40]

            data.append([time_str, duration, severity, notes])

        table = Table(data, colWidths=[1.5 * inch, 1 * inch, 1 * inch, 3 * inch])
        table.setStyle(self._get_table_style())
        return table

    def _get_table_style(self) -> TableStyle:
        """Get standard table style."""
        return TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3498db")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8f9fa")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f9fa")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dee2e6")),
            ]
        )

    def _create_bp_chart(self, bp_entries: list[Entry]) -> Optional[Drawing]:
        """Create a blood pressure chart if enough data points."""
        if len(bp_entries) < 3:
            return None

        try:
            drawing = Drawing(450, 200)

            # Prepare data
            systolic_data = []
            diastolic_data = []

            for i, entry in enumerate(sorted(bp_entries, key=lambda e: e.parsed_timestamp)):
                if entry.vital_data:
                    systolic_data.append((i, entry.vital_data.systolic or 0))
                    diastolic_data.append((i, entry.vital_data.diastolic or 0))

            if not systolic_data:
                return None

            # Create line plot
            lp = LinePlot()
            lp.x = 50
            lp.y = 50
            lp.height = 125
            lp.width = 350
            lp.data = [systolic_data, diastolic_data]

            lp.lines[0].strokeColor = colors.HexColor("#e74c3c")
            lp.lines[0].symbol = makeMarker("Circle")
            lp.lines[1].strokeColor = colors.HexColor("#3498db")
            lp.lines[1].symbol = makeMarker("Square")

            drawing.add(lp)

            # Add legend
            legend = Legend()
            legend.x = 50
            legend.y = 10
            legend.dx = 8
            legend.dy = 8
            legend.fontName = "Helvetica"
            legend.fontSize = 8
            legend.boxAnchor = "w"
            legend.colorNamePairs = [
                (colors.HexColor("#e74c3c"), "Systolic"),
                (colors.HexColor("#3498db"), "Diastolic"),
            ]
            drawing.add(legend)

            return drawing

        except Exception as e:
            logger.warning(f"Failed to create BP chart: {e}")
            return None

    def upload_report(
        self,
        pdf_bytes: bytes,
        household_id: str,
        report_type: str = "report",
    ) -> str:
        """
        Upload PDF to S3 and return signed URL.

        Args:
            pdf_bytes: The PDF file as bytes
            household_id: Household identifier
            report_type: Type of report ("report" or "export")

        Returns:
            Signed URL for the uploaded report
        """
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        key = f"reports/{household_id}/{report_type}-{timestamp}.pdf"

        try:
            self.s3.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=pdf_bytes,
                ContentType="application/pdf",
            )

            # Generate signed URL
            url = self.s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": key},
                ExpiresIn=self.SIGNED_URL_EXPIRY,
            )

            logger.info(f"Report uploaded to s3://{self.bucket_name}/{key}")
            return url

        except ClientError as e:
            logger.error(f"Failed to upload report: {e}")
            raise

    def generate_json_export(
        self,
        entries: list[Entry],
        persons: list[Person],
        household_id: str,
    ) -> str:
        """
        Generate JSON export for GDPR/CCPA compliance.

        Args:
            entries: List of all entries
            persons: List of household members
            household_id: Household identifier

        Returns:
            Signed URL for the uploaded JSON file
        """
        export_data = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "household_id": household_id,
            "persons": [
                {
                    "person_id": p.person_id,
                    "name": p.name,
                    "aliases": p.aliases,
                }
                for p in persons
            ],
            "entries": [
                {
                    "entry_id": e.entry_id,
                    "person_name": e.person_name,
                    "entry_type": e.entry_type.value,
                    "raw_utterance": e.raw_utterance,
                    "parsed_timestamp": e.parsed_timestamp.isoformat(),
                    "logged_timestamp": e.logged_timestamp.isoformat(),
                    "data": e.vital_data.to_dict() if e.vital_data else None,
                    "seizure_data": e.seizure_data.to_dict() if e.seizure_data else None,
                    "activity_type": e.activity_type.value if e.activity_type else None,
                    "symptom_text": e.symptom_text,
                    "keywords": e.keywords,
                }
                for e in entries
            ],
        }

        json_bytes = json.dumps(export_data, indent=2).encode("utf-8")
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        key = f"exports/{household_id}/data-export-{timestamp}.json"

        try:
            self.s3.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=json_bytes,
                ContentType="application/json",
            )

            url = self.s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": key},
                ExpiresIn=self.SIGNED_URL_EXPIRY,
            )

            return url

        except ClientError as e:
            logger.error(f"Failed to upload JSON export: {e}")
            raise
