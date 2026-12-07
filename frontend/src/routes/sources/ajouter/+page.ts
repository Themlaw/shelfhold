// There is nothing to add on this address any more: the sources are a fixed catalogue of kinds
// (Suwayomi, OPDS), each with its own page. The address still opens and leads to the catalogue.
import { redirect } from '@sveltejs/kit';

export const load = () => redirect(307, '/sources');
