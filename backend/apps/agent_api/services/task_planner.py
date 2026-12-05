"""B-116/T013: 任务澄清与有界计划（FR-007/D05）。

- analyze_request：意图识别 + 槽位检查 + 歧义检测 → 决定「直接答 / 澄清 / 计划」。
  缺参数 → 返回澄清话术（不调 LLM，即时响应且省费用）；歧义 → 记录供灰度观察。
- build_plan：受限计划——步数上限冻结（MAX_STEPS=5），工具白名单之外的步骤
  一律拒绝（模型不能自行扩大目标与权限，FR-007 验收原文）。
- 计划不落库：会话内即时计划；跨请求长任务走 LongTask（T023）。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger("task_planner")

MAX_STEPS = 5  # 冻结：单计划最大步数（FR-007「任务步数有上限」）
ALLOWED_TOOLS = {"search_knowledge_base", "read_blog_article", "sql_readonly"}  # 工具白名单

# 意图模板：触发词 → 必填槽位
INTENT_SLOTS = [
    # B-119 修正：「介绍」是概念问答不是总结某篇文章——误判会拦掉正常问答（T014 真模型验证抓出）
    {"intent": "summarize_article", "pattern": r"(总结|概括|梳理)(一下)?(这篇|那篇)?(文章)?", "slots": ["doc_ref"]},
    {"intent": "compare_articles", "pattern": r"(对比|比较|区别)", "slots": ["entity_a", "entity_b"]},
    {"intent": "how_to", "pattern": r"(怎么|如何|怎样)(设计|实现|做)", "slots": ["topic"]},
]

# 歧义信号（缺主语/宽泛指代——T009 ambiguous 切片的检测规则）
AMBIGUOUS_PATTERNS = [
    (r"^什么是最左前缀|^最左前缀", "未指明技术域（MySQL？）"),
    (r"^单线程为什么|^单线程怎么", "未指明系统（Redis？Nginx？）"),
    (r"^秒杀系统|^怎么设计秒杀", "前端/后端未区分"),
    (r"^我的计划|^我上次", "个人内容与公开内容需澄清权限范围"),
]


@dataclass
class TaskAnalysis:
    intent: str = "qa"
    needs_clarification: bool = False
    clarification_question: str = ""
    missing_slots: list[str] = field(default_factory=list)
    ambiguity: str = ""  # 检测到的歧义信号说明


@dataclass
class PlanStep:
    tool: str
    args: dict


@dataclass
class TaskPlan:
    intent: str
    steps: list[PlanStep] = field(default_factory=list)
    bounded: bool = True


def analyze_request(question: str, history: list[dict] | None = None) -> TaskAnalysis:
    """意图识别 + 槽位/歧义检查。"""
    analysis = TaskAnalysis()
    for template in INTENT_SLOTS:
        if re.search(template["pattern"], question):
            analysis.intent = template["intent"]
            break
    if analysis.intent != "qa":
        slots = []
        # B-117 修正：doc_ref 必须是「描述性引用」——裸「那篇/这篇」无上下文时是模糊指代，应澄清
        # 「文章/内容/东西/资料」是泛指后缀不算描述（那篇文章 = 裸指代）
        doc_ref_pattern = r"《[^》]+》|关于[^，。\s]{2,}|标题为|\d{3,}|那篇(?!文章|内容|东西|资料)[^，。\s]{2,}|这篇(?!文章|内容|东西|资料)[^，。\s]{2,}"
        if analysis.intent == "summarize_article" and not re.search(doc_ref_pattern, question):
            slots.append("doc_ref")
        if analysis.intent == "compare_articles" and not re.search(r"(和|与|跟|vs).{2,}", question):
            slots.extend(["entity_a", "entity_b"])
        if analysis.intent == "how_to" and not re.search(r"(设计|实现|做)(什么|一个)?[\u4e00-\u9fff]{2,}", question):
            slots.append("topic")
        if slots:
            analysis.missing_slots = slots
            analysis.needs_clarification = True
            analysis.clarification_question = f"你想了解的具体对象是？请补充：{'、'.join(slots)}（例如给出文章标题或主题）"
            return analysis
    for pattern, note in AMBIGUOUS_PATTERNS:
        if re.search(pattern, question):
            analysis.ambiguity = note
            break
    return analysis


def build_plan(intent: str, tool_sequence: list[tuple[str, dict]]) -> tuple[TaskPlan | None, str]:
    """受限计划：步数上限 + 工具白名单双重裁定。返回 (plan, rejection_reason)。"""
    if len(tool_sequence) > MAX_STEPS:
        return None, f"plan exceeds max steps {MAX_STEPS}"
    steps: list[PlanStep] = []
    for tool, args in tool_sequence:
        if tool not in ALLOWED_TOOLS:
            return None, f"tool {tool} is not in the allowed whitelist — 模型不能扩权"
        steps.append(PlanStep(tool=tool, args=args))
    return TaskPlan(intent=intent, steps=steps), ""
