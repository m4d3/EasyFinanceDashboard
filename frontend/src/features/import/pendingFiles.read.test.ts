import { describe, expect, it } from "vitest"
import type { ImportPreview } from "@/api/generated"
import { loadFiles, type Pending } from "./pendingFiles"

const previewOf = async (item: Pending): Promise<Pending> => ({ ...item, preview: { rows_new: 1 } as ImportPreview })
const good = (name: string) => ({ name, read: async () => "content" })
const bad = (name: string) => ({ name, read: async (): Promise<string> => { throw new Error("locked") } })

describe("loadFiles", () => {
  it("names the unreadable file and still previews the good one", async () => {
    const loaded = await loadFiles([bad("bad.csv"), good("good.csv")], previewOf)
    expect(loaded.map(item => item.name)).toEqual(["bad.csv", "good.csv"])
    expect(loaded[0].error).toContain("bad.csv")
    expect(loaded[0].error).toContain("locked")
    expect(loaded[0].preview).toBeUndefined()
    expect(loaded[1].preview?.rows_new).toBe(1)
    expect(loaded[1].error).toBeUndefined()
  })

  it("settles for a batch of only unreadable files, and a fresh batch afterwards loads", async () => {
    const failed = await loadFiles([bad("bad.csv")], previewOf)
    expect(failed).toHaveLength(1)
    expect(failed.some(item => item.preview)).toBe(false)
    const next = await loadFiles([good("good.csv")], previewOf)
    expect(next[0].preview).toBeDefined()
  })
})
