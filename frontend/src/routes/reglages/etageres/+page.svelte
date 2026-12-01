<script lang="ts">
  // The shelves screen (EF-EXP-002, EF-EXP-005, EF-EXP-030, EF-EXP-037): the naming template of
  // each destination, the naming preview (folded unless the template was changed or the server
  // says names are contested), the rename plan with its warning, and its application.
  import { onDestroy, onMount } from 'svelte';
  import { client } from '#lib/api/client.gen.ts';
  import { listProfiles } from '#lib/api/index.ts';
  import { readerName } from '#lib/admin/readers.ts';
  import { hasMessage, t, type MessageKey } from '#lib/i18n/index.ts';
  import ShelfSettings from '#lib/components/ShelfSettings.svelte';
  import ShelfWithdrawals from '#lib/components/ShelfWithdrawals.svelte';
  import type { ShelfItemOut } from '#lib/api/types.gen.ts';
  import PlanPreview from '#lib/components/PlanPreview.svelte';
  import ShelfBindings, { type Target } from '#lib/components/ShelfBindings.svelte';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { csrfToken } from '#lib/passkeys.ts';
  import { isForbidden, needsReauth, problemOf } from '#lib/triage.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import EmptyState from '#lib/ui/molecules/EmptyState.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import PageHead from '#lib/ui/organisms/PageHead.svelte';

  const FIELDS = ['chapter', 'volume', 'special', 'special_dir', 'segment'] as const;
  type Template = Record<(typeof FIELDS)[number], string>;
  type Destination = {
    id: string;
    shelf_id: string;
    shelf_name: string;
    root_subpath: string;
    flagged_names: number | null; // null: the count failed for this destination
    template: Template;
  };
  type PreviewEntry = { key: string; rel_path: string; status: string };
  type NamingPreview = {
    verified: boolean;
    entries: PreviewEntry[];
    collisions: { kind: string; names: string[] }[];
  };
  type RenamePlan = {
    plan_id: string | null;
    base_version: string;
    steps: { kind: string; src: string; dst: string }[];
    batches: number;
    blocked: { code: string; src: string }[];
    warnings: { code: string; readers: number; exact: boolean; series: string[] }[];
  };
  type Shelf = ShelfItemOut;
  type DestState = {
    template: Template;
    preview: NamingPreview | null;
    previewOpen: boolean;
    asked: number;
    plan: RenamePlan | null;
    planEtag: string | null;
  };

  const DEBOUNCE_MS = 300;

  let shelves = $state<Shelf[]>([]);
  let targets = $state<Target[]>([]);
  let destinations = $state<Destination[]>([]);
  let adminOnly = $state(false);
  let notice = $state<{ text: string; kind: 'status' | 'alert' } | null>(null);
  let states = $state<Record<string, DestState>>({});
  let reauthMethods = $state<string[] | null>(null);
  let retry: (() => Promise<void>) | null = null;
  const timers: Record<string, ReturnType<typeof setTimeout>> = {};

  const headers = () => ({ 'X-CSRF-Token': csrfToken() });
  const say = (text: string, kind: 'status' | 'alert') => (notice = { text, kind });
  const sameTemplate = (a: Template, b: Template) => FIELDS.every((field) => a[field] === b[field]);
  const unplaced = $derived(shelves.filter((s) => !destinations.some((d) => d.shelf_id === s.id)));

  // What a profile sees in Shelfhold: every shelf whose `allowed_profiles` is empty or names it,
  // each book by its own age (a child: by her ceiling). The age ceiling of the shelf is a rule of
  // the export to the reader (the family or the adult library of Kavita), not a rule of the screen.
  // `allowed_profiles` only narrows the CHILDREN: an adult (admin or member) sees every shelf.
  // the age rule of a shelf is the one of the export to a reader: said only when one is connected
  const kavita = $derived(targets.find((target) => target.kind === 'kavita'));
  let profiles = $state<{ id: string; name: string; role: string }[] | null>(null); // null: not read yet
  const childNames = (shelf: Shelf): string[] =>
    (profiles ?? [])
      .filter((p) => p.role === 'child' && (shelf.allowed_profiles ?? []).includes(p.id))
      .map((p) => p.name);
  // The audience of a shelf in the reader: below 18+ the shelf is a family one, anything else an
  // adult one.
  const isFamily = (shelf: Shelf) => shelf.max_age_rating !== null && shelf.max_age_rating < 18;
  const ceilingLabel = (shelf: Shelf): string => {
    const n = shelf.max_age_rating;
    if (n === null) return t('profiles.age_none');
    if (n >= 99) return t('age.x');
    return hasMessage(`age.${n}`) ? t(`age.${n}` as MessageKey) : `${n}+`;
  };

  function statusLabel(status: string, verified: boolean): string {
    if (!verified) return t('shelves.naming.unverified');
    if (status === 'confirmed') return t('shelves.naming.confirmed');
    if (status === 'flagged') return t('shelves.naming.contested');
    return t('shelves.naming.unverified');
  }

  async function load(): Promise<void> {
    const shelvesAnswer = await client.get({ url: '/api/v1/shelves', throwOnError: false });
    const destinationsAnswer = await client.get({ url: '/api/v1/destinations', throwOnError: false });
    const targetsAnswer = await client.get({ url: '/api/v1/targets', throwOnError: false });
    const error = shelvesAnswer.error ?? destinationsAnswer.error ?? targetsAnswer.error;
    if (error) {
      adminOnly = isForbidden(error);
      say(adminOnly ? t('screens.admin_only') : t('shelves.error'), 'alert');
      return;
    }
    shelves = (shelvesAnswer.data as { items: Shelf[] }).items;
    destinations = (destinationsAnswer.data as { items: Destination[] }).items;
    targets = (targetsAnswer.data as { items: Target[] }).items;
    const next: Record<string, DestState> = {};
    for (const d of destinations) {
      next[d.id] = {
        template: { ...d.template },
        preview: null,
        previewOpen: (d.flagged_names ?? 0) > 0,
        asked: 0,
        plan: null,
        planEtag: null
      };
    }
    states = next;
    for (const d of destinations) if ((d.flagged_names ?? 0) > 0) void fetchPreview(d);
    // the names of the profiles: a shelf lists who it is open to; without them the screen still works
    const profilesAnswer = await listProfiles({ throwOnError: false }).catch(() => null);
    profiles = (profilesAnswer?.data?.items ?? []).map((p) => ({ id: p.id, name: p.username, role: p.role }));
  }

  /** The names of the template as it stands in the fields; a late answer never replaces a later one. */
  async function fetchPreview(dest: Destination): Promise<void> {
    const st = states[dest.id];
    if (!st) return;
    const ticket = ++st.asked;
    const { data, error } = await client.post({
      url: '/api/v1/plans/naming-preview',
      headers: headers(),
      body: { shelf_destination_id: dest.id, template: $state.snapshot(st.template) },
      throwOnError: false
    });
    if (ticket !== st.asked) return;
    if (error) {
      say(t('shelves.naming.error'), 'alert');
      return;
    }
    st.preview = data as NamingPreview;
    st.previewOpen = true;
  }

  function onField(dest: Destination, field: keyof Template, value: string): void {
    const st = states[dest.id];
    if (!st) return;
    st.template[field] = value;
    st.plan = null; // a plan was computed for another template
    clearTimeout(timers[dest.id]);
    if (sameTemplate(st.template, dest.template)) return;
    timers[dest.id] = setTimeout(() => void fetchPreview(dest), DEBOUNCE_MS);
  }

  function askAgain(error: unknown, replay: () => Promise<void>): boolean {
    if (!needsReauth(error)) return false;
    retry = replay;
    reauthMethods = problemOf(error).reauth_methods ?? ['password'];
    return true;
  }

  async function rename(dest: Destination): Promise<void> {
    const st = states[dest.id];
    if (!st) return;
    notice = null;
    const { data, error, response } = await client.post({
      url: '/api/v1/plans/renames',
      headers: headers(),
      body: { shelf_destination_id: dest.id, template: $state.snapshot(st.template) },
      throwOnError: false
    });
    if (error) {
      if (!askAgain(error, () => rename(dest))) say(t('shelves.refused'), 'alert');
      return;
    }
    const plan = data as RenamePlan;
    st.plan = plan;
    st.planEtag = response?.headers.get('etag') ?? `"${plan.base_version}"`; // the version the plan was computed on
  }

  async function applyPlan(dest: Destination, confirmProgressLoss: boolean): Promise<void> {
    const st = states[dest.id];
    const planId = st?.plan?.plan_id;
    if (!st || !planId) return;
    const { error } = await client.post({
      url: '/api/v1/plans/{plan_id}/apply',
      path: { plan_id: planId },
      headers: { ...headers(), 'If-Match': st.planEtag ?? '' },
      body: { confirm_progress_loss: confirmProgressLoss },
      throwOnError: false
    });
    if (error) {
      if (askAgain(error, () => applyPlan(dest, confirmProgressLoss))) return;
      const stale = problemOf(error).type?.endsWith('plan.stale') || problemOf(error).code === 'plan.stale';
      if (stale) st.plan = null; // recomputed on « Renommer »
      say(stale ? t('shelves.plan_stale') : t('shelves.refused'), 'alert');
      return;
    }
    st.plan = null;
    say(t('shelves.apply_started'), 'status');
  }

  onMount(load);
  onDestroy(() => Object.values(timers).forEach((timer) => clearTimeout(timer)));
