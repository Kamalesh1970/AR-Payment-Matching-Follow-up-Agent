const EXPONENTS: Record<string, number> = {
  INR: 2,
  USD: 2,
  EUR: 2,
  GBP: 2,
  SGD: 2,
  AED: 2,
  JPY: 0,
  KWD: 3,
  BHD: 3,
}

export function formatCurrency(minor: number, currency = 'INR'): string {
  const code = currency.toUpperCase()
  const exp = EXPONENTS[code] ?? 2
  const neg = minor < 0
  const major = Math.abs(minor) / Math.pow(10, exp)
  if (code === 'INR') {
    return `${neg ? '-' : ''}₹${Math.round(major).toLocaleString('en-IN')}`
  }
  return `${neg ? '-' : ''}${code} ${major.toLocaleString('en-US', {
    minimumFractionDigits: exp,
    maximumFractionDigits: exp,
  })}`
}

export function formatINR(paise: number): string {
  return formatCurrency(paise, 'INR')
}

export function formatPct(ratio: number): string {
  return `${Math.round(ratio * 100)}%`
}
