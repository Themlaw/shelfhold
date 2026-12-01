<script lang="ts">
  // « Favori » and « Suivre » on the sheet of a book (EF-USR-007): two marks the profile keeps for
  // herself, one per profile (the other profiles are not touched). The server decides whether the
  // book may be marked at all: one it may not see is the same answer as one that does not exist, so
  // nothing is shown while the marks have not been read.
  import { getState, putState } from '#lib/api/index.ts';
  import { t } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import { notify } from '#lib/ui/toast.svelte.ts';
  import Alert from '#lib/ui/molecules/Alert.svelte';

  let { workId, child = false }: { workId: string; child?: boolean } = $props();

  type Marks = { favorite: boolean; followed: boolean };
  let marks = $state<Marks | null>(null);
  let busy = $state<keyof Marks | null>(null);
  let failed = $state(false);
  let ticket = 0;

  $effect(() => {
    const id = workId;
    const mine = ++ticket;
    marks = null;
    failed = false;
    void getState({ path: { work_id: id } })
      .then(({ data }) => {
        if (mine === ticket && data) marks = { favorite: data.favorite, followed: data.followed };
      })
      .catch(() => undefined); // the marks are a help: the sheet stays whole without them
  });

  async function toggle(which: keyof Marks): Promise<void> {
    const current = marks;
    if (!current || busy) return;
    busy = which;
    failed = false;
    try {
      const { data, error } = await putState({
        path: { work_id: workId },
        body: { [which]: !current[which] },
        headers: { 'X-CSRF-Token': csrfToken() }
      });
      if (error !== undefined || !data) failed = true;
      else {
        marks = { favorite: data.favorite, followed: data.followed };
        // the button changed its words; the notice says it aloud too, and where the mark went
        const done = which === 'favorite' ? (marks.favorite ? 'work.favorite_done' : 'work.favorite_gone') : marks.followed ? 'work.follow_done' : 'work.follow_gone';
        notify({ title: t(done), action: { label: t('work.marks_see'), href: '/favoris' } });
      }
    } catch {
      failed = true;
    } finally {
      busy = null;
    }
  }
</script>

{#if marks}
  <section class="marks" aria-label={t('work.marks')}>
    <div class="btn-row">
      <Button
        icon="bookmark"
        variant={marks.favorite ? 'primary' : 'secondary'}
        loading={busy === 'favorite'}
        onclick={() => void toggle('favorite')}
      >
        {marks.favorite ? t('work.favorite_remove') : t('work.favorite_add')}
      </Button>
      <Button
        icon="pin"
        variant={marks.followed ? 'primary' : 'secondary'}
        loading={busy === 'followed'}
        onclick={() => void toggle('followed')}
      >
        {marks.followed ? t('work.follow_remove') : t('work.follow_add')}
      </Button>
    </div>
    <p class="marks__hint">{t('work.follow_hint')}</p>
    {#if failed}
      <Alert tone="danger" title={child ? t('work.marks_failed_child') : t('work.marks_failed')} live="assertive" />
    {/if}
  </section>
{/if}

<style>
  .marks {
    display: grid;
    gap: var(--space-3);
    margin-top: var(--space-4);
  }
  .marks__hint {
    margin: 0;
    max-width: var(--measure);
    color: var(--color-muted);
    font-size: var(--step--1);
  }
</style>
