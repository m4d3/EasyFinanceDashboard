import type { MessageCode } from "@/api/generated"

/**
 * The text of every message code the API sends with an error or a skipped import line, keyed
 * "messages.<code>"; the English wording follows backend/app/messages.py. Typed against the generated
 * MessageCode, so tsc fails when the backend adds a code that has no text here. Each {name} is a
 * param of that code; a reason from the operating system stays in the language it came in.
 */
export const messages = {
  "messages.session_missing": "Open the app from its own window, or use the link printed in the terminal.",
  "messages.host_refused": "This app only answers on its own loopback address.",
  "messages.origin_refused": "Requests from other web pages are refused.",
  "messages.request_invalid": "The request was not valid ({fields}). Check the values and try again.",
  "messages.request_failed": "The request failed ({status}). Reload the page and try again.",
  "messages.upload_unreadable": "The file could not be transferred. Choose it again.",
  "messages.file_empty": "The file is empty. Choose a CSV export that contains transactions.",
  "messages.header_missing": "No transaction header found. Export the account statement as CSV from online banking; the file needs at least a booking date and an amount column.",
  "messages.no_booked_transactions": "The file contains no booked transactions. Export a time range that has transactions.",
  "messages.only_pending_transactions": "The file contains no booked transactions. It holds {pending} pending bookings; import it again once the bank has booked them.",
  "messages.amount_unreadable": "Cannot read the amount '{text}'. Expected a number such as -12,34.",
  "messages.date_unreadable": "Cannot read the date '{text}'. Expected a date such as 31.12.2025.",
  "messages.currency_unknown": "Unknown currency '{currency}'. Use a three-letter code such as EUR.",
  "messages.mapping_incomplete": "Assign a column to the booking date and to the amount, or to both debit and credit.",
  "messages.mapping_stale": "The file has no column '{column}', which the column assignment uses. Assign the columns again.",
  "messages.xml_doctype_refused": "The file declares a document type (DOCTYPE), which a CAMT.053 statement never does, so it was not read. Export the statement again as CAMT.053 or CSV from online banking.",
  "messages.xml_not_camt053": "This XML file is not a CAMT.053 bank statement. Export the account statement as CAMT.053 or CSV from online banking.",
  "messages.xml_damaged": "The XML file is damaged or cut off at line {line}. Export the statement again from online banking.",
  "messages.import_not_found": "Import {import_id} does not exist.",
  "messages.account_not_found": "This account does not exist any more. Reload the page.",
  "messages.bookings_not_found": "None of the selected bookings exist any more. Reload the page and select again.",
  "messages.bookings_partly_missing": "{missing} of the selected bookings do not exist any more, so nothing was exported. Reload the page and select again.",
  "messages.category_not_found": "Category {category_id} does not exist. Reload the page to see current categories.",
  "messages.rule_not_found": "Rule {rule_id} does not exist. Reload the page to see current rules.",
  "messages.recurring_not_found": "This recurring payment is no longer detected. Reload the page.",
  "messages.category_name_taken": "A category named '{name}' already exists. Choose another name.",
  "messages.tag_empty": "A tag needs at least one visible character.",
  "messages.regex_invalid": "The pattern is not a valid regular expression: {reason}.",
  "messages.regex_too_slow": "This regular expression needs more than {seconds} s to check your bookings, so it would hold up the app. Simplify it: avoid a repeat inside a repeat such as (a+)+ or (a|aa)+, or use 'contains' or 'starts with' instead.",
  "messages.split_sum_mismatch": "The parts add up to {parts} {currency}, but the booking is {amount} {currency}. Change the parts so they add up to the booking exactly; the split was not changed.",
  "messages.folder_fixed_by_environment": "The environment variable {variable} sets the data folder. Remove it and restart the app to choose a folder here.",
  "messages.data_folder_unavailable": "The data folder {folder} or its database could not be opened, so the app started with the folder below. Connect the drive that holds it and restart the app, or choose a folder with Change folder.",
  "messages.folder_not_absolute": "Enter the full path of a folder, starting with its drive, for example D:\\Finance.",
  "messages.folder_in_program": "This folder belongs to the running program and is deleted when it closes. Choose a folder in your user folder or on another drive.",
  "messages.folder_unchanged": "The database is already in this folder. Choose another one.",
  "messages.folder_not_writable": "This app cannot create or write to {folder}. Choose a folder in your user folder or on a drive you can write to.",
  "messages.folder_has_database": "{folder} already holds a database, and moving would overwrite it. Choose another folder, or use the database in that folder.",
  "messages.folder_has_no_database": "{folder} holds no database to use. Move your database there instead.",
  "messages.database_not_dashboard": "{path} is not a Finance Dashboard database. Choose the folder that holds the {name} this app created, or move your database there instead.",
  "messages.database_move_failed": "The database could not be moved ({reason}). The app keeps using {path}. Choose another folder.",
  "messages.database_open_failed": "The database could not be opened ({reason}). The app keeps using {path}. Choose another folder.",
} satisfies Record<`messages.${MessageCode}`, string>
