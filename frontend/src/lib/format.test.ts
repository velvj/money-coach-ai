import { describe, expect, it } from 'vitest'

import { formatDate, formatINR } from './format'

describe('formatINR', () => {
  it.each([
    ['0', '₹0'],
    ['420', '₹420'],
    ['420.5', '₹420.50'],
    ['420.00', '₹420'],
    ['1000', '₹1,000'],
    ['120000', '₹1,20,000'],
    ['12345678.9', '₹1,23,45,678.90'],
    [45000, '₹45,000'],
  ])('%s → %s (Indian grouping)', (amount, text) => {
    expect(formatINR(amount)).toBe(text)
  })

  it('writes a true minus before the rupee sign (SR2)', () => {
    expect(formatINR('-600')).toBe('\u2212₹600')
    expect(formatINR(-0.5)).toBe('\u2212₹0.50')
  })

  it('has no minus on zero', () => {
    expect(formatINR(-0)).toBe('₹0')
    expect(formatINR('-0.001')).toBe('₹0')
  })

  it('keeps every paisa of a large amount', () => {
    expect(formatINR('9007199254740993.01')).toBe('₹9,00,71,99,25,47,40,993.01')
  })
})

describe('formatDate (SR1)', () => {
  it('leaves out the current year only', () => {
    expect(formatDate('2026-12-01', 2026)).toBe('1 Dec')
    expect(formatDate('2025-12-01', 2026)).toBe('1 Dec 2025')
  })

  it('refuses anything that is not a calendar date', () => {
    expect(() => formatDate('soon')).toThrow()
    expect(() => formatDate('2026-13-01')).toThrow()
  })
})
