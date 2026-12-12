<script lang="ts">
  // Connecting a Kavita (EF-UX-001, D12) as a guided conversation: one question at a time, the
  // answer just under it, and the next question appearing by itself once the answer holds (the
  // person never clicks to move forward). Two ways in: the admin pastes an Auth Key they made in
  // Kavita (it works where Kavita takes no password at all, behind an OIDC provider), or gives the
  // account and its password. Either way Shelfhold signs in once, creates a key of its own that
  // expires, and forgets what was typed: the pasted key is never kept, so the recap says only
  // « Clé fournie », and nothing at all once the form is sent. A refusal lands under the field it
  // is about, in two sentences with the gesture that repairs; the technical details stay folded.
  // Nothing appears because of what is typed: each question is asked when the person validates
  // the one before it (the validate and continue buttons), so an address half-written never
  // brings the next question. In the onboarding (`embedded`) the conversation stands in the column
  // of the page, under the journey's own counter, and ends on « Continuer » instead of moving to
  // the sheet of the reader.
  // The same component renews the key of a reader that already exists (`mode="rotate"`): the
  // question of the way, then the key or the password, without the address (the reader has one)
  // and without the admin-rights question (it was answered when the reader was connected).
  import { onDestroy } from 'svelte';
  import { addTarget } from '#lib/api/index.ts';
  import { listTargets, rotateKey, testKavita } from '#lib/admin/api.ts';
  import { openLink, type TargetRow } from '#lib/admin/readers.ts';
  import ReauthPrompt from '#lib/components/ReauthPrompt.svelte';
  import { formatDate, t, type MessageKey } from '#lib/i18n/index.ts';
  import { csrfToken } from '#lib/passkeys.ts';
  import { problemView, type ProblemView } from '#lib/problems.ts';
  import { needsReauth, needsSession, problemOf } from '#lib/triage.ts';
  import { advanceTo, parsePathMap } from '#lib/wizard.ts';
  import Button from '#lib/ui/atoms/Button.svelte';
  import Icon from '#lib/ui/atoms/Icon.svelte';
  import IconButton from '#lib/ui/atoms/IconButton.svelte';
  import Input from '#lib/ui/atoms/Input.svelte';
  import Ask from '#lib/ui/molecules/Ask.svelte';
  import Field from '#lib/ui/molecules/Field.svelte';
  import Say from '#lib/ui/molecules/Say.svelte';
  import StepRule from '#lib/ui/molecules/StepRule.svelte';
  import Trail, { type TrailItem } from '#lib/ui/molecules/Trail.svelte';

  /** where a refusal lands: the field it is about, the rights card, or the foot of the form */
  type Where = 'url' | 'key' | 'password' | 'risk' | 'map' | 'foot';
  /** the gesture that repairs, beyond what the main button already does */
  type Fix = 'common' | 'retry' | 'reopen' | 'switch-password' | 'switch-key';
  interface Failure {
    where: Where;
    what: string;
    how: string | null;
    fixes: Fix[];
    details: { label: string; value: string }[] | null;
  }

  let {
    name = 'kavita',
    mode = 'connect',
    targetId = null,
    knownUrl = null,
    askLevel = 2,
    embedded = false,
    onfinish,
    onconnected,
    onrotated,
    onsignedout
  }: {
    /** the name of the destination server (one word; the wizard keeps "kavita") */
    name?: string;
    /** connect a new reader, or renew the key of one that already exists */
    mode?: 'connect' | 'rotate';
    /** rotate: the id of the reader whose key is renewed */
    targetId?: string | null;
    /** rotate: where Kavita already is, for the « Ouvrir Kavita » of the recipe */
    knownUrl?: string | null;
    /** the level of the question titles: 2 under the title of a settings page, 3 under the
     * section title of a sheet. Never 1: every screen that embeds this conversation already has
     * its own h1. */
    askLevel?: 1 | 2 | 3;
    /** the conversation stands inside the onboarding: no counter of its own, no move to the sheet */
    embedded?: boolean;
    /** embedded: the reader is connected and the person goes on */
    onfinish?: (summary: string) => void;
    /** the server accepted: the id of the new destination server (the screen moves on by itself) */
    onconnected?: (id: string) => void;
    /** rotate: the server accepted, the key was renewed */
    onrotated?: () => void;
    onsignedout?: () => void;
  } = $props();

  type Way = 'key' | 'password';
  type Question = 'address' | 'way' | 'secret' | 'rights';
  const QUESTIONS = $derived<readonly Question[]>(
    mode === 'rotate' ? ['way', 'secret'] : ['address', 'way', 'secret', 'rights']
  );

  let url = $state('');
  let way = $state<Way | null>(null);
  let apiKey = $state('');
  let username = $state('');
  let password = $state('');
  let accepted = $state(false);
  let pathMap = $state('');
  let showKey = $state(false);
  let busy = $state(false);
  let problem = $state<ProblemView | null>(null);
  /** the local refusals, said before anything is sent: the address, the map of the folders */
  let addressInvalid = $state(false);
  let mapInvalid = $state(false);
  let reauthMethods = $state<string[] | null>(null);
  /** what to run once the password is typed again: the connection, or the look (L91) */
  let replay = $state<(() => Promise<void>) | null>(null);
  /** « Tester la connexion »: what the look found, or the refusal, before anything is created */
  let testing = $state(false);
  let looked = $state<{ ok: boolean; what: string; how: string | null } | null>(null);
  /** the question in hand: the last one the person moved to, which the others fold away from */
  // the mode is that of the screen the component stands on: it never changes while it is drawn
  // svelte-ignore state_referenced_locally
  let current = $state<Question>(mode === 'rotate' ? 'way' : 'address');
  /** a question asked to take the focus once its field is drawn (« Modifier » goes back) */
  let focusWanted = $state<Question | null>(null);
  /** the reader as the server sees it once connected, for the summary of the success screen */
  let connected = $state<{ id: string; row: TargetRow | null } | null>(null);
  let cancelAdvance = () => {};
  onDestroy(() => cancelAdvance());

  const kavitaLink = $derived(openLink(mode === 'rotate' ? (knownUrl ?? '') : url, 'kavita'));
  const secretHolds = $derived(
    way === 'key' ? apiKey.trim() !== '' : mode === 'rotate' ? password !== '' : username.trim() !== '' && password !== ''
  );
  /** how many questions have been asked: the next one comes when the person validates the one in
   * hand, never because of what is typed in it. */
  let confirmed = $state(0);
  /** the question whose answer is missing when « Continuer » is pressed */
  let missing = $state<Question | null>(null);
  const revealed = $derived(Math.min(1 + confirmed, QUESTIONS.length));
  const currentIndex = $derived(QUESTIONS.indexOf(current));
  /** the questions drawn: the one in hand, then those the answers have revealed */
  const visible = $derived(QUESTIONS.slice(currentIndex, revealed));
  /** the gesture that sends is drawn only once every answer holds, the secret included: an empty
   * key or password never has a button to send (the renewal counts its questions the same way) */
  const ready = $derived(revealed === QUESTIONS.length && secretHolds);
  /** the form has been sent: the pasted key is never kept, so the recap says nothing about it */
  const sent = $derived(busy || connected !== null);
  /** the level of a question title: the one in hand, then the ones after it one level lower */
  const askAt = (question: Question): 1 | 2 | 3 =>
    current === question ? askLevel : (Math.min(Math.max(askLevel, 2) + (askLevel === 1 ? 0 : 1), 3) as 2 | 3);
  /** the field of the secret, which depends on the way the person chose */
  const secretFieldId = $derived(
    way === 'key' ? 'kavita-key' : mode === 'rotate' ? 'kavita-password' : 'kavita-username'
  );

  function fieldId(question: Question): string {
    if (question === 'address') return 'kavita-url';
    if (question === 'secret') return secretFieldId;
    return 'kavita-accept';
  }

  /** The technical details of a refusal, for a report: the stable code, the reason, the status. */
  function problemDetails(view: ProblemView): { label: string; value: string }[] | null {
    const rows: { label: string; value: string }[] = [];
    if (view.code) rows.push({ label: t('ui.tech.code'), value: view.code });
    if (view.reason) rows.push({ label: t('ui.tech.reason'), value: view.reason });
    if (view.status) rows.push({ label: t('ui.tech.status'), value: String(view.status) });
    if (view.requestId) rows.push({ label: t('ui.tech.request'), value: view.requestId });
    return rows.length > 0 ? rows : null;
  }

  /** What the server (or the form itself) refused, told in two sentences with the gesture that
   * repairs, placed under the field it is about. The closed words of `target.exchange_failed`
   * each have their sentence; anything else keeps the server's own. */
  const failure = $derived.by(() => {
    if (addressInvalid)
      return {
        where: 'url',
        what: t('readers.kavita.err.address_format.what'),
        how: t('readers.kavita.err.address_format.how'),
        fixes: ['common'],
        details: null
      } satisfies Failure;
    if (mapInvalid)
      return {
        where: 'map',
        what: t('readers.kavita.err.map.what'),
        how: t('admin.wizard.kavita.map_invalid'),
        fixes: [],
        details: null
      } satisfies Failure;
    if (!problem) return null;
    const details = problemDetails(problem);
    const secretWhere: Where = way === 'key' ? 'key' : 'password';
    if (problem.code === 'target.admin_risk_not_accepted')
      return {
        where: 'risk',
        what: t('readers.kavita.err.risk.what'),
        how: t('readers.kavita.err.risk.how'),
        fixes: [],
        details
      } satisfies Failure;
    if (problem.code === 'target.exchange_failed') {
      if (problem.reason === 'unreachable')
        return {
          where: 'url',
          what: t('readers.kavita.err.unreachable.what'),
          how: t('readers.kavita.err.unreachable.how'),
          fixes: ['common', 'retry'],
          details
        } satisfies Failure;
      if (problem.reason === 'password_refused')
        return {
          where: 'password',
          what: t('readers.kavita.err.password_refused.what', { user: username.trim() }),
          how: t('readers.kavita.err.password_refused.how'),
          fixes: ['switch-key'],
          details
        } satisfies Failure;
      if (problem.reason === 'password_disabled')
        return {
          where: 'password',
          what: t('readers.kavita.err.password_disabled.what'),
          how: t('readers.kavita.err.password_disabled.how'),
          fixes: ['switch-key'],
          details
        } satisfies Failure;
      if (problem.reason === 'key_refused')
        return {
          where: 'key',
          what: t('readers.kavita.err.key_refused.what'),
          how: t('readers.kavita.err.key_refused.how'),
          fixes: ['reopen', 'switch-password'],
          details
        } satisfies Failure;
      if (problem.reason === 'key_login_unavailable')
        return {
          where: 'key',
          what: t('readers.kavita.err.key_login_unavailable.what'),
          how: t('readers.kavita.err.key_login_unavailable.how'),
          fixes: ['reopen', 'switch-password'],
          details
        } satisfies Failure;
      if (problem.reason === 'not_admin')
        return {
          where: secretWhere,
          what: t(`readers.kavita.err.not_admin.${way === 'key' ? 'key' : 'password'}` as MessageKey),
          how: t('readers.kavita.err.not_admin.how'),
          fixes: way === 'key' ? ['reopen'] : [],
          details
        } satisfies Failure;
      if (problem.reason === 'key_not_created')
        return {
          where: secretWhere,
          what: t('readers.kavita.err.key_not_created.what'),
          how: t('readers.kavita.err.key_not_created.how'),
          fixes: [],
          details
        } satisfies Failure;
    }
    return {
      where: 'foot',
      what: problem.title,
      how: [problem.cause, problem.action].filter(Boolean).join(' ') || null,
      fixes: ['retry'],
      details
    } satisfies Failure;
  });

  /** The label of a repair gesture; `reopen` is a link, the others act on the form. */
  const fixLabel = (fix: Fix): string =>
    t(
      fix === 'common'
        ? 'readers.kavita.fix.try_common'
        : fix === 'retry'
          ? 'readers.kavita.fix.retry'
          : fix === 'reopen'
            ? 'readers.kavita.fix.reopen'
            : fix === 'switch-password'
              ? 'readers.kavita.fix.use_password'
              : 'readers.kavita.fix.use_key'
    );

  /** The question a refusal is about: the error is drawn under its field, so the conversation
   * goes back to it (the questions after it fold above, each one « Modifier » away). */
  const failureQuestion = $derived.by(() => {
    const where = failure?.where;
    if (where === 'url') return 'address' as Question;
    if (where === 'key' || where === 'password') return 'secret' as Question;
    return (mode === 'rotate' ? 'secret' : 'rights') as Question;
  });

  /** The answers already given, each one « Modifier » away from its question. The pasted key is
   * never kept: its row says « Clé fournie » while the form is not sent, and nothing after. */
  const trail = $derived.by(() => {
    const items: TrailItem[] = [];
    const wayAt = mode === 'rotate' ? 1 : 2;
    const secretAt = mode === 'rotate' ? 2 : 3;
    if (mode === 'connect' && currentIndex >= 1)
      items.push({ id: 'address', label: t('admin.wizard.kavita.url'), value: url.trim() });
    if (currentIndex >= wayAt && way !== null)
      items.push({
        id: 'way',
        label: t('readers.kavita.trail.way'),
        value: t(way === 'key' ? 'readers.kavita.trail.way_key' : 'readers.kavita.trail.way_password')
      });
    if (currentIndex >= secretAt && way !== null) {
      if (way === 'key') {
        if (!sent) items.push({ id: 'secret', label: t('readers.kavita.key'), value: t('readers.kavita.trail.key_given'), ok: true });
      } else if (mode === 'connect') {
        items.push({ id: 'secret', label: t('readers.kavita.trail.account'), value: username.trim() });
      }
    }
    return items;
  });

  /** The address Shelfhold can call: a web address, http or https. */
  function addressHolds(): boolean {
    try {
      const parsed = new URL(url.trim());
      return parsed.protocol === 'http:' || parsed.protocol === 'https:';
    } catch {
      return false;
    }
  }

  /** The validate and continue buttons: the answer holds, so the next question is asked. */
  function advance(question: Question): void {
    missing = null;
    if (question === 'address') {
      addressInvalid = !addressHolds();
      if (addressInvalid) {
        current = 'address';
        focusWanted = 'address';
        return;
      }
    } else if (question === 'way' && way === null) {
      missing = 'way';
      return;
    } else if (question === 'secret' && !secretHolds) {
      missing = 'secret';
      return;
    }
    const at = QUESTIONS.indexOf(question);
    confirmed = Math.max(confirmed, at + 1);
    const next = QUESTIONS[at + 1];
    if (next) {
      current = next;
      focusWanted = next;
    }
  }

  /** The question a field is the question of: moving to it folds the one in hand into the
   * answers above (the focus says it, never the screen on its own). */
  function fieldFocused(question: Question): void {
    current = question;
  }

  /** Enter in a field never submits early (the only submission is the button at the end): it
   * validates the question, as its button does. */
  function keydown(question: Question, event: KeyboardEvent): void {
    if (event.key !== 'Enter') return;
    if (!QUESTIONS[QUESTIONS.indexOf(question) + 1]) return;
    event.preventDefault();
    advance(question);
  }

  /** « Modifier »: back to a question answered before, its field drawn again with what it holds. */
  function edit(id: string): void {
    current = id as Question;
    focusWanted = id as Question;
  }

  // The focus is given once the field is in the page: the question asked for may have been folded
  // above a moment before (« Modifier »), and the drawing follows the state, not the call.
  $effect(() => {
    if (!focusWanted) return;
    // A refused password must put the focus on the password, not on the first field of the group.
    const wanted =
      focusWanted === 'secret' && failure?.where === 'password' ? 'kavita-password' : fieldId(focusWanted);
    document.getElementById(wanted)?.focus();
    focusWanted = null;
  });

  const wipe = () => {
    apiKey = '';
    password = '';
    username = '';
  };

  /** The address must be one Shelfhold can call; the map is read first: a wrong one is refused
   * before the secret leaves this page. Both are said under their own field. */
  function checkLocally(): boolean {
    addressInvalid = false;
    mapInvalid = false;
    problem = null;
    if (mode === 'connect') {
      let parsed: URL | null = null;
      try {
        parsed = new URL(url.trim());
      } catch {
        // an address that is not one: parsed stays null
      }
      if (parsed === null || (parsed.protocol !== 'http:' && parsed.protocol !== 'https:')) {
        addressInvalid = true;
        current = 'address';
        focusWanted = 'address';
        return false;
      }
    }
    const map = parsePathMap(pathMap);
    mapInvalid = map === null;
    if (map === null) {
      current = 'rights';
      return false;
    }
    return true;
  }

  async function connect(): Promise<void> {
    if (way === null) return;
    if (mode === 'rotate') {
      if (!targetId) return;
      if (!checkLocally()) return;
      busy = true;
      problem = null;
      try {
        await rotateKey(targetId, way === 'key' ? { api_key: apiKey.trim() } : { password });
        wipe();
        onrotated?.();
      } catch (error) {
        if (askAgain(error, connect)) return; // the password is asked in place, then it runs again
        if (needsSession(error)) {
          wipe();
          onsignedout?.();
        } else {
          password = '';
          problem = problemView(error);
          const back = failureQuestion;
          if (back) {
            current = back;
            focusWanted = back;
          }
        }
      } finally {
        busy = false;
      }
      return;
    }
    if (!checkLocally()) return;
    busy = true;
    problem = null;
    try {
      const map = parsePathMap(pathMap);
      const { data } = await addTarget({
        headers: { 'X-CSRF-Token': csrfToken() },
        body: {
          kind: 'kavita',
          name,
          url: url.trim(),
          ...(way === 'key' ? { api_key: apiKey.trim() } : { username: username.trim(), password }),
          accept_admin_risk: accepted,
          ...(map ? { path_map: map } : {})
        },
        throwOnError: true
      });
      wipe();
      onconnected?.(data.id);
      // the summary of the success is what the server knows about the reader: its address, the
      // account, the version of Kavita, when the key expires
      let row: TargetRow | null = null;
      try {
        row = (await listTargets()).items.find((item) => item.id === data.id) ?? null;
      } catch {
        row = null; // the summary stays without its facts; the reader is connected all the same
      }
      connected = { id: data.id, row };
      if (!embedded) cancelAdvance = advanceTo(`/reglages/destinations/${encodeURIComponent(data.id)}`, 3000);
    } catch (error) {
      if (askAgain(error, connect)) return; // the password is asked in place, then it runs again
      if (needsSession(error)) {
        wipe();
        onsignedout?.();
      } else {
        // a refusal is not a reason to retype: what was typed stays, except the password (a key
        // the person pasted is theirs to correct; the server never keeps it either way)
        password = '';
        problem = problemView(error);
        const back = failureQuestion;
        if (back) {
          current = back;
          if (back !== 'rights') focusWanted = back;
        }
      }
    } finally {
      busy = false;
    }
  }

  /** The address the look is about: the one typed, or the one a renewal already knows. */
  const lookedUp = $derived(mode === 'rotate' ? (knownUrl ?? '') : url.trim());

  /** « Tester la connexion »: the address, the key (or the account) and the version, without
   * creating a key and without storing anything (L91). The refusal is told where a refusal of the
   * connection would be, and never blocks the connection itself. */
  async function testConnection(): Promise<void> {
    if (way === null || lookedUp === '') return;
    testing = true;
    looked = null;
    try {
      const seen = await testKavita(
        way === 'key'
          ? { url: lookedUp, api_key: apiKey.trim() }
          : { url: lookedUp, username: username.trim(), password }
      );
      const facts = [
        seen.version === null ? null : t('readers.test.version', { version: seen.version }),
        seen.account === null ? null : t('readers.test.account', { account: seen.account })
      ].filter((fact): fact is string => fact !== null);
      looked = { ok: true, what: t('readers.test.ok'), how: facts.join(' · ') || null };
    } catch (error) {
      if (askAgain(error, testConnection)) return; // the password is asked in place
      const view = problemView(error);
      looked = {
        ok: false,
        what: view.title,
        how: [view.cause, view.action].filter(Boolean).join(' ') || null
      };
    } finally {
      testing = false;
    }
  }

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    return connect();
  };

  /** A stale password is asked in place, and the gesture that needed it runs once more. */
  function askAgain(error: unknown, again: () => Promise<void>): boolean {
    if (!needsReauth(error)) return false;
    replay = again;
    reauthMethods = problemOf(error).reauth_methods ?? ['password'];
    return true;
  }

  async function afterReauth(): Promise<void> {
    const again = replay;
    replay = null;
    reauthMethods = null;
    if (again) await again();
  }

  function cancelReauth(): void {
    replay = null;
    reauthMethods = null;
    wipe();
  }

  /** A repair gesture: the usual address of a neighbouring installation (a suggestion, never
   * taken for granted), the same call again, or the other way of connecting Kavita. */
  function repair(fix: Fix): void {
    if (fix === 'common') {
      url = 'http://kavita:5000';
      addressInvalid = false;
      current = 'address';
      focusWanted = 'address';
    } else if (fix === 'switch-password') {
      way = 'password';
      current = 'secret';
      focusWanted = 'secret';
    } else if (fix === 'switch-key') {
      way = 'key';
      current = 'secret';
      focusWanted = 'secret';
    } else if (fix === 'retry') {
      void connect();
    }
  }

  /** The facts of the success, when the server gave them. */
  const facts = $derived.by(() => {
    const row = connected?.row ?? null;
    if (!row) return [];
    const rows: { label: string; value: string }[] = [];
    if (row.url) rows.push({ label: t('readers.sheet.url'), value: row.url });
    if (row.account) rows.push({ label: t('readers.sheet.account'), value: row.account });
    if (row.version) rows.push({ label: t('readers.sheet.version'), value: row.version });
    if (row.key_expires_at)
      rows.push({ label: t('readers.sheet.key_expires'), value: formatDate(row.key_expires_at) });
    return rows;
  });
