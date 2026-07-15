from __future__ import annotations

import base64
import html
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.agents.correlation import correlation_agent
from app.agents.insight import insight_agent
from app.agents.outlier import outlier_agent
from app.agents.visualization_planner import visualization_planner
from app.core.config import settings
from app.models.cleaning import CleaningChangeSummary
from app.models.report import AnalysisBundle, ReportArtifact, ReportRequest, ReportResult, ReportSection
from app.services.eda import eda_service
from app.services.feature_relationships import feature_relationship_service
from app.services.inspector import dataset_inspector
from app.models.execution import CodeExecutionRequest


class ReportAgent:
    """
    Assemble a complete analysis report with overview, cleaning, EDA,
    visualizations, insights, limitations, and recommendations.
    Exports Markdown, HTML, and PDF — charts are embedded into HTML/PDF.
    """

    def generate_for_file(
        self,
        file_id: str,
        request: ReportRequest | None = None,
        bundle: AnalysisBundle | None = None,
    ) -> ReportResult:
        request = request or ReportRequest()
        bundle = bundle or AnalysisBundle()

        if request.run_pipeline:
            bundle = self._populate_bundle(file_id, bundle, include_charts=request.include_charts)

        title = request.title or f"Analysis Report — {file_id[:8]}"
        chart_assets = self._collect_chart_assets(bundle)
        sections = self._build_sections(file_id, title, bundle, chart_assets)
        chart_paths = [asset["png"] or asset["html"] for asset in chart_assets if asset.get("png") or asset.get("html")]
        chart_paths = [str(path) for path in chart_paths if path]

        report_dir = settings.reports_path / file_id
        report_dir.mkdir(parents=True, exist_ok=True)

        markdown_text = self._to_markdown(title, sections, chart_assets)
        artifacts: list[ReportArtifact] = []

        if "markdown" in request.formats:
            md_path = report_dir / "report.md"
            md_path.write_text(markdown_text, encoding="utf-8")
            artifacts.append(
                ReportArtifact(format="markdown", path=str(md_path), size_bytes=md_path.stat().st_size)
            )

        html_text = self._to_html(title, sections, chart_assets)
        if "html" in request.formats:
            html_path = report_dir / "report.html"
            html_path.write_text(html_text, encoding="utf-8")
            artifacts.append(
                ReportArtifact(format="html", path=str(html_path), size_bytes=html_path.stat().st_size)
            )

        if "pdf" in request.formats:
            pdf_path = report_dir / "report.pdf"
            self._to_pdf(pdf_path, title, sections, chart_assets)
            if pdf_path.exists():
                artifacts.append(
                    ReportArtifact(format="pdf", path=str(pdf_path), size_bytes=pdf_path.stat().st_size)
                )

        generator = "rules"
        if bundle.insights and bundle.insights.generator in {"llm", "hybrid"}:
            generator = "hybrid"

        return ReportResult(
            file_id=file_id,
            title=title,
            sections=sections,
            artifacts=artifacts,
            chart_paths=chart_paths,
            generator=generator,  # type: ignore[arg-type]
            metadata={
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "formats": request.formats,
                "section_count": len(sections),
                "embedded_charts": len(chart_assets),
            },
        )

    def _collect_chart_assets(self, bundle: AnalysisBundle) -> list[dict[str, Any]]:
        """Pair chart titles with HTML/PNG outputs for embedding."""
        assets: list[dict[str, Any]] = []
        if not bundle.execution:
            return assets

        for chart in bundle.execution.charts:
            if not chart.success:
                continue
            html_path: Path | None = None
            png_path: Path | None = None
            for raw in chart.output_files:
                path = Path(raw)
                if not path.exists():
                    continue
                suffix = path.suffix.lower()
                if suffix == ".png":
                    png_path = path
                elif suffix in {".html", ".htm"}:
                    html_path = path
                elif suffix in {".jpg", ".jpeg", ".svg"} and png_path is None:
                    png_path = path
            # Discover PNG sibling when only HTML was listed
            if html_path and png_path is None:
                sibling = html_path.with_suffix(".png")
                if sibling.exists():
                    png_path = sibling
            if html_path is None and png_path is None:
                continue
            assets.append(
                {
                    "chart_id": chart.chart_id,
                    "title": chart.title,
                    "html": html_path,
                    "png": png_path,
                }
            )
        return assets

    def _populate_bundle(
        self,
        file_id: str,
        bundle: AnalysisBundle,
        include_charts: bool,
    ) -> AnalysisBundle:
        profile = bundle.profile or dataset_inspector.profile_file(file_id)
        eda = bundle.eda or eda_service.analyze_file(file_id)
        correlations = bundle.correlations or correlation_agent.analyze_file(file_id)
        outliers = bundle.outliers or outlier_agent.analyze_file(file_id)
        relationships = bundle.feature_relationships or feature_relationship_service.analyze_file(
            file_id
        )
        plan = bundle.visualization_plan or visualization_planner.plan_file(file_id)
        insights = bundle.insights or insight_agent.generate(
            file_id=file_id,
            profile=profile,
            eda=eda,
            correlations=correlations,
            outliers=outliers,
            relationships=relationships,
        )

        execution = bundle.execution
        if include_charts and execution is None:
            from app.services.code_runner import secure_code_runner

            execution = secure_code_runner.execute_file(
                file_id,
                CodeExecutionRequest(max_retries=1, timeout_seconds=90, output_format="html"),
            )

        return AnalysisBundle(
            profile=profile,
            cleaning=bundle.cleaning,
            eda=eda,
            correlations=correlations,
            visualization_plan=plan,
            execution=execution,
            insights=insights,
            outliers=outliers,
            feature_relationships=relationships,
        )

    def _build_sections(
        self,
        file_id: str,
        title: str,
        bundle: AnalysisBundle,
        chart_assets: list[dict[str, Any]] | None = None,
    ) -> list[ReportSection]:
        profile = bundle.profile
        eda = bundle.eda
        correlations = bundle.correlations
        insights = bundle.insights
        cleaning = bundle.cleaning
        plan = bundle.visualization_plan
        chart_assets = chart_assets or []

        exec_summary_bits: list[str] = []
        if insights and insights.summary.get("headline"):
            exec_summary_bits.append(f"**Key takeaway:** {insights.summary['headline']}")
        elif insights and insights.insights:
            top = insights.insights[0]
            exec_summary_bits.append(f"**Key takeaway:** {top.statement}")
        if profile:
            exec_summary_bits.append(
                f"Analyzed **{profile.rows}** rows across **{profile.columns}** columns "
                f"({profile.total_missing_pct:.1f}% missing cells)."
            )
        for bullet in (insights.summary.get("exec_bullets") or [])[1:3] if insights else []:
            if bullet and bullet not in "".join(exec_summary_bits):
                exec_summary_bits.append(bullet)
        if bundle.outliers and bundle.outliers.columns:
            top_out = bundle.outliers.columns[0]
            anomaly_line = (
                f"Anomaly spotlight: {top_out.outlier_count} unusual `{top_out.column}` values "
                f"(expected ~{top_out.expected_range})."
            )
            if anomaly_line not in exec_summary_bits:
                exec_summary_bits.append(anomaly_line)
        if correlations and correlations.summary.get("top_associations"):
            top_assoc = correlations.summary["top_associations"][0]
            cols = " vs ".join(top_assoc.get("columns", []))
            assoc_line = (
                f"Strongest observed association: **{cols}** ({top_assoc.get('method')}, "
                f"coef={top_assoc.get('coefficient')})."
            )
            if assoc_line not in "\n".join(exec_summary_bits):
                exec_summary_bits.append(assoc_line)

        sections = [
            ReportSection(
                id="executive_summary",
                title="Executive Summary",
                content_markdown="\n\n".join(exec_summary_bits) or "Analysis complete.",
            ),
            ReportSection(
                id="dataset_overview",
                title="Dataset Overview",
                content_markdown=self._overview_md(file_id, profile),
            ),
            ReportSection(
                id="cleaning_summary",
                title="Cleaning Summary",
                content_markdown=self._cleaning_md(cleaning),
            ),
            ReportSection(
                id="statistics",
                title="Exploratory Statistics",
                content_markdown=self._statistics_md(eda, correlations, bundle.feature_relationships),
            ),
            ReportSection(
                id="outliers",
                title="Anomaly Detection",
                content_markdown=self._outliers_md(bundle.outliers),
            ),
            ReportSection(
                id="charts",
                title="Visualizations",
                content_markdown=self._charts_md(plan, bundle.execution, chart_assets),
            ),
            ReportSection(
                id="business_insights",
                title="Business Insights",
                content_markdown=self._insights_md(insights),
            ),
            ReportSection(
                id="limitations",
                title="Limitations",
                content_markdown=self._limitations_md(insights),
            ),
            ReportSection(
                id="recommendations",
                title="Recommendations",
                content_markdown=self._recommendations_md(insights),
            ),
        ]
        return sections

    def _overview_md(self, file_id: str, profile: Any) -> str:
        if profile is None:
            return f"File ID: `{file_id}`\n\nProfile unavailable."
        dtype_lines = "\n".join(f"- **{key}**: {value}" for key, value in profile.dtype_summary.items())
        cols = ", ".join(f"`{name}`" for name in profile.column_names[:20])
        more = "" if len(profile.column_names) <= 20 else f" (+{len(profile.column_names) - 20} more)"
        return (
            f"- **File ID**: `{file_id}`\n"
            f"- **Filename**: `{profile.filename}`\n"
            f"- **Shape**: {profile.rows} rows × {profile.columns} columns\n"
            f"- **Duplicates**: {profile.duplicate_rows} ({profile.duplicate_pct}%)\n"
            f"- **Missing cells**: {profile.total_missing_cells} ({profile.total_missing_pct}%)\n"
            f"- **Columns**: {cols}{more}\n\n"
            f"**Inferred type mix**\n{dtype_lines or '- n/a'}"
        )

    def _cleaning_md(self, cleaning: CleaningChangeSummary | None) -> str:
        if cleaning is None:
            return (
                "No cleaning summary was provided for this run. "
                "If a cleaned file exists, re-run with cleaning results attached for richer documentation."
            )
        renamed = "\n".join(f"- `{src}` → `{dst}`" for src, dst in cleaning.columns_renamed.items()) or "- None"
        removed = ", ".join(f"`{col}`" for col in cleaning.columns_removed) or "None"
        notes = "\n".join(f"- {note}" for note in cleaning.notes) or "- None"
        return (
            f"- **Rows**: {cleaning.rows_before} → {cleaning.rows_after} "
            f"({cleaning.rows_removed} removed)\n"
            f"- **Columns**: {cleaning.columns_before} → {cleaning.columns_after}\n"
            f"- **Columns removed**: {removed}\n"
            f"- **Missing cells**: {cleaning.missing_cells_before} → {cleaning.missing_cells_after}\n"
            f"- **Duplicates removed**: {cleaning.duplicate_rows_removed}\n"
            f"- **Operations applied**: {cleaning.operations_applied}\n\n"
            f"**Renames**\n{renamed}\n\n"
            f"**Notes**\n{notes}"
        )

    def _statistics_md(self, eda: Any, correlations: Any, relationships: Any = None) -> str:
        parts: list[str] = []
        if eda:
            parts.append("### Numeric summary")
            if not eda.numeric:
                parts.append("No numeric columns profiled.")
            for item in eda.numeric[:10]:
                parts.append(
                    f"- **{item.column}**: mean={item.mean}, median={item.median}, "
                    f"var={item.variance}, skew={item.skewness}, kurtosis={item.kurtosis}"
                )
            parts.append("\n### Categorical summary")
            if not eda.categorical:
                parts.append("No categorical columns profiled.")
            for item in eda.categorical[:10]:
                parts.append(
                    f"- **{item.column}**: unique={item.unique_count}, mode=`{item.mode}` "
                    f"(n={item.mode_frequency})"
                )
        if correlations:
            parts.append("\n### Associations")
            for pair in correlations.pairs[:10]:
                sig = "significant" if pair.significant else "not significant"
                parts.append(
                    f"- **{pair.column_a}** vs **{pair.column_b}** [{pair.method}]: "
                    f"coef={pair.coefficient}, p={pair.p_value} ({sig}; {pair.strength})"
                )
        if relationships:
            if relationships.top_numeric_correlations:
                parts.append("\n### Feature relationships (Pearson)")
                for item in relationships.top_numeric_correlations[:8]:
                    parts.append(
                        f"- **{item.get('column_a')}** vs **{item.get('column_b')}**: "
                        f"r={item.get('pearson')}"
                    )
            if relationships.mutual_information:
                parts.append("\n### Mutual information vs target")
                for item in relationships.mutual_information[:8]:
                    parts.append(
                        f"- **{item.feature}** → **{item.target}**: MI={item.score}"
                    )
            for note in relationships.notes or []:
                parts.append(f"- _{note}_")
        return "\n".join(parts) or "Statistics unavailable."

    def _outliers_md(self, outliers: Any) -> str:
        if outliers is None or not outliers.columns:
            return "No unusual values detected by IQR fences on measure columns."
        lines = [
            f"Scanned measure columns with IQR fences. "
            f"**{outliers.summary.get('columns_with_outliers', 0)}** columns had outliers "
            f"({outliers.summary.get('total_outlier_flags', 0)} flagged values).\n"
        ]
        for item in outliers.columns[:8]:
            top = ", ".join(str(v) for v in item.top_values[:3]) or "n/a"
            lines.append(
                f"- **{item.column}**: {item.outlier_count} outliers ({item.outlier_pct}%). "
                f"Expected range ~{item.expected_range}; fences "
                f"{item.lower_bound}–{item.upper_bound}. Top values: {top}."
            )
        return "\n".join(lines)

    def _charts_md(
        self,
        plan: Any,
        execution: Any,
        chart_assets: list[dict[str, Any]] | None = None,
    ) -> str:
        lines: list[str] = []
        chart_assets = chart_assets or []
        if chart_assets:
            lines.append(
                f"**{len(chart_assets)}** charts are embedded in the HTML and PDF exports "
                "(not separate downloads)."
            )
        if plan and plan.charts:
            lines.append("\nPlanned visualizations:")
            for chart in plan.charts:
                lines.append(f"- **{chart.title}** (`{chart.chart_type}`): {chart.rationale}")
        if execution:
            lines.append("\nExecution results:")
            for chart in execution.charts:
                status = "success" if chart.success else "failed"
                lines.append(f"- **{chart.title}**: {status}")
        if not lines:
            return "No charts planned or generated."
        return "\n".join(lines)

    def _to_markdown(
        self,
        title: str,
        sections: list[ReportSection],
        chart_assets: list[dict[str, Any]],
    ) -> str:
        chunks = [f"# {title}", ""]
        for section in sections:
            chunks.append(f"## {section.title}")
            chunks.append("")
            chunks.append(section.content_markdown)
            chunks.append("")
            if section.id == "charts" and chart_assets:
                for asset in chart_assets:
                    chunks.append(f"### {asset['title']}")
                    png = asset.get("png")
                    if png and Path(png).exists():
                        chunks.append(f"![ {asset['title']} ]({Path(png).as_posix()})")
                    else:
                        chunks.append(f"_Chart image unavailable — see HTML report._")
                    chunks.append("")
        return "\n".join(chunks)

    def _to_html(
        self,
        title: str,
        sections: list[ReportSection],
        chart_assets: list[dict[str, Any]],
    ) -> str:
        body_parts: list[str] = [f"<h1>{html.escape(title)}</h1>"]
        for section in sections:
            body_parts.append(f"<section id='{html.escape(section.id)}'>")
            body_parts.append(f"<h2>{html.escape(section.title)}</h2>")
            body_parts.append(self._markdownish_to_html(section.content_markdown))
            if section.id == "charts":
                body_parts.append(self._embed_charts_html(chart_assets))
            body_parts.append("</section>")

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>{html.escape(title)}</title>
  <style>
    body {{ font-family: Georgia, 'Times New Roman', serif; margin: 2rem auto; max-width: 960px; color: #1a1a1a; line-height: 1.55; }}
    h1,h2,h3 {{ font-family: 'Segoe UI', sans-serif; color: #111827; }}
    code {{ background: #f3f4f6; padding: 0.1rem 0.35rem; border-radius: 4px; }}
    section {{ margin-bottom: 2rem; padding-bottom: 1rem; border-bottom: 1px solid #e5e7eb; }}
    ul {{ padding-left: 1.2rem; }}
    .chart-block {{ margin: 1.25rem 0 2rem; }}
    .chart-block img {{ max-width: 100%; height: auto; border: 1px solid #e5e7eb; border-radius: 8px; }}
    .chart-block iframe {{ width: 100%; height: 460px; border: 1px solid #e5e7eb; border-radius: 8px; background: #fff; }}
  </style>
</head>
<body>
{''.join(body_parts)}
</body>
</html>
"""

    def _embed_charts_html(self, chart_assets: list[dict[str, Any]]) -> str:
        if not chart_assets:
            return "<p><em>No chart images available to embed.</em></p>"
        parts: list[str] = []
        for asset in chart_assets:
            title = html.escape(str(asset.get("title") or "Chart"))
            parts.append(f'<div class="chart-block"><h3>{title}</h3>')
            png = asset.get("png")
            html_path = asset.get("html")
            if png and Path(png).exists():
                data_uri = self._file_to_data_uri(Path(png))
                parts.append(f'<img src="{data_uri}" alt="{title}"/>')
            elif html_path and Path(html_path).exists():
                # Self-contained embedding so one downloaded HTML includes all plots
                chart_html = Path(html_path).read_text(encoding="utf-8", errors="replace")
                parts.append(
                    f'<iframe title="{title}" srcdoc="{html.escape(chart_html, quote=True)}"></iframe>'
                )
            else:
                parts.append("<p><em>Chart file missing.</em></p>")
            parts.append("</div>")
        return "\n".join(parts)

    @staticmethod
    def _file_to_data_uri(path: Path) -> str:
        mime, _ = mimetypes.guess_type(str(path))
        mime = mime or "application/octet-stream"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{encoded}"

    def _to_pdf(
        self,
        pdf_path: Path,
        title: str,
        sections: list[ReportSection],
        chart_assets: list[dict[str, Any]],
    ) -> None:
        try:
            from fpdf import FPDF
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "fpdf2 is required for PDF export. Install with: pip install fpdf2"
            ) from exc

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_left_margin(15)
        pdf.set_right_margin(15)
        pdf.set_x(15)
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(0, 10, self._pdf_text(title))
        pdf.ln(4)

        for section in sections:
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 13)
            pdf.multi_cell(0, 8, self._pdf_text(section.title))
            pdf.ln(1)
            pdf.set_font("Helvetica", size=11)
            text = self._strip_md(section.content_markdown)
            for paragraph in text.split("\n"):
                if paragraph.strip():
                    pdf.set_x(pdf.l_margin)
                    safe = self._pdf_text(paragraph.strip())
                    safe = safe.replace("\\", "/")
                    pdf.multi_cell(0, 6, safe)
            if section.id == "charts":
                self._embed_charts_pdf(pdf, chart_assets)
            pdf.ln(3)

        pdf.output(str(pdf_path))

    def _embed_charts_pdf(self, pdf: Any, chart_assets: list[dict[str, Any]]) -> None:
        usable_width = pdf.w - pdf.l_margin - pdf.r_margin
        for asset in chart_assets:
            title = str(asset.get("title") or "Chart")
            png = asset.get("png")
            pdf.ln(2)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 11)
            pdf.multi_cell(0, 6, self._pdf_text(title))
            if png and Path(png).exists():
                if pdf.get_y() > pdf.h - 90:
                    pdf.add_page()
                pdf.set_x(pdf.l_margin)
                try:
                    pdf.image(str(png), w=usable_width)
                except Exception:  # noqa: BLE001
                    pdf.set_font("Helvetica", size=10)
                    pdf.multi_cell(0, 5, self._pdf_text(f"(Could not embed image: {png})"))
            else:
                pdf.set_font("Helvetica", size=10)
                pdf.multi_cell(
                    0,
                    5,
                    self._pdf_text("Chart image unavailable (PNG not generated). See HTML report."),
                )
            pdf.ln(2)

    def _insights_md(self, insights: Any) -> str:
        if insights is None or not insights.insights:
            return "No insights generated."
        lines: list[str] = []
        for item in insights.insights:
            if item.category == "recommendation":
                continue
            lines.append(f"### {item.title}")
            lines.append(item.statement)
            lines.append(f"\n_Evidence:_ {item.evidence}  ")
            lines.append(f"_Confidence:_ {item.confidence}\n")
        if insights.anomalies:
            lines.append("### Anomalies")
            for item in insights.anomalies:
                lines.append(f"- **{item.title}**: {item.statement}")
        return "\n".join(lines)

    def _limitations_md(self, insights: Any) -> str:
        if insights and insights.limitations:
            return "\n".join(f"- {item}" for item in insights.limitations)
        return (
            "- Associations are observational and may not imply causation.\n"
            "- Report quality depends on input data completeness and representativeness."
        )

    def _recommendations_md(self, insights: Any) -> str:
        recs = []
        if insights:
            recs = [item for item in insights.insights if item.category == "recommendation"]
        if not recs:
            return (
                "- Validate key associations on a holdout sample before operational use.\n"
                "- Monitor data quality for high-missing or unstable fields.\n"
                "- Pair quantitative findings with domain review before major decisions."
            )
        return "\n".join(f"- **{item.title}**: {item.statement}" for item in recs)

    @staticmethod
    def _pdf_text(value: str) -> str:
        return value.encode("latin-1", "replace").decode("latin-1")

    @staticmethod
    def _markdownish_to_html(text: str) -> str:
        lines = text.splitlines()
        html_lines: list[str] = []
        in_list = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("### "):
                if in_list:
                    html_lines.append("</ul>")
                    in_list = False
                html_lines.append(f"<h3>{ReportAgent._inline_md(stripped[4:])}</h3>")
            elif stripped.startswith("- "):
                if not in_list:
                    html_lines.append("<ul>")
                    in_list = True
                html_lines.append(f"<li>{ReportAgent._inline_md(stripped[2:])}</li>")
            elif stripped == "":
                if in_list:
                    html_lines.append("</ul>")
                    in_list = False
                html_lines.append("<br/>")
            else:
                if in_list:
                    html_lines.append("</ul>")
                    in_list = False
                html_lines.append(f"<p>{ReportAgent._inline_md(stripped)}</p>")
        if in_list:
            html_lines.append("</ul>")
        return "\n".join(html_lines)

    @staticmethod
    def _inline_md(text: str) -> str:
        escaped = html.escape(text)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        escaped = re.sub(r"`(.+?)`", r"<code>\1</code>", escaped)
        return escaped

    @staticmethod
    def _strip_md(text: str) -> str:
        cleaned = text.replace("**", "").replace("`", "")
        cleaned = re.sub(r"^#+\s*", "", cleaned, flags=re.MULTILINE)
        return cleaned


report_agent = ReportAgent()
