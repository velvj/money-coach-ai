import { type ChangeEvent, type FocusEvent, useRef, useState } from 'react'

/** One form field. Its problem shows after the user leaves the field with text in it, or presses submit, and
 *  goes away as soon as it is fixed. `problem` returns the message, or null when the value is fine. */
export function useField(problem: (value: string) => string | null) {
  const ref = useRef<HTMLInputElement>(null)
  const [value, setValue] = useState('')
  const [checked, setChecked] = useState(false)
  const found = problem(value)

  return {
    value,
    focus: () => ref.current?.focus(),
    /** On submit: shows the problem, if any. True = the value is fine. */
    check: () => {
      setChecked(true)
      return found === null
    },
    input: {
      ref,
      value,
      error: checked ? found : null,
      onChange: (event: ChangeEvent<HTMLInputElement>) => {
        setValue(event.target.value)
        if (!event.target.value) setChecked(false)
      },
      onBlur: (event: FocusEvent<HTMLInputElement>) => {
        // Not when a link or the submit button was pressed: the message would push it away under the pointer,
        // and the click would be lost.
        const next = event.relatedTarget as Element | null
        if (value && !next?.matches('a, [type=submit]')) setChecked(true)
      },
    },
  }
}
