import type { FormEvent } from 'react'
import { useStore } from 'react-redux'
import { Link } from 'react-router'

import { useLoginMutation } from '../../api/generated/api'
import { getProblem, isProblem } from '../../api/problem'
import { startSession } from '../../api/session'
import shield from '../../assets/3d/shield.webp'
import { SupportLine } from '../../components/SupportLine'
import { ErrorNote } from '../../components/ui/ErrorNote'
import { SubmitButton } from '../../components/ui/SubmitButton'
import { PasswordField, TextField } from '../../components/ui/TextField'
import { useField } from '../../lib/useField'
import { waitTime } from '../../lib/waitTime'
import { AuthLayout, PanelHeading, PanelPicture } from './AuthLayout'
import { emailProblem } from './credentials'

const passwordProblem = (value: string) => (value ? null : 'Enter your password.')

/** S2 Log in (Stitch 24e2b05b; PRD BR-A5, BR-A7, BR-A10). GuestRoute opens the right page once signed in.
 *  "Forgot password?" of the approved page comes with its API in brick 5.3 (F20). */
export function LoginPage() {
  const store = useStore()
  const [login, { isLoading, error }] = useLoginMutation()
  const email = useField(emailProblem)
  const password = useField(passwordProblem)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (isLoading) return
    const emailOk = email.check()
    const passwordOk = password.check()
    if (!emailOk) return email.focus()
    if (!passwordOk) return password.focus()

    const { data } = await login({ loginIn: { email: email.value, password: password.value } })
    if (data) startSession(store, data.access_token)
  }

  return (
    <AuthLayout
      title="Log in"
      heading="Welcome back"
      text="Log in to your private money space."
      panel={
        <>
          <PanelHeading>Your private money space</PanelHeading>
          <PanelPicture src={shield} />
        </>
      }
    >
      <form noValidate onSubmit={submit} className="space-y-5">
        {error ? (
          <ErrorNote>
            <LoginError error={error} />
          </ErrorNote>
        ) : null}
        <TextField
          label="Email"
          name="email"
          type="email"
          autoComplete="email"
          placeholder="name@example.com"
          {...email.input}
        />
        <PasswordField label="Password" name="password" autoComplete="current-password" {...password.input} />
        <div className="pt-2">
          <SubmitButton label="Log in" busyLabel="Logging in…" busy={isLoading} />
        </div>
      </form>
      <p className="mt-5 text-center text-navy-muted">
        New here?{' '}
        <Link
          to="/signup"
          className="inline-flex min-h-11 items-center font-semibold text-navy underline hover:text-navy-hover"
        >
          Create an account
        </Link>
      </p>
    </AuthLayout>
  )
}

function LoginError({ error }: { error: unknown }) {
  if (isProblem(error, 'account-disabled')) {
    return (
      <>
        <p>This account has been disabled.</p>
        <SupportLine />
      </>
    )
  }
  const problem = getProblem(error)
  switch (problem?.status) {
    case 401: // never says which of the two is wrong (BR-A5)
    case 422: // longer than any account's email or password can be
      return 'Email or password is incorrect.'
    case 429:
      return `Too many attempts. Try again in ${waitTime(problem.retry_after ?? 60)}.`
    default:
      return 'We are busy right now. Please try again in a moment.'
  }
}
