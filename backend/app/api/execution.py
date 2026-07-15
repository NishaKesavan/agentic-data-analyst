from fastapi import APIRouter

from app.models.execution import CodeExecutionRequest, CodeExecutionResult
from app.services.code_runner import secure_code_runner

router = APIRouter(prefix="/datasets")


@router.post("/{file_id}/execute-code", response_model=CodeExecutionResult)
async def execute_generated_code(
    file_id: str,
    request: CodeExecutionRequest | None = None,
) -> CodeExecutionResult:
    """
    Securely execute generated Plotly code in a subprocess.

    On failure, attempts LLM (or heuristic) repair and re-runs.
    """
    return secure_code_runner.execute_file(file_id, request=request)
