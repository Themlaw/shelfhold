// The calls of the sources and readers screens, kept in one place: each throws the problem the
// server answered (so the screens triage it the same way) and sends the CSRF header.
import { client } from '#lib/api/client.gen.ts';
import { csrfToken } from '#lib/passkeys.ts';
import type { CatalogueRow, SettingsOut, SourceRow } from './sources.ts';
import type { TargetRow } from './readers.ts';

type Verb = 'get' | 'post' | 'put' | 'patch' | 'delete';

async function send<T>(verb: Verb, url: string, body?: unknown): Promise<T> {
  const { data, error } = await (client[verb] as (o: unknown) => Promise<{ data?: unknown; error?: unknown }>)({
    url,
    ...(verb === 'get' ? {} : { headers: { 'X-CSRF-Token': csrfToken() } }),
    ...(body === undefined ? {} : { body }),
    throwOnError: false
  });
  if (error) throw error;
  return data as T;
}

const enc = encodeURIComponent;

export const listSources = () => send<{ items: SourceRow[] }>('get', '/api/v1/sources');
export const readSettings = (key: string) => send<SettingsOut>('get', `/api/v1/sources/${enc(key)}/settings`);
export const patchSettings = (key: string, values: Record<string, unknown>) =>
  send<SettingsOut>('patch', `/api/v1/sources/${enc(key)}/settings`, { values });
export const putSecret = (key: string, name: string, value: string) =>
  send<unknown>('put', `/api/v1/sources/${enc(key)}/secrets/${enc(name)}`, { value });
export const deleteSecret = (key: string, name: string) =>
  send<unknown>('delete', `/api/v1/sources/${enc(key)}/secrets/${enc(name)}`);
export const putCookies = (key: string, cookies: Record<string, string>) =>
  send<unknown>('put', `/api/v1/sources/${enc(key)}/cookies`, { cookies });
export const recheckSuwayomi = () => send<unknown>('post', '/api/v1/sources/suwayomi/recheck');
export const reconnectSuwayomi = () => send<unknown>('post', '/api/v1/sources/suwayomi/reconnect');
export const confirmRoles = () => send<{ confirmed: boolean }>('post', '/api/v1/sources/suwayomi/confirm-roles');
/** Switch a free library or the OPDS catalogue on or off (a reserved action: a fresh password). */
export const switchSource = (key: string, active: boolean) =>
  send<{ key: string; active: boolean }>('put', `/api/v1/sources/${enc(key)}/active`, { active });
export interface CatalogueBody {
  label: string | null;
  base_url: string;
  auth: 'none' | 'basic' | 'api_key_header' | 'api_key_query' | 'api_key_path';
  username: string | null;
}
/** The OPDS catalogues of the instance (a secret is only said to be set, never returned). */
export const listCatalogues = () => send<{ items: CatalogueRow[] }>('get', '/api/v1/sources/opds/catalogues');
export const addCatalogue = (body: CatalogueBody) => send<CatalogueRow>('post', '/api/v1/sources/opds/catalogues', body);
export const editCatalogue = (key: string, body: CatalogueBody) =>
  send<CatalogueRow>('patch', `/api/v1/sources/opds/catalogues/${enc(key)}`, body);
/** Deleting a catalogue takes its secret with it: a reserved action (a fresh password). */
export const deleteCatalogue = (key: string) => send<unknown>('delete', `/api/v1/sources/opds/catalogues/${enc(key)}`);
export const searchSource = (key: string, q = '') =>
  send<{ items: unknown[]; next: string | null }>('get', `/api/v1/sources/${enc(key)}/search?q=${enc(q)}`);
export const markFamily = (sourceKeys: string[]) =>
  send<{ family: string[] }>('put', '/api/v1/setup/sources/family', { source_keys: sourceKeys });

export const listTargets = () => send<{ items: TargetRow[] }>('get', '/api/v1/targets');
export const addFolderTarget = (kind: 'cwa' | 'kobo' | 'native-folder', name: string, pathMap: unknown[]) =>
  send<{ id: string }>('post', `/api/v1/targets/${kind}`, { name, path_map: pathMap });
export const addKomga = (name: string, url: string, apiKey: string) =>
  send<{ id: string }>('post', '/api/v1/targets/komga', { name, url, api_key: apiKey });
/** What a look at a reader found, with nothing stored (L91): its version, and the account the
 * credential opens (null when the server does not say). */
export interface ConnectionSeen {
  version: string | null;
  account: string | null;
}
/** « Tester la connexion » with a pasted key, or with an account and its password. */
export const testKavita = (body: { url: string; api_key: string } | { url: string; username: string; password: string }) =>
  send<ConnectionSeen>('post', '/api/v1/targets/kavita/test', body);
/** The same look at a Komga: the key is shown once, nothing is stored. */
export const testKomga = (url: string, apiKey: string) =>
  send<ConnectionSeen>('post', '/api/v1/targets/komga/test', { url, api_key: apiKey });

export const recheckTarget = (id: string) =>
  send<{ cleared: string[]; denied: string[] }>('post', `/api/v1/targets/${enc(id)}/recheck`);
export const reconnectTarget = (id: string) => send<unknown>('post', `/api/v1/targets/${enc(id)}/reconnect`);
export const rotateKey = (id: string, body: { password: string } | { api_key: string }) =>
  send<unknown>('post', `/api/v1/targets/${enc(id)}/rotate-key`, body);
export const setSyncProgress = (destinationId: string, enabled: boolean) =>
  send<unknown>('post', `/api/v1/destinations/${enc(destinationId)}/sync-progress`, { enabled });
