import { setLanguageSetting } from "@/lib/language"

// Runs before every test file. Node reads the machine's locale, so without this pin a test asserting
// English text passes on an English machine and fails on a German one. A test about German text, or
// about the "system" setting, sets the language itself.
setLanguageSetting("en")
