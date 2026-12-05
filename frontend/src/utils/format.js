export function formatINR(amount) {
  if (amount === null || amount === undefined || Number.isNaN(Number(amount))) {
    return '₹0'
  }
  const num = Number(amount)
  const neg = num < 0
  const formatted = Math.round(Math.abs(num)).toLocaleString('en-IN')
  return `${neg ? '-' : ''}₹${formatted}`
}

export function getVarianceReason(variance, total) {
  const absVar = Math.abs(variance)
  if (total > 0 && absVar / total >= 0.015 && absVar / total <= 0.025) {
    return 'Possible 2% TDS'
  }
  if (absVar < 1000) {
    return 'Possible bank charge'
  }
  return 'Unexplained variance, review needed'
}

