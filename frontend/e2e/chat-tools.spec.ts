import { expect, test } from "@playwright/test"

test("shows a live web-search tool call and its final answer", async ({
  page,
}) => {
  await page.goto("/fr/chat")
  await page.getByLabel("Message à 9anounji").fill("Find current Tunisia news")
  await page.getByLabel("Envoyer").click()

  await expect(page.getByText("Recherche sur le web")).toBeVisible()
  await expect(page.getByText("En cours", { exact: true })).toBeVisible()
  await expect(page.getByText("Terminé", { exact: true })).toBeVisible()
  await expect(
    page.getByText("Here is the latest verified result.")
  ).toBeVisible()
})

test("keeps a conversation at its own URL across reloads, then deletes it", async ({
  page,
}) => {
  await page.goto("/fr/chat")
  await page.getByLabel("Message à 9anounji").fill("Droit du travail")
  await page.getByLabel("Envoyer").click()
  await expect(page.getByText("Here is the latest verified result.")).toBeVisible()
  await expect(page).toHaveURL(/\/fr\/chat\/[\w-]{36}$/)
  const url = page.url()

  const up = page.getByRole("button", { name: "Réponse utile" })
  await up.click()
  await expect(up).toHaveAttribute("aria-pressed", "true")

  await page.reload()
  await expect(page.getByText("Droit du travail").first()).toBeVisible()
  await expect(page.getByText("Here is the latest verified result.")).toBeVisible()
  const row = page.locator(".history-panel .session-row", { hasText: "Droit du travail" })
  await expect(row).toBeVisible()

  page.once("dialog", (dialog) => dialog.accept())
  await row.getByRole("button", { name: /^Supprimer/ }).click()
  await expect(page).toHaveURL(/\/fr\/chat$/)
  // Other tests' conversations share the mock index; only this one must go.
  await expect(row).toHaveCount(0)

  await page.goto(url)
  await expect(page.getByText("Quelle est votre question ?")).toBeVisible()
})

test("regenerates without duplicating the turn and keeps history on the server", async ({
  page,
}) => {
  await page.goto("/fr/chat")
  await page.getByLabel("Message à 9anounji").fill("Bail commercial")
  await page.getByLabel("Envoyer").click()
  const reply = page.getByText("Here is the latest verified result.")
  await expect(reply).toBeVisible()

  await page.getByRole("button", { name: "Régénérer" }).click()
  await expect(reply).toBeVisible()
  await page.reload()
  await expect(reply).toBeVisible()
  await expect(page.locator(".chat-thread").getByText("Bail commercial")).toHaveCount(1)

  // The sidebar comes from the backend index, not this browser's cache.
  await page.evaluate(() => localStorage.clear())
  await page.reload()
  const row = page.locator(".history-panel .session-row", { hasText: "Bail commercial" })
  await expect(row).toBeVisible()
  await row.getByRole("button", { name: /^Renommer/ }).click()
  await page.getByLabel("Nom de la discussion").fill("Mon bail")
  await page.getByLabel("Enregistrer").click()
  await expect(page.locator(".history-panel .session-row", { hasText: "Mon bail" })).toBeVisible()

  await page.evaluate(() => localStorage.clear())
  await page.reload()
  await expect(page.locator(".history-panel .session-row", { hasText: "Mon bail" })).toBeVisible()
})

test("a new discussion does not continue the previous one", async ({ page }) => {
  const answer = page.getByText("Here is the latest verified result.")
  const send = async (text: string) => {
    await page.getByLabel("Message à 9anounji").fill(text)
    await page.getByLabel("Envoyer").click()
    await expect(answer).toHaveCount(1)
    await expect(page).toHaveURL(/\/chat\/[\w-]{36}$/)
    return page.url()
  }
  await page.goto("/fr/chat")
  const first = await send("Première question")
  await page.getByRole("link", { name: "Nouvelle discussion" }).first().click()
  await expect(page).toHaveURL(/\/fr\/chat$/)
  await expect(answer).toHaveCount(0)
  expect(await send("Deuxième question")).not.toBe(first)
})
