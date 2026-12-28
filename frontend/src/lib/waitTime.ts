/** "40 minutes", "1 minute", "30 seconds": for the `retry_after` seconds of a 429. */
export function waitTime(seconds: number): string {
  const [count, unit] = seconds < 60 ? [seconds, 'second'] : [Math.ceil(seconds / 60), 'minute']
  return `${count} ${unit}${count === 1 ? '' : 's'}`
}
