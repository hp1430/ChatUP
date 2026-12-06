from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from chatup.config.settings import Settings, get_settings
from chatup.schemas import ExecutionDecision

_DECISION_SYSTEM_PROMPT = """\
You are a fast execution-routing gate. Decide whether the user's message requires \
running code or calculations in a sandboxed environment (e.g., math/numerical \
calculations, data analysis, algorithmic verification, code execution/debugging, \
or checking program output in any programming language).

Return should_execute=true whenever code execution or calculation is relevant—even \
if the output seems easy to predict, we must execute it in the sandbox rather than \
guessing. Also set language to the appropriate programming language (e.g. python, cpp, c, \
javascript, bash; default to python for math/calculations).
Return should_execute=false only for general conversation, conceptual explanations, \
opinions, or requests that do not involve code execution or calculation."""


def decide_execution_sync(
    user_input: str,
    settings: Settings | None = None,
) -> ExecutionDecision:
    """Synchronous version of decide_execution for sync runtime paths."""
    cfg = settings or get_settings()
    if not cfg.e2b_enabled or not cfg.e2b_api_key:
        return ExecutionDecision(
            should_execute=False,
            reason="E2B sandbox execution is disabled or not configured.",
        )

    llm = ChatOpenAI(
        model=cfg.decision_model,
        api_key=SecretStr(cfg.openai_api_key) if cfg.openai_api_key else None,
    ).with_structured_output(ExecutionDecision)

    result = llm.invoke(
        [
            SystemMessage(content=_DECISION_SYSTEM_PROMPT),
            HumanMessage(content=user_input),
        ]
    )
    if isinstance(result, ExecutionDecision):
        return result
    return ExecutionDecision.model_validate(result)
