<script lang="ts">
  // "Santé" (ENF-OBS-005, EF-INT-025): whether the instance is well, for the administrator alone. The
  // server refuses anyone else (403, shown, never an empty page). It reads and applies nothing: each
  // entry shows its stable code and the command that leaves it. No secret, host or path is in it.
  import { onMount } from 'svelte';
  import { healthPage } from '#lib/api/index.ts';
  import HealthEntry from '#lib/components/HealthEntry.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';
  import { healthSummary, healthSummaryMessage, healthView, type HealthAction, type HealthView } from '#lib/healthPage.ts';
  import { formatDate, formatNumber, t, tOr } from '#lib/i18n/index.ts';
  import { formatBytes } from '#lib/bytes.ts';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import Badge from '#lib/ui/atoms/Badge.svelte';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Progress from '#lib/ui/atoms/Progress.svelte';
  import Skeleton from '#lib/ui/atoms/Skeleton.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';
  import StatBar, { type Stat } from '#lib/ui/organisms/StatBar.svelte';

  let view = $state<HealthView | null>(null);
  let problem = $state<ProblemView | null>(null);

  onMount(async () => {
    const { data, error } = await healthPage();
    if (error !== undefined || data === undefined) {
      problem = problemView(error);
      return;
    }
    view = healthView(data);
  });

  // the one classification of the page, shared with the home panel: ok, attention or urgent
  const summary = $derived(view ? healthSummary(view) : null);

  const figures = $derived.by<Stat[]>(() => {
    if (!view) return [];
    const bad = view.sources.filter((s) => s.state !== 'ok').length;
    const backupBad = view.backup.warnings.length > 0;
    const sourcesTotal = view.sources.length;
    return [
      {
        label: t('health_page.stat_sources'),
        value: t('health_page.stat_sources_value', { ok: sourcesTotal - bad, total: sourcesTotal }),
        note:
          sourcesTotal === 0
            ? t('health_page.stat_sources_none')
            : bad > 0
              ? t('health_page.stat_sources_bad', { count: bad })
              : t('health_page.stat_sources_good'),
        tone: sourcesTotal === 0 ? undefined : bad > 0 ? 'warning' : 'ok'
      },
      {
        label: t('health_page.stat_bare'),
        value: formatNumber(view.irreplaceable.withoutKeptCopy),
        note: t('health_page.stat_bare_note', { count: view.irreplaceable.count }),
        tone: view.irreplaceable.withoutKeptCopy > 0 ? 'warning' : undefined
      },
      {
        label: t('health_page.stat_backup'),
        value: view.backup.lastOkAt
          ? formatDate(new Date(view.backup.lastOkAt), { day: 'numeric', month: 'short' })
          : t('health_page.stat_backup_never'),
        note: view.backup.lastOkAt
          ? t(backupBad ? 'health_page.stat_backup_warn' : 'health_page.stat_backup_good')
          : t('health_page.stat_backup_missing'),
        tone: view.backup.lastOkAt ? (backupBad ? 'warning' : 'ok') : 'warning'
      },
      {
        label: t('health_page.stat_waiting'),
        value: formatNumber(view.stats.waitingStates),
        note: t('health_page.stat_waiting_note')
      }
    ];
  });

  type AttentionItem = {
    say: string;
    href?: string;
    actionLabel?: string;
    code?: string | null;
    action?: HealthAction | null;
  };
  const attentionItems = $derived.by<AttentionItem[]>(() => {
    if (!view) return [];
    const items: AttentionItem[] = [];
    if (view.sources.length === 0) {
      items.push({
        say: t('health_page.say.no_sources'),
        href: '/sources',
        actionLabel: t('health_page.sources_link')
      });
    }
    for (const source of view.sources.filter((s) => s.state !== 'ok')) {
      items.push({
        say: t('health_page.say.source_not_ok', { name: source.pluginId, state: t(`health_page.state.${source.state}`) }),
        code: source.code,
        action: source.action,
        href: '/sources',
        actionLabel: t('health_page.sources_link')
      });
    }
    for (const entry of view.lostOriginals) {
      items.push({ say: t('health_page.say.lost_originals'), code: entry.code, action: entry.action });
    }
    for (const entry of view.backup.warnings) {
      items.push({
        say: tOr(`health_page.say.${entry.code}`, t('health_page.say.backup_warning')),
        code: entry.code,
        action: entry.action
      });
    }
    if (!view.backup.lastOkAt && view.backup.warnings.length === 0) {
      items.push({ say: t('health_page.say.backup_never') });
    }
    for (const entry of view.kavitaAudit) {
      items.push({ say: t('health_page.say.kavita_audit'), code: entry.code, action: entry.action });
    }
    for (const entry of view.unreadableWebhooks) {
      items.push({ say: t('health_page.say.webhooks'), code: entry.code, action: entry.action });
    }
    for (const entry of view.libraryTypeChanges) {
      items.push({ say: t('health_page.say.library_types'), code: entry.code, action: entry.action });
    }
    for (const cache of view.caches.filter((c) => c.over)) {
      items.push({ say: t('health_page.say.cache_over', { kind: t(`health_page.cache_kind_${cache.kind}`) }), code: null });
    }
    if (view.withdrawalPending.count > 0) {
      items.push({
        say: t('health_page.say.withdrawal', { count: view.withdrawalPending.count }),
        code: 'withdrawal_pending',
        action: view.withdrawalPending.action
      });
    }
    if (view.jurisdiction && !view.jurisdiction.confirmed) {
      items.push({
        say: t('health_page.say.jurisdiction', { country: view.jurisdiction.country }),
        code: 'rights.jurisdiction_unconfirmed',
        action: view.jurisdiction.action
      });
    }
    return items;
  });
