<script lang="ts">
  // The shelf of one edition, on the sheet of its book (EF-EXP-046, ADR-0027 D-P3). A child sees a
  // book only when it is filed on a shelf open to her: an edition on no shelf is said so, with the
  // way to file it. Filing goes through the one admission of the server (`POST
  // /editions/{id}/shelf`): a shelf below 18+ takes only what an administrator rated under its
  // ceiling, and a refusal is said in a sentence. Filing never shows a child a book above her
  // ceiling: her ceiling is checked on every list, whatever the shelf.
  import { onMount } from 'svelte';
  import { fileEdition, shelves as listShelves } from '#lib/api/index.ts';
  import type { ShelfItemOut } from '#lib/api/types.gen.ts';
  import { AdminAction } from '#lib/admin-action.svelte.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { t, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Select from '#lib/ui/atoms/Select.svelte';
  import Alert from '#lib/ui/molecules/Alert.svelte';
  import ProblemAlert, { refusalOf } from '#lib/ui/molecules/ProblemAlert.svelte';

  let {
    editionId,
    shelfId,
    shelfName,
    onchanged
  }: {
    editionId: string;
    shelfId: string | null;
    shelfName: string | null;
    onchanged?: () => void | Promise<void>;
  } = $props();

  const DEFAULT = '__default'; // no shelf named: the one the kind of the book proposes
  const REFUSED: Record<string, MessageKey> = {
    no_default_shelf: 'shelfPicker.refused.no_default_shelf',
    unrated_edition: 'shelfPicker.refused.unrated',
    suggestion_above: 'shelfPicker.refused.unrated',
    above_ceiling: 'shelfPicker.refused.above_ceiling'
  };

  let shelves = $state<ShelfItemOut[]>([]);
  let chosen = $state('');
  let refused = $state('');
  const action = new AdminAction();

  onMount(async () => {
    try {
      const found = await listShelves({ throwOnError: false });
      shelves = found.data?.items ?? [];
    } catch {
      shelves = []; // the shelf the kind proposes can still be chosen
    }
  });

  async function file(): Promise<void> {
    const pick = chosen;
    if (!pick) return;
    refused = '';
    await action.act(async () => {
      const { data } = await fileEdition({
        headers: { 'X-CSRF-Token': csrfToken() },
        path: { edition_id: editionId },
        body: { shelf_id: pick === DEFAULT ? null : pick },
        throwOnError: true
      });
      if (!data.filed) {
        refused = t(REFUSED[data.reason ?? ''] ?? 'shelfPicker.refused.other');
        return;
      }
      action.notice = t('shelfPicker.filed');
      chosen = '';
      await onchanged?.();
    });
  }
</script>

<section class="shelf" aria-labelledby="shelf-picker-title" data-testid="shelf-picker">
  <h2 id="shelf-picker-title" class="shelf__title">{t('shelfPicker.title')}</h2>
  {#if shelfId}
    <p>{t('shelfPicker.current', { name: shelfName ?? '' })}</p>
  {:else}
    <Alert tone="warning" title={t('shelfPicker.none')}>{t('shelfPicker.none_help')}</Alert>
  {/if}
  <div class="shelf__row">
    <Select
      aria-label={t('shelfPicker.pick')}
      value={chosen}
      options={[
        { value: '', label: t('admin.toshelve.choose'), disabled: true },
        { value: DEFAULT, label: t('admin.toshelve.by_kind') },
        ...shelves.filter((s) => s.id !== shelfId).map((s) => ({ value: s.id, label: s.name }))
      ]}
      onchange={(e) => (chosen = (e.target as HTMLSelectElement).value)}
    />
    <Button variant="primary" disabled={!chosen || action.busy} onclick={file}>{t('shelfPicker.file')}</Button>
  </div>
  {#if refused}<Alert tone="warning" live="polite" title={refused} />{/if}
  {#if action.notice}<Alert tone="success" live="polite" title={action.notice} />{/if}
  {#if action.problem}<ProblemAlert problem={action.problem} kind={refusalOf(action.problem)} level={3} />{/if}
  {#if action.reauthMethods}
    <ReauthPrompt methods={action.reauthMethods} ondone={() => action.afterReauth()} oncancel={() => action.cancelReauth()} />
  {/if}
</section>

<style>
  .shelf {
    display: grid;
    gap: var(--space-3);
    max-width: var(--measure);
    margin-top: var(--space-6);
  }
  .shelf__title {
    margin: 0;
    font-size: var(--step-1);
  }
  .shelf__row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
  }
</style>