</script>

<div class="conv">
  {#if connected}
    <!-- the reader is connected: the summary, then the sheet of the reader by itself (the link
         stays for whoever does not want to wait, and adoption is one gesture away) -->
    <Ask title={t('readers.kavita.done.title')} />
    <Say
      tone="success"
      what={t('readers.kavita.done.what')}
      how={t('readers.kavita.done.how')}
      live="polite"
    />
    {#if facts.length > 0}
      <dl class="facts">
        {#each facts as fact (fact.label)}
          <div><dt>{fact.label}</dt><dd>{fact.value}</dd></div>
        {/each}
      </dl>
    {/if}
    {#if embedded}
      <div class="go go--start">
        <div class="go__main">
          <Button
            variant="primary"
            size="lg"
            iconEnd="right"
            onclick={() => onfinish?.(connected?.row?.url ?? url.trim())}
          >
            {t('onb.continue')}
          </Button>
        </div>
      </div>
    {:else}
      <p class="next-gesture">{t('readers.kavita.done.next')}</p>
      <div class="go go--start">
        <div class="go__main">
          <Button href="/reglages/destinations/{connected.id}" variant="primary" size="lg" iconEnd="right">
            {t('readers.kavita.done.go_sheet')}
          </Button>
          <Button href="/reglages/adoption" variant="ghost">{t('readers.kavita.done.adopt')}</Button>
        </div>
      </div>
    {/if}
  {:else if busy}
    <Ask title={mode === 'rotate' ? t('readers.kavita.wait.rotate') : t('readers.kavita.wait.title')} />
    <div class="wait" role="status" aria-live="polite">
      <span class="spinner" aria-hidden="true"></span>
      <div>
        <p><strong>{mode === 'rotate' ? t('readers.kavita.wait.rotate_what') : t('readers.kavita.wait.what')}</strong></p>
        <p>{t('readers.kavita.wait.how')}</p>
      </div>
    </div>
  {:else}
    {#if mode === 'connect' && !embedded}
      <StepRule
        line={t('admin.wizard.question', { n: currentIndex + 1, total: QUESTIONS.length })}
        name={t('admin.wizard.step.kavita')}
        total={QUESTIONS.length}
        done={currentIndex}
      />
    {/if}
    <Trail
      items={trail}
      listLabel={t('readers.kavita.trail.label')}
      foldLabel={t('readers.kavita.trail.fold', { count: trail.length })}
      editLabel={t('readers.kavita.edit')}
      onedit={edit}
    />
    <form class="answer" onsubmit={submit} autocomplete="off" novalidate>
      {#if visible.includes('address')}
        <div class="question">
          <Ask
            title={t('readers.kavita.q.address.title')}
            why={t('readers.kavita.q.address.why')}
            level={askAt('address')}
          />
          <Field id="kavita-url" label={t('admin.wizard.kavita.url')} hint={t('readers.kavita.url_hint')} required>
            {#snippet children(control)}
              <div class="field-col">
                <Input
                  {...control}
                  type="url"
                  bind:value={url}
                  placeholder={t('admin.wizard.kavita.url_placeholder')}
                  autocomplete="off"
                  autocapitalize="none"
                  spellcheck={false}
                  mono
                  onfocus={() => fieldFocused('address')}
                  onkeydown={(event) => keydown('address', event)}
                />
                {#if failure?.where === 'url'}
                  <Say what={failure.what} how={failure.how} details={failure.details} field>
                    {#snippet fix()}
                      {#each failure.fixes as fix (fix)}
                        {#if fix === 'common' || fix === 'retry'}
                          <Button size="sm" variant="ghost" onclick={() => repair(fix)}>
                            {fixLabel(fix)}
                          </Button>
                        {/if}
                      {/each}
                    {/snippet}
                  </Say>
                {/if}
              </div>
            {/snippet}
          </Field>
          <details class="aside">
            <summary><Icon name="down" size="sm" />{t('readers.kavita.q.address.docker')}</summary>
            <p class="aside__body">{t('readers.kavita.q.address.docker_help')}</p>
          </details>
          <div class="next">
            <Button type="button" variant="primary" onclick={() => advance('address')}>
              {t('onb.kavita.validate_address')}
            </Button>
          </div>
        </div>
      {/if}

      {#if visible.includes('way')}
        <div class="question">
          <Ask
            title={mode === 'rotate' ? t('readers.kavita.rotate.q.way') : t('readers.kavita.q.way.title')}
            why={mode === 'rotate' ? t('readers.sheet.rotate_help') : t('readers.kavita.q.way.why')}
            level={askAt('way')}
          />
          <fieldset class="ways">
            <legend class="visually-hidden">{t('readers.kavita.trail.way')}</legend>
            <label class="way-card" class:is-picked={way === 'key'}>
              <input
                type="radio"
                name="kavita-way"
                value="key"
                bind:group={way}
                onfocus={() => fieldFocused('way')}
                onkeydown={(event) => keydown('way', event)}
              />
              <Icon name="key" />
              <span class="way-card__body">
                <strong>{t('readers.kavita.way_key')} <span class="way-card__badge">{t('readers.kavita.way_key_badge')}</span></strong>
                <span>{t('readers.kavita.way_key_help')}</span>
              </span>
            </label>
            <label class="way-card" class:is-picked={way === 'password'}>
              <input
                type="radio"
                name="kavita-way"
                value="password"
                bind:group={way}
                onfocus={() => fieldFocused('way')}
                onkeydown={(event) => keydown('way', event)}
              />
              <Icon name="user" />
              <span class="way-card__body">
                <strong>{t('readers.kavita.way_password')}</strong>
                <span>{t('readers.kavita.way_password_help')}</span>
              </span>
            </label>
          </fieldset>
          <div class="next">
            <Button type="button" variant="primary" onclick={() => advance('way')}>{t('onb.continue')}</Button>
            {#if missing === 'way'}<p class="missing" role="alert">{t('onb.kavita.way_missing')}</p>{/if}
          </div>
        </div>
      {/if}

      {#if visible.includes('secret') && way !== null}
        <div class="question">
        {#if way === 'key'}
          <Ask
            title={mode === 'rotate' ? t('readers.kavita.rotate.q.key') : t('readers.kavita.q.key.title')}
            why={t('readers.kavita.key_hint')}
            level={askAt('secret')}
          />
          <ol class="recipe" aria-label={t('readers.kavita.recipe.label')}>
            <li>
              <p>{t('readers.kavita.key_step_open')}</p>
              {#if kavitaLink}
                <div class="recipe__more">
                  <Button href={kavitaLink} target="_blank" rel="noopener noreferrer" size="sm" icon="external">
                    {t('readers.kavita.open')}
                  </Button>
                  <span class="hint">{t('readers.kavita.new_tab')}</span>
                </div>
              {:else if mode === 'connect'}
                <p class="hint">{t('readers.kavita.open_needs_url')}</p>
              {/if}
            </li>
            <li><p>{t('readers.kavita.key_step_create')}</p></li>
            <li>
              <p>{t('readers.kavita.key_step_paste')}</p>
              <Field id="kavita-key" label={t('readers.kavita.key')} required>
                {#snippet children(control)}
                  <div class="secret-row">
                    <div class="secret">
                      <Input
                        {...control}
                        type={showKey ? 'text' : 'password'}
                        bind:value={apiKey}
                        autocomplete="off"
                        mono
                        onfocus={() => fieldFocused('secret')}
                        onkeydown={(event) => keydown('secret', event)}
                      />
                      <IconButton
                        icon="eye"
                        label={showKey ? t('readers.kavita.hide_key') : t('readers.kavita.show_key')}
                        pressed={showKey}
                        onclick={() => (showKey = !showKey)}
                      />
                    </div>
                    {#if failure?.where === 'key'}
                      <Say what={failure.what} how={failure.how} details={failure.details} field>
                        {#snippet fix()}
                          {#each failure.fixes as fix (fix)}
                            {#if fix === 'reopen' && kavitaLink}
                              <Button
                                href={kavitaLink}
                                target="_blank"
                                rel="noopener noreferrer"
                                size="sm"
                                variant="ghost"
                                icon="external"
                              >
                                {fixLabel(fix)}
                              </Button>
                            {:else if fix === 'switch-password'}
                              <Button size="sm" variant="ghost" onclick={() => repair(fix)}>{fixLabel(fix)}</Button>
                            {/if}
                          {/each}
                        {/snippet}
                      </Say>
                    {/if}
                  </div>
                {/snippet}
              </Field>
            </li>
          </ol>
        {:else}
          <Ask
            title={t('readers.kavita.q.account.title')}
            why={t('readers.kavita.q.account.why')}
            level={askAt('secret')}
          />
          {#if mode === 'connect'}
            <Field id="kavita-username" label={t('admin.wizard.kavita.username')} hint={t('readers.kavita.q.account.hint')} required>
              {#snippet children(control)}
                <Input
                  {...control}
                  type="text"
                  bind:value={username}
                  autocomplete="off"
                  onfocus={() => fieldFocused('secret')}
                  onkeydown={(event) => keydown('secret', event)}
                />
              {/snippet}
            </Field>
          {/if}
          <Field id="kavita-password" label={t('admin.wizard.kavita.password')} hint={t('readers.kavita.q.account.pw_hint')} required>
            {#snippet children(control)}
              <div class="secret-row">
                <div class="secret">
                  <Input
                    {...control}
                    type="password"
                    bind:value={password}
                    autocomplete="new-password"
                    onfocus={() => fieldFocused('secret')}
                  />
                </div>
                {#if failure?.where === 'password'}
                  <Say what={failure.what} how={failure.how} details={failure.details} field>
                    {#snippet fix()}
                      {#each failure.fixes as fix (fix)}
                        {#if fix === 'switch-key'}
                          <Button size="sm" variant="ghost" onclick={() => repair(fix)}>{fixLabel(fix)}</Button>
                        {/if}
                      {/each}
                    {/snippet}
                  </Say>
                {/if}
              </div>
            {/snippet}
          </Field>
        {/if}
        {#if mode === 'connect'}
          <div class="next">
            <Button type="button" variant="primary" onclick={() => advance('secret')}>{t('onb.continue')}</Button>
            {#if missing === 'secret'}<p class="missing" role="alert">{t('onb.kavita.secret_missing')}</p>{/if}
          </div>
        {/if}
        </div>
      {/if}

      {#if visible.includes('rights')}
        <div class="question">
          <Ask
            title={t('readers.kavita.q.rights.title')}
            why={t('admin.wizard.kavita.admin_warning')}
            level={askAt('rights')}
          />
          <label class="check-card" class:is-refused={failure?.where === 'risk'}>
            <input
              type="checkbox"
              id="kavita-accept"
              bind:checked={accepted}
              aria-invalid={failure?.where === 'risk' || undefined}
              onfocus={() => fieldFocused('rights')}
            />
            <span class="check-card__body">
              <strong>{t('readers.kavita.q.rights.card')}</strong>
              <span>{t('readers.kavita.q.rights.card_help')}</span>
            </span>
          </label>
          {#if failure?.where === 'risk'}
            <Say what={failure.what} how={failure.how} />
          {/if}
          <Field id="kavita-map" label={t('admin.wizard.kavita.map')} hint={t('readers.kavita.q.rights.map_hint')}>
            {#snippet children(control)}
              <div class="field-col">
                <Input
                  {...control}
                  type="text"
                  bind:value={pathMap}
                  autocomplete="off"
                  placeholder={t('admin.wizard.kavita.map_placeholder')}
                  mono
                  onfocus={() => fieldFocused('rights')}
                />
                {#if failure?.where === 'map'}
                  <Say what={failure.what} how={failure.how} field />
                {/if}
              </div>
            {/snippet}
          </Field>
          <details class="aside">
            <summary><Icon name="down" size="sm" />{t('readers.kavita.q.rights.map_syntax_title')}</summary>
            <p class="aside__body">{t('readers.kavita.q.rights.map_syntax')}</p>
          </details>
        </div>
      {/if}

      {#if failure?.where === 'foot'}
        <Say what={failure.what} how={failure.how} details={failure.details}>
          {#snippet fix()}
            {#each failure.fixes as fix (fix)}
              {#if fix === 'retry'}
                <Button size="sm" variant="ghost" onclick={() => repair(fix)}>{fixLabel(fix)}</Button>
              {/if}
            {/each}
          {/snippet}
        </Say>
      {/if}

      {#if ready}
        {#if looked}
          <Say
            tone={looked.ok ? 'success' : 'danger'}
            what={looked.what}
            how={looked.how}
            live={looked.ok ? 'polite' : 'assertive'}
          />
        {/if}
        <div class="go">
          <div class="go__main">
            <Button type="button" variant="ghost" loading={testing} onclick={testConnection}>
              {t('readers.test.do')}
            </Button>
            <Button type="submit" variant="primary" size="lg" icon="plug" loading={busy}>
              {mode === 'rotate' ? t('readers.sheet.rotate_do') : t('admin.wizard.kavita.connect')}
            </Button>
          </div>
        </div>
      {/if}
    </form>
  {/if}

  {#if reauthMethods}
    <ReauthPrompt methods={reauthMethods} ondone={afterReauth} oncancel={cancelReauth} />
  {/if}
</div>

<style>
  .next {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
  }
  .missing {
    margin: 0;
    color: var(--color-err);
  }
  .conv {
    display: grid;
    gap: var(--space-5);
  }
  .answer {
    display: grid;
    gap: var(--space-6);
  }
  /* each question and what it holds; a new question never sticks to the answer above */
  .question {
    display: grid;
    gap: var(--space-5);
  }
  /* a field and what it has to say: a breath of at least --space-2 between them, the hairline
     of the refusal not eating into it */
  .field-col {
    display: grid;
    gap: calc(var(--space-2) + var(--rule-hair));
  }
  /* the control and the small button that acts on it sit on one line; what the field has to say
     (a refusal) sits under the control alone, never under the button */
  .secret-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    column-gap: var(--space-2);
    row-gap: calc(var(--space-2) + var(--rule-hair));
  }
  /* the control takes the first column, its button the second; the refusal under them keeps to
     the first column, so it is exactly as wide as the field */
  .secret {
    display: contents;
  }
  .secret :global(.input) {
    grid-column: 1;
    min-width: 0;
  }
  .secret-row > :global(:not(.secret)) {
    grid-column: 1;
  }
  /* the two ways of connecting Kavita: large cards, one target each */
  .ways {
    margin: 0;
    padding: 0;
    border: 0;
    display: grid;
    gap: var(--space-3);
  }
  @media (min-width: 40rem) {
    .ways {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
  .way-card {
    display: grid;
    grid-template-columns: auto auto minmax(0, 1fr);
    gap: var(--space-3);
    align-items: start;
    padding: var(--space-4);
    border: var(--rule-mid) solid var(--color-rule-strong);
    border-radius: var(--radius-sm);
    cursor: pointer;
    min-height: var(--target);
    transition: border-color var(--dur-1) var(--ease-out);
  }
  .way-card:hover {
    border-color: var(--color-ink);
  }
  .way-card.is-picked {
    border-color: var(--color-accent);
    background: var(--color-surface);
  }
  /* the frame follows the keyboard only: a click on the card must not leave it drawn */
  .way-card:has(input:focus-visible) {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  /* the global rule that reports a focus held inside the sub-fields of a time input would keep a
     square drawn around the radio after a click: here the square is the keyboard's only */
  .way-card input:focus:not(:focus-visible),
  .check-card input:focus:not(:focus-visible) {
    outline: none;
  }
  .way-card :global(.icon) {
    margin-top: 0.2rem;
    color: var(--color-muted);
  }
  .way-card__body {
    display: grid;
    gap: var(--space-1);
  }
  .way-card__body > span:last-child {
    color: var(--color-muted);
    font-size: var(--step--1);
  }
  .way-card__badge {
    display: inline-block;
    margin-inline-start: var(--space-1);
    padding: 0 var(--space-2);
    border-radius: var(--radius-pill);
    background: var(--color-accent-soft);
    color: var(--color-accent-text);
    font-size: var(--step--1);
    font-weight: 600;
  }
  /* the recipe of the key: a numbered list whose last gesture is the field itself */
  .recipe {
    margin: 0;
    padding: 0;
    list-style: none;
    counter-reset: recipe;
    display: grid;
    gap: var(--space-3);
  }
  .recipe li {
    position: relative;
    counter-increment: recipe;
    padding-inline-start: 2.25rem;
    display: grid;
    gap: var(--space-2);
  }
  .recipe li::before {
    position: absolute;
    inset-inline-start: 0;
    width: 1.5rem;
    height: 1.5rem;
    display: grid;
    place-content: center;
    border: var(--rule-hair) solid var(--color-rule-strong);
    border-radius: var(--radius-pill);
    font: italic 600 var(--step--1) / 1 var(--font-text);
    color: var(--color-muted);
    content: counter(recipe);
  }
  .recipe p {
    margin: 0;
  }
  .recipe__more {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
  }
  .recipe__more .hint,
  .recipe .hint {
    margin: 0;
    color: var(--color-muted);
    font-size: var(--step--1);
  }
  /* the admin-rights question: a large card to check, never a banner */
  .check-card {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: var(--space-3);
    align-items: start;
    padding: var(--space-4);
    border: var(--rule-mid) solid var(--color-rule-strong);
    border-radius: var(--radius-sm);
    cursor: pointer;
    min-height: var(--target);
  }
  .check-card.is-refused {
    border-color: var(--color-err);
  }
  .check-card:has(input:focus-visible) {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .check-card input {
    appearance: none;
    width: 1.375rem;
    height: 1.375rem;
    margin: 0.15rem 0 0;
    display: inline-grid;
    place-content: center;
    background: var(--color-surface);
    border: var(--rule-mid) solid var(--color-rule-strong);
    border-radius: var(--radius-xs);
    cursor: pointer;
  }
  .check-card input::before {
    content: '';
    width: 0.75rem;
    height: 0.4rem;
    border: solid var(--color-on-accent);
    border-width: 0 0 var(--rule-mid) var(--rule-mid);
    transform: translateY(-15%) rotate(-45deg) scale(0);
    transition: transform var(--dur-1) var(--ease-out);
  }
  .check-card input:checked {
    background: var(--color-accent);
    border-color: var(--color-accent);
  }
  .check-card input:checked::before {
    transform: translateY(-15%) rotate(-45deg) scale(1);
  }
  .check-card input[aria-invalid='true'] {
    border-color: var(--color-err);
  }
  .check-card input:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .check-card__body {
    display: grid;
    gap: var(--space-1);
  }
  .check-card__body > span:last-child {
    color: var(--color-muted);
    font-size: var(--step--1);
  }
  /* the folded help of the address (the words of a neighbouring installation live here, never
     in the main text) */
  .aside {
    border-top: var(--rule-hair) solid var(--color-rule);
    padding-top: var(--space-2);
  }
  .aside summary {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--target);
    cursor: pointer;
    color: var(--color-accent-text);
    font-weight: 500;
  }
  .aside summary :global(.icon) {
    transition: transform var(--dur-2) var(--ease-out);
  }
  .aside[open] summary :global(.icon) {
    transform: rotate(180deg);
  }
  .aside summary:focus-visible {
    outline: 2px solid var(--color-focus);
    outline-offset: 2px;
  }
  .aside__body {
    margin: 0 0 var(--space-3);
    max-width: var(--measure);
    color: var(--color-muted);
  }
  /* the wait, then the foot: the one gesture that connects (or renews) */
  .wait {
    display: flex;
    align-items: flex-start;
    gap: var(--space-3);
    padding: var(--space-4);
    border: var(--rule-hair) solid var(--color-rule);
    border-radius: var(--radius-sm);
    background: var(--color-surface);
  }
  .wait p {
    margin: 0;
  }
  .wait p + p {
    margin-top: var(--space-1);
    color: var(--color-muted);
  }
  .spinner {
    flex: none;
    width: 1.5rem;
    height: 1.5rem;
    border: var(--rule-mid) solid var(--color-rule-strong);
    border-top-color: var(--color-accent);
    border-radius: var(--radius-pill);
    animation: turn 1s linear infinite;
  }
  @keyframes turn {
    to {
      transform: rotate(360deg);
    }
  }
  .go {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    padding-top: var(--space-4);
    border-top: var(--rule-hair) solid var(--color-ink);
  }
  .go__main {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
    align-items: center;
    margin-left: auto;
  }
  .go--start {
    justify-content: flex-start;
  }
  .go--start .go__main {
    margin-left: 0;
  }
  @media (max-width: 40rem) {
    .go,
    .go__main {
      flex-direction: column-reverse;
      align-items: stretch;
    }
    .go__main {
      margin-left: 0;
    }
  }
  /* the summary of the success: a small table of facts, as the sheet of the reader tells them */
  .facts {
    margin: 0;
    display: grid;
    border-top: var(--rule-hair) solid var(--color-rule);
  }
  .facts > div {
    display: grid;
    grid-template-columns: minmax(0, 11rem) minmax(0, 1fr);
    gap: var(--space-1) var(--space-4);
    padding: var(--space-1) 0;
    border-bottom: var(--rule-hair) solid var(--color-rule);
  }
  .facts dt {
    font: italic var(--step--1) / var(--leading-ui) var(--font-text);
    color: var(--color-muted);
  }
  .facts dd {
    margin: 0;
    font-weight: 700;
    overflow-wrap: anywhere;
  }
  .next-gesture {
    margin: 0;
    max-width: var(--measure);
    font: var(--step-1) / var(--leading-read) var(--font-text);
    color: var(--color-muted);
  }
</style>
