# Setup prompt

Paste everything in the box below into any AI agent that can run commands on your computer (Claude Code, Codex, Gemini CLI, Cursor, or similar). It sets up your memory and asks you three questions. You don't need to know git.

```text
Set up a private personal memory for me, using the template at
https://github.com/mcrimi/agent-memory-ledger. Work step by step and explain each step in one plain sentence.

1. Check that git, python3 (3.8 or later) and the GitHub CLI (gh) are installed, and that gh is
   logged in (gh auth status). If something is missing, tell me how to install it for my system
   and wait. If I don't want gh, ask me to click «Use this template» on the GitHub page, choose
   «Private», name it my-memory, and give you the new repo's address.
2. Create my private copy and clone it to ~/my-memory:
     gh repo create my-memory --private --template mcrimi/agent-memory-ledger --clone
   (run it from my home folder). Never make the repo public.
3. Run ./install.sh inside ~/my-memory. If I use Claude Code, run ./install.sh --hooks so every
   session starts with my memory. On Windows, do all of this inside WSL.
4. Read ~/my-memory/AGENTS.md. Register yourself as an actor with the mem register command.
5. Ask me these questions one at a time, and wait for each answer:
   a. Which sources may you read to seed my memory (email, documents, notes, chat history), and
      which must you leave alone?
   b. Which AI agents will share this memory? Each gets the skill read-only; one of them, or a
      scheduled task, runs the nightly sweep in prompts/dream-sweep.md.
   c. Besides passwords, card numbers and contact details (never stored), are there topics I
      don't want stored at all?
6. Seed the memory from what I allowed, following AGENTS.md: owner's words as quotes, a precise
   --ref for each record, nothing sensitive in commit messages. Show me the list of topics before
   you commit. Push only when I say so.
7. If your harness can schedule tasks, offer to schedule prompts/dream-sweep.md every night.
8. Finish with three example phrases I can use with any agent from now on.
```

## Without an agent

1. Open https://github.com/mcrimi/agent-memory-ledger, click **Use this template**, then **Create a new repository**. Pick **Private** and a name such as `my-memory`.
2. On your computer, open a terminal and run, with your GitHub user name in place of `YOU`:

   ```sh
   curl -fsSL https://raw.githubusercontent.com/mcrimi/agent-memory-ledger/main/install.sh | sh -s -- YOU/my-memory
   ```

3. Open your agent and say: «Read AGENTS.md in ~/my-memory and help me seed my memory.»
