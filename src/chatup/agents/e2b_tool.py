from __future__ import annotations

from typing import cast

from e2b_code_interpreter import Sandbox
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from chatup.agents.sandbox_store import get_sandbox_id, set_sandbox_id
from chatup.config.settings import get_settings

_MAX_OUTPUT_CHARS = 8000


def _truncate(text: str, limit: int = _MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} chars]"


def _get_or_create_sandbox(thread_id: str, api_key: str, timeout: int) -> Sandbox:
    """Reconnect to an existing thread sandbox or create and store a new one."""
    existing_id = get_sandbox_id(thread_id)
    if existing_id:
        try:
            return cast(Sandbox, Sandbox.connect(existing_id, api_key=api_key))
        except Exception:
            pass

    sandbox = Sandbox.create(api_key=api_key, timeout=timeout)
    set_sandbox_id(thread_id, sandbox.sandbox_id)
    return sandbox


def _run_shell_command(sandbox: Sandbox, command: str) -> str:
    """Run a shell command in the sandbox and format stdout/stderr/exit_code."""
    cmd_res = sandbox.commands.run(command)
    parts: list[str] = []
    if cmd_res.stdout:
        parts.append("stdout:\n" + cmd_res.stdout.strip())
    if cmd_res.stderr:
        parts.append("stderr:\n" + cmd_res.stderr.strip())
    if cmd_res.exit_code != 0:
        parts.append(f"exit_code: {cmd_res.exit_code}")
    return _truncate("\n\n".join(parts) if parts else "(no output)")


_COMMAND_RUNNERS: dict[str, tuple[str, str]] = {
    "cpp": ("/home/user/main.cpp", "g++ -std=c++17 /home/user/main.cpp -o /home/user/main && /home/user/main"),
    "c++": ("/home/user/main.cpp", "g++ -std=c++17 /home/user/main.cpp -o /home/user/main && /home/user/main"),
    "c": ("/home/user/main.c", "gcc /home/user/main.c -o /home/user/main && /home/user/main"),
    "javascript": ("/home/user/main.js", "node /home/user/main.js"),
    "js": ("/home/user/main.js", "node /home/user/main.js"),
    "node": ("/home/user/main.js", "node /home/user/main.js"),
    "typescript": ("/home/user/main.ts", "npx --yes tsx /home/user/main.ts"),
    "ts": ("/home/user/main.ts", "npx --yes tsx /home/user/main.ts"),
    "go": ("/home/user/main.go", "go run /home/user/main.go"),
    "golang": ("/home/user/main.go", "go run /home/user/main.go"),
    "rust": ("/home/user/main.rs", "rustc /home/user/main.rs -o /home/user/main_rs && /home/user/main_rs"),
    "rs": ("/home/user/main.rs", "rustc /home/user/main.rs -o /home/user/main_rs && /home/user/main_rs"),
    "bash": ("/home/user/main.sh", "bash /home/user/main.sh"),
    "sh": ("/home/user/main.sh", "bash /home/user/main.sh"),
    "shell": ("/home/user/main.sh", "bash /home/user/main.sh"),
    "ruby": ("/home/user/main.rb", "ruby /home/user/main.rb"),
    "rb": ("/home/user/main.rb", "ruby /home/user/main.rb"),
    "php": ("/home/user/main.php", "php /home/user/main.php"),
}


@tool
def execute_code_in_sandbox(code: str, config: RunnableConfig, language: str = "python") -> str:
    """Execute code in a persistent per-thread E2B sandbox and return the output.

    Supports python, cpp, c, java, javascript, typescript, go, rust, bash, ruby, and php.
    Variables, imports, and files persist across calls within the same thread.
    """
    settings = get_settings()
    if not settings.e2b_enabled or not settings.e2b_api_key:
        return "E2B sandbox execution is disabled or E2B_API_KEY is not configured."

    thread_id = str(config.get("configurable", {}).get("thread_id") or "default")
    sandbox = _get_or_create_sandbox(
        thread_id=thread_id,
        api_key=settings.e2b_api_key,
        timeout=settings.e2b_timeout_seconds,
    )

    lang = language.strip().lower() or "python"
    if lang == "java":
        import re

        match = re.search(r"public\s+class\s+([A-Za-z_]\w*)", code)
        class_name = match.group(1) if match else "Main"
        java_file = f"/home/user/{class_name}.java"
        sandbox.files.write(java_file, code)
        return _run_shell_command(sandbox, f"javac {java_file} && java -cp /home/user {class_name}")

    if lang in _COMMAND_RUNNERS:
        file_path, command = _COMMAND_RUNNERS[lang]
        sandbox.files.write(file_path, code)
        return _run_shell_command(sandbox, command)

    execution = sandbox.run_code(code, language="python" if lang == "py" else lang)

    parts: list[str] = []
    if execution.logs.stdout:
        parts.append("stdout:\n" + "".join(execution.logs.stdout).strip())
    if execution.logs.stderr:
        parts.append("stderr:\n" + "".join(execution.logs.stderr).strip())
    if execution.results:
        rendered = [str(r.text if hasattr(r, "text") and r.text is not None else r) for r in execution.results]
        parts.append("results:\n" + "\n".join(rendered))
    if execution.error:
        parts.append(
            f"error:\n{execution.error.name}: {execution.error.value}\n{execution.error.traceback}"
        )

    output = "\n\n".join(parts) if parts else "(no output)"
    return _truncate(output)
