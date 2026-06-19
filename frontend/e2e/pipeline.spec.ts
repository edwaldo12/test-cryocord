import { expect, test, type Page } from "@playwright/test";

/**
 * Drives the whole CRM → ERPNext pipeline through the UI:
 * lead → contract → sign → ERPNext Sales Invoice → payment.
 *
 * Requires the stack running (backend :8000, frontend :3000, mock-providers :9100).
 * It waits on the real API responses (not list re-render timing) so it is
 * deterministic in headless CI.
 */

const api = (p: Page, method: string, path: RegExp) =>
  p.waitForResponse((r) => method === r.request().method() && path.test(r.url()));

test("lead to paid pipeline through the UI", async ({ page }) => {
  const stamp = `${Date.now()}`.slice(-6);
  const leadName = `E2E Lead ${stamp}`;
  const title = `E2E Package ${stamp}`;

  // 1. Create a lead
  await page.goto("/leads");
  await page.getByPlaceholder("John Tan").fill(leadName);
  await page.getByPlaceholder("john@example.com").fill(`e2e${stamp}@example.com`);
  const [leadRes] = await Promise.all([
    api(page, "POST", /\/leads$/),
    page.getByRole("button", { name: "Create lead" }).click(),
  ]);
  expect((await leadRes.json()).name).toBe(leadName);

  // 2. Create a contract for that lead
  await page.goto("/contracts");
  const option = page.locator("select option", { hasText: leadName });
  await option.waitFor({ state: "attached" });
  await page.locator("select").selectOption((await option.getAttribute("value"))!);
  await page.getByPlaceholder("John Tan").fill(`Customer ${stamp}`);
  await page.getByPlaceholder("Service Package A").fill(title);
  await page.getByPlaceholder("50000").fill("50000");
  await page.getByPlaceholder("MYR").fill("MYR");
  const [contractRes] = await Promise.all([
    api(page, "POST", /\/contracts$/),
    page.getByRole("button", { name: "Create contract" }).click(),
  ]);
  const contractId = (await contractRes.json()).id as number;

  // 3. Open the contract and sign it
  await page.goto(`/contracts/${contractId}`);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await Promise.all([
    api(page, "POST", new RegExp(`/contracts/${contractId}/sign$`)),
    page.getByRole("button", { name: "Sign manually" }).click(),
  ]);

  // 4. The worker creates the ERPNext invoice; its id is stored back on the CRM.
  await expect(async () => {
    await page.goto(`/contracts/${contractId}`);
    await expect(page.getByText(/ACC-SINV-\d{4}-\d{5}/)).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 30_000 });

  // 5. Collect payment (mock gateway → webhook → PAID)
  await page.getByRole("button", { name: "Create payment" }).click();
  await expect(async () => {
    await page.goto(`/contracts/${contractId}`);
    await expect(page.getByText("PAID", { exact: true }).first()).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 30_000 });
});
