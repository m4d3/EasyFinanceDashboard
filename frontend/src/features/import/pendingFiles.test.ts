import { describe, expect, it } from "vitest"
import type { ImportPreview } from "@/api/generated"
import { applyPreview, edit, nextId, type Pending } from "./pendingFiles"

const preview = (rows_new: number) => ({ rows_new }) as ImportPreview
const file = (name: string): Pending => ({ id: nextId(), request: 0, name, content: name })

/** A preview request that resolves when the test says so. */
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(done => { resolve = done })
  return { promise, resolve }
}

describe("preview responses arriving late", () => {
  it("keeps a name typed while the sign preview was loading", () => {
    let list = [file("a.csv")]
    const id = list[0].id
    list = edit(list, id, { invert: true }, true)
    const request = list[0].request
    list = edit(list, id, { accountName: "Visa" }, false)
    list = applyPreview(list, id, request, { preview: preview(3) })
    expect(list[0]).toMatchObject({ accountName: "Visa", invert: true, checking: false, preview: { rows_new: 3 } })
  })

  it("ignores the response of a superseded request, in either arrival order", () => {
    let list = [file("a.csv")]
    const id = list[0].id
    list = edit(list, id, { invert: true }, true)
    const first = list[0].request
    list = edit(list, id, { invert: false }, true)
    const second = list[0].request
    list = applyPreview(list, id, second, { preview: preview(2) })
    list = applyPreview(list, id, first, { preview: preview(99) })
    expect(list[0]).toMatchObject({ invert: false, preview: { rows_new: 2 }, checking: false })
  })

  it("stays checking until the latest request answers, so a stale response cannot unlock the import", () => {
    let list = [file("a.csv")]
    const id = list[0].id
    list = edit(list, id, { invert: true }, true)
    const first = list[0].request
    list = edit(list, id, { invert: false }, true)
    list = applyPreview(list, id, first, { preview: preview(99) })
    expect(list[0].checking).toBe(true)
    expect(list[0].preview).toBeUndefined()
  })

  it("never brings back a cancelled file or overwrites a replacement at the same position", () => {
    const old = file("old.csv")
    const request = edit([old], old.id, { invert: true }, true)[0].request
    expect(applyPreview([], old.id, request, { preview: preview(1) })).toEqual([])
    const replacement = file("new.csv")
    const list = applyPreview([replacement], old.id, request, { preview: preview(1) })
    expect(list).toEqual([replacement])
  })

  it("applies deferred responses resolved out of order to the latest choices only", async () => {
    let list = [file("a.csv")]
    const id = list[0].id
    const answers = [deferred<ImportPreview>(), deferred<ImportPreview>()]
    const pendingResponses: Promise<void>[] = []
    for (const [position, invert] of [true, false].entries()) {
      list = edit(list, id, { invert }, true)
      const request = list[0].request
      pendingResponses.push(answers[position].promise.then(result => { list = applyPreview(list, id, request, { preview: result }) }))
    }
    answers[1].resolve(preview(2))
    answers[0].resolve(preview(99))
    await Promise.all(pendingResponses)
    expect(list[0]).toMatchObject({ invert: false, preview: { rows_new: 2 } })
  })
})
