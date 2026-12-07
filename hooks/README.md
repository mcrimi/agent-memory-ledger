# Hooks

The hardest part of agent memory is getting the agent to look. Hooks take that decision away.

| Hook | Command | Effect |
|---|---|---|
| Session start | `mem context` | The agent starts every session with your instructions, preferences and the index of topics. |
| Each prompt | `mem recall --stdin-json` | Before each message, a quick search adds up to four clearly matching topics, or nothing. Identity is never included. |

`./install.sh --hooks` merges both into `~/.claude/settings.json` (Claude Code) and keeps any hooks you already have. `./install.sh --uninstall` removes them. `claude-code-settings.json` here shows the result if you prefer to edit by hand.

Other harnesses: run `mem context` from whatever startup instruction they support (a rules file, a system prompt, a session-start script), and `mem recall` from a pre-prompt hook if they have one. Add `--semantic` to `recall` once the optional extra is installed (`docs/SEMANTIC-SEARCH.md`).
