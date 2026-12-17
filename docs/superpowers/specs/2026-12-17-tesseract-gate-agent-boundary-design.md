# tesseract-gate, sub-project 2: the agent boundary

Status: design, for the owner's approval. Date: 2026-12-17. Builds on the core
(`2026-12-16-tesseract-gate-core-design.md`, "the core spec" below), which
section 13 already sketches this boundary in.

Decisions are marked by who made them: **[user]** for the owner's answers in
the design conversation, **[our call]** for a proposal the owner did not
correct and may still veto, **[spec]** for what the core spec fixed.

## 1. Intent

The owner asked at the start that the gate guard "first of all itself, then the
entries and exits of the system it is installed on". The core guards files,
code and git pushes. This sub-project guards the boundary that AI agents open:
an agent such as Claude Code reads files and web pages, runs tools and talks to
its model provider, all as the owner's user, so it can carry a secret out,
bring a poisoned input in, or change the gate itself without the owner seeing.

## 2. Goals, non-goals, anti-goals

Goals, as the owner chose them **[user]**:

- **G1. The agent must not touch the gate.** A tool call that reads or changes
  the gate's home (keys, config, log, quarantine, trust, feed, local
  overrides and releases), the gate's installed code, or the agent's own hook
  settings, or that uninstalls or stops the gate, is refused. Reading is
  refused too: the service key has no passphrase.
