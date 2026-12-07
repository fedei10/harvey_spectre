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
  if (existing.data.length === 0) {
    await clerkClient.users.createUser({
      emailAddress: [emailAddress],
      password: `E2e!${randomBytes(24).toString("base64url")}`,
    })
  }

  await page.goto("/login")
  await clerk.signIn({ page, emailAddress })
  await page.goto("/fr/assistant")
  await expect(page.getByLabel("Message à 9anounji")).toBeVisible()
  await page.context().storageState({ path: authFile })
})
