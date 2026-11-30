// What the address of the reader says it should open.

/** `/lire/unit/U1?scope=excerpt&from=W1` → what the reader opens; anything else is nothing to open. */
export function parseLocation(pathname: string, search: string): { carrierType: string; carrierId: string; scope: 'excerpt' | null; from: string | null } | null {
  const match = /^\/lire\/([A-Za-z_]{1,32})\/([A-Za-z0-9_-]{1,64})\/?$/.exec(pathname);
  if (!match) return null;
  const params = new URLSearchParams(search);
  return {
    carrierType: match[1]!,
    carrierId: match[2]!,
    scope: params.get('scope') === 'excerpt' ? 'excerpt' : null,
    // the book whose sheet the reader goes back to: an identifier, nothing else is believed
    from: /^[0-9A-Za-z]{26}$/.test(params.get('from') ?? '') ? params.get('from') : null
  };
}
