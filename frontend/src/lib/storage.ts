/** The browser-storage key of one remembered setting; every key the app writes shares this prefix. */
export const storageKey = (name: string) => `finance-dashboard.${name}`
