import { test, expect } from "@playwright/test";
import { readdir, writeFile } from "node:fs/promises";

const preview = "/blog/code-lab/preview";

test("desktop: real Python and JavaScript, edited code, errors, timeout and stop", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto(preview);
  const lab = page.getByRole("region", { name: "代码实验台", exact: true });
  const editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await expect(editor).toContainText("def binary_search");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByText("运行完成", { exact: true })).toBeVisible({ timeout: 35000 });
  await expect(lab.getByRole("tabpanel")).toContainText("索引位置：5");
  await page.screenshot({ path: "test-results/code-lab-runtime-desktop.png" });
  await editor.fill("import sys\nprint('你好', end='')\nprint(sys.stdin.read())");
  await lab.getByLabel("标准输入", { exact: true }).fill("测试\n第二行");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toContainText("你好测试\n第二行", { timeout: 35000 });
  await lab.getByLabel("运行语言", { exact: true }).selectOption("javascript");
  await expect(editor).toHaveText("");
  await editor.fill("const values = [2,5,8,12,16,23]; console.log('索引位置：' + values.indexOf(Number(readline())));");
  await lab.getByLabel("标准输入", { exact: true }).fill("23");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toContainText("索引位置：5", { timeout: 35000 });
  await editor.fill("console.log(Number(readline()) * 3)");
  await lab.getByLabel("标准输入", { exact: true }).fill("14");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toHaveText("42");
  await editor.fill("throw new Error('真实异常')");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toContainText("真实异常");
  await editor.fill("while(true) {}");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByText("运行超时", { exact: true })).toBeVisible({ timeout: 16000 });
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("button", { name: "运行中…", exact: true })).toBeVisible();
  await lab.getByRole("button", { name: "停止", exact: true }).click();
  await expect(lab.getByText("已停止", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("mobile: reading position, code loading, retained edits, and no page overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(preview);
  const mobileTabs = page.getByRole("tablist", { name: "阅读与实验台" });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("region", { name: "代码实验台", exact: true })).toBeHidden();
  await page.screenshot({ path: "test-results/code-lab-preview-mobile-article.png" });
  await page.getByRole("button", { name: "载入实验台", exact: true }).click();
  const lab = page.getByRole("region", { name: "代码实验台", exact: true });
  await expect(lab).toBeVisible();
  await expect(mobileTabs.getByRole("tab", { name: "代码实验台", exact: true })).toHaveAttribute("aria-selected", "true");
  expect(await page.evaluate(() => window.scrollY)).toBeLessThan(100);
  const editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await editor.fill("print('retained')");
  await mobileTabs.getByRole("tab", { name: "阅读文章", exact: true }).click();
  expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(100);
  await mobileTabs.getByRole("tab", { name: "代码实验台", exact: true }).click();
  await expect(editor).toHaveText("print('retained')");
  await page.screenshot({ path: "test-results/code-lab-preview-mobile-lab.png" });
  const size = await page.evaluate(() => ({ content: document.documentElement.scrollWidth, viewport: window.innerWidth }));
  expect(size.content).toBeLessThanOrEqual(size.viewport);
  await lab.getByRole("button", { name: "关闭实验台", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("category preview is local, switches availability, and reopens the panel", async ({ page }) => {
  await page.goto(preview);
  await page.getByLabel("预览文章分类", { exact: true }).selectOption("随笔杂记");
  await expect(page.getByRole("heading", { name: "这个分类还没有开启实验台" })).toBeVisible();
  await page.getByRole("button", { name: "调整预览配置" }).click();
  await page.getByLabel("分类配置预览").getByLabel("随笔杂记").check();
  await page.getByRole("button", { name: "关闭预览配置" }).click();
  const lab = page.getByRole("region", { name: "代码实验台", exact: true });
  await expect(lab).toBeVisible();
  await lab.getByRole("button", { name: "关闭实验台", exact: true }).click();
  await page.getByRole("button", { name: "打开实验台", exact: true }).click();
  await expect(lab).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("预览文章分类", { exact: true })).toHaveValue("算法与数据结构");
});

test("tablet and compact desktop keep all content within the viewport", async ({ page }) => {
  for (const width of [768, 1280]) {
    await page.setViewportSize({ width, height: 960 });
    await page.goto(preview);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    if (width === 768) await page.getByRole("tablist", { name: "阅读与实验台" }).getByRole("tab", { name: "代码实验台", exact: true }).click();
    await expect(page.getByRole("region", { name: "代码实验台", exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

test("runtime boundaries: fresh Python state, errors, output cap, stop and safe text", async ({ page }) => {
  await page.goto(preview);
  const lab = page.getByRole("region", { name: "代码实验台", exact: true });
  const editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await expect(page.locator("iframe")).toHaveCount(0);
  async function run(code: string) { await editor.fill(code); await lab.getByRole("button", { name: "运行", exact: true }).click(); }
  await run("import math, json, collections, itertools\nx = 42\nopen('state.txt','w').write('private')\nprint(math.isqrt(81))");
  await expect(lab.getByRole("tabpanel")).toHaveText("9", { timeout: 35000 });
  await run("from pathlib import Path\nprint('x' in globals(), Path('state.txt').exists())");
  await expect(lab.getByRole("tabpanel")).toHaveText("False False");
  // Probe the actual worker response: CSP errors are asynchronous, and the
  // controller normally terminates a finished Python worker before that event.
  const workerAsset = (await readdir(new URL("../../code-lab-runtime/dist/assets/", import.meta.url))).find(name => name.startsWith("python.worker-"))!;
  const workerURL = `http://127.0.0.1:5175/assets/${workerAsset}`;
  const response = await page.request.get(workerURL);
  expect(response.headers()["content-security-policy"]).toContain("worker-src 'none'");
  const probePage = await page.context().newPage();
  try {
    await probePage.goto("http://127.0.0.1:5175/");
    const created = probePage.waitForEvent("worker");
    await probePage.evaluate(url => { new Worker(url, { type: "module" }); }, workerURL);
    const worker = await created;
    await expect.poll(() => worker.evaluate(() => typeof self.onmessage)).toBe("function");
    const result = await worker.evaluate(() => new Promise<string>(resolve => {
      let nested: Worker;
      try { nested = new Worker(self.location.href, { type: "module" }); }
      catch { resolve("blocked"); return; }
      const timer = setTimeout(() => { nested.terminate(); resolve("not blocked"); }, 1500);
      nested.onerror = event => { event.preventDefault(); clearTimeout(timer); nested.terminate(); resolve("blocked"); };
    }));
    expect(result).toBe("blocked");
  } finally { await probePage.close(); }
  await run("input()");
  await lab.getByLabel("标准输入", { exact: true }).fill("");
  // The previous run used its frozen input; run once more with an empty snapshot.
  await expect(lab.getByText("运行完成", { exact: true })).toBeVisible();
  await run("input()");
  await expect(lab.getByRole("tabpanel")).toContainText("EOFError");
  await run("while True: print('输出' * 100)");
  await expect(lab.getByText("输出超限", { exact: true })).toBeVisible({ timeout: 10000 });
  await expect(page.locator("iframe")).toHaveCount(0);
  await run("while True: pass");
  await expect(lab.getByRole("button", { name: "运行中…", exact: true })).toBeVisible();
  await lab.getByRole("button", { name: "停止", exact: true }).click();
  await expect(lab.getByText("已停止", { exact: true })).toBeVisible();
  await run("print('<img src=x onerror=alert(1)>')");
  await expect(lab.getByRole("tabpanel")).toContainText("<img src=x");
  await expect(lab.getByRole("tabpanel").locator("img")).toHaveCount(0);
  // A forged window message from the parent origin cannot impersonate the runtime.
  await page.evaluate(() => window.postMessage({ protocol: 1, type: "output", text: "FORGED", stream: "stdout" }, location.origin));
  await expect(lab.getByRole("tabpanel")).not.toContainText("FORGED");
  await lab.getByLabel("运行语言", { exact: true }).selectOption("javascript");
  await run("console.log(typeof fetch, typeof document, typeof process, typeof require); globalThis.marker = 1;");
  await expect(lab.getByRole("tabpanel")).toHaveText("undefined undefined undefined undefined");
  await run("console.log(typeof marker); console.log('x'.repeat(65537)); console.log('超出');");
  await expect(lab.getByText("输出超限", { exact: true })).toBeVisible();
  await run("console.log(typeof marker)");
  await expect(lab.getByRole("tabpanel")).toHaveText("undefined");
});

test("existing article: code-block entry, source mapping, mobile reading and policy closure", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const category = { id: 11, name: "Python", slug: "python", description: "", article_count: 1 };
  const article = {
    id: 501, title: "原文与实验台集成", slug: "code-lab-fixture", author_name: "演示作者", summary: "验证原文、旁注和实验台共存。",
    content: '# 原文标题\n\n保持正文和高亮表面不变。\n\n```python\nprint("hello from article")\n```\n\n## 原文第二节\n\n继续阅读。\n\n```py\nprint("hello from article")\n```\n\n```js\nconsole.log("<b>原始源码</b>");\n```\n\n```rust\nunsupported\n```',
    code_lab_available: true,
    status: "published", category, tags: [], cover_image: "", view_count: 1, comment_count: 0,
    code_lab: { enabled: true, languages: ["python", "javascript"], default_language: "python", policy_version: 1, runtime_origin: "http://127.0.0.1:5175" },
    publication_version: 1, published_at: "2026-11-26T00:00:00Z", created_at: "2026-11-26T00:00:00Z", knowledge_document_id: null,
  };
  await page.route("**/api/agent/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/auth/csrf/")) return route.fulfill({ json: { csrfToken: "ui-test-only" } });
    if (path.includes("/auth/")) return route.fulfill({ status: 401, json: { detail: "guest" } });
    if (path.endsWith("/discover/")) return route.fulfill({ json: { items: [article], total: 1, pages: 1 } });
    if (path.endsWith("/code-lab-fixture/code-lab/")) return route.fulfill({ json: { code_lab: article.code_lab, publication_version: 1 } });
    if (path.endsWith("/code-lab-fixture/")) return route.fulfill({ json: article });
    if (path.endsWith("/comments/")) return route.fulfill({ json: { items: [], total: 0, next_before_id: null } });
    if (path.endsWith("/context/")) return route.fulfill({ status: 404, json: { detail: "No collection context" } });
    if (path.endsWith("/categories/")) return route.fulfill({ json: [category] });
    if (path.endsWith("/settings/")) return route.fulfill({ json: { site_title: "前端预览", articles_per_page: 10 } });
    if (path.endsWith("/about/")) return route.fulfill({ json: { title: "前端预览", content: "", highlights: [] } });
    if (path.includes("/agent/chat/")) return route.fulfill({ json: { messages: [], has_more_before: false } });
    return route.fulfill({ json: [] });
  });
  await page.goto("/blog/code-lab-fixture");
  await expect(page.getByRole("heading", { name: article.title, exact: true })).toBeVisible();
  await expect(page.getByLabel("高亮与侧边评论")).toBeVisible();
  const runButtons = page.getByRole("button", { name: /^运行代码 ·/ });
  await expect(runButtons).toHaveCount(3);
  await expect(page.getByRole("region", { name: "代码实验台", exact: true })).toHaveCount(0);
  const originalText = await page.locator(".article-content").textContent();
  expect(originalText).not.toContain("运行代码");
  await runButtons.first().click();
  const lab = page.getByRole("region", { name: "代码实验台", exact: true });
  const editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await expect(editor).toHaveText('print("hello from article")');
  await expect(page.getByLabel("高亮与侧边评论")).toBeHidden();
  expect(await page.locator(".article-content").textContent()).toBe(originalText);
  await expect(page.locator("iframe")).toHaveCount(0); // Loading a source never executes it.
  await page.screenshot({ path: "test-results/code-lab-article-desktop.png" });
  await editor.fill("print('retained in article')");
  await lab.getByRole("button", { name: "关闭实验台", exact: true }).click();
  await expect(page.getByLabel("高亮与侧边评论")).toBeVisible();
  await runButtons.first().click();
  await expect(editor).toHaveText("print('retained in article')");
  await runButtons.nth(1).click();
  await expect(lab.getByText("保留你刚刚的修改？")).toBeVisible();
  await lab.getByRole("button", { name: "保留编辑" }).click();
  await expect(editor).toHaveText("print('retained in article')");
  await runButtons.nth(2).click();
  await lab.getByRole("button", { name: "替换内容" }).click();
  await expect(editor).toHaveText('console.log("<b>原始源码</b>");');
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toHaveText("<b>原始源码</b>", { timeout: 35000 });
  await expect(lab.getByRole("tabpanel").locator("b")).toHaveCount(0);
  await lab.getByRole("button", { name: "关闭实验台", exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await runButtons.nth(2).scrollIntoViewIfNeeded();
  const readingTop = await page.locator(".article-main").evaluate(element => element.scrollTop);
  await runButtons.nth(2).click();
  const tabs = page.getByRole("tablist", { name: "阅读与实验台" });
  await expect(lab).toBeVisible();
  await page.screenshot({ path: "test-results/code-lab-article-mobile.png" });
  await tabs.getByRole("tab", { name: "阅读文章", exact: true }).click();
  await expect.poll(() => page.locator(".article-main").evaluate((element, saved) =>
    Math.abs(element.scrollTop - Math.min(saved, element.scrollHeight - element.clientHeight)), readingTop)).toBeLessThanOrEqual(1);
  await tabs.getByRole("tab", { name: "代码实验台", exact: true }).click();
  await expect(editor).toHaveText('console.log("<b>原始源码</b>");');
  await expect(page.locator(".article-content")).toContainText('print("hello from article")');
  await expect.poll(() => page.evaluate(() => Object.keys(sessionStorage).some(key => key.startsWith("blogCodeLab:v1:") && sessionStorage.getItem(key)?.includes("retained in article")))).toBe(true);
  await page.reload();
  await runButtons.first().click();
  await expect(editor).toHaveText("print('retained in article')");
  // Disabling the policy is picked up before the next execution, without uploading code.
  await page.route("**/api/agent/blog/articles/code-lab-fixture/code-lab/", route => route.fulfill({ json: { code_lab: { ...article.code_lab, enabled: false, languages: [] }, publication_version: 1 } }));
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toContainText("实验台已关闭");
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.goto("/blog");
  await expect(page.locator(".article-card .card-code-lab")).toHaveText("可在线运行");
  expect(errors).toEqual([]);
});

test("admin configuration: languages, save, and conflict preserve unsaved choices", async ({ page }) => {
  let saves = 0;
  let policy = { enabled: false, version: 0, deployment_available: true, categories: [] as Array<{category_id: number; languages: string[]; default_language: string}> };
  await page.route("**/api/agent/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/csrf/")) return route.fulfill({ json: { csrfToken: "test-only" } });
    if (path.endsWith("/refresh/")) return route.fulfill({ json: { access: "test-only-mocked-jwt" } });
    if (path.endsWith("/me/")) return route.fulfill({ json: { actor: "admin", role: "admin", authenticated: true, workspace_key: "default", security_enforced: true } });
    if (path.endsWith("/code-lab/policy/")) {
      if (route.request().method() === "PUT") {
        saves++;
        const body = route.request().postDataJSON();
        expect(body.expected_version).toBe(policy.version);
        if (saves === 2) return route.fulfill({ status: 409, json: { detail: "配置已被更新，请重新加载后再保存", code: "CODE_LAB_POLICY_CONFLICT" } });
        policy = { ...policy, enabled: body.enabled, version: policy.version + 1, categories: body.categories };
      }
      return route.fulfill({ json: policy });
    }
    if (path.endsWith("/categories/")) return route.fulfill({ json: [{ id: 11, name: "算法", slug: "algorithms", description: "", article_count: 0 }] });
    if (path.endsWith("/settings/")) return route.fulfill({ json: { site_title: "测试站点", articles_per_page: 12 } });
    return route.fulfill({ json: {} });
  });
  await page.goto("/blog/settings");
  const settings = page.getByRole("region", { name: "代码实验台配置" });
  await settings.getByRole("switch", { name: "启用代码实验台" }).check();
  await settings.getByRole("checkbox", { name: "算法", exact: true }).check();
  await settings.getByLabel("算法 默认语言", { exact: true }).selectOption("javascript");
  await settings.getByRole("button", { name: "保存实验台配置" }).click();
  await expect(settings.getByRole("status")).toContainText("实验台配置已保存");
  expect(policy.categories[0].default_language).toBe("javascript");
  await settings.getByRole("switch", { name: "启用代码实验台" }).uncheck();
  await settings.getByRole("button", { name: "保存实验台配置" }).click();
  await expect(settings.getByRole("alert")).toContainText("配置已被更新");
  await expect(settings.getByRole("switch", { name: "启用代码实验台" })).not.toBeChecked();
});

test("bounded memory probe records the locked QuickJS version without claiming a hard quota", async ({ page }) => {
  await page.goto(preview);
  const lab = page.getByRole("region", { name: "代码实验台", exact: true });
  await lab.getByLabel("运行语言", { exact: true }).selectOption("javascript");
  await lab.getByRole("textbox", { name: "实验台代码编辑器" }).fill("const chunks = Array.from({length:3}, () => new Uint8Array(24*1024*1024)); console.log(chunks.reduce((sum, x) => sum + x.byteLength, 0));");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect.poll(async () => ["运行完成", "代码错误"].includes(await lab.locator(".lab-state").innerText())).toBe(true);
  await writeFile("test-results/code-lab-memory-probe.json", JSON.stringify({
    version: "quickjs-emscripten-core@0.32.0", configuredVmBytes: 67108864,
    boundedRequestedBytes: 75497472, status: await lab.locator(".lab-state").innerText(),
    output: await lab.getByRole("tabpanel").innerText(),
    note: "One bounded allocation probe; not a proof of hard memory isolation.",
  }, null, 2));
});