- **G2. Secrets must not go out through the agent.** Everything the agent sends
  to its model provider leaves the machine:
  - a prompt that holds a secret is blocked;
  - a tool call that would carry a secret to another party is refused;
  - a secret in what the agent reads (a tool's output) is withheld before the
    model sees it, because that output goes to the provider too **[our call]**.
- **G3. Poisoned inputs are held back.** A tool output that matches the signed
  threat lists is replaced by a short notice before the model sees it, and is
  kept in quarantine for the owner **[our call]**.
- **G4. Read-only while the gate is down** **[user]**. While the gate cannot
  vouch for anything, the agent may still read and search files in its
  project, unchecked. Shell commands, writes, web access and MCP tools are
  refused until the gate is healthy.
  - **A project is a real project folder [user].** A session started in `~`, in
    `/`, or in any folder above `~` has none, and reads nothing unchecked.
  - **Prompts.** The owner's prompts still pass, unchecked, because they come
    from the owner **[our call]**.
  - **Session tools.** Tools that only talk to the owner or manage the session
    also pass, so a gate that is down can still say so **[our call]**.
- **G6. No blind spot passes silently [user].** Some output reaches the model
  where no hook can rewrite it:
  - a tool call that fails;
  - files @-mentioned in a prompt;
  - events from long-running monitors.

  Where it can be seen and holds a stopping secret or a threat, the gate stops
  the agent's turn before the next model call, and tells the owner to rewind.
  @-mentioned files go through Read, where they are checked. Monitor events
  stay a documented limit.
- **G5. Every decision is logged**, as in the core **[spec]**.

Non-goals:

- **Checking the code the agent runs** (scripts and commands it writes or
  downloads). The owner left this out **[user]**: an agent writes and runs code
  all the time, and `gate run` stays for code the owner runs.
- **Agents other than Claude Code**, for now **[our call]**.
- **A home-made prompt-injection detector.** It would miss what is new and
  raise false alarms on the rest. Known injection phrases are published as
  `quarantine_literal` advisories, like any threat **[our call]**.
- **The network boundary**, which is sub-project 3.
- **What goes to the model provider directly.** Hooks see prompts and tool
  events, never the provider's traffic.

Anti-goals: what would make this a failure even if it worked.

- A message, log entry, alert or report that shows a secret or a poisoned
  input's content.
- The gate approving anything on Claude Code's behalf. The hook only ever
  refuses or withholds; it never answers "allow", so Claude Code's own
  permission rules and prompts stay in force.
- The gate resisting its owner: from their own terminal, the owner can always
  remove the hook by hand.

## 3. Constraints

From Claude Code's hooks documentation (code.claude.com/docs/en/hooks), read
on 2026-12-17:

- **The events.** `UserPromptSubmit` can block a prompt, but cannot edit it.
  `PreToolUse` can refuse a tool call (`permissionDecision: "deny"`, with a
  reason that Claude sees) or rewrite its input. `PostToolUse` cannot undo a
  call, but `updatedToolOutput` replaces the output before Claude sees it;
  the value must keep the tool output's shape.
- **What the hooks cover.** MCP tools pass through the same events, named
  `mcp__<server>__<tool>`. Hooks never see the provider request.
- **When a hook fails.** A hook that crashes, is missing or times out lets the
  action through, unless its entry sets `"onFailure": "block"` (Claude Code
  2.1.295 or later). Hooks for one event run in parallel.
- **Timeouts.** The default is 600 s for command hooks and 30 s for
  `UserPromptSubmit`.

Measured on the owner's Mac: a warm Python start with the gate's imports takes
about 0.06 s, and opening the gate on a small home takes about 0.01 s.

## 4. Approaches

- **A. One hook command per event, chosen [user].** Claude Code runs
  `gate agent hook` on each prompt, tool call and tool result. It costs about
  0.1 s a call, nothing runs between calls, and it updates only through
  root-signed releases.
- **B. A local gate service with HTTP hooks.** A few milliseconds a call, but it
  is a daemon to install and keep running, its local port is a new surface any
  program can reach, and when it stops everything rests on Claude Code's
  failure setting.
- **C. A Claude Code plugin bundling the hooks.** The same runtime as A, but
  plugins update through their own channel, which goes around the rule that
  the gate's code changes only through root-signed releases.

## 5. Design

### 5.1 The boundary and its kinds [spec §13]

The adapter is boundary `agent`, with three kinds:

| Claude Code event | Request direction, kind | content checked | subject |
|---|---|---|---|
| `UserPromptSubmit` | `out`, `prompt` | the prompt text | `prompt` |
| `PreToolUse` | `out`, `tool_call` | the tool input, serialised | the tool name |
| `PostToolUse` | `in`, `tool_result` | the tool output, serialised | the tool name |

**The one change to the core.** `decide`'s closed list of kinds (`KINDS`)
gains these three [our call]. Their rules are the existing rules for each
direction, and no boundary is named in `decide`, as the core spec asks:

- `prompt` and `tool_call` follow the outgoing rules (rule 7). A stopping
  secret finding gives `ask` with `secret_stop`, and an override held for that
  finding lifts it, as for `gate out`.
- `tool_result` follows the incoming rules for a non-code kind (rule 6). A
  threat finding gives `quarantine`.

No automatic advisory comes from this boundary; the closed evidence list of
core section 7.2 is unchanged.

### 5.2 Checkers, one per kind

**`out`/`prompt`** runs the secret scan of core section 9 on the prompt text.

**The gate's own source must not match its own rules [our call].** The
root-key marker (`TESSERACT-GATE-KEY-ROOT`, in `crypto.py`'s markers and in
the `gate-root-key` rule of `checks/secrets.py`) and the secret vectors in the
tests appear literally in the gate's source today. Without a fix:

- an agent working on the gate would be refused for good, since the
  `gate-root-key` finding can never be overridden;
- a push of the repository through the pre-push hook would stop too.

This sub-project therefore changes the core so that those strings are built
from parts at run time and in the tests, and no file of the gate matches its
own rules. New fixtures follow the same rule. The release digest changes with
it.

**`out`/`tool_call`** has two parts.

1. **Self-protection (G1).** It looks for any protected path, and for any
   command that uninstalls the gate or edits hook settings, in the tool input.
   - For file tools (Read, Write, Edit, MultiEdit, NotebookEdit, Glob, Grep)
     it looks at the path fields, resolved.
   - For Bash, and for MCP tools, it looks at the input text, with the forms a
     path is commonly written in: absolute, `~/`, `$HOME`, `$GATE_HOME`.
   - The protected paths are:
     - the gate's home;
     - in release mode, the installed package and the `gate` executable;
     - every Claude Code settings file that can hold hooks: `~/.claude/settings.json`,
       `~/.claude/settings.local.json`, and any `.claude/settings.json` or
       `.claude/settings.local.json` in a project;
     - managed settings.

   A match is a stopping finding with a new rule, `gate-self`, that cannot be
   overridden. This is a check on text: it stops slips and naive attempts, not
   a determined agent, which is the core spec's own limit (core section 3,
   "Bypass").
2. **Secrets (G2).** It runs the secret scan on the input of every tool that
   sends to another party: WebFetch, WebSearch, every MCP tool, and Bash. A
   secret in a shell command line is refused whatever the command, since it
   also lands in shell history and logs. File writes are left to `gate out`
   and the pre-push hook.

