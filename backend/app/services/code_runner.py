from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

from app.agents.code_generator import code_generator
from app.core.config import settings
from app.models.execution import (
    ChartExecutionResult,
    CodeExecutionRequest,
    CodeExecutionResult,
)
from app.models.visualization import CodeGenerationRequest, GeneratedChartCode
from app.prompts.insights import CODE_REPAIR_SYSTEM
from app.utils.llm import complete_json

FORBIDDEN_MODULES = {
    "subprocess",
    "socket",
    "ctypes",
    "pickle",
    "pathlib",  # still allow via pandas paths hardcoded; block dynamic pathlib usage in generated code
    "shutil",
    "http",
    "urllib",
    "requests",
    "ftplib",
    "paramiko",
    "multiprocessing",
    "asyncio",
    "importlib",
    "pty",
    "signal",
    "builtins",
}

# pathlib is commonly needed? Our templates don't import pathlib. Keep forbidden.
# Actually generated templates use string paths only - good.

FORBIDDEN_NAMES = {"eval", "exec", "compile", "__import__", "breakpoint", "input", "open"}
# open is used by pandas read_csv internally but not in user code if they use pd.read_csv
# Blocking open in AST of user code is good.


class SecurityValidationError(ValueError):
    pass


class SecureCodeRunner:
    """
    Execute generated visualization code in an isolated subprocess.

    Captures stdout/stderr/exceptions/output files and optionally repairs
    failing code with an LLM before retrying.
    """

    ALLOWED_OUTPUT_SUFFIXES = {".html", ".png", ".jpg", ".jpeg", ".svg", ".pdf", ".json"}

    def execute_file(self, file_id: str, request: CodeExecutionRequest | None = None) -> CodeExecutionResult:
        request = request or CodeExecutionRequest()
        chart_codes = self._resolve_codes(file_id, request)
        figures_dir = settings.figures_path / file_id
        figures_dir.mkdir(parents=True, exist_ok=True)

        # Prefer one combined script run when available (faster, fewer subprocesses).
        combined = request.combined_script
        if combined:
            combined_result = self._execute_combined(
                file_id=file_id,
                chart_codes=chart_codes,
                combined_script=combined,
                figures_dir=figures_dir,
                timeout_seconds=max(request.timeout_seconds, 120),
            )
            if combined_result.success or not chart_codes:
                return combined_result

        chart_results: list[ChartExecutionResult] = []
        all_outputs: list[str] = []

        for item in chart_codes:
            result = self._execute_with_repair(
                item=item,
                figures_dir=figures_dir,
                max_retries=request.max_retries,
                timeout_seconds=request.timeout_seconds,
            )
            chart_results.append(result)
            all_outputs.extend(result.output_files)

        success = all(chart.success for chart in chart_results) if chart_results else False
        return CodeExecutionResult(
            file_id=file_id,
            success=success,
            charts=chart_results,
            output_files=sorted(set(all_outputs)),
            summary={
                "total_charts": len(chart_results),
                "succeeded": sum(1 for chart in chart_results if chart.success),
                "failed": sum(1 for chart in chart_results if not chart.success),
                "repaired": sum(1 for chart in chart_results if chart.repaired),
                "blocked": sum(1 for chart in chart_results if chart.security_blocked),
                "mode": "per_chart",
            },
        )

    def _execute_combined(
        self,
        file_id: str,
        chart_codes: list[GeneratedChartCode],
        combined_script: str,
        figures_dir: Path,
        timeout_seconds: int,
    ) -> CodeExecutionResult:
        try:
            self.validate_code_security(combined_script)
        except SecurityValidationError as exc:
            return CodeExecutionResult(
                file_id=file_id,
                success=False,
                charts=[
                    ChartExecutionResult(
                        chart_id=item.chart_id,
                        title=item.title,
                        success=False,
                        attempts=1,
                        exception="SecurityValidationError",
                        traceback=str(exc),
                        final_code=item.code,
                        security_blocked=True,
                    )
                    for item in chart_codes
                ],
                output_files=[],
                summary={"mode": "combined", "blocked": True, "error": str(exc)},
            )

        before = self._snapshot_outputs(figures_dir)
        run = self._run_subprocess(combined_script, cwd=figures_dir, timeout_seconds=timeout_seconds)
        after = self._snapshot_outputs(figures_dir)
        new_files = sorted(after - before)
        success = bool(run["success"])

        charts = []
        for item in chart_codes:
            declared = Path(item.output_path) if item.output_path else None
            stem = declared.stem if declared else item.chart_id
            own_files = [
                path
                for path in new_files
                if Path(path).stem == stem
            ]
            if not own_files and declared and declared.exists():
                own_files = [str(declared)]
                png_sibling = declared.with_suffix(".png")
                if png_sibling.exists():
                    own_files.append(str(png_sibling))
            charts.append(
                ChartExecutionResult(
                    chart_id=item.chart_id,
                    title=item.title,
                    success=success and (bool(own_files) or success),
                    attempts=1,
                    stdout=str(run["stdout"] or "") if success else "",
                    stderr=str(run["stderr"] or ""),
                    exception=None if success else str(run["exception"]),
                    traceback=None if success else str(run["traceback"]),
                    output_files=own_files,
                    final_code=combined_script if item == chart_codes[0] else item.code,
                )
            )

        return CodeExecutionResult(
            file_id=file_id,
            success=success,
            charts=charts,
            output_files=new_files,
            summary={
                "mode": "combined",
                "total_charts": len(charts),
                "succeeded": sum(1 for chart in charts if chart.success),
                "failed": sum(1 for chart in charts if not chart.success),
            },
        )

    def _resolve_codes(self, file_id: str, request: CodeExecutionRequest) -> list[GeneratedChartCode]:
        if request.codes:
            items: list[GeneratedChartCode] = []
            for raw in request.codes:
                items.append(
                    GeneratedChartCode(
                        chart_id=str(raw.get("chart_id", "chart")),
                        chart_type=raw.get("chart_type", "histogram"),  # type: ignore[arg-type]
                        title=str(raw.get("title", "Chart")),
                        code=str(raw["code"]),
                        output_path=str(raw.get("output_path") or ""),
                        rationale=str(raw.get("rationale", "")),
                    )
                )
            return items

        if not request.generate_if_missing:
            raise ValueError("No codes provided and generate_if_missing is false.")

        generated = code_generator.generate_for_file(
            file_id,
            CodeGenerationRequest(chart_ids=request.chart_ids, output_format=request.output_format),
        )
        return generated.codes

    def _execute_with_repair(
        self,
        item: GeneratedChartCode,
        figures_dir: Path,
        max_retries: int,
        timeout_seconds: int,
    ) -> ChartExecutionResult:
        code = item.code
        repaired = False
        last_stdout = ""
        last_stderr = ""
        last_exception = None
        last_traceback = None
        output_files: list[str] = []

        for attempt in range(1, max_retries + 2):
            try:
                self.validate_code_security(code)
            except SecurityValidationError as exc:
                return ChartExecutionResult(
                    chart_id=item.chart_id,
                    title=item.title,
                    success=False,
                    attempts=attempt,
                    stdout="",
                    stderr=str(exc),
                    exception="SecurityValidationError",
                    traceback=str(exc),
                    output_files=[],
                    final_code=code,
                    repaired=repaired,
                    security_blocked=True,
                )

            before = self._snapshot_outputs(figures_dir)
            run = self._run_subprocess(code, cwd=figures_dir, timeout_seconds=timeout_seconds)
            after = self._snapshot_outputs(figures_dir)
            new_files = sorted(after - before)
            # Also include declared output_path if it exists
            declared = Path(item.output_path) if item.output_path else None
            if declared and declared.exists():
                new_files.append(str(declared.resolve()))
            output_files = sorted({str(Path(path).resolve()) for path in new_files})

            last_stdout = run["stdout"]
            last_stderr = run["stderr"]
            last_exception = run["exception"]
            last_traceback = run["traceback"]

            if run["success"]:
                return ChartExecutionResult(
                    chart_id=item.chart_id,
                    title=item.title,
                    success=True,
                    attempts=attempt,
                    stdout=last_stdout,
                    stderr=last_stderr,
                    exception=None,
                    traceback=None,
                    output_files=output_files,
                    final_code=code,
                    repaired=repaired,
                )

            if attempt > max_retries:
                break

            fixed = self._repair_code(code, last_traceback or last_stderr or last_exception or "Unknown error")
            if not fixed or fixed.strip() == code.strip():
                break
            code = fixed
            repaired = True

        return ChartExecutionResult(
            chart_id=item.chart_id,
            title=item.title,
            success=False,
            attempts=max_retries + 1,
            stdout=last_stdout,
            stderr=last_stderr,
            exception=last_exception,
            traceback=last_traceback,
            output_files=output_files,
            final_code=code,
            repaired=repaired,
        )

    def validate_code_security(self, code: str) -> None:
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            raise SecurityValidationError(f"Code has syntax errors: {exc}") from exc

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in FORBIDDEN_MODULES or root == "os":
                        raise SecurityValidationError(f"Import of '{alias.name}' is not allowed.")
            elif isinstance(node, ast.ImportFrom):
                module = (node.module or "").split(".")[0]
                if module in FORBIDDEN_MODULES or module == "os":
                    raise SecurityValidationError(f"Import from '{node.module}' is not allowed.")
            elif isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id in FORBIDDEN_NAMES:
                    raise SecurityValidationError(f"Call to '{func.id}' is not allowed.")
                if isinstance(func, ast.Attribute) and func.attr in {"system", "popen", "remove", "rmtree"}:
                    raise SecurityValidationError(f"Call to '{func.attr}' is not allowed.")

    def _run_subprocess(self, code: str, cwd: Path, timeout_seconds: int) -> dict[str, str | bool | None]:
        cwd.mkdir(parents=True, exist_ok=True)
        # Keep temp scripts outside the project tree so uvicorn --reload
        # does not restart the API mid-execution when files appear under data/.
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            delete=False,
            dir=tempfile.gettempdir(),
            encoding="utf-8",
        ) as handle:
            handle.write(code)
            script_path = Path(handle.name)

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["MPLBACKEND"] = "Agg"

        try:
            completed = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=env,
                check=False,
            )
            success = completed.returncode == 0
            stderr = completed.stderr or ""
            stdout = completed.stdout or ""
            exception = None if success else f"Process exited with code {completed.returncode}"
            tb = None if success else stderr
            return {
                "success": success,
                "stdout": stdout,
                "stderr": stderr,
                "exception": exception,
                "traceback": tb,
            }
        except subprocess.TimeoutExpired as exc:
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else f"Timed out after {timeout_seconds}s"
            return {
                "success": False,
                "stdout": stdout,
                "stderr": stderr,
                "exception": "TimeoutExpired",
                "traceback": stderr,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "success": False,
                "stdout": "",
                "stderr": str(exc),
                "exception": type(exc).__name__,
                "traceback": traceback.format_exc(),
            }
        finally:
            script_path.unlink(missing_ok=True)

    def _repair_code(self, code: str, error_text: str) -> str | None:
        result = complete_json(
            CODE_REPAIR_SYSTEM,
            f"Fix this Plotly script.\n\nCODE:\n{code}\n\nERROR:\n{error_text}",
            require_viz_flag=False,
        )
        if not isinstance(result, dict) or not result.get("code"):
            return self._heuristic_repair(code, error_text)
        fixed = str(result["code"])
        if "fig.show(" in fixed:
            fixed = fixed.replace("fig.show()", "# fig.show() disabled")
        return fixed

    def _heuristic_repair(self, code: str, error_text: str) -> str | None:
        """Best-effort local repairs when no LLM is available."""
        fixed = code
        changed = False

        if "fig.show(" in fixed:
            fixed = fixed.replace("fig.show()", "# fig.show() disabled")
            changed = True

        if "ModuleNotFoundError" in error_text and "kaleido" in error_text.lower():
            # Fall back to HTML when PNG export backend is missing
            if "write_image(" in fixed:
                fixed = fixed.replace("fig.write_image(", "fig.write_html(")
                fixed = fixed.replace(".png'", ".html'").replace('.png"', ".html\"")
                changed = True

        if "read_excel" in fixed and "openpyxl" in error_text.lower():
            fixed = fixed.replace("pd.read_excel(DATA_PATH)", "pd.read_csv(DATA_PATH)")
            changed = True

        return fixed if changed else None

    def _snapshot_outputs(self, directory: Path) -> set[str]:
        if not directory.exists():
            return set()
        files: set[str] = set()
        for path in directory.rglob("*"):
            if path.is_file() and path.suffix.lower() in self.ALLOWED_OUTPUT_SUFFIXES:
                files.add(str(path.resolve()))
        return files


secure_code_runner = SecureCodeRunner()
