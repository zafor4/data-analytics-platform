/** Capture real Plotly panels from the running Flask build for the capstone report. */
import { chromium } from "@playwright/test";
import fs from "node:fs/promises";

const out = new URL("../docs/figures/", import.meta.url);
await fs.mkdir(out, {recursive:true});
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || "chrome" });
try {
  const page = await browser.newPage({viewport:{width:1440, height:1024}, deviceScaleFactor:1.5});
  page.on("pageerror", e => console.error(e.message));
  await page.goto(process.env.DASHBOARD_URL || "http://127.0.0.1:5073");
  await page.locator(".trend .main-svg").first().waitFor();
  await page.evaluate(() => document.fonts.ready);
  const data = await page.evaluate(() => fetch("/api/bootstrap").then(r => r.json()));
  if (data.total_rows !== 51290 || data.dataset_name !== "Superstore import")
    throw Error("Start the dashboard with the real D1 dataset.");
  await page.screenshot({path:new URL("overview.png",out).pathname});
  await page.getByRole("button",{name:"Explore",exact:true}).click();
  // Print layout gives each panel the same width without changing the chart or data.
  await page.addStyleTag({content:".workspace > div[class*=grid] {display:contents} [data-chart] {width:1020px} .topbar{position:static}"});
  for (const id of ["choropleth","dual_axis","heatmap","distribution","hierarchy","regression","bar_drilldown","animated"]) {
    const panel = page.locator('[data-chart="'+id+'"]');
    await panel.locator(".main-svg").first().waitFor();
    await panel.scrollIntoViewIfNeeded();
    await page.mouse.move(0,0);
    await panel.locator(id === "choropleth" ? ".choroplethlayer path" : ".main-svg").first().waitFor({state:"attached"});
    await page.waitForTimeout(600);
    await panel.screenshot({path:new URL(id+".png",out).pathname});
    console.log("Captured",id);
  }
} finally { await browser.close(); }
