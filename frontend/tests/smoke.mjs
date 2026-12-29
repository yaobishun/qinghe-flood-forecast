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
  await page.locator(".settings select").nth(0).selectOption("event4");
  await page.locator(".settings select").nth(0).selectOption("event2");
  await page.locator(".settings select").nth(2).selectOption("ensemble");
  await click("开始预报");
  await page.getByRole("heading", {name: "集合预报 · 15 组情景"}).waitFor();
  assert.equal(await page.locator(".members span").count(), 15);
  assert.ok(await page.locator("canvas").count());
  await snap("forecast");
  await click("快照回放");
  await page.getByText(/最大流量差 0.000000/).waitFor();
  await click("水文数据");
  await text("数据批次 · 5")
    .or(page.getByRole("heading", { name: /数据批次/ }))
    .first()
    .waitFor();
  await click("立即巡检");
  await page.waitForTimeout(600);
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
  page.on("dialog", async (d) => d.accept());
  await click("启用");
  await page
    .locator("section.panel")
    .first()
    .getByText(/回归演示方案/)
    .first()
    .waitFor();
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
    "PASS: forecast, 15 scenarios, replay, patrol, issue, product, scheme activation, mobile overflow",
  );
} catch (e) {
  console.log((await page.locator("body").innerText()).slice(-450));
  await snap("failure");
  throw e;
} finally {
  await browser.close();
}
