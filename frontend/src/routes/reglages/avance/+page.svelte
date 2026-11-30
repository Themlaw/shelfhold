<script lang="ts">
  // Advanced settings of the instance (ia-admin, lot 6): what a normal use never needs. The
  // modules and the webhooks have their own screens (linked here), then the update check, the
  // task queue and the settings key by key. The longest part, the raw settings, comes last.
  import JobsPanel from '#lib/components/JobsPanel.svelte';
  import RawSettings from '#lib/components/RawSettings.svelte';
  import UpdatePanel from '#lib/components/UpdatePanel.svelte';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import type { IconName } from '#lib/ui/atoms/icons.ts';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import AdminGate from '#lib/components/AdminGate.svelte';

  const LINKS: { href: string; label: MessageKey; help: MessageKey; icon: IconName }[] = [
    { href: '/reglages/modules', label: 'modules.title', help: 'advanced.link.modules', icon: 'plug' },
    { href: '/reglages/webhooks', label: 'webhooks.title', help: 'advanced.link.webhooks', icon: 'send' },
    { href: '/reglages/avance/cles-api', label: 'advanced.link.keys', help: 'advanced.link.keys_help', icon: 'key' },
    { href: '/sante#h-diagnostic', label: 'advanced.link.diagnostic', help: 'advanced.link.diagnostic_help', icon: 'pulse' },
    { href: '/sources', label: 'settings.link.sources', help: 'advanced.link.sources', icon: 'antenna' }
  ];
</script>

<svelte:head>
  <title>{t('advanced.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('advanced.title')}
    lede={t('advanced.lede')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('advanced.title') }]}
  />

  <AdminGate>
    <nav aria-label={t('advanced.links')} class="links">
      <ul>
        {#each LINKS as link (link.href)}
          <li>
            <!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the app is served at the root of its origin -->
            <a href={link.href}><Icon name={link.icon} /><span><strong>{t(link.label)}</strong><small>{t(link.help)}</small></span></a>
          </li>
        {/each}
      </ul>
    </nav>

    <UpdatePanel />
    <JobsPanel />
    <RawSettings />
  </AdminGate>
</main>

<style>
  .links ul {
    list-style: none;
    margin: 0 0 var(--space-6);
    padding: 0;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
    gap: var(--space-3) var(--space-5);
  }
  .links a {
    display: flex;
    gap: var(--space-3);
    align-items: flex-start;
    min-height: 2.75rem;
    padding: var(--space-2) 0;
    color: var(--color-ink);
    text-decoration: none;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .links a:hover strong {
    color: var(--color-accent-text);
    text-decoration: underline;
  }
  .links span {
    display: grid;
  }
  .links small {
    color: var(--color-muted);
  }
</style>