</script>

<svelte:head>
  <title>{t('shelves.title')}</title>
</svelte:head>

<main class="page">
  <PageHead
    title={t('shelves.title')}
    crumbs={[{ label: t('settings.title'), href: '/reglages' }, { label: t('shelves.title') }]}
  />
  {#if adminOnly}
    <Alert tone="danger" title={notice?.text ?? ''} live="assertive" />
  {:else}
    <section class="section who" aria-labelledby="h-who">
      <div class="section-head"><h2 id="h-who">{t('shelves.who_sees')}</h2></div>
      <p class="who__lede">{t('shelves.who_sees_lede')}</p>
      {#if shelves.length > 0}
        <table class="who__table">
          <caption class="visually-hidden">{t('shelves.who_sees')}</caption>
          <thead>
            <tr>
              <th scope="col">{t('shelves.who_sees_shelf')}</th>
              <th scope="col">{t('shelves.who_sees_ceiling')}</th>
              <th scope="col">{t('shelves.who_sees_audience')}</th>
            </tr>
          </thead>
          <tbody>
            {#each shelves as shelf (shelf.id)}
              {@const family = isFamily(shelf)}
              <tr>
                <th scope="row">{shelf.name}</th>
                <td>{ceilingLabel(shelf)}</td>
                <td>
                  {#if (shelf.allowed_profiles ?? []).length === 0}
                    {t('shelves.audience.everyone')}
                  {:else if profiles === null}
                    …
                  {:else if childNames(shelf).length === 0}
                    {t('shelves.audience.adults_only')}
                  {:else}
                    {t('shelves.audience.adults_and', { names: childNames(shelf).join(', ') })}
                  {/if}
                  {#if kavita}
                    <span class="muted">{t(family ? 'shelves.audience.reader_family' : 'shelves.audience.reader_adult', { reader: readerName(kavita.kind) })}</span>
                  {/if}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/if}
    </section>
    <ShelfSettings {shelves} onchanged={load} />
    <ShelfWithdrawals {shelves} />
    <details class="advanced">
      <summary>{t('shelves.advanced')}</summary>
      <p class="hint">{t('shelves.advanced_hint')}</p>
      {#each shelves as shelf (shelf.id)}
        <ShelfBindings {shelf} {targets} />
      {/each}
      {#if destinations.length === 0}
        <EmptyState title={t('shelves.empty')} art={false} />
      {/if}
      <ul class="dests">
        {#each destinations as dest (dest.id)}
          {@const st = states[dest.id]}
          {#if st}
            <li class="panel dest">
              <fieldset>
                <legend>{dest.shelf_name} <code>{dest.root_subpath}</code></legend>
                <div class="fields">
                  {#each FIELDS as field (field)}
                    <Field label={t(`shelves.field.${field}`)}>
                      {#snippet children(control)}
                        <Input
                          {...control}
                          type="text"
                          mono
                          value={st.template[field]}
                          oninput={(event: Event) => onField(dest, field, (event.currentTarget as HTMLInputElement).value)}
                        />
                      {/snippet}
                    </Field>
                  {/each}
                </div>
              </fieldset>
              {#if dest.flagged_names === null}
                <Alert tone="info" title={t('shelves.naming.unknown')} />
              {/if}
              <details open={st.previewOpen} ontoggle={(event) => (st.previewOpen = event.currentTarget.open)}>
                <summary>{t('shelves.naming.title')}</summary>
                {#if st.preview}
                  {@const verified = st.preview.verified}
                  <ul class="preview">
                    {#each st.preview.entries as entry (entry.key)}
                      <li><span class="path">{entry.rel_path}</span> <span class="status">{statusLabel(entry.status, verified)}</span></li>
                    {/each}
                  </ul>
                  {#each st.preview.collisions as collision (collision.names.join('\u0000'))}
                    <p class="collision">{collision.names.join(', ')}</p>
                  {/each}
                {/if}
              </details>
              <div>
                <Button variant="primary" disabled={sameTemplate(st.template, dest.template)} onclick={() => rename(dest)}>
                  {t('shelves.rename')}
                </Button>
              </div>
              {#if st.plan}
                <div class="plan">
                  <PlanPreview
                    plan={st.plan}
                    onapply={(result) => applyPlan(dest, result.confirmProgressLoss)}
                    oncancel={() => (st.plan = null)}
                  />
                </div>
              {/if}
            </li>
          {/if}
        {/each}
      </ul>
      {#each unplaced as shelf (shelf.id)}
        <p class="muted">{t('shelves.no_destination', { name: shelf.name })}</p>
      {/each}
    </details>
    {#if notice}
      <Alert tone={notice.kind === 'alert' ? 'danger' : 'success'} live={notice.kind === 'alert' ? 'assertive' : 'polite'} title={notice.text} />
    {/if}
  {/if}
  {#if reauthMethods}
    <ReauthPrompt
      methods={reauthMethods}
      ondone={async () => {
        reauthMethods = null;
        const replay = retry;
        retry = null;
        await replay?.();
      }}
      oncancel={() => {
        reauthMethods = null;
        retry = null;
      }}
    />
  {/if}
</main>

<style>
  .who__lede {
    max-width: var(--measure);
    margin: 0 0 var(--space-4);
  }
  .who__table {
    border-collapse: collapse;
    inline-size: 100%;
    max-inline-size: 46rem;
  }
  .who__table th,
  .who__table td {
    padding: var(--space-2) var(--space-3) var(--space-2) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
    text-align: left;
    vertical-align: top;
  }
  .who__table thead th {
    font-size: var(--step--1);
    color: var(--color-muted);
    border-bottom: var(--rule-hair) solid var(--color-ink);
  }
  .who__table tbody th {
    font-weight: 600;
  }
  .who__table .muted {
    display: block;
    font-size: var(--step--1);
  }
  .advanced {
    margin-top: var(--space-7);
  }
  .advanced > summary {
    min-height: 2.75rem;
    display: flex;
    align-items: center;
    cursor: pointer;
    font: 600 var(--step-1) / var(--leading-tight) var(--font-text);
  }
  .advanced > .hint {
    margin: 0 0 var(--space-4);
    max-width: var(--measure);
  }
  .dests {
    list-style: none;
    margin: var(--space-7) 0 0;
    padding: 0;
    display: grid;
    gap: var(--space-5);
  }
  .dest {
    display: grid;
    gap: var(--space-4);
    justify-items: start;
    min-width: 0;
  }
  .dest > :global(*) {
    max-width: 100%;
  }
  fieldset {
    border: 0;
    padding: 0;
    margin: 0;
    min-width: 0;
    inline-size: 100%;
  }
  legend {
    padding: 0;
    margin-bottom: var(--space-3);
    font: 500 var(--step-1) / var(--leading-tight) var(--font-text);
  }
  legend code {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
    color: var(--color-muted);
  }
  .fields {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
    gap: var(--space-3) var(--space-5);
  }
  summary {
    min-height: 2.75rem;
    display: flex;
    align-items: center;
    cursor: pointer;
    font-weight: 600;
  }
  .preview {
    list-style: none;
    margin: 0;
    padding: 0;
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  .preview li {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: var(--space-1) var(--space-4);
    padding: var(--space-2) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .path {
    font-family: var(--font-mono, ui-monospace, monospace);
    font-size: var(--step--1);
    overflow-wrap: anywhere;
  }
  .status {
    color: var(--color-muted);
    font-size: var(--step--1);
  }
  .collision {
    margin: var(--space-2) 0 0;
    color: var(--color-err);
  }
  .plan {
    display: grid;
    gap: var(--space-3);
    justify-items: start;
    inline-size: 100%;
  }
</style>
