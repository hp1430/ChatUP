from __future__ import annotations

from pydantic import BaseModel, Field


class ExecutionDecision(BaseModel):
    """Structured decision on whether to execute code in the E2B sandbox."""

    should_execute: bool = Field(
        description="True if the user's request requires sandboxed code execution or calculation."
    )
    reason: str = Field(
        description="Brief explanation of why sandbox execution is or is not required."
    )
    language: str = Field(
        default="python",
        description="Target programming language for execution (e.g. python, cpp, c, javascript, bash).",
    )
