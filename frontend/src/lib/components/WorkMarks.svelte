<script lang="ts">
  // « Favori » and « Suivre » on the sheet of a book (EF-USR-007): two marks the profile keeps for
  // herself, one per profile (the other profiles are not touched). A child reads them in her words:
  // she « keeps » a series (« Garder cette série »), the same mark under a word she knows. The server decides whether the
  // book may be marked at all: one it may not see is the same answer as one that does not exist, so
  // nothing is shown while the marks have not been read.
  import { getState, putState } from '#lib/api/index.ts';
  import { t, tFor, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import { notify } from '#lib/ui/toast.svelte.ts';
  import Alert from '#lib/ui/molecules/Alert.svelte';

  // `single`: a lone book (one EPUB or PDF) is kept, not followed as a series: the words say so
  let { workId, child = false, single = false }: { workId: string; child?: boolean; single?: boolean } = $props();
  const word = (key: string): MessageKey => (single ? `${key}_book` : key) as MessageKey;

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
        const done: MessageKey = which === 'favorite' ? (marks.favorite ? 'work.favorite_done' : 'work.favorite_gone') : marks.followed ? word('work.follow_done') : word('work.follow_gone');
        notify({ title: tFor(child, done), action: { label: t('work.marks_see'), href: '/favoris' } });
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
        {marks.followed ? tFor(child, word('work.follow_remove')) : tFor(child, word('work.follow_add'))}
      </Button>
    </div>
    <p class="marks__hint">{tFor(child, 'work.favorite_hint')}</p>
    <p class="marks__hint">{tFor(child, word('work.follow_hint'))}</p>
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
