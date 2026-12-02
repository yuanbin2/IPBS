# Code Lab 运行域部署（B-082）

1. 服务器构建：`cd code-lab-runtime && npm ci && npm run build`（自托管 Pyodide 0.27.7，产物 14MB）
2. 产物：`cp -r code-lab-runtime/dist/* /var/www/code-lab-runtime/`
3. nginx：`ln -sf /etc/nginx/sites-available/code-lab-runner.conf /etc/nginx/sites-enabled/ && nginx -t && nginx -s reload`
4. 防火墙：TCP 8443 开放（Lighthouse 控制台/防火墙管理）
5. `.env`：`BLOG_CODE_LAB_AVAILABLE=true`、`BLOG_CODE_LAB_ORIGIN=https://app6592.acapp.acwing.com.cn:8443`
6. `docker-compose.override.yml`：backend/worker/beat 注入上述两变量（${VAR} 引用 .env）
7. 前端：`frontend/.env.production` 写 `VITE_CODE_LAB_ORIGIN=<同 origin>` 后 `npm run build`
8. 策略：`BlogCodeLabPolicy(workspace_key="default").enabled=True`（管理设置或 ORM）
9. **MIME**：/etc/nginx/mime.types 加 `text/javascript  mjs;`（nginx 默认无 .mjs 条目，octet-stream 会被模块脚本严格校验拒绝，报 error loading dynamically imported module）
11. **config.json**：/var/www/code-lab-runtime/config.json 写 `{"parents":["https://app6592.acapp.acwing.com.cn"]}`（宿主 origin 白名单——runner 启动 fetch 校验 init 来源，缺失会导致「运行环境加载超时」）
10. 验证：policy API `deployment_available=true` + `runtime_origin` 正确；8443 页面 `<title>Code Lab Runtime`

## B-086 加载性能（2026-12-02）

- HTTP/2 + /python /assets immutable 长缓存（max-age=31536000）——二次打开走浏览器缓存秒开
- 全局 gzip_types 补 javascript/wasm（.mjs 压缩 ~75%）
- 首次加载仍需拉 10MB wasm（带宽决定），Pyodide wasm 编译 3~5s 为 CPU 固有成本
- 待办：runner 内 Pyodide fetch 进度上报 → 宿主进度条（消除无反馈等待）
