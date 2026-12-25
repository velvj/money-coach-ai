import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { type ToastOptions, ToastProvider, useToast } from './toast'

let show: (toast: ToastOptions) => void
function Page() {
  show = useToast()
  return <button type="button">Delete</button>
}

beforeEach(() => {
  vi.useFakeTimers()
  render(
    <ToastProvider>
      <Page />
    </ToastProvider>,
  )
})
afterEach(() => vi.useRealTimers())

const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms))

it('is announced and closes after 5 seconds', () => {
  const onClose = vi.fn()
  act(() => show({ kind: 'success', text: 'Saved', onClose }))
  expect(screen.getByRole('status').textContent).toContain('Saved')
  wait(4999)
  expect(screen.queryByText('Saved')).not.toBeNull()
  wait(1)
  expect(screen.queryByText('Saved')).toBeNull()
  expect(onClose.mock.calls).toEqual([['timeout']])
})

it('announces errors at once', () => {
  act(() => show({ kind: 'error', text: 'Could not save. Please try again.' }))
  expect(screen.getByRole('alert').textContent).toContain('Could not save')
})

it('pauses while hovered and then continues with the time that was left', () => {
  act(() => show({ kind: 'info', text: 'Export requested.' }))
  const text = screen.getByText('Export requested.')
  wait(3000)
  fireEvent.pointerEnter(text.closest('.max-w-lg') as Element)
  wait(60_000)
  expect(screen.queryByText('Export requested.')).not.toBeNull()
  fireEvent.pointerLeave(text.closest('.max-w-lg') as Element)
  wait(1999)
  expect(screen.queryByText('Export requested.')).not.toBeNull()
  wait(1)
  expect(screen.queryByText('Export requested.')).toBeNull()
})

it('moves focus to Undo, waits for the user, and gives focus back (BR-C10)', () => {
  const [undo, onClose] = [vi.fn(), vi.fn()]
  const deleteButton = screen.getByText('Delete')
  deleteButton.focus()
  act(() => show({ kind: 'success', text: 'Entry deleted', action: { label: 'Undo', onClick: undo }, onClose }))
  expect(document.activeElement?.textContent).toBe('Undo')
  wait(60_000) // focus pauses the timer
  fireEvent.click(screen.getByText('Undo'))
  expect(undo).toHaveBeenCalledOnce()
  expect(onClose.mock.calls).toEqual([['action']])
  expect(document.activeElement).toBe(deleteButton)
})

it('shows one toast at a time and tells the first one it was replaced', () => {
  const onClose = vi.fn()
  act(() => show({ kind: 'success', text: 'First', onClose }))
  act(() => show({ kind: 'success', text: 'Second' }))
  expect(screen.queryByText('First')).toBeNull()
  expect(screen.queryByText('Second')).not.toBeNull()
  expect(onClose.mock.calls).toEqual([['replaced']])
  wait(5000)
  expect(onClose).toHaveBeenCalledOnce()
})
