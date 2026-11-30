<script lang="ts">
  // The settings of the instance, key by key (EF-UX-009): a human label and a sentence of help
  // for each, the control that fits the value (a switch, a number, a choice, a list, a text),
  // grouped by what they are about. The server decides everything else: a setting it fixes is
  // greyed with its origin, a secret is not drawn, a value it refuses comes back as a sentence.
  // The expert level stays closed until asked for.
  import { onMount } from 'svelte';
  import { patchConfig, readConfig } from '#lib/api/index.ts';
  import type { ConfigRow } from '#lib/api/types.gen.ts';
  import {
    CHOICES,
    groupOf,
    helpOf,
    kindOf,
    labelOf,
    refusal,
    shownValue,
    type ConfigGroup,
    type ConfigKind
  } from '#lib/adminAdvanced.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { hasMessage, t, tOr, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { isForbidden, needsReauth, problemOf } from '#lib/triage.ts';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import Switch from '#lib/ui/atoms/Switch.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import SettingRow from '#lib/ui/molecules/SettingRow.svelte';
  import SettingsForm from '#lib/ui/organisms/SettingsForm.svelte';

  const GROUPS: readonly ConfigGroup[] = ['instance', 'sources', 'checks', 'paths', 'other'];

  let items = $state<ConfigRow[]>([]);
  let loaded = $state(false);
  let failed = $state(false);
  let refused = $state(false);
  let message = $state('');
  let errors = $state<Record<string, MessageKey>>({});
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });

  const originOf = (row: ConfigRow): string => row.overridden_by ?? row.source;
  const originText = (row: ConfigRow): string => {
    const key = `settings.origin.${originOf(row)}`;
    return t('settings.origin', { origin: hasMessage(key) ? t(key) : originOf(row) });
  };
  const shown = (row: ConfigRow): string => shownValue(kindOf(row), row.value);
  const choiceLabel = (value: string): string => tOr(`settings.value.${value}`, value);

  async function load(): Promise<void> {
    try {
      const { data } = await readConfig({ throwOnError: true });
      items = data.items;
    } catch (error) {
      failed = true;
      refused = isForbidden(error);
    }
    loaded = true;
  }
  onMount(load);

  async function save(row: ConfigRow, kind: ConfigKind, value: string): Promise<void> {
    const wrong = refusal(row.key, kind, value);
    errors = { ...errors };
    if (wrong) {
      errors[row.key] = wrong;
      return;
    }
    delete errors[row.key];
    failed = false;
    message = '';
    try {
      const { data } = await patchConfig({
        headers: headers(),
        body: { values: { [row.key]: value } },
        throwOnError: true
      });
      items = data.items;
      message = t('settings.saved');
    } catch (error) {
      if (needsReauth(error)) {
        retry = () => save(row, kind, value);
        reauthMethods = problemOf(error).reauth_methods ?? ['password'];
        return;
      }
      failed = true;
      message =
        problemOf(error).code === 'config.key_readonly' ? t('settings.locked_refused') : t('settings.refused');
    }
  }

  function afterReauth(): void {
    const again = retry;
    retry = null;
    reauthMethods = null;
    if (again) void again();
  }

  const grouped = $derived.by(() => {
    const byGroup: Record<ConfigGroup, ConfigRow[]> = { instance: [], sources: [], checks: [], paths: [], other: [] };
    for (const row of items) if (row.level !== 'expert') byGroup[groupOf(row.key)].push(row);
    return byGroup;
  });
  const expert = $derived(items.filter((row) => row.level === 'expert'));
</script>

