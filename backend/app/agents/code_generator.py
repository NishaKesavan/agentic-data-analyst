from __future__ import annotations

import json
import textwrap
from pathlib import Path

from app.core.config import settings
from app.models.visualization import (
    ChartSpec,
    CodeGenerationRequest,
    CodeGenerationResult,
    GeneratedChartCode,
    VisualizationPlan,
)
from app.prompts.visualization import CODE_GENERATOR_SYSTEM
from app.services.dataset_loader import resolve_upload_path
from app.agents.visualization_planner import visualization_planner
from app.utils.llm import complete_json


class CodeGeneratorAgent:
    """Convert visualization specs into executable Plotly Python code that saves files."""

    def generate_for_file(
        self,
        file_id: str,
        request: CodeGenerationRequest | None = None,
    ) -> CodeGenerationResult:
        request = request or CodeGenerationRequest()
        plan = request.plan or visualization_planner.plan_file(file_id)
        charts = plan.charts
        if request.chart_ids:
            wanted = set(request.chart_ids)
            charts = [chart for chart in charts if chart.chart_id in wanted]

        data_path = resolve_upload_path(file_id)
        figures_dir = settings.figures_path / file_id
        figures_dir.mkdir(parents=True, exist_ok=True)

        codes: list[GeneratedChartCode] = []
        generator: str = "templates"

        for chart in charts:
            output_path = self._output_path(figures_dir, chart, request.output_format)
            llm_code = self._try_llm_code(chart, data_path, output_path, request.output_format)
            if llm_code:
                code = llm_code
                generator = "llm"
            else:
                code = self._template_code(chart, data_path, output_path, request.output_format)

            codes.append(
                GeneratedChartCode(
                    chart_id=chart.chart_id,
                    chart_type=chart.chart_type,
                    title=chart.title,
                    code=code,
                    output_path=str(output_path),
                    rationale=chart.rationale,
                )
            )

        combined = self._combined_script(file_id, data_path, figures_dir, codes, request.output_format)
        # Persist as .txt so file watchers do not treat chart scripts as app reloads.
        combined_path = figures_dir / "generate_all_charts.py.txt"
        combined_path.write_text(combined, encoding="utf-8")

        return CodeGenerationResult(
            file_id=file_id,
            figures_dir=str(figures_dir),
            codes=codes,
            combined_script=combined,
            generator=generator if codes and generator == "llm" else "templates",  # type: ignore[arg-type]
        )

    def _try_llm_code(
        self,
        chart: ChartSpec,
        data_path: Path,
        output_path: Path,
        output_format: str,
    ) -> str | None:
        payload = {
            "chart": chart.model_dump(),
            "data_path": str(data_path),
            "output_path": str(output_path),
            "output_format": output_format,
        }
        result = complete_json(
            CODE_GENERATOR_SYSTEM,
            f"Generate Plotly code for:\n{json.dumps(payload)}",
            require_viz_flag=True,
        )
        if not isinstance(result, dict) or not result.get("code"):
            return None
        code = str(result["code"]).strip()
        if "fig.show(" in code:
            code = code.replace("fig.show()", "# fig.show() disabled")
        return code

    def _template_code(
        self,
        chart: ChartSpec,
        data_path: Path,
        output_path: Path,
        output_format: str,
    ) -> str:
        x = repr(chart.x)
        y = repr(chart.y)
        color = repr(chart.color)
        title = repr(chart.title)
        nbins = chart.params.get("nbins", 20)
        cols = chart.data_columns or [c for c in [chart.x, chart.y, chart.color] if c]

        save_lines = self._save_lines("fig", output_path, output_format)

        if chart.chart_type == "histogram":
            body = f"fig = px.histogram(df, x={x}, nbins={nbins}, title={title})"
        elif chart.chart_type == "box":
            if chart.x and chart.y:
                body = f"fig = px.box(df, x={x}, y={y}, title={title})"
            else:
                body = f"fig = px.box(df, y={y or x}, title={title})"
        elif chart.chart_type == "bar":
            agg = (chart.aggregation or chart.params.get("agg") or "count").lower()
            if chart.y and agg in {"sum", "mean", "median"}:
                body = textwrap.dedent(
                    f"""
                    plot_df = df[[{x}, {y}]].copy()
                    plot_df[{y}] = pd.to_numeric(plot_df[{y}], errors="coerce")
                    plot_df = plot_df.dropna(subset=[{x}, {y}])
                    plot_df = plot_df.groupby({x}, dropna=False)[{y}].{agg}().reset_index()
                    plot_df = plot_df.sort_values({y}, ascending=False)
                    fig = px.bar(plot_df, x={x}, y={y}, title={title})
                    """
                ).strip()
            else:
                body = textwrap.dedent(
                    f"""
                    counts = df[{x}].astype(str).value_counts().reset_index()
                    counts.columns = [{x}, "count"]
                    fig = px.bar(counts, x={x}, y="count", title={title})
                    """
                ).strip()
        elif chart.chart_type == "pie":
            col = chart.y or chart.x
            body = textwrap.dedent(
                f"""
                counts = df[{col!r}].astype(str).value_counts().reset_index()
                counts.columns = ["label", "count"]
                fig = px.pie(counts, names="label", values="count", title={title})
                """
            ).strip()
        elif chart.chart_type == "scatter":
            body = textwrap.dedent(
                f"""
                plot_df = df.copy()
                plot_df[{x}] = pd.to_numeric(plot_df[{x}], errors="coerce")
                plot_df[{y}] = pd.to_numeric(plot_df[{y}], errors="coerce")
                fig = px.scatter(plot_df, x={x}, y={y}, color={color}, title={title}, opacity=0.65)
                """
            ).strip()
        elif chart.chart_type == "line":
            freq = chart.params.get("freq", "ME")
            agg = (chart.aggregation or chart.params.get("agg") or "sum").lower()
            if agg not in {"sum", "mean", "median", "count"}:
                agg = "sum"
            body = textwrap.dedent(
                f"""
                plot_df = df[[{x}, {y}]].copy()
                plot_df[{x}] = pd.to_datetime(plot_df[{x}], errors="coerce")
                plot_df[{y}] = pd.to_numeric(plot_df[{y}], errors="coerce")
                plot_df = plot_df.dropna(subset=[{x}, {y}]).set_index({x})
                plot_df = plot_df.resample({freq!r})[{y}].{agg}().reset_index()
                fig = px.line(plot_df, x={x}, y={y}, title={title})
                """
            ).strip()
        elif chart.chart_type == "grouped_bar":
            body = f"fig = px.histogram(df, x={x}, color={color}, barmode='group', title={title})"
        elif chart.chart_type == "heatmap":
            numeric_cols = [repr(col) for col in cols]
            body = textwrap.dedent(
                f"""
                numeric_cols = [{', '.join(numeric_cols)}]
                corr = df[numeric_cols].apply(pd.to_numeric, errors="coerce").corr(method="pearson")
                fig = px.imshow(corr, text_auto=True, title={title}, aspect="auto", color_continuous_scale="RdBu_r")
                """
            ).strip()
        else:
            body = f"fig = px.histogram(df, x={x or y}, title={title})"

        lines = [
            "import pandas as pd",
            "import plotly.express as px",
            "",
            f"DATA_PATH = {str(data_path)!r}",
            f"OUTPUT_PATH = {str(output_path)!r}",
            "",
            'df = pd.read_csv(DATA_PATH) if DATA_PATH.lower().endswith(".csv") else pd.read_excel(DATA_PATH)',
            *body.splitlines(),
            *save_lines.splitlines(),
            "",
        ]
        return "\n".join(lines)

    def _combined_script(
        self,
        file_id: str,
        data_path: Path,
        figures_dir: Path,
        codes: list[GeneratedChartCode],
        output_format: str,
    ) -> str:
        sections = [
            "import pandas as pd",
            "import plotly.express as px",
            f"DATA_PATH = {str(data_path)!r}",
            f"FIGURES_DIR = {str(figures_dir)!r}",
            "df = pd.read_csv(DATA_PATH) if DATA_PATH.lower().endswith('.csv') else pd.read_excel(DATA_PATH)",
            "",
            f"# Auto-generated combined Plotly script for file_id={file_id}",
            "",
        ]
        for item in codes:
            sections.append(f"# --- {item.chart_id}: {item.title} ---")
            # Strip per-chart imports/load for combined script; keep figure body+save.
            lines = [
                line
                for line in item.code.splitlines()
                if not line.startswith("import ")
                and not line.startswith("DATA_PATH")
                and not line.startswith("OUTPUT_PATH")
                and "read_csv" not in line
                and "read_excel" not in line
            ]
            # Ensure OUTPUT_PATH local var exists for each chart
            sections.append(f"OUTPUT_PATH = {item.output_path!r}")
            sections.extend(lines)
            sections.append("")
        return "\n".join(sections).strip() + "\n"

    @staticmethod
    def _output_path(figures_dir: Path, chart: ChartSpec, output_format: str) -> Path:
        suffix = ".png" if output_format == "png" else ".html"
        safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in chart.chart_id)
        return figures_dir / f"{safe_id}{suffix}"

    @staticmethod
    def _save_lines(fig_var: str, output_path: Path, output_format: str) -> str:
        html_path = output_path if output_path.suffix == ".html" else output_path.with_suffix(".html")
        png_path = output_path if output_path.suffix == ".png" else output_path.with_suffix(".png")
        if output_format == "png":
            return f'{fig_var}.write_image({str(png_path)!r})\n# Interactive display disabled'
        if output_format == "both":
            return (
                f"{fig_var}.write_html({str(html_path)!r})\n"
                f"try:\n"
                f"    {fig_var}.write_image({str(png_path)!r})\n"
                f"except Exception as _png_err:\n"
                f"    print(f'PNG export skipped: {{_png_err}}')\n"
                f"# Interactive display disabled"
            )
        return f'{fig_var}.write_html({str(html_path)!r})\n# Interactive display disabled'


code_generator = CodeGeneratorAgent()
