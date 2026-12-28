// Money and dates as the PRD writes them (sections 5 and 7.5: SR1, SR2).

const inr = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  trailingZeroDisplay: 'stripIfInteger', // ₹420, but ₹420.50
  signDisplay: 'negative', // no minus on an amount that rounds to zero
})

/** ₹1,20,000 · ₹420.50 · −₹600 (SR2: U+2212, which screen readers say as "minus").
 *  Takes the API's decimal text as it is: turning it into a JS number first could change the paise. */
export function formatINR(amount: string | number): string {
  return inr.format(amount as Intl.StringNumericLiteral).replace('-', '\u2212')
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** SR1: "1 Dec" in the current year, "1 Dec 2025" in any other. Takes a calendar date (`YYYY-MM-DD`, PRD MM3)
 *  and never goes through `Date`, which could move it to the day before in another time zone. */
export function formatDate(date: string, currentYear = new Date().getFullYear()): string {
  const [year, month, day] = date.split('-').map(Number)
  const name = month === undefined ? undefined : MONTHS[month - 1]
  if (!year || !day || !name) throw new Error('Expected a date as YYYY-MM-DD')
  return year === currentYear ? `${day} ${name}` : `${day} ${name} ${year}`
}