**`in`/`tool_result`** has two parts.

1. **Secrets (G2).** Stopping secret findings are withheld from the output (see
   5.3). Warning-level rules (`password-assignment`, `jwt`, `high-entropy`) do
   not withhold, because they would mangle hashes and identifiers in ordinary
   output.
2. **Threats (G3).** The threat lists are run on the output:
   - literals on the content;
   - the name rules on the file name, for file tools;
   - blocked digests on the file's bytes for Read, hashed from the file
     itself, since Read's output adds line numbers.

### 5.3 What the hook answers

On every verdict the hook writes the decision to the log first, as the core
requires.

| event | verdict | answer to Claude Code |
|---|---|---|
| `UserPromptSubmit` | `ask` or `deny` | `{"decision": "block", "reason": …}`. The reason, shown to the owner, names the rule and the finding id and says how to override; it never shows the secret. |
| `PreToolUse` | `ask` or `deny` | `permissionDecision: "deny"`, with a reason Claude sees: the rule names and ids, and for `gate-self` that the gate guards its own files. |
| any | `allow` | nothing. The hook never answers "allow". |
| `PostToolUse` | `quarantine` | `updatedToolOutput`: the output's shape, with its text replaced by a notice naming the rule and the quarantine id. A copy of the output is kept in quarantine with boundary `agent`; nothing in the owner's project is moved. |
| `PostToolUse` | `allow` with stopping secret findings | `updatedToolOutput` with each matched secret replaced by `[secret withheld by tesseract-gate: <rule> <id>]`. |

**Overrides.** The agent cannot override anything: overrides need the owner at
a terminal with the sign key, and an agent's shell is not a terminal. The
owner overrides a false positive with the same `gate out --override ID` that
`gate out` uses, and the override holds for that finding on this machine
**[our call]**.

**A consequence to accept.** An agent cannot edit a line it never saw. To
change a file's secret lines, the owner edits them, or overrides that finding.

### 5.4 Blind spots (G6)

Only `PostToolUse` can replace output, and only for a call that succeeded.

- **A failed call.** For a failed call (any tool, including a Bash command
  that exits non-zero), the text the model receives is checked where a hook
  sees it: in `PostToolUseFailure`'s `error` text and in `PostToolBatch`,
  which sees the batch the model is about to receive. If that text holds a
  stopping secret or a threat, the hook stops the turn (`continue: false`).
  It tells the owner which rule matched, never the secret, and that the text
  is already in the session's history, so they should rewind (Esc Esc) before
  continuing. The decision is logged like any other, with direction `in`,
  kind `tool_result`.
- **@-mentioned files.** `gate agent install` sets
  `CLAUDE_CODE_DISABLE_FILE_MENTIONS=1` in the settings' `env`, so a mentioned
  file is read through Read and checked.
- **Monitor events** arrive as notifications, not tool results. No hook sees
  them, and the README says so.

### 5.5 Read-only while down (G4)

There are two ways the gate can be down, and both must give the owner's
choice.

- **The gate runs but is unhealthy.** The hook answers by tool, as the owner
  chose.
  - Read, Glob and Grep inside the session's project directory pass,
    unchecked.
    - The project directory is the session's working directory, unless that
      is `~`, `/` or a folder above `~`, in which case there is none and no
      read passes [user].
    - Self-protection still applies to these reads, since it needs no trust
      state.
    - Search goes through Grep and Glob. Shell commands stay refused, because
      a check on a command's text is too weak to call it read-only
      [our call].
  - Tools that only talk to the owner or manage the session pass [our call]:
    asking the owner a question, entering and leaving plan mode, the to-do
    list, finding a deferred tool, loading a skill, starting a subagent (whose
    own calls are hooked the same way), and handing back a subagent's report.
    The builder fixes the exact names. Monitor runs commands and is refused.
  - Every other tool call is refused, with the health reasons.
  - Tool outputs pass unchanged, since the gate vouches for nothing.
  - Prompts pass.
