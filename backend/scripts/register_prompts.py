"""B-112/T019 部署配套：把代码内置 Prompt 登记进注册表（幂等，可重复执行）。"""

from apps.agent_api.services.blog_agent import BLOG_ANSWER_SYSTEM_PROMPT
from apps.agent_api.services.prompt_registry import activate_prompt, register_prompt, resolve_prompt


def main():
    artifact = register_prompt(
        "blog-answer",
        BLOG_ANSWER_SYSTEM_PROMPT,
        required_variables=["question", "source_context", "history"],
        notes="v1 内置默认迁入（B-112/T019）",
    )
    if artifact.status != "current":
        activate_prompt("blog-answer", artifact.version)
    resolved = resolve_prompt("blog-answer")
    print(f"registered: {resolved.name} v{resolved.version} [{resolved.status}]")


main()
