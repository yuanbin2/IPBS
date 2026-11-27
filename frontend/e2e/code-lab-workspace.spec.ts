import { test, expect, type Page } from "@playwright/test";
const capability = { enabled: true, languages: ["python", "javascript"], default_language: "python", policy_version: 1, runtime_origin: "http://127.0.0.1:5175" };
async function mockBlog(page: Page, enabled = true) {
  const article = { id: 700, slug: "no-code", title: "没有代码的随笔", summary: "也可以随时练习", content: "# 自由思考\n\n正文没有任何代码，也没有分类。", status: "published", category: null, tags: [], view_count: 0, comment_count: 0, publication_version: 1, code_lab: { ...capability, enabled: false, languages: [] } };
  await page.route("**/api/agent/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.includes("/auth/")) return route.fulfill({ status: 401, json: {} });
    if (path.endsWith("/capabilities/")) return route.fulfill({ json: { ...capability, enabled } });
    if (path.endsWith("/no-code/")) return route.fulfill({ json: article });
    if (path.endsWith("/discover/")) return route.fulfill({ json: { items: [article], total: 1, page: 1, pages: 1 } });
    if (path.endsWith("/comments/")) return route.fulfill({ json: { items: [], total: 0, next_before_id: null } });
    if (path.endsWith("/context/")) return route.fulfill({ status: 404, json: {} });
    if (path.endsWith("/settings/")) return route.fulfill({ json: { site_title: "知行博客", articles_per_page: 10 } });
    if (path.endsWith("/about/")) return route.fulfill({ json: { title: "博客", content: "", highlights: [] } });
    return route.fulfill({ json: [] });
  });
}
const labFor = (page: Page) => page.getByRole("region", { name: "代码实验台", exact: true });

test("free workspace: all eight templates execute real Python/JS, including calls and stdin", async ({ page }) => {
  await mockBlog(page);
  await page.goto("/blog/tools/code-lab");
  const lab = labFor(page), editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await expect(editor).toHaveText("");
  await expect(lab.getByText("10 秒 / 次")).toBeVisible();
  for (const language of ["python", "javascript"]) {
    await lab.getByLabel("运行语言", { exact: true }).selectOption(language);
    for (const title of ["空白", "函数模板", "类模板", "标准输入"]) {
      if (!await lab.getByLabel("代码模板", { exact: true }).isVisible()) await lab.getByRole("button", { name: "选择模板", exact: true }).click();
      await lab.getByLabel("代码模板", { exact: true }).getByRole("button", { name: title, exact: true }).click();
      await expect(page.locator("iframe")).toHaveCount(0);
      await lab.getByRole("button", { name: "使用此模板" }).click();
      if (await lab.getByRole("button", { name: "替换内容" }).isVisible()) await lab.getByRole("button", { name: "替换内容" }).click();
      await lab.getByRole("button", { name: "运行", exact: true }).click();
      await expect(lab.getByText("运行完成", { exact: true })).toBeVisible({ timeout: 35000 });
      await expect(lab.getByRole("tabpanel")).toHaveText(title === "空白" ? "运行完成，无输出" : "5");
    }
  }
  await editor.fill("console.log(Number(readline()) * 7)");
  await lab.getByLabel("标准输入", { exact: true }).fill("6");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toHaveText("42");
  await page.screenshot({ path: "test-results/code-lab-v2-workspace.png" });
});

test("no-code article, separate language drafts, template cancel/reset, refresh and navigation", async ({ page }) => {
  const errors: string[] = []; page.on("pageerror", error => errors.push(error.message));
  await mockBlog(page);
  await page.goto("/blog/no-code");
  await page.getByRole("button", { name: "代码实验台", exact: true }).click();
  const lab = labFor(page), editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await expect(editor).toHaveText("");
  await editor.fill("print('my python')");
  await lab.getByLabel("标准输入", { exact: true }).fill("my input");
  await lab.getByLabel("运行语言", { exact: true }).selectOption("javascript");
  await expect(editor).toHaveText("");
  await editor.fill("console.log('my js')");
  await lab.getByLabel("运行语言", { exact: true }).selectOption("python");
  await expect(editor).toHaveText("print('my python')");
  await expect(lab.getByLabel("标准输入", { exact: true })).toHaveValue("my input");
  await lab.getByLabel("代码模板", { exact: true }).getByRole("button", { name: "类模板", exact: true }).click();
  await lab.getByRole("button", { name: "使用此模板" }).click();
  await lab.getByRole("button", { name: "保留编辑" }).click();
  await expect(editor).toHaveText("print('my python')");
  await lab.getByRole("button", { name: "使用此模板" }).click();
  await lab.getByRole("button", { name: "替换内容" }).click();
  await expect(editor).toContainText("class Solution:");
  await editor.fill("print('changed')");
  await lab.getByRole("button", { name: "恢复模板" }).click();
  await lab.getByRole("button", { name: "替换内容" }).click();
  await expect(editor).toContainText("class Solution:");
  await expect.poll(() => page.evaluate(() => Object.keys(sessionStorage).some(key => key.startsWith("blogCodeLab:v2:") && sessionStorage.getItem(key)?.includes("class Solution")))).toBe(true);
  await page.reload();
  await page.getByRole("button", { name: "代码实验台", exact: true }).click();
  await expect(editor).toContainText("class Solution:");
  await page.getByRole("link", { name: "独立练习页" }).click();
  await expect(editor).toContainText("class Solution:");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: "test-results/code-lab-v2-mobile.png" });
  expect(errors).toEqual([]);
});

