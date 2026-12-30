import { chromium } from "playwright-core";
import { mkdir } from "node:fs/promises";
import { strict as assert } from "node:assert";
const out = "../runtime/screens";
await mkdir(out, { recursive: true });
const browser = await chromium.launch({
  channel: process.env.QH_BROWSER || "chrome",
  headless: true,
});
const page = await browser.newPage({
  viewport: { width: 1440, height: 960 },
  locale: "zh-CN",
});
const errors = [];
page.on("response", (r) => {
  if (r.status() >= 400) errors.push(r.status() + " " + r.url());
});
page.on("pageerror", (e) => {
  errors.push(e.message);
  console.log(e.message);
});
page.on("console", (m) => {
  if (m.type() === "error") console.log(m.text().slice(0, 120));
});
page.setDefaultTimeout(18000);
const btn = (s) => page.getByRole("button", { name: s, exact: true }).first();
const text = (s) => page.getByText(s, { exact: true }).first();
const click = async (s) => btn(s).click();
async function checkWidth() {
  // Check the initial layout and the actual chart size once ResizeObserver has run.
  const measure = () =>
    page.evaluate(() => ({
      viewport: window.innerWidth,
      document: document.documentElement.scrollWidth,
      overflow: [
        ...document.querySelectorAll(
          "main, .panel, .graph, .graph canvas, .members, .settings, .stats, .actions, .title",
        ),
      ]
        .filter(
          (el) => el.getBoundingClientRect().right > window.innerWidth + 1,
        )
        .map((el) => [el.tagName, el.className, el.clientWidth]),
    }));
  const before = await measure();
  assert.ok(before.document <= before.viewport, JSON.stringify(before));
  await page.waitForFunction(
    () => {
      const container = document.querySelector(".graph");
      if (!container) return true;
      const canvas = container.querySelector("canvas");
      return (
        canvas &&
        Math.abs(parseFloat(canvas.style.width) - container.clientWidth) <= 1
      );
    },
    null,
    { timeout: 5000 },
  );
  const after = await measure();
  assert.ok(after.document <= after.viewport, JSON.stringify(after));
}
async function alerts() {
  return page.evaluate(async () => {
    const res = await fetch("/api/v1/alerts", {
      headers: { Authorization: "Bearer " + sessionStorage.getItem("token") },
    });
    return (await res.json()).filter((a) => a.kind === "超警").map((a) => a.id);
  });
}
async function login(role) {
  await click(role);
  await page.locator("input[type=password]").fill("qinghe-demo");
  await click("登录系统");
  await text("起报信息").waitFor();
}
async function snap(file) {
  await page.waitForTimeout(1900);
  await page.screenshot({ path: out + "/" + file + ".png", fullPage: true });
}
try {
  await page.goto(process.env.QH_URL || "http://127.0.0.1:8765/");
  await text("登录工作台").waitFor();
  await snap("login");
  await login("预报员");
  await click("紧凑视图");
  await page.reload();
  await text("起报信息").waitFor();
  assert.equal(await btn("紧凑视图").getAttribute("aria-pressed"), "true");
  await click("紧凑视图");
  await page.locator(".settings select").nth(0).selectOption("event4");
  await page.locator(".settings select").nth(0).selectOption("event2");
  await page.locator(".settings select").nth(2).selectOption("correct");
  await page.locator(".settings input[type=number]").fill("20");
  await click("开始预报");
  await text("344.17").waitFor();
  await text("警戒以下").waitFor();
  await page
    .locator(".note")
    .filter({ hasText: "2023-07-21 00:00" })
    .first()
    .waitFor();
  await click("返回起报");
  await page.locator(".settings select").nth(2).selectOption("ensemble");
  await click("开始预报");
  await page.getByRole("heading", { name: "集合预报 · 15 组情景" }).waitFor();
  assert.equal(await page.locator(".members span").count(), 15);
  assert.ok(await page.locator("canvas").count());
  await snap("forecast");
  const before = await alerts();
  assert.ok(before.length);
  await page.setViewportSize({ width: 390, height: 844 });
  await checkWidth();
  await snap("mobile-forecast");
  await page.setViewportSize({ width: 1440, height: 960 });
  await click("快照回放");
  await page.getByText(/最大流量差 0.000000/).waitFor();
  assert.deepEqual(await alerts(), before);
  await click("预报记录");
  const filtered = (query) =>
    page.waitForResponse(
      (r) => r.url().includes("forecasts/page?") && r.url().includes(query),
    );
  await Promise.all([
    filtered("status=replay"),
    page.getByLabel("预报状态").selectOption("replay"),
  ]);
  await Promise.all([
    filtered("q=event2"),
    page.getByLabel("搜索预报").fill("event2"),
  ]);
  await text("已回放").waitFor();
  const labels = await page
    .locator(".history-panel tbody .tag")
    .allTextContents();
  assert.ok(labels.length && labels.every((label) => label === "已回放"));
  await page.setViewportSize({ width: 390, height: 844 });
  await checkWidth();
  await page.setViewportSize({ width: 1440, height: 960 });
  await click("水文数据");
  await text("数据批次 · 5")
    .or(page.getByRole("heading", { name: /数据批次/ }))
    .first()
    .waitFor();
  await click("立即巡检");
  await page.getByText("巡检完成").first().waitFor();
  const sample = page
    .locator("tr")
    .filter({ hasText: /第2场.*率定/ })
    .last();
  await sample.getByRole("button", { name: "订正" }).click();
  const csv = page.locator("dialog textarea, [role=dialog] textarea").first();
  const rows = (await csv.inputValue()).trim().split(/\r?\n/);
  await csv.fill(
    rows
      .map((line, i) =>
        i <= 20 ? line : line.slice(0, line.lastIndexOf(",") + 1),
      )
      .join("\n"),
  );
  const partial = "滚动演示 " + Date.now();
  await page.getByLabel("批次名称").fill(partial);
  await click("校验并入库");
  const saved = page.locator("tr").filter({ hasText: partial });
  await saved.getByText("20 / 40").waitFor();
  await saved.getByRole("button", { name: "载入" }).click();
  await click("开始预报");
  await text("未来流量尚无实测，预报期指标暂缺。").waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  await checkWidth();
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.getByTitle("退出登录").click();
  await login("值班长");
  await page.locator("aside button").nth(4).click();
  await click("查看");
  await page
    .locator(".settings")
    .getByRole("button", { name: "复核签发" })
    .click();
  await page.locator("textarea").fill("教学流程复核，快照与流量一致");
  await click("确认签发");
  await btn("下载产品").waitFor();
  const pending = page.waitForEvent("download");
  await click("下载产品");
  assert.match((await pending).suggestedFilename(), /product.json$/);
  await page.getByTitle("退出登录").click();
  await login("管理员");
  await click("方案管理");
  await click("新增方案");
  const dialog = page.getByRole("dialog");
  await dialog.locator("input").first().fill("回归演示方案");
  await dialog.locator("input").last().fill("三角色联调验证");
  await click("检查四场回归并保存");
  await dialog.waitFor({ state: "hidden" });
  // Keep a second user on the former default while the administrator switches it.
  const stale = await browser.newPage({ locale: "zh-CN" });
  await stale.goto(page.url());
  await stale.locator("input[type=password]").fill("qinghe-demo");
  await stale.getByRole("button", { name: "登录系统" }).click();
  await stale.getByText("起报信息").first().waitFor();
  const oldBatch = await stale.locator(".settings select").first().inputValue();
  page.on("dialog", async (d) => d.accept());
  await click("启用");
  await page
    .locator("section.panel")
    .first()
    .getByText(/回归演示方案/)
    .first()
    .waitFor();
  const [conflict] = await Promise.all([
    stale.waitForResponse(
      (r) =>
        r.url().endsWith("/api/v1/forecasts") &&
        r.request().method() === "POST",
    ),
    stale.getByRole("button", { name: "开始预报" }).click(),
  ]);
  assert.equal(conflict.status(), 409);
  await stale.getByRole("dialog", { name: "方案已变更" }).waitFor();
  await stale.getByText("返回核对后再起报").click();
  assert.equal(
    await stale.locator(".settings select").first().inputValue(),
    oldBatch,
  );
  await stale.close();
  await click("启用");
  await page
    .locator("section.panel")
    .first()
    .getByText(/青河标准方案/)
    .first()
    .waitFor();
  await click("归档");
  await page
    .getByText("回归演示方案", { exact: false })
    .first()
    .waitFor({ state: "hidden" });
  await click("值班日志");
  await text("操作留痕").waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  );
  await page.screenshot({ path: out + "/mobile.png" });
  assert.deepEqual(errors, []);
  console.log(
    "PASS: forecast horizon, density, ensemble, replay, history, partial data, issue, download, version conflict, mobile overflow",
  );
} catch (e) {
  console.log((await page.locator("body").innerText()).slice(-450));
  await snap("failure");
  throw e;
} finally {
  await browser.close();
}