{#snippet field(row: ConfigRow)}
  {@const kind = kindOf(row)}
  <div data-testid="setting-field" data-key={row.key}>
    {#if kind === 'boolean'}
      <SettingRow label={labelOf(row.key)} meta={row.key} help={helpOf(row.key)}>
        {#snippet children(control)}
          <Switch
            {...control}
            label={labelOf(row.key)}
            checked={row.value === true}
            disabled={row.locked}
            onchange={(e: Event) => save(row, kind, String((e.target as HTMLInputElement).checked))}
          />
          {@render notes(row)}
        {/snippet}
      </SettingRow>
    {:else}
      <SettingRow label={labelOf(row.key)} meta={row.key} help={helpOf(row.key)}>
        {#snippet children(control)}
          {#if kind === 'secret'}
            <p class="origin"><Icon name="lock" size="sm" />{t('settings.secret')}</p>
          {:else if kind === 'choice'}
            <Select
              {...control}
              value={shown(row)}
              disabled={row.locked}
              options={(CHOICES[row.key] ?? []).map((value) => ({ value, label: choiceLabel(value) }))}
              onchange={(e: Event) => save(row, kind, (e.target as HTMLSelectElement).value)}
            />
          {:else}
            <Input
              {...control}
              mono={kind !== 'number'}
              type={kind === 'number' ? 'number' : 'text'}
              inputmode={kind === 'number' ? 'decimal' : undefined}
              step={kind === 'number' ? 'any' : undefined}
              value={shown(row)}
              placeholder={kind === 'list' ? t('rawsettings.list_hint') : undefined}
              disabled={row.locked}
              invalid={Boolean(errors[row.key])}
              onchange={(e: Event) => save(row, kind, (e.target as HTMLInputElement).value)}
            />
            {#if errors[row.key]}
              <p class="warn" role="alert"><Icon name="alert" size="sm" />{t(errors[row.key]!)}</p>
            {/if}
          {/if}
          {@render notes(row)}
        {/snippet}
      </SettingRow>
    {/if}
  </div>
{/snippet}

{#snippet notes(row: ConfigRow)}
  {#if row.locked}
    <p class="origin"><Icon name="lock" size="sm" />{originText(row)}</p>
  {/if}
  {#if row.warning}
    <p class="warn"><Icon name="alert" size="sm" />{row.warning}</p>
  {/if}
{/snippet}

<section class="raw" aria-labelledby="raw-title" data-testid="raw-settings">
  <h2 id="raw-title">{t('rawsettings.title')}</h2>
  <p class="lede">{t('rawsettings.lede')}</p>

  {#if message && !refused}
    <Alert tone={failed ? 'danger' : 'success'} title={message} live={failed ? 'assertive' : 'polite'} />
  {/if}

  {#if !loaded}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('settings.loading')}</p>
      <Skeleton /><Skeleton short />
    </div>
  {:else if refused}
    <Alert tone="warning" title={t('settings.admin_only')} />
  {:else if failed && items.length === 0}
    <Alert tone="danger" title={t('settings.error')}>
      {#snippet actions()}<Button icon="refresh" onclick={load}>{t('security.retry')}</Button>{/snippet}
    </Alert>
  {:else if items.length === 0}
    <p class="lede">{t('rawsettings.none')}</p>
  {:else}
    {#each GROUPS as group (group)}
      {#if grouped[group].length > 0}
        <section class="group" data-group={group} aria-labelledby={`group-${group}`}>
          <h3 id={`group-${group}`}>{t(`rawsettings.group.${group}` as MessageKey)}</h3>
          <SettingsForm label={t(`rawsettings.group.${group}` as MessageKey)}>
            {#each grouped[group] as row (row.key)}{@render field(row)}{/each}
          </SettingsForm>
        </section>
      {/if}
    {/each}

    {#if expert.length > 0}
      <details class="expert" data-testid="raw-expert">
        <summary>{t('rawsettings.expert')}</summary>
        <p class="lede">{t('rawsettings.expert_help')}</p>
        <SettingsForm label={t('rawsettings.expert')}>
          {#each expert as row (row.key)}{@render field(row)}{/each}
        </SettingsForm>
      </details>
    {/if}
  {/if}

  {#if reauthMethods}
    <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={() => { retry = null; reauthMethods = null; }} />
  {/if}
</section>

<style>
  .raw {
    display: grid;
    gap: var(--space-4);
    margin-bottom: var(--space-6);
  }
  .raw h2,
  .raw h3 {
    margin: 0;
  }
  .lede {
    color: var(--color-muted);
    margin: 0;
  }
  .expert summary {
    cursor: pointer;
    min-height: 2.75rem;
    display: flex;
    align-items: center;
    font-weight: 600;
  }
  .origin {
    display: flex;
    gap: var(--space-1);
    align-items: flex-start;
    margin: var(--space-1) 0 0;
    font-size: var(--step--1);
    color: var(--color-muted);
    overflow-wrap: anywhere;
  }
  .warn {
    display: flex;
    gap: var(--space-1);
    margin: var(--space-1) 0 0;
    color: var(--color-warn);
    font-size: var(--step--1);
  }
</style>
