<script lang="ts">
  // What is drawn the moment the page opens, while the shell still asks the server who is
  // signed in and what they may see: a line that says the library is opening, instead of a blank
  // sheet (a reader taps a blank page, or thinks the application is broken). No masthead, no name
  // and no logo: a visitor who is not signed in sees this screen until the sign-in page of the
  // server, which names nothing either (ENF-PRIV-002). The layout takes it away once it is drawn.
  import { t } from '#lib/i18n/index.ts';
</script>

<main class="boot page">
  <p class="boot__text" role="status">{t('ui.layout.loading')}</p>
</main>

<style>
  .boot {
    padding-block: var(--space-7);
  }
  .boot__text {
    margin: 0;
    font: italic var(--step-1) / 1.4 var(--font-text);
    color: var(--color-muted);
  }
</style>
