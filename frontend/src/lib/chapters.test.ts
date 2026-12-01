import { afterEach, describe, expect, it } from 'vitest';
import { setUiLanguage } from '#lib/i18n/index.ts';
import { chapterLabel, chapterNumber } from './chapters.ts';

afterEach(() => setUiLanguage('fr'));

describe('the name of a chapter', () => {
  // req: EF-BIB-005
  it('tells a title made of the series and a code of the file as « Chapitre N », the number in French', () => {
    expect(chapterLabel('Cartographe du Vent c004.5', '4.5', 'Cartographe du Vent')).toBe('Chapitre 4,5');
    expect(chapterLabel('Cartographe du Vent c001', '1', 'Cartographe du Vent')).toBe('Chapitre 1');
    expect(chapterLabel('cartographe_du_vent ch.12', '12', 'Cartographe du Vent')).toBe('Chapitre 12');
    // the series unknown to the screen: the number of the unit vouches for it
    expect(chapterLabel('Cartographe du Vent c004.5', '4.5')).toBe('Chapitre 4,5');
    // the home screen knows the series, not the number
    expect(chapterLabel('Cartographe du Vent c004.5', null, 'Cartographe du Vent')).toBe('Chapitre 4,5');
    expect(chapterLabel('c004.5', null)).toBe('Chapitre 4,5');
    expect(chapterLabel('012', '12')).toBe('Chapitre 12');
    expect(chapterLabel('Cartographe du Vent #7', '7', 'Cartographe du Vent')).toBe('Chapitre 7');
    expect(chapterLabel(null, '3')).toBe('Chapitre 3');
  });

  // req: EF-BIB-005
  it('keeps a real title, and a code that does not match the number of the chapter', () => {
    expect(chapterLabel('Chapitre 3 : Le phare', '3', 'Série')).toBe('Chapitre 3 : Le phare');
    expect(chapterLabel('Le départ', '1', 'Série')).toBe('Le départ');
    expect(chapterLabel('Cartographe du Vent Extra', null, 'Cartographe du Vent')).toBe('Cartographe du Vent Extra');
    expect(chapterLabel('Cartographe du Vent c004.5', '5', 'Cartographe du Vent')).toBe('Cartographe du Vent c004.5');
    expect(chapterLabel('Autre série c2', null, 'Cartographe du Vent')).toBe('Autre série c2');
    expect(chapterLabel('Tome 2', '2', 'Série')).toBe('Tome 2');
  });

  // req: EF-BIB-005, ENF-I18N-001
  it('writes the number as the language does', () => {
    expect(chapterNumber('4.5')).toBe('4,5');
    expect(chapterNumber('007')).toBe('7');
    expect(chapterNumber('1a')).toBe('1a');
    expect(chapterNumber(null)).toBe('');
    setUiLanguage('en');
    expect(chapterNumber('4.5')).toBe('4.5');
    expect(chapterLabel('Cartographe du Vent c004.5', '4.5', 'Cartographe du Vent')).toBe('Chapter 4.5');
  });
});
