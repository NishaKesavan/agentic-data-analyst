from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class CodeExecutionRequest(BaseModel):
    """Run generated Plotly code securely, optionally regenerating first."""

    codes: list[dict[str, Any]] | None = Field(
        default=None,
        description="Optional list of {chart_id, title, code, output_path}. If omitted, code is generated.",
    )
    combined_script: str | None = Field(
        default=None,
        description="Optional combined Plotly script to execute in one subprocess",
    )
    chart_ids: list[str] | None = None
    output_format: Literal["html", "png", "both"] = "html"
    max_retries: int = Field(default=2, ge=0, le=5)
    timeout_seconds: int = Field(default=60, ge=5, le=300)
    generate_if_missing: bool = True


class ChartExecutionResult(BaseModel):
    chart_id: str
    title: str
    success: bool
    attempts: int
    stdout: str = ""
    stderr: str = ""
    exception: str | None = None
    traceback: str | None = None
    output_files: list[str] = Field(default_factory=list)
    final_code: str
    repaired: bool = False
    security_blocked: bool = False


class CodeExecutionResult(BaseModel):
    file_id: str
    success: bool
    charts: list[ChartExecutionResult]
    output_files: list[str] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