test("disabled workspace still opens and edits; refresh capabilities enables real execution", async ({ page }) => {
  await mockBlog(page, false);
  await page.goto("/blog/tools/code-lab");
  const lab = labFor(page), editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await editor.fill("print('retained while disabled')");
  await expect(lab.getByRole("button", { name: "运行", exact: true })).toBeDisabled();
  await expect(page.locator("iframe")).toHaveCount(0);
  await page.route("**/api/agent/blog/code-lab/capabilities/", route => route.fulfill({ json: capability }));
  await page.getByRole("button", { name: "刷新运行能力" }).click();
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toHaveText("retained while disabled", { timeout: 35000 });
});

test("home and category pages share one panel, with bounded layouts and reopenable dedicated page", async ({ page }) => {
  await mockBlog(page);
  for (const width of [768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/blog?category=notes");
    await page.getByRole("button", { name: "代码实验台", exact: true }).click();
    await expect(labFor(page)).toHaveCount(1);
    await expect(labFor(page)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await labFor(page).getByRole("button", { name: "关闭实验台", exact: true }).click();
  }
  await page.goto("/blog/tools/code-lab");
  await labFor(page).getByRole("button", { name: "关闭实验台", exact: true }).click();
  await page.getByRole("button", { name: "打开实验台", exact: true }).click();
  await expect(labFor(page)).toBeVisible();
});

test("article edits and free practice never overwrite each other's buffers", async ({ page }) => {
  await mockBlog(page);
  const article = { id: 701, slug: "no-code", title: "正文代码与自由练习", content: "# 原文\n\n```python\nprint('article original')\n```", status: "published", category: null, tags: [], view_count: 0, comment_count: 0, publication_version: 1, code_lab: capability };
  await page.route(/\/api\/agent\/blog\/articles\/no-code\/(?:\?.*)?$/, route => route.fulfill({ json: article }));
  await page.route("**/api/agent/blog/articles/no-code/code-lab/", route => route.fulfill({ json: { code_lab: capability, publication_version: 1 } }));
  await page.goto("/blog/no-code");
  await page.getByRole("button", { name: "代码实验台", exact: true }).click();
  const lab = labFor(page), editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await editor.fill("print('free buffer')");
  await page.getByRole("button", { name: /^运行代码 ·/ }).click();
  await lab.getByRole("button", { name: "替换内容" }).click();
  await expect(editor).toHaveText("print('article original')");
  await editor.fill("print('article edited')");
  await lab.getByRole("button", { name: "返回自由练习" }).click();
  await expect(editor).toHaveText("print('free buffer')");
  await page.getByRole("button", { name: /^运行代码 ·/ }).click();
  await lab.getByRole("button", { name: "替换内容" }).click();
  await expect(editor).toHaveText("print('article edited')");
  await page.getByRole("link", { name: "独立练习页" }).click();
  await expect(editor).toHaveText("print('free buffer')");
});

test("cancelled template replacement preserves a running task; confirmed replacement stops it", async ({ page }) => {
  await mockBlog(page);
  await page.goto("/blog/tools/code-lab");
  const lab = labFor(page), editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await lab.getByLabel("运行语言", { exact: true }).selectOption("javascript");
  await editor.fill("while(true) {}");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("button", { name: "运行中…", exact: true })).toBeVisible();
  await lab.getByRole("button", { name: "新建空白", exact: true }).click();
  await lab.getByRole("button", { name: "保留编辑" }).click();
  await expect(lab.getByRole("button", { name: "停止", exact: true })).toBeVisible();
  await lab.getByRole("button", { name: "新建空白", exact: true }).click();
  await lab.getByRole("button", { name: "替换内容" }).click();
  await expect(editor).toHaveText("");
  await expect(page.locator("iframe")).toHaveCount(0);
  await editor.fill("console.log('next run')");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toHaveText("next run");
});

test("ten-second deadline permits a six-second program and interrupts an infinite loop", async ({ page }) => {
  await mockBlog(page);
  await page.goto("/blog/tools/code-lab");
  const lab = labFor(page), editor = lab.getByRole("textbox", { name: "实验台代码编辑器" });
  await lab.getByLabel("运行语言", { exact: true }).selectOption("javascript");
  await editor.fill("const start = Date.now(); while (Date.now() - start < 6000) {} console.log('six seconds passed');");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByRole("tabpanel")).toHaveText("six seconds passed", { timeout: 16000 });
  await editor.fill("while (true) {}");
  await lab.getByRole("button", { name: "运行", exact: true }).click();
  await expect(lab.getByText("运行中…", { exact: true }).first()).toBeVisible();
  const started = Date.now();
  await expect(lab.getByText("运行超时", { exact: true })).toBeVisible({ timeout: 16000 });
  expect(Date.now() - started).toBeGreaterThan(8500);
  await expect(page.locator("iframe")).toHaveCount(0);
});