- **The hook does not run** (crash, missing install, timeout). Only Claude
  Code's failure setting acts, and without the hook nothing can tell a project
  from `~`. So `gate agent install` writes the entries so that:
  - prompts and the session tools fail open;
  - the read tools fail closed with everything else [our call, from the
    owner's project rule].

  Read-only access is therefore the mode of a gate that runs but is
  unhealthy; a gate that cannot run at all stops every tool but those that
  talk to the owner.

**The settings `gate agent install` writes**, merged into the owner's
`~/.claude/settings.json` and keeping every existing hook (the owner has a
`Stop` hook today):

- `UserPromptSubmit`: `gate agent hook`, failing open.
- `PreToolUse`, matcher for the session tools: `gate agent hook`, failing open.
- `PreToolUse`, every other tool (the read tools included):
  `gate agent hook` with `"onFailure": "block"`.
- `PostToolUse`, `PostToolUseFailure` and `PostToolBatch`, every tool:
  `gate agent hook`, failing open. If it does not run, the tools were already
  refused by their `PreToolUse` entry.
- `env`: `CLAUDE_CODE_DISABLE_FILE_MENTIONS=1` (G6).

`gate agent install` refuses to run where Claude Code is older than the
version that has `onFailure`, and needs the owner at a terminal.
`gate agent uninstall` removes exactly what install wrote. Both print what
they changed.

### 5.6 Logging and alerts

- **Log entries.** Every decision is logged: boundary `agent`, the kind, the
  tool name as subject, the digest and size of the content, the verdict,
  reasons and findings, never content. A busy session logs thousands of entries
  a day. The log has no rotation yet (a core decision), so this is noted for
  later.
- **Alerts.** Three new kinds go through the existing machinery, merged by key
  and capped per kind:
  - `agent_refused` for a `gate-self` finding;
  - `agent_withheld` for a quarantined output;
  - `agent_down` for read-only mode.

  A withheld secret is logged but not alerted: it is the system working as
  meant, and it would be frequent.

### 5.7 Installing

The owner runs `gate agent install` on each machine where an agent runs. It
is never done by the gate itself (core anti-goal: no self-spreading). The
hook command is the installed `gate`, found by absolute path when installing.

## 6. Testing

- **Event fixtures:** recorded hook payloads (JSON as Claude Code sends it) for
  each event and for Read, Write, Edit, Bash, WebFetch, WebSearch and one MCP
  tool. For each, the expected answer and the logged decision.
- **Secrets:** a prompt, a Bash command, a WebFetch URL and an MCP input
  carrying the core's secret vectors are each refused, and the answer, the log,
  the alerts and the report never contain the secret.
  - Read on a `.env` file returns the same output shape with the secret
    withheld.
  - An override lifts exactly that finding.
- **Self-protection:** reads and writes of each protected path, in each written
  form, are refused, including through Bash. A dev-mode (editable) install does
  not protect its source.
- **Threats:** a literal, a name and a blocked digest each give a replaced
  output and a quarantine copy.
- **Blind spots:**
  - a failed Bash call whose error text holds a secret stops the turn, and the
    message names the rule, not the secret;
  - the install sets the file-mention variable.
- **The gate's own source:** the gate's repository, scanned with the gate's
  own secret rules, gives no stopping finding.
- **Read-only mode:**
  - an unhealthy gate passes Read inside the project and refuses Read outside
    it and every other tool;
  - a session started in `~` or `/` reads nothing;
  - the session tools pass;
  - the settings install validates against the documented schema, keeps the
    owner's other hooks, and splits fail-open from fail-closed as in 5.4;
  - uninstall restores the file.
- **The hook never prints "allow".** A property test over random payloads
  checks that its answer is either nothing, a refusal or a replaced output,
  and that it never raises.
- **Speed:** the median `PreToolUse` call on a small home is measured and kept
  under 0.2 s on the owner's Mac (reported, not a CI gate).

## 7. Left to the builder

- The exact names of the session tools that pass while the gate is down.
- Which of `PostToolUseFailure` and `PostToolBatch` carries the text the model
  receives, for each tool, and how `continue: false` is answered there.

- The matcher pattern that selects "every other tool". Check whether Claude
  Code's matcher accepts a negative lookahead; otherwise list the known tool
  names and `mcp__.*`.
- The exact output shape per tool for `updatedToolOutput`, and a generic
  walker that withholds inside every string leaf while keeping the shape.
- The forms of path and the uninstall commands the self-protection check
  knows.
- How the Claude Code version is read for the `onFailure` check.
- How a quarantined tool output is stored (as a document payload with
  boundary `agent`), and how `gate quarantine show` presents it.
