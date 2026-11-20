// The value when it parses as an https URL, else null. A link built from
// anything else (javascript:, data:, plain http) must not be rendered.
export function httpsUrl(value: string): string | null {
  try {
    return new URL(value).protocol === "https:" ? value : null;
  } catch {
    return null;
  }
}