</script>

<svelte:head>
  <title>{t('health_page.title')}</title>
</svelte:head>

<main class="page health">
  <PageHead
    title={t('health_page.title')}
    crumbs={[{ label: t('health_page.crumb'), href: '/reglages' }, { label: t('health_page.title') }]}
    lede={summary ? healthSummaryMessage(summary) : undefined}
  />
  {#if problem}
    <ProblemAlert {problem} kind={refusalOf(problem)} />
  {:else if !view}
    <div aria-busy="true">
      <p class="visually-hidden" role="status">{t('health_page.loading')}</p>
      <Skeleton shape="block" /><Skeleton /><Skeleton short />
    </div>
  {:else}
    <StatBar stats={figures} label={t('health_page.figures')} />
    {#if attentionItems.length > 0}
      <section class="section" aria-labelledby="h-attention">
        <div class="section-head"><h2 id="h-attention">{t('health_page.attention')}</h2></div>
        <div class="attention-list">
          {#each attentionItems as item, i (i)}
            <Alert tone={summary?.level === 'urgent' ? 'danger' : 'warning'} title={item.say}>
              {#snippet actions()}
                {#if item.href && item.actionLabel}
                  <Button href={item.href} variant="ghost" size="sm" iconEnd="right">{item.actionLabel}</Button>
                {/if}
              {/snippet}
              {#if item.code || item.action}
                <details class="tech">
                  <summary>{t('health_page.technical')}</summary>
                  <div class="tech-body">
                    {#if item.code}<code class="tech-code">{item.code}</code>{/if}
                    {#if item.action}
                      <p class="tech-action">
                        {#if item.action.text}{item.action.text}{/if}
                        <span class="tech-command">{t('health_page.run')} <code>{item.action.command}</code></span>
                        {#if item.action.reserved}<Badge tone="warning" icon="lock">{t('health_page.reserved')}</Badge>{/if}
                      </p>
                    {/if}
                  </div>
                </details>
              {/if}
            </Alert>
          {/each}
        </div>
      </section>
    {/if}
    <section class="section" aria-labelledby="h-sources">
      <div class="section-head"><h2 id="h-sources">{t('health_page.sources')}</h2></div>
      <ul class="entries">
        {#each view.sources as source (source.pluginId)}
          <HealthEntry
            label={`${source.pluginId} — ${t(`health_page.state.${source.state}`)}`}
            code={source.code}
            action={source.action}
          />
        {/each}
      </ul>
      <p class="more"><Button href="/sources" variant="ghost" size="sm" iconEnd="right">{t('health_page.sources_link')}</Button></p>
    </section>

    <section class="section" aria-labelledby="h-irreplaceable">
      <div class="section-head"><h2 id="h-irreplaceable">{t('health_page.irreplaceable')}</h2></div>
      <p>
        {t('health_page.irreplaceable_counts', {
          count: view.irreplaceable.count,
          bare: view.irreplaceable.withoutKeptCopy,
          single: view.irreplaceable.singleCopy
        })}
      </p>
      <p>
        {#if view.irreplaceable.backupAgeDays === null}
          {t('health_page.store_backup_none')}
        {:else}
          {t('health_page.store_backup_age', { days: view.irreplaceable.backupAgeDays })}
        {/if}
      </p>
      {#if view.lostOriginals.length > 0}
        <h3 class="sub">{t('health_page.lost_originals')}</h3>
        <ul class="entries">
          {#each view.lostOriginals as entry, i (i)}
            <HealthEntry label={entry.subject ?? ''} code={entry.code} action={entry.action} />
          {/each}
        </ul>
      {/if}
    </section>

    <section class="section" aria-labelledby="h-backup">
      <div class="section-head"><h2 id="h-backup">{t('health_page.backup')}</h2></div>
      <p>
        {view.backup.lastOkAt
          ? t('health_page.backup_last', { at: view.backup.lastOkAt })
          : t('health_page.backup_never')}
      </p>
      <ul class="entries">
        {#each view.backup.warnings as entry (entry.code)}
          <HealthEntry label="" code={entry.code} action={entry.action} />
        {/each}
      </ul>
    </section>

    <section class="section" aria-labelledby="h-kavita">
      <div class="section-head"><h2 id="h-kavita">{t('health_page.kavita_audit')}</h2></div>
      {#if view.kavitaAudit.length === 0}
        <p class="muted">{t('health_page.kavita_audit_none')}</p>
      {:else}
        <ul class="entries">
          {#each view.kavitaAudit as entry, i (i)}
            <HealthEntry label={entry.subject ?? ''} code={entry.code} action={entry.action} />
          {/each}
        </ul>
      {/if}
    </section>

    {#if view.unreadableWebhooks.length > 0}
      <section class="section" aria-labelledby="h-webhooks">
        <div class="section-head"><h2 id="h-webhooks">{t('health_page.unreadable_webhooks')}</h2></div>
        <ul class="entries">
          {#each view.unreadableWebhooks as entry, i (i)}
            <HealthEntry label={entry.subject ?? ''} code={entry.code} action={entry.action} />
          {/each}
        </ul>
      </section>
    {/if}

    <section class="section" aria-labelledby="h-types">
      <div class="section-head"><h2 id="h-types">{t('health_page.library_types')}</h2></div>
      {#if view.libraryTypeChanges.length === 0}
        <p class="muted">{t('health_page.library_types_none')}</p>
      {:else}
        <ul class="entries">
          {#each view.libraryTypeChanges as entry, i (i)}
            <HealthEntry label={entry.subject ?? ''} code={entry.code} action={entry.action} />
          {/each}
        </ul>
      {/if}
    </section>

    {#if view.relay.length > 0}
      <section class="section" aria-labelledby="h-relay">
        <div class="section-head"><h2 id="h-relay">{t('health_page.relay')}</h2></div>
        <ul class="entries">
          {#each view.relay as entry, i (i)}
            <HealthEntry
              label={t(
                entry.code.startsWith('kosync.')
                  ? 'health_page.relay_documents'
                  : entry.code.startsWith('page')
                    ? 'health_page.pages_set_aside'
                    : 'health_page.relay_chapters',
                { count: entry.count, subject: entry.subject ?? '' }
              )}
              code={entry.code}
              action={null}
            />
          {/each}
        </ul>
      </section>
    {/if}

    {#if view.withdrawalPending.count > 0 || (view.jurisdiction && !view.jurisdiction.confirmed)}
      <section class="section" aria-labelledby="h-waits">
        <div class="section-head"><h2 id="h-waits">{t('health_page.waits')}</h2></div>
        <ul class="entries">
          {#if view.withdrawalPending.count > 0}
            <HealthEntry
              label={t('health_page.withdrawal', { count: view.withdrawalPending.count })}
              code="withdrawal_pending"
              action={view.withdrawalPending.action}
            />
          {/if}
          {#if view.jurisdiction && !view.jurisdiction.confirmed}
            <HealthEntry
              label={t('health_page.jurisdiction', { country: view.jurisdiction.country })}
              code="rights.jurisdiction_unconfirmed"
              action={view.jurisdiction.action}
            />
          {/if}
        </ul>
      </section>
    {/if}

    <section class="section" aria-labelledby="h-stats">
      <div class="section-head"><h2 id="h-stats">{t('health_page.stats')}</h2></div>
      <dl class="meta-list num">
        <dt>{t('health_page.stats_waiting')}</dt>
        <dd>{view.stats.waitingStates}</dd>
        <dt>{t('health_page.stats_exported')}</dt>
        <dd>{view.stats.unitsExported}</dd>
        <dt>{t('health_page.stats_arrivals')}</dt>
        <dd>{view.stats.arrivalsPending}</dd>
      </dl>
    </section>

    <section class="section" aria-labelledby="h-caches">
      <div class="section-head"><h2 id="h-caches">{t('health_page.caches')}</h2></div>
      <dl class="caches">
        {#each view.caches as cache (cache.kind)}
          <div class="cache">
            <dt>{t(`health_page.cache_kind_${cache.kind}`)}</dt>
            <dd>
              <span class="num">
                {#if cache.quotaBytes === null}
                  {t('health_page.cache_rows', { entries: cache.entries, quota: cache.quotaEntries ?? 0 })}
                {:else if cache.usedBytes === null}
                  {t('health_page.cache_entries', { entries: cache.entries, quota: formatBytes(cache.quotaBytes) })}
                {:else}
                  {t('health_page.cache_bytes', {
                    entries: cache.entries,
                    used: formatBytes(cache.usedBytes),
                    quota: formatBytes(cache.quotaBytes)
                  })}
                {/if}
              </span>
              <Badge tone={cache.over ? 'danger' : 'success'}>{t(cache.over ? 'health_page.cache_over' : 'health_page.cache_within')}</Badge>
              {#if cache.quotaBytes && cache.usedBytes !== null}
                <Progress
                  value={cache.usedBytes / cache.quotaBytes}
                  label={t(`health_page.cache_kind_${cache.kind}`)}
                  tone={cache.over ? 'danger' : 'accent'}
                />
              {/if}
            </dd>
          </div>
        {/each}
      </dl>
    </section>

    <section class="section" aria-labelledby="h-diagnostic">
      <div class="panel diagnostic">
        <div>
          <h2 id="h-diagnostic">{t('health_page.diagnostic')}</h2>
          <p class="muted">{t('health_page.diagnostic_help')}</p>
        </div>
        <Button href="/api/v1/diagnostic/bundle" download="diagnostic-bundle.zip" icon="download">
          {t('health_page.diagnostic_download')}
        </Button>
      </div>
    </section>
  {/if}
</main>

<style>
  .more {
    margin: var(--space-2) 0 0;
  }
  .sub {
    margin: var(--space-5) 0 var(--space-1);
    font-size: var(--step-1);
  }
  .caches {
    margin: 0;
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  .cache {
    display: grid;
    grid-template-columns: minmax(10rem, 1fr) minmax(0, 2fr);
    gap: var(--space-1) var(--space-4);
    padding: var(--space-3) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .cache dt {
    font-weight: 600;
  }
  .cache dd {
    margin: 0;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
  }
  .cache dd :global(.progress) {
    flex: 1 0 100%;
  }
  .diagnostic {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-4);
  }
  .diagnostic h2 {
    margin: 0 0 var(--space-1);
    font-size: var(--step-2);
  }
  .diagnostic p {
    margin: 0;
    max-width: var(--measure);
    font-size: var(--step-0);
  }
  .attention-list {
    display: grid;
    gap: var(--space-3);
  }
  .tech summary {
    min-height: 2.75rem;
    display: flex;
    align-items: center;
    cursor: pointer;
    font-size: var(--step--1);
    font-weight: 600;
    color: var(--color-muted);
  }
  .tech-body {
    display: grid;
    gap: var(--space-1);
    justify-items: start;
  }
  .tech-code,
  .tech-command code {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
    overflow-wrap: anywhere;
    color: var(--color-muted);
  }
  .tech-action {
    margin: 0;
    color: var(--color-muted);
  }
  .tech-command {
    display: block;
  }
  .tech-command code {
    padding: var(--space-1) var(--space-2);
    background: var(--color-surface-2);
    border-radius: var(--radius-sm);
    color: var(--color-ink);
  }
  .tech-action :global(.badge) {
    max-width: 100%;
    white-space: normal;
  }
  .health .section > p,
  .health .section .muted {
    font-size: var(--step-0);
  }
  .health :global(.stats dt),
  .health :global(.stats__note) {
    font-size: var(--step-0);
  }
  @media (max-width: 40rem) {
    .cache {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
