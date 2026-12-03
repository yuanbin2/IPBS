# T001 基线核查：现有能力清单（B-092）

> 任务：T001（M0）。产出：按 spec 24 个 FR 逐项核查现有代码/配置/测试，标注「复用/部分/缺失」与证据。
> 核查日期：2026-12-03。核查人：晓斌 + WorkBuddy 协作（证据为仓库文件与生产实测，标注见下）。
> 状态标记：✅=可复用（符合规格或差距小）｜◐=部分（有骨架缺关键能力）｜❌=缺失。

## 1. 逐 FR 基线

| FR | 状态 | 现有证据 | 缺口 |
| --- | --- | --- | --- |
| FR-001 版本摘要 | ◐ | git 提交链完整；`docs/specs/` 四件套；无版本文件阻断机制、CI 未建 | T002：版本摘要文件+干净 Compose 校验 |
| FR-002 API 契约 | ◐ | JWT/CSRF/LenientJWT（blog_articles.py）；SSE 流式；错误语义统一（ErrorCode）；**契约测试无** | T003/T004：冻结契约+兼容矩阵+测试 |
| FR-003 解析器 | ◐ | ZIP 批量导入管线（manifest/校验链/解压炸弹防护，B-078）；OCR/DOCX/网页适配无 | T005/T006：解析器注册表+格式样本 |
| FR-004 SourceVersion/代际 | ❌ | 文章直接入库无版本代际；**可复用**：sync_uuid（0054）、ZIP 去重指纹 | T007/T008：版本/代际/墓碑模型 |
| FR-005 冻结题集评测 | ◐ | I-001 小语料 38 题（eval_data/i001_*）+ **T009 全库 50 题（ea_questions_v1，candidate）**；缺真实模型跑分与消融 | T010：真实 embedding/回答评测 |
| FR-006 模型路由/容错 | ❌ | `max_retries=0`（writing_agent.py:77）、单模型配置、无熔断 | T011/T012：模型网关（有界重试/退避/熔断/备用） |
| FR-007 澄清/有界计划 | ◐ | supervisor 任务路由（supervisor_routing.py）✓；澄清/槽位缺失 | T013/T014 |
| FR-008 工具网关 | ◐ | 只读 SQL 七道校验链（blog_agent._resolve_via_sql）✓；HITL 审批闸门 ✓；MCP 执行网关/审批指纹缺失 | T015/T016 |
| FR-009 密钥/隔离 | ◐ | workspace_key 隔离 ✓；密钥在 .env（无 secret_ref/轮换）；敏感脱敏无 | T017/T018 |
| FR-010 Prompt 版本化 | ❌ | Prompt 硬编码在各 service | T019/T020：PromptArtifact/PolicyRelease |
| FR-011 预算账户 | ◐ | model_accounting（0048/0049 迁移，purpose 统计）✓；原子预留/配额/费用换算缺失 | T021/T022 |
| FR-012 长任务恢复 | ◐ | Celery worker ✓；租约 fencing/checkpoint/补偿缺失 | T023/T024 |
| FR-013 全链路可观测 | ◐ | AgentObservation trace（supervisor→agent→retrieval 分层）✓✓；告警/费用指标缺失 | T021/T022 外的告警项 |
| FR-014 外部数据回退 | ◐ | MCP 文件搜索接入 ✓；撤权语义/版本一致性缺失 | T017/T018 覆盖 |
| FR-015 容量测量 | ◐ | I-013 PG 性能基准文档 ✓；P95/QPS 常态测量缺失 | 后续批次 |
| FR-016 反馈复核 | ◐ | 评论治理/审批流 ✓；badcase 归因回归缺失 | M4 批次 |
| FR-017 Web 编辑/采集 | ✅ | 编辑器/草稿恢复/审批流/移动端适配（B-079~090）全有 | — |
| FR-018 扩展采集 | ✅ | browser-extension 模块（页面/截图采集） | — |
| FR-019 桌面截图 | ◐ | desktop/app-desktop 模块 | M3 批次 |
| FR-020 代码实验台 | ✅ | 独立 origin 沙箱全套（8443 双 origin、MIME/白名单/握手协议，B-082/B-086/B-091 修完） | — |
| FR-021 桌面安装 | ◐ | desktop-app 模块 | M3 批次 |
| FR-022 发布门禁 | ◐ | deploy/ 手册（九步清单/回退）✓；CI 门禁缺失 | T002 |
| FR-023 备份恢复 | ◐ | I-011 数据生命周期文档 ✓；RPO/RTO 实测缺 | 后续批次 |
| FR-024 用户价值 | ◐ | 真实用户（作者+访客）、收藏/阅读历史（B-088）；业务指标未记录 | M4 批次 |

## 2. 能力启用清单（M0/M1 起点决策）

**立即可复用（不重做）**：JWT/CSRF/Lenient 认证、supervisor 路由、AgentObservation trace、ZIP 导入管线、只读 SQL 校验链、HITL 审批、代码实验台沙箱、编辑器与草稿恢复、sync_uuid（同步已验证 200/200 全绿）。

**M0 剩余关键项**：T002 版本摘要/CI、T003/T004 契约冻结与测试、**T009 已完成（candidate 待人工抽查冻结）**。

**M1 之前必须补的阻断项**：模型网关容错（T011，否则预算/恢复无意义）、SourceVersion 代际模型（T007）。

**存量风险**：①文章 slug=「回答重点」1 篇异常（slug 生成残留）；②ArticleCategory 存在空 slug 分类 1 条（Python学习，B-091 实测发现）——T007 迁移时一并清理。

## 3. 结论

平台在「服务化/治理/可观测/客户端矩阵」四块已具备企业级骨架（FR-002/013/017/020 可复用），**M1 前的两条硬缺口是模型容错（FR-006）与数据版本代际（FR-004）**。T009 评测集已就位（candidate），人工抽查冻结后即可支撑 D04 的「先测再上线」约束。
