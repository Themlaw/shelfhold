// A catalogue of the admin has its list and its form on `/sources/opds`; every other source, the
// free libraries included (Gutenberg needs its mirror), has its own sheet.
import { redirect } from '@sveltejs/kit';
import { isCatalogueKey } from '#lib/admin/sources.ts';

export const load = ({ params }: { params: { kind?: string } }) => {
  if (isCatalogueKey(params.kind ?? '')) redirect(307, '/sources/opds');
};
