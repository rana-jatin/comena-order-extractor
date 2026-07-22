/** Locating a field's `source_quote` inside the original email.
 *
 * This is what turns the model's evidence into provenance the reviewer can
 * see: hovering or focusing a cell highlights the exact span in the email the
 * value was read from, so checking a flagged field stops being a manual hunt
 * through the raw text.
 *
 * Matching is progressively looser, in the same spirit as the server's
 * grounding check (backend/extraction/grounding.py): a model re-typing a span
 * may not reproduce its whitespace or case exactly, and that is formatting
 * noise rather than a failure to find it.
 */

export interface QuoteRange {
  start: number;
  end: number;
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function locateQuote(email: string, quote: string | null | undefined): QuoteRange | null {
  const needle = quote?.trim();
  if (!email || !needle) return null;

  const exact = email.indexOf(needle);
  if (exact !== -1) return { start: exact, end: exact + needle.length };

  const insensitive = email.toLowerCase().indexOf(needle.toLowerCase());
  if (insensitive !== -1) return { start: insensitive, end: insensitive + needle.length };

  // Whitespace-flexible: the quote's words in order, separated by any run of
  // whitespace. Catches a quote that collapsed a line break into a space.
  const words = needle.split(/\s+/).filter(Boolean).map(escapeRegExp);
  if (words.length === 0) return null;

  const match = new RegExp(words.join("\\s+"), "i").exec(email);
  return match ? { start: match.index, end: match.index + match[0].length } : null;
}

export interface EmailSegment {
  text: string;
  highlighted: boolean;
}

/** Splits the email into segments for rendering, with the located quote marked. */
export function segmentEmail(email: string, quote: string | null | undefined): EmailSegment[] {
  const range = locateQuote(email, quote);
  if (!range) return [{ text: email, highlighted: false }];

  return [
    { text: email.slice(0, range.start), highlighted: false },
    { text: email.slice(range.start, range.end), highlighted: true },
    { text: email.slice(range.end), highlighted: false },
  ].filter((segment) => segment.text.length > 0);
}
