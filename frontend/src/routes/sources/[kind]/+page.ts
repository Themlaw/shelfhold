// The free libraries are entries of the OPDS list now, not sources with a sheet of their own.
import { redirect } from '@sveltejs/kit';
import { LIBRARIES } from '#lib/admin/sources.ts';

export const load = ({ params }: { params: { kind?: string } }) => {
  if ((LIBRARIES as readonly string[]).includes(params.kind ?? '')) redirect(307, '/sources/opds');
};
