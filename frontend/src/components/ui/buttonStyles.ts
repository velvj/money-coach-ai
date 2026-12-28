// One look for <button> and <Link>. 52 px in forms and full pages, 44 px in toolbars and banners.
const base =
  'inline-flex items-center justify-center gap-1.5 rounded-control font-semibold transition-colors ' +
  'disabled:cursor-not-allowed disabled:border-tint-5 disabled:bg-tint-4 disabled:text-navy-muted'

const variants = {
  primary: 'bg-navy text-white hover:bg-navy-hover',
  secondary: 'border-[1.5px] border-navy-muted bg-white text-navy-dark hover:bg-tint-4',
  outline: 'border border-navy bg-white text-navy hover:bg-tint-1',
}

const sizes = { form: 'min-h-[52px] px-7 text-base', compact: 'min-h-11 px-5 text-sm' }

export function buttonStyles(variant: keyof typeof variants = 'primary', size: keyof typeof sizes = 'form'): string {
  return `${base} ${variants[variant]} ${sizes[size]}`
}
