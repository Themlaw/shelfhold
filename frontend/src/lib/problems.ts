// What the error component shows (EF-UX-003): the stable code, the text, the cause and the action of
// an `application/problem+json` body, or, when the answer is not one the server wrote (a proxy page,
// a network failure, an unreadable body), a generic text and the request identifier to report.
// (Not in `api/`: that folder is generated and emptied by `open-api/generate.sh`.)
import { t } from '#lib/i18n/index.ts';

export interface ProblemView {
  /** The stable code of the catalog; null when the answer carried none we can trust. */
  code: string | null;
  /** The closed word a code carries when it refuses for one reason among several
   * (`target.exchange_failed`: `unreachable`, `key_refused`…); null when there is none. */
  reason?: string | null;
  title: string;
  cause: string | null;
  action: string | null;
  /** The identifier a person can report; always shown when there is one. */
  requestId: string | null;
  /** The HTTP status the problem body states (401, 403…), when it states one. */
  status?: number | null;
}

const CODE = /^[a-z][a-z0-9_.]{0,63}$/;
const REASON = /^[a-z0-9_]+$/;
const MAX_TEXT = 500;
const REQUEST_ID_HEADER = 'X-Request-ID';

function text(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  const trimmed = value.trim();
  return trimmed ? trimmed.slice(0, MAX_TEXT) : null;
}

function statusOf(value: unknown): number | null {
  return typeof value === 'number' && Number.isInteger(value) && value >= 100 && value <= 599 ? value : null;
}

/** An answer with no usable code: the generic text, and the request id when we have one. */
export function genericProblem(requestId: string | null = null): ProblemView {
  return {
    code: null,
    reason: null,
    title: t('problem.generic'),
    cause: null,
    action: null,
    requestId: text(requestId)
  };
}

/** The view of a parsed body; `headerRequestId` backs up a body that does not carry one. */
export function problemView(body: unknown, headerRequestId: string | null = null): ProblemView {
  const record = body !== null && typeof body === 'object' ? (body as Record<string, unknown>) : {};
  const requestId = text(record.request_id) ?? text(headerRequestId);
  const code = text(record.code);
  const title = text(record.title);
  if (code === null || !CODE.test(code) || title === null) return genericProblem(requestId);
  // the closed word of a refusal that has more than one (`target.exchange_failed`): the server
  // sends it as an extension, never free text
  const rawReason = text(record.reason);
  const reason = rawReason !== null && REASON.test(rawReason) ? rawReason : null;
  return {
    code,
    reason,
    title,
    cause: text(record.cause),
    action: text(record.action),
    requestId,
    status: statusOf(record.status)
  };
}

/** The refusals of a request that a person can do something about, told in a sentence of ours
 * (no code, no cause, no incident number to read out): a child may not ask for a title that is not
 * one of her results, and an approval can find nothing to fetch. Any other problem is unchanged. */
export function requestProblem(view: ProblemView): ProblemView {
  const sentence =
    view.code === 'request.kind_not_allowed'
      ? t('problem.request_kind_not_allowed')
      : view.code === 'request.unresolved'
        ? t('problem.request_unresolved')
        : null;
  return sentence === null
    ? view
    : { code: null, reason: null, title: sentence, cause: null, action: null, requestId: null, status: view.status };
}

/** The view of a failed response: reads the body only when it is a problem+json, never throws. */
export async function problemFromResponse(response: Response): Promise<ProblemView> {
  const requestId = response.headers.get(REQUEST_ID_HEADER);
  const type = response.headers.get('content-type') ?? '';
  const status = statusOf(response.status);
  if (!type.startsWith('application/problem+json')) return { ...genericProblem(requestId), status };
  try {
    const view = problemView(await response.json(), requestId);
    return { ...view, status: view.status ?? status };
  } catch {
    return { ...genericProblem(requestId), status };
  }
}
