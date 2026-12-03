import { setLanguageSetting } from "@/lib/language"

// Runs before every test file. Node reads the machine's locale, so without these pins a test asserting
// English text passes on an English machine and fails on a German one. A test about German text, or
// about the "system" setting, sets the language itself.
//
// The region is pinned too: English keeps the system's region when the system is English, so an en-US
// machine wrote "May 1 – May 14" where every other machine writes "1 May – 14 May" (the public CI runner,
// 2026-12-03). de-DE is the system the app is made for; a test about another system stubs navigator itself.
if (typeof navigator === "undefined") Object.defineProperty(globalThis, "navigator", { value: {}, configurable: true })
Object.defineProperty(navigator, "language", { value: "de-DE", configurable: true })
setLanguageSetting("en")
