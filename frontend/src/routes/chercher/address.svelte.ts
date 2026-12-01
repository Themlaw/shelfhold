// The address of the page under test, reactive as the router's is: a test changes `url` and the
// screen sees it (the router is not there under jsdom).
export const address = $state<{ url: URL; data: Record<string, unknown> }>({
  // eslint-disable-next-line svelte/prefer-svelte-reactivity -- the URL is replaced as a whole, never mutated
  url: new URL('/chercher', globalThis.location?.origin ?? 'http://localhost'),
  data: {}
});
