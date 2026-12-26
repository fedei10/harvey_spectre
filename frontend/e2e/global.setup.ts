import { clerk, clerkSetup } from "@clerk/testing/playwright"
import { createClerkClient } from "@clerk/backend"
import { expect, test as setup } from "@playwright/test"
import { randomBytes } from "node:crypto"
import path from "node:path"

setup.describe.configure({ mode: "serial" })

const authFile = path.join(process.cwd(), "playwright/.clerk/user.json")

setup("configure Clerk testing", async () => {
  await clerkSetup()
})

setup("authenticate test user", async ({ page }) => {
  // The dev server compiles each of these pages on first visit.
  setup.setTimeout(120_000)
  const emailAddress =
    process.env.E2E_CLERK_USER_EMAIL ?? "harvey-e2e+clerk_test@example.com"
  const secretKey = process.env.CLERK_SECRET_KEY
  if (!secretKey?.startsWith("sk_test_")) {
    throw new Error("E2E requires a Clerk development secret key.")
  }

  const clerkClient = createClerkClient({ secretKey })
  const existing = await clerkClient.users.getUserList({
    emailAddress: [emailAddress],
    limit: 1,
  })
  const user =
    existing.data[0] ??
    (await clerkClient.users.createUser({
      emailAddress: [emailAddress],
      password: `E2e!${randomBytes(24).toString("base64url")}`,
    }))
  // Every run starts as a new account, so onboarding is exercised too.
  await clerkClient.users.updateUserMetadata(user.id, {
    publicMetadata: { profile: null },
  })

  await page.goto("/login")
  await clerk.signIn({ page, emailAddress })
  await page.goto("/fr/chat?q=Bonjour")
  await expect(page).toHaveURL(/\/fr\/onboarding/, { timeout: 30_000 })
  await expect(page.getByLabel("Master")).toBeHidden()
  await page.getByLabel("Étudiant·e en droit").check()
  await page.getByLabel("Master").check()
  await page.getByLabel("Réviser mes cours").check()
  await page.getByLabel("Trouver des textes et des références").check()
  await page.getByRole("button", { name: "Commencer" }).click()
  await expect(page).toHaveURL(/\/fr\/chat/, { timeout: 30_000 })
  await page.goto("/fr/onboarding")
  await expect(page).toHaveURL(/\/fr\/chat$/)
  await expect(page.getByLabel("Message à 9anounji")).toBeVisible()
  await page.context().storageState({ path: authFile })
})
