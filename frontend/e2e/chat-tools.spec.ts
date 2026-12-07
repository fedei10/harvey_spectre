import { expect, test } from "@playwright/test"

test("shows a live web-search tool call and its final answer", async ({
  page,
}) => {
  await page.goto("/fr/assistant")
  await page.getByLabel("Message à 9anounji").fill("Find current Tunisia news")
  await page.getByLabel("Envoyer").click()

  await expect(page.getByText("Recherche sur le web")).toBeVisible()
  await expect(page.getByText("En cours", { exact: true })).toBeVisible()
  await expect(page.getByText("Terminé", { exact: true })).toBeVisible()
  await expect(
    page.getByText("Here is the latest verified result.")
  ).toBeVisible()
})
