from __future__ import annotations

from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.core.tracing import configure_langsmith, get_traceable
from app.graph.state import (
    AnalysisState,
    PIPELINE_STAGES,
    clean_node,
    correlation_node,
    eda_node,
    generate_code_node,
    increment_viz_retry_node,
    insights_node,
    inspect_node,
    outliers_node,
    report_node,
    route_after_run_code,
    run_code_node,
    supervisor_node,
    visualization_plan_node,
)

traceable = get_traceable()


def build_analysis_graph():
    """Compile the LangGraph workflow that orchestrates all analysis stages."""
    configure_langsmith()

    graph = StateGraph(AnalysisState)

    graph.add_node("n_inspect", inspect_node)
    graph.add_node("n_supervisor", supervisor_node)
    graph.add_node("n_clean", clean_node)
    graph.add_node("n_eda", eda_node)
    graph.add_node("n_correlation", correlation_node)
    graph.add_node("n_outliers", outliers_node)
    graph.add_node("n_visualization_plan", visualization_plan_node)
    graph.add_node("n_generate_code", generate_code_node)
    graph.add_node("n_run_code", run_code_node)
    graph.add_node("n_increment_viz_retry", increment_viz_retry_node)
    graph.add_node("n_insights", insights_node)
    graph.add_node("n_report", report_node)

    graph.add_edge(START, "n_inspect")
    graph.add_edge("n_inspect", "n_supervisor")
    graph.add_edge("n_supervisor", "n_clean")
    graph.add_edge("n_clean", "n_eda")
    graph.add_edge("n_eda", "n_correlation")
    graph.add_edge("n_correlation", "n_outliers")
    graph.add_edge("n_outliers", "n_visualization_plan")
    graph.add_edge("n_visualization_plan", "n_generate_code")
    graph.add_edge("n_generate_code", "n_run_code")

    graph.add_conditional_edges(
        "n_run_code",
        route_after_run_code,
        {
            "insights": "n_insights",
            "retry_generate_code": "n_increment_viz_retry",
        },
    )
    graph.add_edge("n_increment_viz_retry", "n_generate_code")
    graph.add_edge("n_insights", "n_report")
    graph.add_edge("n_report", END)

    return graph.compile()


@lru_cache
def get_analysis_graph():
    return build_analysis_graph()


@traceable(name="analysis_workflow", run_type="chain")
def run_analysis_workflow(
    file_id: str,
    *,
    job_id: str = "",
    include_charts: bool = True,
    max_viz_retries: int = 2,
    report_formats: list[str] | None = None,
) -> AnalysisState:
    """Execute the full analysis graph and return the final shared state."""
    configure_langsmith()
    graph = get_analysis_graph()
    initial: AnalysisState = {
        "file_id": file_id,
        "active_file_id": file_id,
        "job_id": job_id,
        "current_stage": "inspect",
        "errors": [],
        "warnings": [],
        "stage_timings": {},
        "stage_status": {stage: "pending" for stage in PIPELINE_STAGES},
        "viz_retries": 0,
        "max_viz_retries": max_viz_retries,
        "include_charts": include_charts,
        "report_formats": report_formats or ["markdown", "html", "pdf"],
    }
    result: dict[str, Any] = graph.invoke(
        initial,
        config={
            "run_name": f"analysis:{file_id[:8]}",
            "tags": ["agentic-data-analyst", "pipeline"],
            "metadata": {
                "file_id": file_id,
                "job_id": job_id,
                "include_charts": include_charts,
            },
        },
    )
    return result  # type: ignore[return-value]
