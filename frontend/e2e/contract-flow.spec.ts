import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

/**
 * Phase 32 end-to-end scenarios, run in order against a real backend:
 *
 *   32.2 register -> logout -> login -> upload synthetic PDF -> extract ->
 *        accept/edit/reject every clause -> confirmed obligations
 *   32.3 convert obligation -> task -> assign owner -> evidence -> done -> audit
 *   32.4 calendar shows the task; manual notification scan creates the alert
 *        (email delivery is verified out-of-band via the console provider)
 *
 * The backend uses `LLM_PROVIDER=mock` (key-free deterministic rules) and a
 * throwaway SQLite database, so this suite is safe to run offline. See
 * `docs/e2e.md` for the local runbook.
 */

const API_URL = "http://127.0.0.1:8010";
const PASSWORD = "E2e-Password-123";
const stamp = Date.now();
const ORG_NAME = `E2E Org ${stamp}`;
const ADMIN_EMAIL = `admin-${stamp}@example.com`;
const MEMBER_EMAIL = `member-${stamp}@example.com`;
const TASK_TITLE = "Send renewal notice to counterparty";
const PDF_FIXTURE = path.join(process.cwd(), "e2e", "fixtures", "synthetic_contract.pdf");

function isoToday(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

async function accessToken(page: Page): Promise<string> {
  const token = await page.evaluate(() => localStorage.getItem("obt.access_token"));
  expect(token, "access token should be stored after login").toBeTruthy();
  return token as string;
}

test("full flow: contract -> verified obligations -> task -> evidence -> alerts", async ({
  page,
}) => {
  let taskUrl = "";

  await test.step("32.2a register, log out, and log back in", async () => {
    await page.goto("/register");
    await page.locator("#org-name").fill(ORG_NAME);
    await page.locator("#email").fill(ADMIN_EMAIL);
    await page.locator("#password").fill(PASSWORD);
    await page.getByTestId("register-submit").click();

    await expect(page).toHaveURL(/\/documents$/);
    await expect(page.getByTestId("disclaimer-banner")).toBeVisible();

    await page.getByTestId("user-menu-button").click();
    await page.getByTestId("logout-button").click();
    await expect(page).toHaveURL(/\/login$/);

    await page.locator("#email").fill(ADMIN_EMAIL);
    await page.locator("#password").fill(PASSWORD);
    await page.getByTestId("login-submit").click();
    await expect(page).toHaveURL(/\/documents$/);
  });

  await test.step("32.2b upload a synthetic PDF and run extraction", async () => {
    await page.getByTestId("toggle-upload").click();
    await page.getByTestId("file-input").setInputFiles(PDF_FIXTURE);

    const row = page.getByTestId("document-row").first();
    await expect(row).toContainText("synthetic_contract.pdf", { timeout: 30_000 });

    await row.locator('button[data-testid^="extract-"]').click();
    await expect(row.locator('[data-testid^="status-"]')).toContainText("completed", {
      timeout: 90_000,
    });

    await row.getByRole("link", { name: "Review" }).click();
    await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+$/);
    await expect(page.getByTestId("review-disclaimer")).toBeVisible();
  });

  await test.step("32.2c accept, edit, and reject every clause", async () => {
    const cards = page.locator('[data-testid^="clause-card-"]');
    await expect(cards.first()).toBeVisible();
    const count = await cards.count();
    expect(count, "mock extraction should surface the synthetic obligations").toBeGreaterThanOrEqual(4);

    const ids = await cards.evaluateAll((elements) =>
      elements.map((element) => element.getAttribute("data-testid")!.replace("clause-card-", "")),
    );
    const [first, second, third, ...rest] = ids;
    expect(first && second && third && rest.length > 0).toBeTruthy();

    await page.getByTestId(`accept-${first}`).click();
    await expect(page.getByTestId(`clause-status-${first}`)).toContainText("Accepted");

    await page.getByTestId(`accept-${second}`).click();
    await expect(page.getByTestId(`clause-status-${second}`)).toContainText("Accepted");

    await page.getByTestId(`edit-${third}`).click();
    await expect(page.getByTestId(`edit-form-${third}`)).toBeVisible();
    await page
      .getByTestId(`edit-form-${third}`)
      .locator("textarea")
      .fill("Edited by E2E: this clause appears to require a certificate of insurance each year.");
    await page.getByTestId(`save-edit-${third}`).click();
    await expect(page.getByTestId(`clause-status-${third}`)).toContainText("Edited & accepted");

    for (const id of rest) {
      await page.getByTestId(`reject-${id}`).click();
      await page.getByTestId(`confirm-reject-button-${id}`).click();
      await expect(page.getByTestId(`clause-status-${id}`)).toContainText("Rejected");
    }

    await expect(page.getByTestId("review-complete-panel")).toBeVisible();
    await expect(page.getByTestId("confirmed-obligations").locator("li")).toHaveCount(3);
    await page.getByTestId("acknowledge-review").click();
    await expect(page.getByTestId("review-acknowledged")).toBeVisible();

    await page.getByRole("link", { name: "Obligations", exact: true }).click();
    await expect(page).toHaveURL(/\/obligations$/);
    await expect(page.getByTestId("obligation-row")).toHaveCount(3);
  });

  await test.step("32.3 create a task, assign an owner, attach evidence, mark done", async () => {
    const token = await accessToken(page);

    // Invite a member through the admin API so the owner picker has a real
    // second person to assign (v1 invite flow: temp password out-of-band).
    const invite = await page.request.post(`${API_URL}/users`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { email: MEMBER_EMAIL, password: PASSWORD },
    });
    expect(invite.ok(), await invite.text()).toBeTruthy();

    const firstRow = page.getByTestId("obligation-row").first();
    await firstRow.locator('button[data-testid^="convert-"]').click();
    await expect(page.getByTestId("convert-dialog")).toBeVisible();

    await page.locator("#task-title").fill(TASK_TITLE);
    await expect(page.locator('#task-owner option', { hasText: MEMBER_EMAIL })).toHaveCount(1);
    await page.locator("#task-owner").selectOption({ label: MEMBER_EMAIL });
    await page.locator("#task-due").fill(isoToday());
    await page.getByTestId("convert-submit").click();

    await expect(page).toHaveURL(/\/tasks\/[0-9a-f-]+$/);
    taskUrl = page.url();
    await expect(page.getByTestId("task-status")).toContainText("Open");
    await expect(page.getByText(MEMBER_EMAIL).first()).toBeVisible();

    await page.getByTestId("evidence-input").setInputFiles({
      name: "completion-proof.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("E2E completion proof: renewal notice sent."),
    });
    await page.getByTestId("evidence-upload").click();
    await expect(page.getByTestId("evidence-list")).toContainText("completion-proof.txt");
  });

  await test.step("32.4 calendar shows the task and the notification scan creates an alert", async () => {
    await page.getByRole("link", { name: "Calendar", exact: true }).click();
    await expect(page).toHaveURL(/\/calendar$/);
    await expect(page.getByTestId("calendar")).toBeVisible();
    await expect(page.locator(".rbc-event", { hasText: TASK_TITLE })).toBeVisible();
    await expect(page.getByTestId("task-digest")).toContainText(TASK_TITLE);

    const token = await accessToken(page);
    const scan = await page.request.post(`${API_URL}/notifications/scan`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(scan.ok(), await scan.text()).toBeTruthy();
    const scanResult = (await scan.json()) as {
      created: number;
      emails_sent: number;
      emails_failed: number;
    };
    expect(scanResult.created).toBeGreaterThanOrEqual(1);
    // Console email provider: dispatch is exercised without a real send.
    expect(scanResult.emails_sent).toBeGreaterThanOrEqual(1);
    expect(scanResult.emails_failed).toBe(0);

    await page.goto("/notifications");
    const notifications = page.getByTestId("notification-row");
    await expect(notifications.first()).toContainText(TASK_TITLE);
    await expect(page.getByTestId("notification-filter-read")).toBeVisible();
  });

  await test.step("32.3b mark the task done and verify the audit trail", async () => {
    await page.goto(taskUrl);
    await page.getByTestId("transition-done").click();
    await expect(page.getByTestId("task-status")).toContainText("Done");

    const audit = page.getByTestId("task-audit");
    await expect(audit).toBeVisible();
    await expect(page.getByTestId("audit-entry").first()).toBeVisible();
    await expect(audit).toContainText("changed status from Open to Done");
    await expect(audit).toContainText("created this task");
    await expect(audit).toContainText("attached evidence");
  });
});
