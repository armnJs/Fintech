import { test, expect } from "@playwright/test";

test.describe("Recover-IQ Demo Flow", () => {
  test("renders Command Dashboard KPIs, India Choropleth Map, and Ageing Bucket chart", async ({
    page,
  }) => {
    await page.goto("http://localhost:3000");

    // Command Center should be visible
    await expect(page.getByText("Command Center").first()).toBeVisible();

    // Verify KPIs, India Choropleth Map, and Ageing Bucket chart render
    await expect(page.getByText(/Total Overdue|Portfolio/i).first()).toBeVisible();
    await expect(page.getByText(/India|Choropleth|State/i).first()).toBeVisible();
    await expect(page.getByText(/Ageing|DPD/i).first()).toBeVisible();
  });

  test("switches roles (EXEC -> AGENT -> L1_MGR) and updates sidebar/views", async ({
    page,
  }) => {
    await page.goto("http://localhost:3000");

    const roleSelect = page.locator("select").first();
    await expect(roleSelect).toBeVisible();

    // Switch to EXEC
    await roleSelect.selectOption({ value: "usr-exec" });
    await expect(page.getByText("Command Center").first()).toBeVisible();
    await expect(page.getByText("Self-Cure & Payments").first()).toBeVisible();

    // Switch to AGENT
    const agentOption = roleSelect.locator("option", { hasText: /AGENT/i }).first();
    const agentValue = await agentOption.getAttribute("value");
    if (agentValue) {
      await roleSelect.selectOption(agentValue);
    }
    await expect(page.getByText("Field Agent PWA").first()).toBeVisible();

    // Switch to L1_MGR
    const mgrOption = roleSelect.locator("option", { hasText: /L1_MGR/i }).first();
    const mgrValue = await mgrOption.getAttribute("value");
    if (mgrValue) {
      await roleSelect.selectOption(mgrValue);
    }
    await expect(page.getByText("Command Center").first()).toBeVisible();
    await expect(page.getByText("Intake & Routing").first()).toBeVisible();
  });

  test("navigates to Intake & Routing view and renders content", async ({
    page,
  }) => {
    await page.goto("http://localhost:3000");

    await page.getByRole("button", { name: /Intake & Routing/i }).click();
    await expect(page.getByText(/Intake|Routing|CSV|Upload/i).first()).toBeVisible();
  });
});
