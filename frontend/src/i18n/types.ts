/** A message whose noun follows a count: `{ one: "{n} booking", other: "{n} bookings" }`, chosen by Intl.PluralRules. */
export type PluralMessage = { one: string; other: string }
export type Message = string | PluralMessage
/** What every English section file satisfies; its German twin then satisfies the English file's own type. */
export type Section = Record<string, Message>
