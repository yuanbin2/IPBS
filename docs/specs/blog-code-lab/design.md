# 博客代码实验台：技术设计

> 功能 ID：CODE-LAB；日期：2026-11-26；修订：V2 自由练习与模板；状态：§9/§10 记录 V1 本地实现，§11 为 V2 设计，§12 记录本轮实现；生产验收仍待完成。
> 上游：[需求规格](spec.md)；下游：[实施任务](tasks.md)。文中路径除“现有”标记外均为拟新增/拟修改。

## 1. 关键决策

| 决策 | 选择与理由 | 调整条件 |
| --- | --- | --- |
| D01 执行位置 | 浏览器执行适合教学单文件，避免为每次阅读实验新增服务器执行资源与队列 | 需要系统库、多文件、完整 Node.js、更多编译语言或硬资源配额时，另立远端沙箱方案 |
| D02 Python | 候选 Pyodide + Dedicated Worker；可重定向标准流，兼容基础 Python 教学 | 固定版本的启动成本、浏览器兼容和基础库验收失败则重新评估 |
| D03 JavaScript | 候选 QuickJS WASM + Dedicated Worker；仅注入 console 和 readline，减少宿主能力暴露 | 验证语法、内存、构建兼容后锁版本；不能把 Node.js 示例标为兼容 |
| D04 安全来源 | 可信控制 iframe 部署到独立、无认证数据的静态 origin，内部 Worker 执行；不把读者代码交给主站 eval/Function | 缺少独立 origin 时保持功能不可用；不降级为主站同源 Worker |
| D05 入口与内容兼容 | 自由练习独立于文章内容；现有 Markdown 围栏仍可载入，不引入自定义可执行指令 | 文章关联沿用原策略，自由练习使用 workspace 能力；详见 §11 |
| D06 暂存 | 宿主 sessionStorage 有界暂存代码和输入；运行输出不持久化 | 云端同步必须单独定义用户所有权、保留、删除和配额 |
| D07 模板 | 静态版本化的空白/函数/类/标准输入模板，调用与输入处理代码全部可见可编辑 | 不建设隐藏判题驱动；函数签名生成、算法模板库按后续需求扩展 |

