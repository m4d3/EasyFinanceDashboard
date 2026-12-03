import { afterEach, describe, expect, it } from "vitest"
import { call } from "./api"
import { setLanguageSetting } from "./language"
import { messageText } from "./messages"

afterEach(() => setLanguageSetting("en"))

// What the API sends for a category name that is already taken (backend/app/messages.py).
const taken = { detail: "A category named 'Rent' already exists. Choose another name.", code: "category_name_taken", params: { name: "Rent" } }
const failed = (body: unknown, status: number) => call(Promise.resolve({ error: body, response: new Response(null, { status }) }))

describe("an API message code", () => {
  it("reads in English and in German, params filled in", () => {
    expect(messageText(taken.code, taken.params, taken.detail)).toBe("A category named 'Rent' already exists. Choose another name.")
    setLanguageSetting("de")
    expect(messageText(taken.code, taken.params, taken.detail)).toBe("Eine Kategorie namens 'Rent' gibt es bereits. Wählen Sie einen anderen Namen.")
  })

  it("translates the data-folder notice of the app info", () => {
    // What /api/info sends beside `data_folder_problem` when the saved folder is gone.
    const notice = { code: "data_folder_unavailable", params: { folder: "E:\\Finance" }, detail: "English fallback" }
    setLanguageSetting("de")
    const german = messageText(notice.code, notice.params, notice.detail)
    expect(german).toContain("E:\\Finance")
    expect(german).toContain("Datenordner")
    expect(german).not.toBe(notice.detail)
  })

  it("names the fields of an invalid request in the German sentence", () => {
    setLanguageSetting("de")
    expect(messageText("request_invalid", { fields: "name, color" }, "x")).toBe(
      "Die Anfrage war ungültig (name, color). Prüfen Sie die Werte und versuchen Sie es erneut.")
  })

  it("falls back to the English detail for a code this UI does not know", () => {
    setLanguageSetting("de")
    expect(messageText("added_by_a_newer_backend", {}, "Something new went wrong.")).toBe("Something new went wrong.")
    expect(messageText(undefined, undefined, "No code at all.")).toBe("No code at all.")
  })

  it("is what a failed request throws, in the current language", async () => {
    setLanguageSetting("de")
    await expect(failed(taken, 409)).rejects.toThrow("Eine Kategorie namens 'Rent' gibt es bereits.")
    await expect(failed({ ...taken, code: "added_by_a_newer_backend" }, 409)).rejects.toThrow(taken.detail)
  })
})
