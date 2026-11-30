<script lang="ts">
  // Security of the instance (ia-admin, lot 6): the backup, the keyring and the jurisdiction, each
  // told in words with the next action. The server decides what is allowed; each panel shows the
  // refusal it gets (a role that may not, a stale session) in place.
  import BackupPanel from '#lib/components/BackupPanel.svelte';
  import JurisdictionPanel from '#lib/components/JurisdictionPanel.svelte';
  import KeyringPanel from '#lib/components/KeyringPanel.svelte';
  import { t } from '#lib/i18n/index.ts';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import AdminGate from '#lib/components/AdminGate.svelte';
</script>

<svelte:head>
  <title>{t('security.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('security.title')}
    lede={t('security.lede')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('security.title') }]}
  />
  <AdminGate>
    <BackupPanel />
    <KeyringPanel />
    <JurisdictionPanel />
  </AdminGate>
</main>
