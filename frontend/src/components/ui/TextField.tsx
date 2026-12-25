import { type ComponentProps, type ReactNode, useId, useState } from 'react'

import { ErrorNote } from './ErrorNote'
import { Icon } from './Icon'

interface TextFieldProps extends Omit<ComponentProps<'input'>, 'id' | 'className'> {
  label: string
  error: string | null
  hint?: ReactNode // under the input; read out together with the field
  end?: ReactNode // inside the input, on the right
}

/** Label, 52 px input, hint and error message: the one form field of the approved pages. */
export function TextField({ label, error, hint, end, ...input }: TextFieldProps) {
  const id = useId()
  const describedBy = [hint ? `${id}-hint` : '', error ? `${id}-error` : ''].join(' ').trim()
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">
        {label}
      </label>
      <div className="relative">
        <input
          {...input}
          id={id}
          aria-invalid={error !== null}
          aria-describedby={describedBy || undefined}
          className={`h-[52px] w-full rounded-control border-[1.5px] border-navy-muted bg-white pl-4 placeholder:text-navy-muted aria-invalid:border-2 aria-invalid:border-coral aria-invalid:bg-coral-bg ${end ? 'pr-14' : 'pr-4'}`}
        />
        {end}
      </div>
      {hint ? <div id={`${id}-hint`}>{hint}</div> : null}
      {error ? (
        <div className="mt-2">
          <ErrorNote id={`${id}-error`}>{error}</ErrorNote>
        </div>
      ) : null}
    </div>
  )
}

/** A text field that hides what is typed until the eye button is pressed. */
export function PasswordField(props: Omit<TextFieldProps, 'type' | 'end'>) {
  const [visible, setVisible] = useState(false)
  return (
    <TextField
      {...props}
      type={visible ? 'text' : 'password'}
      end={
        <button
          type="button"
          aria-label={visible ? 'Hide password' : 'Show password'}
          onClick={() => setVisible(!visible)}
          className="absolute top-1 right-1.5 inline-flex size-11 items-center justify-center rounded-control text-navy-muted hover:text-navy-dark"
        >
          <Icon name={visible ? 'visibility_off' : 'visibility'} size={22} />
        </button>
      }
    />
  )
}
