// The API answers in English. Each sentence it can send is mapped to a message key here, so the app shows it in the
// viewer's language; a sentence not listed is shown as written (and is a backlog item: see docs/i18n/qa-report-ru.md).
// Alias-free on purpose: node --test imports it directly.

export type ApiMessage = { key: string; values?: Record<string, string> };

// [pattern, message key under "api", names of the captured groups]
const quote = "['\"]?";
const rules: [RegExp, string, string[]?][] = [
  // the web client's own fallbacks
  [/^I can't reach the server\. Try again\.$/, "unreachable"],
  [/^Request failed\.$/, "requestFailed"],
  [/^Check the form\.$/, "checkForm"],
  // auth
  [/^Not signed in\.$/, "notSignedIn"],
  [/^Your role can't do this\.$/, "roleDenied"],
  [/^Wrong email or password\.$/, "wrongLogin"],
  [/^Sign-up is closed\. Ask an admin for an account\.$/, "signupClosed"],
  [/^An account with this email already exists\.$/, "accountExists"],
  [/^Enter a valid email address\.$/, "validEmail"],
  // not found
  [/^No such asset\.$/, "noAsset"],
  [/^No such evidence\.$/, "noEvidence"],
  [/^No such finding\.$/, "noFinding"],
  [/^No such plugin\.$/, "noPlugin"],
  [/^No such profile\.$/, "noProfile"],
  [/^No such run\.$/, "noRun"],
  [/^No such scan\.$/, "noScan"],
  [/^No such scope entry\.$/, "noScope"],
  // plugins and profiles
  [/^(.+) is disabled\.$/, "pluginDisabled", ["name"]],
  [/^(.+)'s image is missing\. Build it with: docker compose --profile plugins build$/, "imageMissing", ["name"]],
  [/^(.+) does not accept (\w+) targets\.$/, "notAccepted", ["name", "type"]],
  [/^(.+) can't run: it is disabled or its image is missing\.$/, "cantRun", ["name"]],
  [/^A profile named (.+) already exists\.$/, "profileExists", ["name"]],
  [/^Unknown plugin (.+)\.$/, "unknownPlugin", ["plugin"]],
  [/^Built-in profiles are read-only\.$/, "builtinReadOnly"],
  [/^(.+) in this profile is not available\.$/, "profilePluginUnavailable", ["plugin"]],
  [/^Config for (.+), which is not selected\.$/, "configNotSelected", ["plugin"]],
  [/^(.+) config: (.+)$/, "pluginConfig", ["plugin", "detail"]],
  [/^Select at least one plugin\.$/, "selectPlugin"],
  [/^Unknown (\w+): (.+)\.$/, "unknownFilter", ["what", "value"]],
  // scans and runs
  [/^The scan has finished\.$/, "scanFinished"],
  [/^Scan engine unavailable\.$/, "engineUnavailable"],
  [/^Database unreachable\.$/, "dbUnreachable"],
  [/^Stopped at (\d+) targets\.$/, "stoppedAtTargets", ["count"]],
  [/^Coverage incomplete: (\d+) plugin runs reported checks they could not run\.$/, "coverageIncomplete", ["count"]],
  [/^Cancelled before it started\.$/, "cancelledBeforeStart"],
  [/^Cancelled\.$/, "cancelled"],
  [/^No selected plugin accepts this target\.$/, "noPluginAccepts"],
  [/^No plugin run succeeded\.$/, "noRunSucceeded"],
  [/^Too much output: stopped after (\d+) events\.$/, "tooMuchOutput", ["count"]],
  [/^Could not store the plugin's output\.$/, "couldNotStore"],
  [/^Runner ended without a result\.$/, "runnerNoResult"],
  [/^Stopped at the plugin's time limit\.$/, "timeLimit"],
  [/^The evidence store is unreachable, so the content can't be shown right now\.$/, "evidenceStoreDown"],
  // scope
  [/^Intrusive plugins are disabled in this version of NYX\.$/, "intrusiveDisabled"],
  [/^(.+) is in scope for passive plugins only\. Allow active scanning on its scope entry first\.$/, "passiveOnly", ["target"]],
  [/^(.+) is not in scope\.$/, "notInScope", ["target"]],
  [/^(.+) is already in scope\.$/, "alreadyInScope", ["target"]],
  [/^Say who allowed this target and on what basis\.$/, "sayWhoAllowed"],
  [new RegExp(`^${quote}(.+?)${quote} is not a domain name\\.$`), "notDomain", ["value"]],
  [/^Write example\.com, not \*\.example\.com: a domain entry already covers its subdomains\.$/, "noWildcard"],
  [new RegExp(`^${quote}(.+?)${quote} is not an IP address or CIDR range\\.$`), "notIpOrCidr", ["value"]],
  [/^(.+) is too wide\. Use \/(\d+) or narrower\.$/, "tooWide", ["net", "prefix"]],
  [/^Unknown scope kind (.+)\.$/, "unknownScopeKind", ["kind"]],
  [new RegExp(`^${quote}(.+?)${quote} is not host:port\\.$`), "notHostPort", ["value"]],
  [/^Targets cannot contain spaces, line breaks or control characters\.$/, "badChars"],
  [/^URLs with @ or backslashes are refused: they can point somewhere other than they look\.$/, "urlRefused"],
  [new RegExp(`^${quote}(.+?)${quote} has no host\\.$`), "noHost", ["value"]],
  [/^Unknown target type (.+)\.$/, "unknownTargetType", ["type"]],
];

/** The message key (under "api") and values for a sentence the API sent, or null when the web does not know it. */
export function apiMessage(raw: string): ApiMessage | null {
  for (const [re, key, names] of rules) {
    const m = re.exec(raw);
    if (!m) continue;
    return names ? { key: `api.${key}`, values: Object.fromEntries(names.map((n, i) => [n, m[i + 1]])) } : { key: `api.${key}` };
  }
  return null;
}
