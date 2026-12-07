// The free libraries are entries of the OPDS list now, not sources with a sheet of their own.
import { redirect } from '@sveltejs/kit';
import { isCatalogueKey, LIBRARIES } from '#lib/admin/sources.ts';

export const load = ({ params }: { params: { kind?: string } }) => {
  const key = params.kind ?? '';
  if ((LIBRARIES as readonly string[]).includes(key) || isCatalogueKey(key)) redirect(307, '/sources/opds');
};
