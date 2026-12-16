const whole = new Intl.NumberFormat("en-US")
export function money(cents: number) {
  const digits = Math.abs(cents).toString().padStart(3, "0")
  return (cents < 0 ? "-$" : "$") + whole.format(Number(digits.slice(0, -2))) + "." + digits.slice(-2)
}
export const signed = (cents: number) => (cents > 0 ? "+" : "") + money(cents)

// Parse the two decimal digits as a string so issuance never rounds a float.
export function parseCents(value: string) {
  if (!/^\d+(\.\d{1,2})?$/.test(value)) return null
  const [dollars, fraction = ""] = value.split(".")
  const cents = Number(dollars + fraction.padEnd(2, "0"))
  return Number.isSafeInteger(cents) && cents > 0 ? cents : null
}

const calendar = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
})
export function day(iso: string, offset = 0) {
  const date = new Date(iso)
  date.setUTCDate(date.getUTCDate() + offset)
  return calendar.format(date)
}
export const postedDay = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", { dateStyle: "medium" })
export const posted = (iso: string) =>
  new Date(iso).toLocaleString("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  })
export const title = (text: string) => text[0].toUpperCase() + text.slice(1).replaceAll("_", " ")
