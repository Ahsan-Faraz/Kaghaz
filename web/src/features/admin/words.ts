import type { ApiKey, AuditAction, AuditEntry, Role } from "@/lib/api/client";

/** Why the scan stopped a file, for someone who doesn't know its rules. */
const REASONS: Record<string, string> = {
  cancels_instructions: "Tells a reader to ignore its instructions",
  addresses_an_ai: "Speaks to an AI, not to a person",
  asks_for_hidden_data: "Asks for hidden or other people's data",
  imitates_chat_markup: "Imitates the code used in AI chats",
  controls_this_app: "Tries to steer Kaghaz itself",
  hidden_characters: "Has invisible characters between the letters",
  hidden_text_no_contrast: "Is hidden: same colour as the page",
  hidden_text_tiny: "Is hidden: too small to read",
  hidden_text_off_page: "Is hidden: outside the edge of the page",
  model_suspects: "Looked planted to the AI model. The model is often unsure",
};

export const reason = (rule: string) => REASONS[rule] ?? "Looks planted";

export const ROLES: Record<Role, { name: string; may: string }> = {
  viewer: { name: "Viewer", may: "Asks questions and reads the firm's notices." },
  consultant: {
    name: "Consultant",
    may: "Also adds notices and case files, and drafts replies.",
  },
  admin: { name: "Admin", may: "Also manages people, keys, held files and reported mistakes." },
};

export type KeyState = "works" | "cancelled" | "expired";

export function keyState({ revoked_at, expires_at }: ApiKey, now = Date.now()): KeyState {
  if (revoked_at) return "cancelled";
  return Date.parse(expires_at) <= now ? "expired" : "works";
}

const DID: Record<AuditAction, string> = {
  "tenant.registered": "Opened the firm's account",
  "auth.login_succeeded": "Signed in",
  "auth.login_failed": "Failed to sign in",
  "auth.logout": "Signed out",
  "auth.refresh_reuse_detected": "Signed out by Kaghaz: an old session was used again",
  "user.created": "Added",
  "user.role_changed": "Changed the role of",
  "user.turned_off": "Turned off the account of",
  "user.turned_on": "Turned on the account of",
  "document.uploaded": "Added a file",
  "document.held": "Added a file that was held",
  "document.released": "Released a held file",
  "document.rejected": "Rejected a held file",
  "answer.reported": "Reported a wrong answer",
  "answer_report.confirmed": "Confirmed a reported mistake",
  "answer_report.rejected": "Closed a report: the answer was right",
  "answer_report.promoted": "Made a mistake into a test",
  "notice.read_requested": "Had a notice read again",
  "notice.reply_drafted": "Drafted a reply to a notice",
  "case.facts_corrected": "Corrected the details of a case",
  "agent.started": "Started a task",
  "agent.tool_used": "Task",
  "agent.tool_refused": "Task: a step was refused",
  "agent.tool_approved": "Agreed to a step of a task",
  "agent.tool_declined": "Said no to a step of a task",
  "api_key.created": "Made the key",
  "api_key.revoked": "Cancelled the key",
  "notice.read_by_key": "Read a notice",
};
const STEPS: Record<string, string> = {
  search_law: "searched the law",
  get_section: "read a section",
  compare_versions: "compared two years",
  extract_notice: "read the notice",
  calculate_deadline: "counted a deadline",
  draft_reply: "drafted a reply",
};

/** One log entry as a sentence. `names` holds people and keys by id. */
export function describeEntry(
  { action, target }: Pick<AuditEntry, "action" | "target">,
  names: ReadonlyMap<string, string>,
): string {
  const [kind, id = "", detail = ""] = (target ?? "").split(":");
  if (action === "agent.tool_used") return `Task: ${STEPS[detail] ?? "took a step"}`;
  if (kind !== "user" && kind !== "api_key") return DID[action];
  const name = names.get(id) ?? (kind === "user" ? "someone" : "that has since been removed");
  const to = action === "user.role_changed" ? ` to ${detail}` : "";
  return `${DID[action]} ${name}${to}`;
}