技术依据：[Pyodide Worker 用法](https://pyodide.org/en/stable/usage/webworker.html)、[标准流](https://pyodide.org/en/stable/usage/streams.html)、[中断条件](https://pyodide.org/en/stable/usage/keyboard-interrupts.html)、[QuickJS WASM 项目](https://github.com/justjake/quickjs-emscripten)、[MDN Worker 能力及 CSP](https://developer.mozilla.org/en-US/docs/Web/API/Web_Workers_API/Using_web_workers)。这些材料支持候选方案，不能替代本项目验证。Pyodide 协作中断依赖 SharedArrayBuffer 和相应安全响应头；首期使用 Worker.terminate，不为它改全站 COOP/COEP。

QuickJS 提供内存限制与中断 API，但已有[内存计量问题报告 #271](https://github.com/justjake/quickjs-emscripten/issues/271)。该报告不是本项目复现结果；实施时针对锁定版本复验大字符串、TypedArray 和连续分配，不能仅凭配置 `setMemoryLimit` 声称硬配额。

## 2. 架构与信任边界

```mermaid
flowchart LR
    API["Django：文章公开版本、workspace 策略"] --> Host["Vue：阅读页、编辑器、输出"]
    Host <-->|"受限 postMessage"| Frame["独立静态 origin：可信控制 iframe"]
    Frame <-->|"消息、终止"| Worker["每次运行独立 Worker"]
    Worker --> Python["Pyodide / Python"]
    Worker --> JS["QuickJS / JavaScript"]
```

宿主只发送本次代码、输入、语言、运行标识和可信上限；不发送 JWT、Cookie、用户资料、私有笔记或全文。宿主向服务端仅请求文章与策略，不提供 `/execute/`。运行器不持有 Django 凭据，也不代理博客 API。

### 2.1 来源、网络与部署契约

- 正式环境使用独立静态域名，优先不同可注册域，避免共享 Domain Cookie；该 origin 不托管登录、上传、业务 API 或用户生成 HTML。主站 Cookie 必须为 host-only，认证存储不能复制到运行域。
- iframe 使用 `sandbox="allow-scripts allow-same-origin"`、`referrerpolicy="no-referrer"`。保留 same-origin 是为了运行域自行加载 Worker/WASM；iframe 与博客必须严格跨来源。禁止同源 URL、导航顶层、弹窗、表单、下载和不需要的 Permissions Policy 能力。
- 宿主 `frame-src` 只信任配置的运行域；运行域 `frame-ancestors` 只允许正式博客来源。iframe 和 Worker 脚本响应都配置 CSP，不能假定 iframe CSP 自动覆盖所有 Worker。
- 候选运行域 CSP：`default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; style-src 'self'; img-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'`。`frame-ancestors` 由部署配置补全。运行时构建如需更宽松的 eval 权限，应先记录原因并重新评估，不能直接放宽为通配符。
- `connect-src 'self'` 用于固定版本的静态资源加载，不代表“禁止所有请求”；只能访问无凭据静态 origin，不能反向代理 `/api`，不启用跨域业务 CORS。Python 可经 JS 桥访问 Worker 的部分浏览器能力，不能把删除 `fetch` 或 Python import 黑名单当安全边界。
- 自托管运行资源、清单和缓存版本，不使用运行时任意 CDN URL；关闭请求查询串等可能包含用户数据的访问日志，不记录源代码/输入。选定运行域必须是可信基础设施。
- 本地开发增设独立静态服务（建议 5175），现有 8001/5174 入口继续沿用。不同端口不隔离 Cookie；运行服务只提供静态文件、忽略 Cookie 且不记录 Cookie，不代理后端。自动化测试同时运行两个来源，不能只 mock postMessage。
- 配置建议：服务端 `BLOG_CODE_LAB_AVAILABLE` 和受信任运行域，前端 `VITE_CODE_LAB_ORIGIN`；两端部署清单必须一致。V2 可用性未满足时保留入口与本地编辑，禁用运行。TLS、CSP、WASM MIME、静态缓存与 origin 约束须真实部署验收。

Worker 是响应性机制，跨来源与最小能力共同减少主站数据暴露；浏览器漏洞、设备资源耗尽和运行域自身可信代码被攻破仍在剩余风险内，不承诺绝对隔离。

## 3. 阅读页与代码块集成

现有 `ArticleDetail.vue` 使用 `MdPreview`，同时维护折叠章节、目录、旁注选择偏移。优先让实验台作为正文容器外的兄弟组件，不修改 Markdown 源、不放宽 XSS 白名单。

拟新增宿主目录 `frontend/src/features/blog/code-lab/`：

| 模块 | 职责 |
| --- | --- |
| `CodeLabPanel.vue` | 工具栏、CodeMirror 6 编辑器、标准输入、输出、来源、环境说明；编辑器按打开动作懒加载 |
| `useCodeLab.ts` | 开关、语言/代码草稿、运行状态、任务世代、超时、资源释放 |
| `runnerBridge.ts` | iframe 握手、消息 schema/来源/大小校验、可信 deadline、背压与终止 |
| `codeBlocks.ts` | 语言别名、原始围栏源码提取、稳定标识、载入动作 |
| `sessionDraft.ts` | 有界 sessionStorage、版本识别、退出清理 |
| `contracts.ts` | 语言/状态/消息的判别联合及限制常量 |

代码块集成先验证 `md-editor-v3` 的 renderer/插槽能力；若无合适扩展点，用渲染完成后的有限增强层。增强按钮应在正文文本计算表面外，或统一从旁注文本采集中排除，并补历史锚点回归。不能把高亮器的行号、复制按钮和增强按钮的 innerText 当作源码；源码来自原始 Markdown token，映射需覆盖重复块、嵌套列表和重新渲染。

V1 实际代码块标识为 `article-fence-<token 起始行>`，文章草稿隔离键含 owner/workspace/article_id/publication_version；不构成权限依据。V2 无选定代码块时恢复自由缓冲或展示空白编辑器及模板选项，不选择演示文章。导航终止任务、清空输出，自由缓冲跨文章保留，文章示例按原隔离键恢复；详见 §11。

宽屏收起目录后保证正文与编辑器各至少约 440px；不能满足时切到标签模式。实验台与旁注互斥，保存并恢复原状态。移动端保留滚动位置。运行快捷键限定编辑器内的 Ctrl/Cmd+Enter，不能在全文输入框抢占；停止按钮始终可达。

## 4. 数据模型与审批

不直接向全局 `ArticleCategory` 增加执行开关，避免一个空间的配置影响另一个空间。

| 对象 | 建议字段与约束 | 生命周期 |
| --- | --- | --- |
| `BlogCodeLabPolicy`（V1 已有，V2 扩展） | `workspace_key` 唯一、`enabled=false`、V2 增加 `languages` JSON 和 `default_language`；version、更新时间、updated_by | 不存在返回关闭且 version=0；首次保存创建，更新递增 version；迁移见 §11.3 |
| `BlogCodeLabCategoryRule`（新增） | policy FK、category FK、`languages` JSON、`default_language`；`(policy, category)` 唯一 | 管理员全量替换规则；分类删除级联清理规则；只允许固定语言 ID |
| `BlogArticle.code_lab_mode`（新增） | `inherit/disabled`，默认 inherit | 公开值由文章发布链路更新，不允许读者写 |
| `BlogArticleRevision.code_lab_mode`（新增） | 同枚举、默认 inherit | 提交时冻结、审核时复制；纳入冲突检测与发布指纹 |
| 本地实验草稿 | V2 区分自由练习 owner/workspace/language 与文章 owner/workspace/article/version/block；source、template_version、code/stdin/saved_at | 两类共用最多 20 条/总 2 MiB；只存本地、不存输出；旧缓存兼容与模板升级见 §11.4 |

workspace 与分类语言列表非空、去重，默认语言属于自身列表，分类语言须为 workspace 集合的子集；最多 100 条分类，允许 categories=[]；未知/重复分类 ID 返回 400。workspace、updated_by、运行器来源不能由请求体指定。旧客户端兼容见 §11.3。

模型迁移只新增表和默认字段，不按“Python/算法”等名字自动启用。配置保存使用 `transaction.atomic`，锁定 policy 后核对 expected_version；并发首次创建依靠 workspace 唯一约束处理冲突。规则全部验证后一次替换；失败不写任何部分。

文章字段必须覆盖：前端 `BlogDraft`/本地缓存、普通草稿写入、待审 revision 创建/序列化、行内编辑、发布指纹、审批执行、导入缺省和详情读取。既有作者名是字符串，不能拿 author_name 当新增权限依据。沿用原有文章编辑权限，不新设“同名作者可改”路径。

管理员执行策略属于运行配置，单独即时生效、记录 `SecurityAuditEvent`（操作者、workspace、旧/新策略版本及受影响分类 ID，不含代码）。单篇开关属于文章内容，仍走既有审批；两者职责在设置界面说明。关闭策略无法撤回已经加载到浏览器的程序：页面后续取得新策略时停止本页任务，首次打开/每次运行前重新取当前文章策略，失败则不运行；不宣传实时远程撤销。

## 5. HTTP 与运行消息契约

### 5.1 Django API（拟新增/扩展）

| 方法与路径 | 权限与请求 | 响应/失败 |
| --- | --- | --- |
| `GET /api/agent/blog/code-lab/policy/` | 真实 JWT 且 admin；workspace 从现有安全上下文解析 | 200 当前策略/规则/version；不存在返回关闭默认及 version=0，不因 GET 建表记录 |
| `PUT /api/agent/blog/code-lab/policy/` | admin；V2 为 `expected_version, enabled, languages, default_language, categories[]`，每项保留分类语言/默认值 | 200 新版本；401/403/400/409 沿用；首次 expected_version=0；≤32 KiB；旧客户端省略新字段时保留现值 |
| `GET /api/agent/blog/code-lab/capabilities/`（V2） | 公开；workspace 由服务端上下文认定，不要求 article_id、slug 或分类 | 200 自由练习能力、版本及运行限制；no-store；不公开完整管理员规则；部署不可用返回 enabled=false 及 reason |
| 既有 `GET /api/agent/blog/articles/<slug>/` | 沿用当前公开/草稿访问规则 | 在文章响应中增加只读 `code_lab`；不公开完整管理员策略 |
| 既有草稿/修订写接口 | 沿用现有角色、workspace、对象权限 | 接受 code_lab_mode；非法枚举 400；旧客户端省略时新建默认 inherit，更新保留原值 |

文章只读字段示例：

```json
{
  "code_lab": {
    "enabled": true,
    "languages": ["python", "javascript"],
    "default_language": "python",
    "policy_version": 3,
    "runtime_manifest_version": "locked-build-id",
    "limits": {"execution_ms": 10000, "startup_ms": 30000, "code_bytes": 65536, "stdin_bytes": 65536, "output_bytes": 65536, "output_events": 2000}
  }
}
```

文章关联生效条件为“部署可用 AND workspace 开启 AND 分类有规则且语言属于 workspace 集合 AND 单篇非 disabled AND 当前调用有文章读取权限”；不要求实际存在代码即可进入自由练习。自由练习运行条件只有部署、workspace 总开关和允许语言，不读取分类。服务器输出白名单字段，`code_lab` 不接受客户端回写；列表不加载 WASM、不逐卡查询详细策略。`CODE_LAB_POLICY_CONFLICT` 沿用现有错误码。

每次运行前复取详情/策略时保留 `publication_version` 快照；公开版本变化先提示重新载入或保留旧代码继续作为自定义实验，不悄悄替换编辑区。私有详情不缓存为公开响应；公开缓存须含 workspace 和策略版本或在更新时失效。

### 5.2 主站与可信 iframe

固定 `protocol_version=1`，消息使用严格枚举；每次 iframe 会话包含随机 `session_id`，每次启动含 `run_id` 与递增 `generation`。宿主校验 event.origin 精确匹配运行域、event.source 匹配当前 iframe；iframe 校验宿主来源白名单和 parent。使用确切 targetOrigin，不能用 `*`。会话 ID 是关联标识，不代替来源校验。

| 方向 | 消息 | 关键字段 |
| --- | --- | --- |
| iframe → 宿主 | `ready` | protocol_version、静态资源清单版本、支持语言 |
| 宿主 → iframe | `run` | session/run/generation、language、code、stdin、限制 |
| iframe → 宿主 | `started` | run_id、generation；VM 就绪后才开始执行计时 |
| iframe → 宿主 | `output` | run_id、generation、seq、stream=`stdout/stderr`、text |
| iframe → 宿主 | `finished` | status、可信控制器计算的 duration_ms、截断后的错误文本/行号 |
| 宿主 → iframe | `cancel` | run_id、generation、reason |
| iframe → 宿主 | `cancelled` | run_id、generation |

信任 iframe 控制代码，不信任 Worker/用户代码发来的 payload。全部消息做类型、长度、枚举检查；宿主只按纯文本呈现输出，忽略任意未知字段。过时世代、重复终态、无 active run 的 output 丢弃。不能开放“调用 API/保存/导航”等宿主命令。控制 iframe 不把输出内容当自身代码执行。

## 6. 运行器生命周期、输入输出与限额

运行器独立工程建议 `code-lab-runtime/`，单独 Vite 构建并部署静态产物：可信控制页、`python.worker.ts`、`javascript.worker.ts`、固定版本 runtime 清单与资源。宿主构建不静态导入这些 WASM。

1. 用户打开实验台后加载编辑器与 iframe；不运行示例。点击运行前校验当前策略、语言、UTF-8 字节限额，冻结快照并分配 run_id。
2. iframe 创建单次 Worker，初始化固定版本运行时；30 秒启动超时由宿主和 iframe 看门狗处理。下载可走 HTTP 缓存，VM 每次新建，避免脆弱的“只清 globals”状态泄漏。
3. Python 配置 stdin 字节缓冲和 EOF、stdout/stderr writer；用非缓冲字节写入与流式 UTF-8 解码保留不带换行的输出。仅使用运行时标准分发，不自动探测代码后安装包，不调用 micropip 下载任意依赖。
4. JS 创建独立 QuickJS runtime/context，注入固定 console 和基于预填行缓冲的 readline；脚本模式执行，不提供模块 loader、宿主对象、计时器或网络代理。立即 resolved 的 Promise job 可有界排空；未完成 Promise 不等待外部事件，不提供顶层 await。console 对循环对象/大对象采取深度和长度上限，序列化同样处于 deadline 内，不调用宿主无界 dump。
5. VM 就绪后发 started，开启 10 秒执行 deadline。JS 中断处理器尽力主动中断；两语言都以可信控制器 Worker.terminate 为最终停止方式，不要求 Worker 收到 cancel 后自觉处理。
6. 源头累计输出 UTF-8 字节/事件数，按有界批次输出；控制器再计量、宿主再兜底，防止 Python 经 JS 桥绕过预置 stdout。达到上限立即停止；控制层有界队列、限消息速率并对持续刷屏移除 iframe，不能先积累无限消息再在 UI 截断。截断时保留合法 UTF-8 边界。
7. 停止/超时先记唯一终态、使 generation 失效，再 terminate 并释放 Worker、VM 引用、监听器、定时器。宿主 1 秒内未收到可信取消确认则移除整个 iframe，下一次重新握手。切路由/unmount 同样清理。

QuickJS 可设置候选 64 MiB VM 限制及栈上限，但不等同浏览器进程上限，且必须验证前述上游问题。Pyodide 首期无可依赖的跨浏览器硬内存限制，不能承诺 128/256 MiB 上限。设备资源压力、后台计时器节流和浏览器终止页进程须如实记录；这类问题不能通过 Python 字符串黑名单解决。

## 7. 权限、异常与恢复

| 场景 | 处理与用户反馈 |
| --- | --- |
| WASM 下载/缓存损坏/清单不匹配 | load_error，显示重试；不自动运行、不无限重试；按版本缓存避免旧脚本配新 WASM |
| 不支持语言或依赖 | 运行前禁用/运行中清晰错误，保留编辑内容；正文仍可复制 |
| 用户代码异常 | code_error，纯文本错误、行号（若可得）、保留本轮前序输出 |
| Worker 崩溃、静默无响应 | error/messageerror/deadline 进入 runtime_error 或 timed_out；重建后可重试 |
| 输入耗尽 | Python EOF/JS null；不切换成弹窗，不永久等待输入 |
| 存储失败/旧文章版本 | 内存降级或用户主动恢复旧草稿，不覆盖新版示例 |
| 关闭/路由切换/连续运行 | 失效旧 generation 并销毁；迟到事件丢弃，旧 stdout 不出现在新文章 |
| 策略更新冲突 | 409，显示版本冲突与重新加载入口，不静默覆盖管理员新设置 |
| 伪造消息/HTML 输出 | 丢弃非法消息、文本转义；不触发主站业务动作 |

日志只采集 run_id、语言、状态、运行时版本、启动/执行时长、是否超限等必要诊断；首期可以仅本地调试，若接入遥测须显式排除源码、stdin/stdout/stderr 与可含用户内容的异常堆栈。配置更新用既有安全审计事件，不复用 AgentRun/问答消息表保存实验代码。

## 8. 发布、回滚和替代方案

先完成独立来源两语言原型与风险验证，再做持久配置及完整页面集成；性能/内存结果不达标时先调整规格，不能绕过隔离门槛。依赖版本由实施时锁定并记录来源、许可证、静态资源哈希和体积，不在规划中宣称某个浮动版本已兼容。

发布顺序：新增 schema → 部署关闭状态的后端契约 → 运行域静态资源及安全头 → 宿主界面 → 指定 workspace/分类试用。紧急回退先关闭总开关/部署开关并回退前端；已有文章按普通 Markdown 阅读。停止新增任务不等于强制终止所有用户已打开页面。保留新增数据，数据库降迁移前另做数据检查与备份，不直接删表。

替代方案：普通 JS Worker 更简单但暴露宿主 Worker 能力更多；直接在主站 eval 会穿透文章与认证边界；现有 Django/Celery 进程内执行任意代码会把读者代码引入应用权限范围；通用远端执行平台增加独立运维与数据传输。首期不选择这些路径，后续完整编译场景应另行评估受隔离的远端执行器。

## 9. 前端预览实现边界（2026-11-26）

用户要求先查看前端设计，因此先实现 T09–T11 的界面部分，暂不按 P0–P3 顺序接入真实运行能力：

- 独立公开预览地址 `/blog/code-lab/preview`，无需 Django 或账号；博客首页提供“代码实验台预览”入口。示例文章内容仅用于界面展示，不写数据库。
- `CodeLabPanel.vue`、`CodeLabEditor.vue`、`LabIcon.vue`、`examples.ts` 位于 `frontend/src/features/blog/code-lab/`；编辑器使用仓库已有锁定版本的 CodeMirror 依赖，增加直接依赖声明。
- 实验台支持代码编辑、高亮、行号、缩进、撤销、语言切换、输入、复制、恢复、保留修改提示、展开、关闭，以及成功/错误/超时/停止演示。固定示例输出明确标注；修改代码或输入后不会生成伪执行结果，不使用 eval/Function，不上传代码。
- 预览中的分类选择与开关仅在页面内存中生效，不具备管理员授权或持久配置语义。浏览器刷新恢复默认值；没有后端策略 API、文章模式字段或迁移。
- 已有文章只读页提供“实验台预览”与正文示例载入条；实验台与旁注/目录互斥。载入条位于 Markdown 渲染表面之外，不改 XSS 白名单或正文。此阶段仅用有限围栏解析器提取普通 Python/JS 代码块，尚未完成 §3 的完整 token 映射和逐块按钮。
- 桌面并排，窄屏切换阅读/实验台；当前页面保留编辑内容。未实现 sessionStorage、云端保存、真实 Worker、资源配额、运行域、服务端策略、文章审批字段或生产部署。

本地启动：`npm --prefix frontend run dev:code-lab`，访问 `http://127.0.0.1:5176/blog/code-lab/preview`。专项界面检查：`npm --prefix frontend run test:e2e:code-lab`；它使用独立前端测试配置，不启动 Django，也不作为真实运行器验收。

## 10. 真实运行与后端实现（2026-11-26，替代 §9 的当前状态）

- `code-lab-runtime/` 使用独立静态来源、可信控制 iframe、单次 Dedicated Worker。Pyodide 固定 0.27.7，QuickJS WASM 固定 0.32.0；Python 资源约 13.85 MB，自托管并生成大小/SHA-256 清单。`contracts.ts` 与运行域共享协议常量，`runnerBridge.ts` 校验精确来源、窗口、会话、运行 ID 和消息序列。
- `CodeLabPanel` 已移除固定输出与状态演示，直接运行修改后的代码/输入。使用可信控制层的 30s 初始化、5s 执行计时，64 KiB/2000 条输出限额；停止、超限、终态与离开销毁 iframe/Worker。Python 标准流、EOF、中文、无换行、基础库和 JS console/readline 经真实 WASM 回归；不实现 Node.js、外网或任意安装包。
- Worker 脚本响应单独使用 `worker-src 'none'; child-src 'none'`，阻止 Python JS 桥创建后代 Worker；控制页仍可创建本轮 Worker。Worker 是静态编译产物，不把读者代码交给主站 eval 或 Django。输出仍以纯文本渲染。
- 新增 `BlogCodeLabPolicy`、`BlogCodeLabCategoryRule`，迁移 0050；0051 注册配置审计类型。真实 JWT admin 可读写 workspace 策略，事务与 expected_version 保证全量配置不部分覆盖。详情返回生效策略；新增 `/articles/<slug>/code-lab/` 供运行前复核，沿用文章权限且不增加浏览量。
- `code_lab_mode` 已贯通文章、待审 revision、序列化、草稿、行内编辑与审批执行。默认 inherit 的旧发布指纹保持兼容，disabled 改变指纹；公开文章只在审核通过后切换单篇开关。作者可从编辑进入实验台阅读模式，再返回编辑，本机草稿沿用现有保护。
- 新增 admin 的 `CodeLabSettings.vue`，真实分类/语言/默认语言/版本冲突交互；预览页自己的分类配置仍是页面内存演示，两者明确区分。普通文章执行入口服从后端策略，默认关闭。
- 代码/输入按 owner/workspace、文章 ID、publication_version 和示例 ID 暂存到 sessionStorage，最多 20 项/总 2 MiB；不存输出。登出清理并阻止卸载时重新保存；存储异常降级内存。旧文章版本不会自动覆盖新示例，但“发现并主动恢复旧版本”的完整交互仍待补。
- 本地 SQLite 已备份至 `.run/db-before-code-lab.sqlite3` 并应用两项迁移。原 8001 进程身份无法核验，保留原服务，新版后端使用 8002；预览 5176 已代理到新版后端，运行域 5175。启动记录增加 URL，`dev:code-lab` 可复用本项目记录的后端地址；不终止无法核验的旧服务。

实测限制：锁定 QuickJS 版本在配置 64 MiB VM 限制时，有限探针仍成功持有 3×24 MiB TypedArray（输出 75,497,472 字节），与上游计量问题相符。因此该配置不能作为硬内存配额，当前浏览器方案不承诺内存耗尽隔离；此问题不影响“代码不在 Django 进程执行”的边界。证据位于本地 `frontend/test-results/code-lab-memory-probe.json`，该文件可由专项测试重建。

正式界面接入：文章 MdPreview 使用专用 ID；在现有 Markdown-it 管线中标记 fence token 的源行，保留原渲染与 XSS 清洗。实验台从 token.content 载入源码；受分类语言策略允许且渲染文本匹配的代码块在原代码头部增加“运行代码”，点击只载入。按钮用 aria-label 命名、CSS 生成可见标签，保持正文文本节点及旁注偏移不变。别名、重复块、嵌套列表/引用及长围栏由解析器处理；新示例 ID 使用 article-fence 前缀避免与旧正则序号缓存冲突。移动端切换时恢复原阅读 scrollTop（受新布局最大滚动范围约束）。发现列表返回 code_lab_available 标记，每页读取一次 workspace 生效分类集合，尊重文章 disabled，不逐卡查询策略。

剩余规格差异：扩展代码标签组等非普通围栏场景、旧版本暂存主动恢复、更多无障碍人工检查、30 次性能统计、正式双域/TLS/Cookie、PostgreSQL 并发及真实用户试用未完成。详情和精确验证口径见 tasks.md，不能把本地实现写成生产验收。

## 11. V2：随时打开的自由练习与模板

### 11.1 参考依据与取舍

参考资料查阅于 2026-11-26，采用交互原则，不复刻对方题库、界面或判题系统：

| 官方资料 | 可借鉴部分 | 本项目采用方式 |
| --- | --- | --- |
| [LeetCode：Start your Coding Practice](https://support.leetcode.com/hc/en-us/articles/360012016874-Start-your-Coding-Practice) | 按语言提供默认代码、重置、Playground 中显示调用驱动、自定义测试输入 | 本地模板库、语言独立缓冲、可见调用代码、自填 stdin；模板更换保护修改 |
| [HackerRank：Generating Code Stubs](https://support.hackerrank.com/articles/9168425479-generating-code-stubs) | 代码骨架处理输入输出，减少重复工作 | 函数/类模板包含输入解析、调用与输出；首批固定骨架，不建设签名生成器 |
| [HackerRank：Answer Coding Questions](https://candidatesupport.hackerrank.com/articles/9623161883-answer-coding-questions) | 描述与编辑区并排、自定义输入、运行结果；运行与提交评测区分 | 保留博客并排阅读，仅执行当前输入并展示真实结果；不引入提交、评分、隐藏测试 |

以上是基于官方说明作出的本项目设计判断。保留 CodeMirror 与当前双语言运行器；不因参考平台使用别的编辑器而重写编辑器，不复制其全部语言能力。首批模板由本项目独立编写。

### 11.2 入口、页面与共享宿主

| 入口/上下文 | 打开行为 | 与文章的关系 |
| --- | --- | --- |
| 博客公共导航“代码实验台” | 打开当前页面旁的自由练习面板，恢复缓冲；窄屏切到实验台 | 不要求文章、分类、代码块或登录 |
| 任意可访问文章顶部“代码实验台” | 与公共导航一致，默认恢复自由练习 | 删除 codeExamples.length/source 存在才可打开的门槛；包括无分类和非编程文章 |
| 已授权代码块“运行代码” | 保存自由缓冲，载入对应文章示例；用户再点击“运行”执行 | 继续遵守文章分类语言与单篇开关，不自动改写自由缓冲 |
| `/blog/tools/code-lab` | 使用同一状态和实验台组件，编辑区占主体；提供返回博客/上个页面 | 正式独立练习页，无示例文章参数；与现有 preview 分开 |

宿主拟拆为 `BlogCodeLabHost.vue` + `useCodeLabWorkspace.ts`，由博客公共布局统一承载，页面只发 `openScratchpad`/`loadArticleExample`，不能同时挂两个面板或创建两轮任务。路由页与侧栏复用同一控制层；导航先结束旧运行再恢复同一缓冲。独立路由静态注册在文章匹配之前，采用多段 `/blog/tools/code-lab`，避免占用单段文章 slug。原 preview 保留为开发展示，不作为实际能力回退。

桌面沿用并排/展开；手机沿用“当前页面 / 实验台”切换及阅读位置恢复。关闭时保存编辑内容、终止 Worker，恢复原旁注；模板选择为面板内可展开区域，不用必须完成的首次弹窗。初始状态为“空白编辑区 + 模板快捷选项”，不强制点击模板。

### 11.3 自由能力、分类关联与后端兼容

将 workspace 执行能力与文章关联区分：

```text
自由练习执行 = 部署可用 ∧ workspace.enabled ∧ 所选语言属于 workspace.languages
文章示例载入/执行 = 自由能力 ∧ 分类关联规则 ∧ 单篇未关闭 ∧ 原文章可访问
打开/编辑/选择模板 = 博客实验台界面可访问，不要求存在文章代码或部署已就绪
```

`BlogCodeLabPolicy` 新增 `languages` 和 `default_language`。新 workspace 的配置默认允许选项为 Python/JavaScript、默认 Python，但 `enabled=false`；界面展示语言配置在前、可选文章分类在后，允许 `categories=[]`。管理员“单篇关闭”文案改为“关闭本文代码关联”，明确读者仍能自由编写代码。`code_lab_available` 列表标记维持文章关联含义，不代表有没有自由入口。

迁移已有策略时，从有效分类规则取语言并集，默认语言优先 Python（若不存在则 JavaScript），不扩大已有语言集合、不按分类名猜测。旧策略已启用但没有任何有效语言时保守设为关闭，并在升级说明中登记；原分类和文章字段、审批指纹不改。迁移前备份并测试有规则/无规则/损坏规则/关闭策略。

管理员 GET 返回新增字段，PUT 显式新字段需成对提供并校验；旧客户端同时省略两者时更新保留现值，首次创建按分类有效语言推导。首次既无新字段也无可推导语言且 enabled=true 时返回 400；enabled=false 时可保存关闭状态的默认选项，不能仅靠遗漏字段开启执行。新客户端显式传 workspace 语言，缩小语言集合时必须一并调整冲突分类规则，否则整体 400，不静默删规则。`expected_version`、事务、真实 JWT admin 和审计沿用，审计增加语言变化，不记录读者代码。

拟新增公开只读能力接口，不查询文章：

```json
{
  "enabled": true,
  "languages": ["python", "javascript"],
  "default_language": "python",
  "policy_version": 4,
  "runtime_origin": "https://configured-runtime.example",
  "runtime_manifest_version": "code-lab-v1-py0277-js0320",
  "limits": {"execution_ms": 10000, "startup_ms": 30000, "code_bytes": 65536, "stdin_bytes": 65536, "output_bytes": 65536, "output_events": 2000},
  "reason": null
}
```

`GET /api/agent/blog/code-lab/capabilities/` 使用服务端 workspace 解析、返回白名单及 `Cache-Control: no-store`，不泄露分类规则、操作者或私有文章。关闭/未配置返回 200、enabled=false、reason 为 `workspace_disabled`/`runtime_unavailable`，runtime_origin 为空；传输失败由 UI 显示“无法确认运行能力，请重试”，不可默认放行。关闭状态下返回的 languages/default_language 仅供选择和编辑，不等于运行授权。

自由练习每次运行复核此能力接口；正文示例复核既有文章策略。两种 preflight 均不上传代码。总开关或语言更新时保留缓冲、禁用未授权执行；分类关闭只停止/拒绝文章来源的任务，不影响合法自由练习。不能把复制同一段代码当作权限违规：分类策略治理正文关联，不是按代码内容做访问控制。

### 11.4 缓冲、来源与模板清单

替代 `CodeLabPanel` 对 `CodeLabExample` 的必选依赖及 `demoExamples` 回退，采用显式来源：

```ts
type CodeSource =
  | { kind: "blank" }
  | { kind: "template"; templateId: string; templateVersion: number }
  | { kind: "article"; articleId: number; publicationVersion: number; blockKey: string };

type CodeTemplate = {
  id: string; version: number; language: "python" | "javascript";
  kind: "blank" | "function" | "class" | "stdin";
  title: string; description: string;
  code: string; stdin: string; sampleOutput: string;
};
```

模板位于拟新增 `templates.ts`，有稳定 ID（如 `python-function`/`javascript-class`）和单调版本。不存在“从缓存恢复时必须用新版模板覆盖”的分支；保留缓存代码和记录的模板版本，显示可手动更新，确认后才采用新模板。`sampleOutput` 仅在模板预览中标为“示例输出”，不能写入运行结果状态。

自由草稿键建议 `blogCodeLab:v2:scratch:<workspace>:<owner>:<language>`；其中 owner 继续区分游客与账号。值包含 code/stdin/source/templateVersion/savedAt 及 dirty 基线；记录最后活动语言，但恢复前对照当前能力。每种语言一份自由缓冲，不按模板各建无限历史；模板更换覆盖该语言自由缓冲前须保护修改。文章缓冲继续使用现有文章/版本/围栏键，不能把旧文章缓存批量转成自由练习。两类存储统一计入 20 项/2 MiB 上限，旧 V1 缓存兼容读取，登出同时清理 V1/V2。

模板切换采用“预览候选 → 若覆盖修改则确认 → 原子替换代码/输入/来源 → 清空旧输出”，取消不改当前来源或运行状态。确认替换或换语言先结束旧运行；换语言则先保存旧语言缓冲，再恢复目标语言缓冲，没有目标草稿时进入空白+模板选择。`恢复模板` 会清除该语言对应修改并设置新基线，必须确认；不能误读刚保存的旧缓存导致重置无效。

跨路由、面板关闭重开及全屏模式切换保留缓冲；真实导航必须释放本轮 iframe/Worker。从文章来源返回自由练习时恢复先前自由缓冲，不把文章源码当模板。账号/workspace 切换使用新的命名空间，停止旧任务、清理内存引用，不把游客缓冲默默迁移到登录账号。

### 11.5 首批模板与运行约定

| 起点 | Python | JavaScript | 演示输入/结果 |
| --- | --- | --- | --- |
| 空白 | 空文件、空 stdin | 空文件、空 stdin | 用户可直接输入；空文件主动运行显示“运行完成，无输出” |
| 函数 | `solve(numbers)`、JSON 输入解析、`print(solve(...))` | `solve(numbers)`、JSON 输入解析、`console.log(solve(...))` | `[2, 3]`，演示求和输出 `5` |
| 类 | `Solution` 构造参数 multiplier=1、solve 方法、实例化、调用和 print | 同等 `class Solution`、constructor、solve、实例化和 console.log | `[2, 3]`，默认输出 `5`，修改倍率可验证行为 |
| 标准输入 | sys.stdin 读取空白分隔的数字并输出和 | 用实验台 readline 读到 null，解析空白分隔数字并输出和 | `2\n3`，输出 `5`；无 process/require |

函数示意（Python，完整输入解析和调用均可编辑）：

```python
import json
import sys

def solve(numbers):
    return sum(numbers)

if __name__ == "__main__":
    numbers = json.loads(sys.stdin.read().strip() or "[]")
    print(solve(numbers))
```

类示意（JavaScript；stdin 第一行是一个 JSON 数组）：

```javascript
class Solution {
  constructor(multiplier = 1) {
    this.multiplier = multiplier;
  }
  solve(numbers) {
    return numbers.reduce((sum, value) => sum + value, 0) * this.multiplier;
  }
}

const numbers = JSON.parse(readline()?.trim() || "[]");
console.log(new Solution().solve(numbers));
```

这些是演示骨架，不是自动判断函数参数的框架。Python JSON 模板支持完整 stdin JSON 文本，JS JSON 模板明确为单行 JSON；模板说明区标清输入格式，不假装与某个 OJ 的隐藏驱动兼容。用户只写定义而未调用时继续显示真实“无输出”；非法 JSON、异常、死循环和输出超限沿用真实运行器处理。

### 11.6 实施顺序、异常与回滚

按任务表 T15–T21 推进：先能力接口/迁移与角色测试，再来源及缓冲模型，随后公共宿主/独立页和模板选择，最后跑真实双语言验收。V1 文章执行协议、静态运行域及资源限额可复用，不新增执行 API。仅打开/选模板只加载编辑器与静态模板，不下载 WASM；主动运行才创建运行域与 Worker。

模板清单不存在/损坏时保留编辑器及空白起点并提示，不回退固定演示；缓存丢失则显示空白，不创建假输出。停止、能力检查失败、模板替换后旧消息、连续点击均须复用世代失效机制。清空输出只作用当前面板，不删除源码。

先部署兼容的后端新增字段/能力接口，再部署 V2 宿主；旧前端继续使用文章契约。回滚前端保留新增列及数据，旧分类策略继续可用；不直接数据库降迁移或删草稿。V2 仅扩展入口与编辑体验，生产双域、PostgreSQL 和既有内存边界仍按原验收要求单列。本轮实现与验证证据见 §12 和 tasks.md，生产验收单列。

## 12. V2 本地实现与 10 秒执行上限（2026-11-26）

- 用户实施时指定执行上限 10 秒：`LIMITS.execution_ms=10000` 同步到宿主桥、可信控制器、QuickJS deadline、服务端能力及 UI；初始化加载仍为 30 秒。协议版本升级为 `code-lab-v2-10s-py0277-js0320`，两端版本不匹配时不运行。
- `BlogCodeLabHost.vue` 由 App 的博客布局统一承载，`workspace.ts` 传递打开/来源请求及 dock，所有正式页面只有一个面板与执行桥。文章通过 dock 并排显示；首页/分类页在宽屏预留侧栏空间，窄屏可切回当前页面；正式独立路由为 `/blog/tools/code-lab`。顶部/常驻入口均不再判断正文是否有代码，关闭后可重开。
- `templates.ts` 提供两语言各 4 个版本化模板，面板支持代码预览、示例输入/输出说明、选择、空白、重置与覆盖确认；函数/类有可见调用。语言切换保存/恢复独立自由缓冲，不再回退 demoExamples；正文示例有单独缓存与“返回自由练习”。确认替换才终止当前运行，取消保留运行；任何模板选择均不自动执行。
- `sessionDraft.ts` 兼容 V1 文章键，新增 `blogCodeLab:v2:scratch:<ownerScope>:<language>` 及最后活动语言键，共同计入 20 项/2 MiB 限额。模板 ID/版本随自由草稿保存；模板升级不会覆盖编辑。存储失败时保留有界内存缓冲并提示，登出清理两个版本。旧文章发布版本的主动发现/恢复仍沿用既有待办，未冒称完成。
- 迁移 `0052_code_lab_workspace` 增加 workspace 语言与默认语言，按旧分类有效并集转换并递增策略版本；无有效语言的旧策略保持关闭。管理员 PUT 校验成对字段、语言子集、空分类及旧客户端省略字段；新增公开只读 capabilities 接口，响应 no-store，不接收代码。文章字段及审批流程保持 V1 契约。
- 本地数据库已备份到 `.run/db-before-code-lab-v2.sqlite3` 后迁移；makemigrations 检查无遗漏。已核验身份并重启 8002 后端，5176 代理访问能力接口返回 200、execution_ms=10000；运行域 5175 已使用新构建。没有自动打开任何管理员开关，现有有效策略沿用。

验证与限制：后端 71 项、前端 183 项单测、类型/生产构建和运行域构建/类型检查通过。8 个模板真实 WASM 样本、无代码文章/首页/分类/独立页、语言/来源缓冲、取消与确认替换、6 秒程序成功和约 10 秒死循环终止已有专项浏览器证据，精确最终结果记在 tasks.md。本地 UI 测试的文章/能力使用 API fixture，后端策略另以真实 JWT/SQLite 验证；不从这些推断生产双域、PostgreSQL 并发或完整人工无障碍验收完成。
