import { expect, test } from "@playwright/test";

test.beforeEach(async ({page}) => {
  page.on("pageerror", err => { throw err; });
  await page.goto("/");
  await expect(page.locator(".stat")).toHaveCount(4);
  await expect(page.locator(".trend .main-svg").first()).toBeVisible();
});

test("chart settings persist and later anomaly pages remain reachable", async ({page}) => {
  await page.setViewportSize({width:1280, height:900});
  await page.getByLabel("Trend interval").selectOption("Yearly");
  await page.getByRole("button",{name:"Monitoring", exact:true}).click();
  await page.getByRole("button",{name:"2.0×IQR"}).click();
  await page.getByRole("button",{name:"Next", exact:true}).click();
  await expect(page.locator("tbody tr").first().locator("td").first()).toHaveText("6");
  await page.getByRole("button",{name:"Overview", exact:true}).click();
  await expect(page.getByLabel("Trend interval")).toHaveValue("Yearly");
  await page.reload();
  await expect(page.getByLabel("Trend interval")).toHaveValue("Yearly");
});

test("AI memo keeps its original filters and model after dashboard changes", async ({page}) => {
  let original;
  await page.route("**/api/assistant/query", route => {
    original = route.request().postDataJSON();
    return route.fulfill({json: {
      question: original.question, answer_markdown: "**Regional sales**", mode: "pipeline", success: true,
      memory_turns: 1, result_columns: ["region","sales"], recommended_chart_type: "bar",
      result_rows: [{region:"North", sales:30}, {region:"South", sales:20}],
    }});
  });
  await page.getByText("Model settings", {exact:true}).click();
  await page.getByLabel("Provider", {exact:true}).selectOption("ollama");
  await page.getByRole("button", {name:"Save", exact:true}).click();
  await page.getByText("Ask AI", {exact:true}).click();
  await page.route("**/api/insights", route => route.fulfill({json: {
    title: "Saved briefing", preset_key: "overview", supporting_tables: [],
    markdown_narrative: "Sample narrative", model: "fixture", elapsed_seconds: 0.2,
  }}));
  await page.getByRole("button", {name:"Overview", exact:true}).click();
  await page.getByText("Executive summary", {exact:true}).click();
  await expect(page.getByText("Saved briefing")).toBeVisible();
  await page.getByText("Ask AI", {exact:true}).click();
  await page.getByRole("button", {name:"Overview", exact:true}).click();
  await expect(page.getByText("Saved briefing")).toBeVisible();
  await page.getByText("Ask AI", {exact:true}).click();
  await page.locator("textarea").fill("Compare regions");
  await page.getByText("Run query", {exact:true}).click();
  await expect(page.locator(".md-prose strong")).toHaveText("Regional sales");
  await page.getByRole("button", {name:"Bar", exact:true}).click();
  await expect(page.locator(".memo-card .js-plotly-plot")).toBeVisible();
  await page.locator(".filter-bar .btn").first().click();
  await page.getByLabel("Start year").selectOption(String(original.filters.year_max));
  await page.getByText("Apply filters").click();
  const request = page.waitForRequest("**/api/export/report");
  await page.getByText("Export PDF", {exact:true}).click();
  const report = (await request).postDataJSON();
  expect(report.filters).toEqual(original.filters);
  expect(report.llm_label).toContain(original.llm.model);
  await page.getByText("Clear session").click();
  await expect(page.locator(".memo-card")).toHaveCount(0);
  await page.getByRole("button", {name:"Overview", exact:true}).click();
  await expect(page.getByText("Saved briefing")).toHaveCount(0);
});

test("filter, empty state, reset, export and quality", async ({page}) => {
  await page.setViewportSize({width:1440, height:960});
  await page.getByLabel("Trend interval").selectOption("Quarterly");
  await expect(page.locator(".trend .xtick").first()).toContainText("Q");
  await page.getByRole("button", {name:"Category", exact:true}).click();
  await expect(page.locator(".breakdown tbody tr")).toHaveCount(3);
  await page.getByRole("button", {name:"Filters", exact:true}).click();
  await page.getByRole("button", {name:"Clear", exact:true}).first().click();
  await page.getByText("Apply filters").click();
  await expect(page.getByText("No matching sales")).toBeVisible();
  await page.locator(".empty button").click();
  await expect(page.locator(".stat")).toHaveCount(4);
  await page.locator(".export-menu summary").click();
  const download = page.waitForEvent("download");
  await page.getByText("PDF report", {exact:true}).click();
  expect((await download).suggestedFilename()).toBe("sales_overview.pdf");
  await page.getByRole("button", {name:"Data quality", exact:true}).click();
  await expect(page.getByText("Dataset schema JSON")).toBeVisible();
});

test("eight charts and all three anomaly methods", async ({page}) => {
  await page.getByRole("button", {name:"Explore", exact:true}).click();
  await expect(page.locator(".workspace .js-plotly-plot")).toHaveCount(8, {timeout:35000});
  await page.getByRole("button", {name:"Monitoring", exact:true}).click();
  for (const name of ["Isolation Forest","Z-Score","2.0×IQR"]) {
    await page.getByRole("button", {name, exact:true}).click();
    await expect(page.locator(".workspace .js-plotly-plot")).toHaveCount(2);
  }
  await page.getByText("Multi-step agent", {exact:true}).click();
  await expect(page.getByText("Run agent", {exact:true})).toBeVisible();
});

test("narrow screen and model settings", async ({page}) => {
  await page.setViewportSize({width:390, height:844});
  for (const name of ["Overview","Explore","Monitoring","Ask data","Data quality","Model settings"]) {
    await page.getByLabel("Toggle navigation").click();
    await page.locator("nav").getByText(name, {exact:true}).click();
    await page.waitForTimeout(400);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), name).toBeLessThanOrEqual(390);
  }
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
});

test("failed AI questions can be edited without exporting partial results", async ({page}) => {
  await page.getByText("Model settings", {exact:true}).click();
  await page.getByLabel("Provider", {exact:true}).selectOption("ollama");
  await page.getByRole("button", {name:"Save", exact:true}).click();
  await page.route("**/api/assistant/query", route => route.fulfill({json:{
    ...route.request().postDataJSON(), success:false, retried:true,
    error_message:"The model response was truncated.", result_rows:[{sales:12}]
  }}));
  await page.getByText("Ask AI", {exact:true}).click();
  await expect(page.locator(".starter-item")).toHaveCount(4);
  await page.getByRole("button", {name:"Multi-step agent"}).click();
  await page.getByLabel("Analytics question").fill("Show profit by region");
  await page.getByText("Run query", {exact:true}).click();
  await expect(page.getByRole("alert")).toContainText("truncated");
  await expect(page.getByText("Auto-corrected on retry")).toHaveCount(0);
  await expect(page.getByText("Export PDF")).toHaveCount(0);
  await page.setViewportSize({width:390, height:844});
  await page.getByText("Edit question").click();
  await expect(page.getByLabel("Analytics question")).toHaveValue("Show profit by region");
  await expect(page.getByLabel("Analytics question")).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
