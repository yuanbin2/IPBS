# T003/T004：API 契约冻结与兼容矩阵（B-105）

> 任务：T003（契约冻结）+ T004（契约测试）。日期：2026-12-04。测试：`apps/agent_api/tests/test_api_contract.py`（5 用例全过）。

## 1. 冻结的响应契约（破坏即破坏三端兼容）

### 错误响应（统一结构）
```json
{"detail": "<给人看>", "code": "<给前端程序化分支>", **extra}
```
- 实现锚点：`views/common.py::error_response`；`exceptions.py::ErrorCode`
- HTTP 映射：400 参数/校验、401 未认证、403 越权、404 不存在、409 幂等冲突、429 限流、502/503 上游、500 内部

### ErrorCode 枚举（封闭集）
missing_field / validation_error / not_authenticated / invalid_credentials / forbidden / not_found / conflict / rate_limited / upstream_unavailable / internal_error
——新增错误码必须先进枚举再使用（契约测试守门）。

### 认证契约
- `Authorization: Bearer <access>`（LenientJWT 兼容历史 token）；Cookie 模式并行
- 未认证访问受保护端点：401 + `not_authenticated`；过期：401 + 同码（客户端据此刷新）
- 跨端一致：Web/扩展/桌面按同一 `code` 分支，不解析 detail 文案

### 健康检查
`GET /api/health/` → 200（部署门禁与演练脚本依赖，不得改名/改语义）

### 分页 / SSE / 幂等（现有形态，冻结为现状）
- 分页：响应内 `count/next/previous/results`（DRF 默认）——前端只认字段名
- SSE：`text/event-stream`，事件按 `event/data` 行协议；断线客户端重查不重复触发
- 幂等键：写操作重复提交同键同参返回原状态，同键异参 409 conflict

## 2. 客户端兼容矩阵

| 契约点 | Web | 浏览器扩展 | 桌面端 | 约定 |
| --- | --- | --- | --- | --- |
| 错误 {detail, code} | ✅ | ✅ | ✅ | 三端按 code 分支 |
| Bearer 认证 + 刷新 | ✅ | ✅ | ✅ | 过期统一走 refresh |
| SSE 流式 | ✅ | — | ✅ | 断线重查 |
| 健康检查 | 部署门禁 | — | 启动探测 | 200 才可用 |
| 分页字段 | ✅ | ✅ | ✅ | 只认字段名 |

## 3. 守门机制

契约测试进回归：`manage.py test apps.agent_api.tests.test_api_contract`——**任何破坏 {detail, code} 结构、ErrorCode 封闭性、认证语义、健康检查的改动在本地/CI 即失败**，不必等三端联调暴露。
