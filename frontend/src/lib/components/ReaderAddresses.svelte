<script lang="ts">
  // The two addresses an e-reader is given (EF-UX-004): the catalogue and the progress sync.
  // Every screen that shows them renders this one component, fed by the same setup call, so an
  // address is never written twice with two different values. Addresses only: no key, no token,
  // and an address that is not a web address is shown as the path alone, with no code drawn.
  import type { DeviceTokenSetup } from '#lib/api/types.gen.ts';
  import QrCode from '#lib/components/QrCode.svelte';
  import { t } from '#lib/i18n/index.ts';
  import { webAddress } from '#lib/links.ts';
  import { notify } from '#lib/ui/toast.svelte.ts';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';

  let { setup }: { setup: DeviceTokenSetup } = $props();

  const origin = () => (typeof window === 'undefined' ? '' : window.location.origin);
  const opdsAddress = $derived(webAddress(origin() + setup.opds_path));
  const kosyncAddress = $derived(webAddress(origin() + setup.kosync_path));

  async function copy(url: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(url);
      notify({ title: t('ui.secret.copied', { what: url }) });
    } catch {
      notify({ title: t('ui.secret.copy_failed'), tone: 'warning' });
    }
  }
</script>

{#if !setup.https}
  <Alert
    tone="warning"
    title={setup.plain_http_allowed ? t('deviceTokens.plain_allowed') : t('deviceTokens.plain_refused')}
    live="assertive"
  >
    <p class="plain">{t('devices.plain_http_body')}</p>
  </Alert>
{/if}
<div class="cols">
  <div>
    <dl class="meta-list addresses">
      <dt>{t('devices.opds_address')}</dt>
      <dd class="address">
        <code>{opdsAddress ?? setup.opds_path}</code>
        {#if opdsAddress}
          <Button size="sm" icon="copy" aria-label={`${t('devices.copy_address')} : ${t('devices.opds_address')}`} onclick={() => copy(opdsAddress)}>{t('ui.secret.copy_short')}</Button>
        {/if}
      </dd>
      <dt>{t('devices.kosync_address')}</dt>
      <dd class="address">
        <code>{kosyncAddress ?? setup.kosync_path}</code>
        {#if kosyncAddress}
          <Button size="sm" icon="copy" aria-label={`${t('devices.copy_address')} : ${t('devices.kosync_address')}`} onclick={() => copy(kosyncAddress)}>{t('ui.secret.copy_short')}</Button>
        {/if}
      </dd>
    </dl>
    <p class="hint">{t('devices.addresses_note')}</p>
  </div>
  {#if opdsAddress}
    <figure class="qr">
      <QrCode text={opdsAddress} label={t('deviceTokens.qr_label', { url: opdsAddress })} />
      <figcaption class="hint">{t('deviceTokens.qr_note')}</figcaption>
    </figure>
  {/if}
</div>

<style>
  .plain {
    margin: 0;
  }
  .cols {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-5);
    align-items: start;
    justify-content: space-between;
  }
  .addresses {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-1);
    margin-bottom: var(--space-3);
  }
  .addresses dd {
    margin-bottom: var(--space-3);
  }
  .address {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
  }
  .address code {
    flex: 1 1 14rem;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .qr {
    margin: 0;
    display: grid;
    gap: var(--space-2);
    justify-items: start;
  }
</style>
