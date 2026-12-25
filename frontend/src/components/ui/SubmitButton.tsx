import { buttonStyles } from './buttonStyles'

/** While the request runs it shows a spinner. It is not `disabled`, because that would drop the keyboard focus;
 *  the form's submit handler ignores a second press. */
export function SubmitButton({ label, busyLabel, busy }: { label: string; busyLabel: string; busy: boolean }) {
  return (
    <button type="submit" aria-disabled={busy} className={`w-full aria-disabled:cursor-not-allowed ${buttonStyles()}`}>
      {busy ? (
        <span aria-hidden="true" className="size-[18px] animate-spin rounded-full border-[2.5px] border-white/35 border-t-white" />
      ) : null}
      {busy ? busyLabel : label}
    </button>
  )
}
