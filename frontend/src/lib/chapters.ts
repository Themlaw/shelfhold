// How a chapter is named on a screen. A file that says nothing of itself is titled by its name
// (`Cartographe du Vent c004.5.cbz` gives « Cartographe du Vent c004.5 »): a code of the file, not
// a title. Such a title, the series and a chapter mark followed by the number of the chapter, is
// told as « Chapitre 4,5 »; any other title is kept as it is. The number is written the way the
// language writes it (« 4,5 » in French, « 4.5 » in English).
import { formatNumber, t } from '#lib/i18n/index.ts';

const MARKED = /^(?:(.*?)[\s._-]+)?(?:c|ch|chap|chapitre|chapter|#)\.?\s*0*(\d+(?:[.,]\d+)?)$/iu;
const BARE = /^[\s._-]*0*(\d+(?:[.,]\d+)?)$/u;
const fold = (text: string) =>
  text
    .normalize('NFD')
    .replace(/\p{Mn}/gu, '')
    .toLocaleLowerCase()
    .replace(/[\s._-]+/g, ' ')
    .trim();
const same = (a: string, b: string) => Number(a.replace(',', '.')) === Number(b.replace(',', '.'));

/** The number of a chapter as the language writes it: `4.5` -> « 4,5 », `012` -> « 12 »; anything
 * that is not a number (`1a`, `Extra`) is kept. */
export function chapterNumber(number: string | number | null | undefined): string {
  if (number === null || number === undefined) return '';
  const text = String(number).trim();
  if (!/^\d+(?:[.,]\d+)?$/.test(text)) return text;
  return formatNumber(Number(text.replace(',', '.')), { maximumFractionDigits: 3 });
}

/** The name of a chapter: its title, or « Chapitre N » when it has none or when its title is only the
 * series and the number of the chapter. `series` is the name of the series (or of the book), when
 * the screen knows it; `volume` says the unit is a volume (« Tome N »). */
export function chapterLabel(
  title: string | null | undefined,
  number: string | null | undefined,
  series?: string | null,
  volume = false
): string {
  const named = (value: string) => t(volume ? 'chapters.untitled_volume' : 'chapters.untitled', { number: chapterNumber(value) });
  const text = (title ?? '').trim();
  if (!text) return number ? named(number) : '';
  const bare = BARE.exec(text);
  if (bare && (!number || same(bare[1]!, number))) return named(bare[1]!);
  const marked = MARKED.exec(text);
  if (marked) {
    const [, before = '', value = ''] = marked;
    const prefix = fold(before);
    const fits = number ? same(value, number) : true;
    const ofSeries = prefix === '' || (series ? prefix === fold(series) : Boolean(number));
    if (fits && ofSeries) return named(value);
  }
  return text;
}
