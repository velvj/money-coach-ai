/** PRD SR4: `SUPPORT_EMAIL` from the project's .env, put into the build by vite.config.ts. */
export function SupportLine({ email = import.meta.env.VITE_SUPPORT_EMAIL }: { email?: string }) {
  return (
    <p className="text-sm text-navy-muted">
      {email ? (
        <>
          Need help? Email{' '}
          <a href={`mailto:${email}`} className="rounded font-semibold text-navy underline">
            {email}
          </a>
          .
        </>
      ) : (
        'Ask the person who runs this app.'
      )}
    </p>
  )
}
