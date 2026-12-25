import type { FormEvent } from 'react'
import { useStore } from 'react-redux'
import { Link } from 'react-router'

import { useSignupMutation } from '../../api/generated/api'
import { getProblem, isProblem } from '../../api/problem'
import { startSession } from '../../api/session'
import wallet from '../../assets/3d/wallet.webp'
import { ErrorNote } from '../../components/ui/ErrorNote'
import { Icon } from '../../components/ui/Icon'
import { SubmitButton } from '../../components/ui/SubmitButton'
import { PasswordField, TextField } from '../../components/ui/TextField'
import { useField } from '../../lib/useField'
import { waitTime } from '../../lib/waitTime'
import { AuthLayout, PanelHeading, PanelPicture } from './AuthLayout'
import { emailProblem, newPasswordProblem, passwordStrength } from './credentials'

const link = 'font-semibold text-navy underline hover:text-navy-hover'

/** S1 Sign up (Stitch 0355c7d3; PRD BR-A1, BR-A5, journey J1). GuestRoute opens the app once signed in. */
export function SignupPage() {
  const store = useStore()
  const [signup, { isLoading, error, originalArgs }] = useSignupMutation()
  const email = useField(emailProblem)
  // The API refused this exact password (BR-A1); the message goes away when the user changes it
  const refused = isProblem(error, 'password-too-common') ? originalArgs?.signupIn.password : undefined
  const password = useField((value) =>
    value === refused ? 'This password is too common. Choose another one.' : newPasswordProblem(value),
  )

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (isLoading) return
    const emailOk = email.check()
    const passwordOk = password.check()
    if (!emailOk) return email.focus()
    if (!passwordOk) return password.focus()

    const result = await signup({ signupIn: { email: email.value, password: password.value } })
    if (result.data) startSession(store, result.data.access_token)
    else if (isProblem(result.error, 'password-too-common')) password.focus()
  }

  return (
    <AuthLayout
      title="Sign up"
      heading="Create your account"
      text="Your own private space to understand your money."
      phoneText="Set up in three short steps"
      panel={<SetupSteps />}
    >
      <form noValidate onSubmit={submit} className="space-y-5">
        {error && refused === undefined ? (
          <ErrorNote>
            <SignupError error={error} />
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
        <PasswordField
          label="Password"
          name="password"
          autoComplete="new-password"
          hint={<StrengthMeter password={password.value} showRule={password.input.error === null} />}
          {...password.input}
        />
        <div className="pt-2">
          <SubmitButton label="Create account" busyLabel="Creating account…" busy={isLoading} />
        </div>
      </form>
      <p className="mt-5 text-center text-navy-muted">
        Already have an account?{' '}
        <Link to="/login" className={`inline-flex min-h-11 items-center ${link}`}>
          Log in
        </Link>
      </p>
    </AuthLayout>
  )
}

function SignupError({ error }: { error: unknown }) {
  if (isProblem(error, 'email-taken')) {
    return (
      <>
        This email already has an account.{' '}
        <Link to="/login" className={link}>
          Log in instead.
        </Link>
      </>
    )
  }
  const problem = getProblem(error)
  if (problem?.status === 429) {
    return `Too many new accounts from this network. Try again in ${waitTime(problem.retry_after ?? 60)}.`
  }
  return 'We are busy right now. Please try again in a moment.'
}

const barColours = ['', 'bg-coral', 'bg-coral', 'bg-navy', 'bg-navy']

/** The rule and the word make room for the error message, which says the same or more. */
function StrengthMeter({ password, showRule }: { password: string; showRule: boolean }) {
  const { level, word } = passwordStrength(password)
  return (
    <>
      <div aria-hidden="true" className="mt-2.5 grid grid-cols-4 gap-1.5">
        {[1, 2, 3, 4].map((bar) => (
          <span key={bar} className={`h-[5px] rounded-full ${bar <= level && (showRule || level === 1) ? barColours[level] : 'bg-tint-5'}`} />
        ))}
      </div>
      {showRule ? (
        <div className="mt-2 flex items-center justify-between gap-3 text-sm text-navy-muted">
          <span className="flex items-center gap-1.5">
            {level >= 2 ? <Icon name="check" size={18} className="text-navy" /> : null}
            Use at least 10 characters
          </span>
          <span role="status" className="font-semibold text-navy-dark">
            {word}
          </span>
        </div>
      ) : null}
    </>
  )
}

const steps = [
  { title: 'Create your account', text: 'Just an email and a password.' },
  { title: 'Choose your currency', text: 'Indian rupee by default.' },
  { title: 'Pick a template', text: 'Salaried professional, Student or Freelancer, or start blank.' },
]

function SetupSteps() {
  return (
    <>
      <PanelHeading>Set up in three short steps</PanelHeading>
      <PanelPicture src={wallet} />
      <ol className="w-full max-w-[384px] space-y-3">
        {steps.map(({ title, text }, index) => (
          <li
            key={title}
            aria-current={index === 0 ? 'step' : undefined}
            className="group flex items-center gap-4 rounded-card border border-white/15 bg-white/5 px-5 py-4 aria-[current=step]:bg-white/15"
          >
            <span className="flex size-9 shrink-0 items-center justify-center rounded-full border border-white/25 bg-navy text-[15px] font-bold group-aria-[current=step]:border-coral group-aria-[current=step]:bg-coral group-aria-[current=step]:text-navy-dark">
              {index + 1}
            </span>
            <div>
              <h3 className="font-heading font-semibold">{title}</h3>
              <p className="text-sm text-white/90">{text}</p>
            </div>
          </li>
        ))}
      </ol>
    </>
  )
}
