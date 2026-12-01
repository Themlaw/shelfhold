// The address of the page under test, reactive as the router's is: a test changes `url` and the
// screen sees it (the router is not there under jsdom).
export const address = $state<{ url: URL; data: Record<string, unknown> }>({
  url: new URL('http://shelfhold.test/chercher'),
  data: {}
});
