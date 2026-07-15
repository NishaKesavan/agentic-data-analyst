"""LangGraph / LangChain agent nodes and analysis agents."""

# Keep imports minimal to avoid circular imports with app.services.

__all__ = [
    "cleaning_agent",
    "correlation_agent",
    "outlier_agent",
    "visualization_planner",
    "code_generator",
    "insight_agent",
    "report_agent",
]


def __getattr__(name: str):
    if name == "cleaning_agent" or name == "CleaningAgent":
        from app.agents.cleaning import CleaningAgent, cleaning_agent

        return CleaningAgent if name == "CleaningAgent" else cleaning_agent
    if name == "correlation_agent" or name == "CorrelationAgent":
        from app.agents.correlation import CorrelationAgent, correlation_agent

        return CorrelationAgent if name == "CorrelationAgent" else correlation_agent
    if name == "outlier_agent" or name == "OutlierAgent":
        from app.agents.outlier import OutlierAgent, outlier_agent

        return OutlierAgent if name == "OutlierAgent" else outlier_agent
    if name == "visualization_planner" or name == "VisualizationPlannerAgent":
        from app.agents.visualization_planner import (
            VisualizationPlannerAgent,
            visualization_planner,
        )

        return VisualizationPlannerAgent if name == "VisualizationPlannerAgent" else visualization_planner
    if name == "code_generator" or name == "CodeGeneratorAgent":
        from app.agents.code_generator import CodeGeneratorAgent, code_generator

        return CodeGeneratorAgent if name == "CodeGeneratorAgent" else code_generator
    if name == "insight_agent" or name == "InsightAgent":
        from app.agents.insight import InsightAgent, insight_agent

        return InsightAgent if name == "InsightAgent" else insight_agent
    if name == "report_agent" or name == "ReportAgent":
        from app.agents.report import ReportAgent, report_agent

        return ReportAgent if name == "ReportAgent" else report_agent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
