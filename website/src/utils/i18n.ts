import ptContent from '../content/pt.json';
import enContent from '../content/en.json';

export type Lang = 'pt' | 'en';
export type Content = typeof ptContent;

const contents: Record<Lang, Content> = {
  pt: ptContent,
  en: enContent,
};

export function getContent(lang: Lang): Content {
  return contents[lang] || enContent;
}

export function getLangFromPath(pathname: string): Lang {
  if (pathname.startsWith('/pt/') || pathname === '/pt') return 'pt';
  return 'en';
}

export function getLocalizedPath(pathname: string, targetLang: Lang): string {
  const currentLang = getLangFromPath(pathname);
  const pathWithoutLang = pathname.replace(/^\/(pt|en)/, '') || '/';

  if (targetLang === 'pt') {
    return `/pt${pathWithoutLang === '/' ? '' : pathWithoutLang}`;
  }

  return pathWithoutLang === '/' ? '/' : pathWithoutLang;
}