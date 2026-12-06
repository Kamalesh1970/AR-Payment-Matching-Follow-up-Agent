export function formatINR(paise: number): string {
  const neg = paise < 0
  const rupees = Math.round(Math.abs(paise) / 100)
  return `${neg ? '-' : ''}₹${rupees.toLocaleString('en-IN')}`
}

export function formatPct(ratio: number): string {
  return `${Math.round(ratio * 100)}%`
}

