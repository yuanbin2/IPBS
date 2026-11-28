# 博客代码运行域

独立静态 origin 托管可信控制页、单次 Worker、Pyodide 0.27.7 与 QuickJS WASM 0.32.0。这里不运行服务端 Python/Node.js 代码，也不代理业务 API。

## 本地开发

日常使用项目根目录的 `restart.bat`：现在会启动/复用独立运行服务（5175），并记录 `.run/code-lab-runtime.pid.json` 及 stdout/stderr 日志。`start.bat` 会安装运行域依赖后走同一启动流程。前端端口回退跳过 5175，避免占用运行域。新前端来源需要加入精确允许列表时，仅重启身份核验匹配的托管运行进程。

若博客能打开但代码一直显示加载中，先检查 `http://127.0.0.1:5175/config.json`；服务未启动时可从仓库根目录运行 `powershell -ExecutionPolicy Bypass -File scripts/ensure-code-lab-runtime.ps1`，然后重新运行代码。模板/编辑可用不代表执行服务正在运行；独立运行域需与 Django/Vite 一起保持启动。

在仓库根目录安装一次运行域依赖：`npm --prefix code-lab-runtime ci --ignore-scripts`。前端依赖按项目原流程安装。随后：

```powershell
npm --prefix frontend run dev:code-lab
```

打开正式自由练习页 `http://127.0.0.1:5176/blog/tools/code-lab`，或在博客任意页面点击“代码实验台”。无需文章、分类或登录即可编辑、选择模板；运行遵守 workspace 总开关。原 `/blog/code-lab/preview` 继续用于示例展示。5175 是只读运行域；5176 是阅读/编辑界面。脚本只清理自己启动的进程，不接管其他服务。已有的前端热更新服务也可使用：单独运行 `npm --prefix code-lab-runtime run build` 和 `npm --prefix code-lab-runtime start`。

先执行 Django 迁移至 `0052_code_lab_workspace`；由真实 admin 配置 workspace 总开关、语言和默认语言，无需选择分类即可开放自由练习。分类只控制正文代码关联，单篇 disabled 只关闭本文关联并随文章审批生效；不会禁用自由编辑。新配置默认关闭。配置权限不授予 operator/visitor。迁移本身不修改已有分类或自动开启实验台。

## 正式部署契约

1. 使用独立、可信且无认证数据的静态域，优先不同可注册域；主站 Cookie 应为 host-only。禁止将运行域映射到主站同 origin、代理 `/api`、共享认证存储或接收用户文件。
2. 构建时前端设置 `VITE_CODE_LAB_ORIGIN=https://run.example.net`。后端配置 `BLOG_CODE_LAB_AVAILABLE=true`、`BLOG_CODE_LAB_ORIGIN=https://run.example.net`；未配置时保持不可用。非本地运行域必须为 HTTPS。
3. 运行 `npm --prefix code-lab-runtime ci --ignore-scripts`、`npm --prefix code-lab-runtime run build`，仅部署其 `dist/`。Python 资源共约 13.85 MB；复制脚本生成 SHA-256/字节清单。不运行第三方 CDN 加载或任意包安装。
4. 可在 TLS 代理后运行 `server.mjs`，配置 `CODE_LAB_PARENT_ORIGINS=https://blog.example.org`（逗号分隔精确来源）、`CODE_LAB_HOST`、`CODE_LAB_PORT`。静态服务器默认仅绑定 127.0.0.1，不记录请求或代码，不处理上传；不要发布构建目录以外的文件。
5. 使用其他静态服务器时，复制 `server.mjs` 的 CSP、frame-ancestors、MIME、Referrer-Policy、Permissions-Policy 和 `/config.json` 契约。CSP 也必须配置在 Worker 脚本响应上。主站 frame-src 允许精确运行域，禁止通配符；不需要修改全站 COOP/COEP。
6. 正式 TLS、Cookie 作用域、响应头、跨站消息及缓存清理仍须实站验证。本地双端口通过不能替代正式双域验收。更新时原子替换运行域静态资源，短缓存或版本化域目录，避免旧控制页配新 Worker。

浏览器运行没有操作系统级硬内存保证；QuickJS 配置的内存限制也不能当作硬配额。严格内存隔离、完整 Node.js、外网和更多语言不在本版范围。Python 可以访问运行域的一部分浏览器能力，独立来源与 CSP 才是主站隔离边界。

## 验证

`npm --prefix frontend run test:e2e:code-lab` 使用真实双来源与真实 WASM。运行域类型检查：`node frontend/node_modules/typescript/bin/tsc -p code-lab-runtime/tsconfig.json`。后端专项为 `apps.agent_api.tests.test_blog_code_lab`；隔离配置使用 `--settings=config.settings_security_test`，实际命令和结果见 `docs/specs/blog-code-lab/tasks.md`。

停止新运行：关闭 workspace 或部署总开关。自由练习/文章示例每次运行前分别读取 workspace/文章最新策略，已有加载的浏览器环境不能当作可远程强制撤销。回退前端后文章仍按普通 Markdown 显示，不直接降迁移删除策略数据。

V2 使用 Pyodide/QuickJS 现有运行器，执行上限 10 秒、初始化加载上限 30 秒；协议版本为 `code-lab-v2-10s-py0277-js0320`，宿主与静态运行域需一同更新。8 个内置模板不自动执行，函数/类包含可见调用，JavaScript JSON 模板要求 stdin 第一行为 JSON 数组。
