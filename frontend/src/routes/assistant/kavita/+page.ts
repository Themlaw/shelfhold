// This screen of the old first-run wizard moved: the address still opens, and leads to where its
// content lives now (the getting-started list, EF-UX-001).
import { redirect } from '@sveltejs/kit';

export const load = () => redirect(307, '/reglages/destinations/ajouter?kind=kavita');
