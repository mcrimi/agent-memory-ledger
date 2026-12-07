# Weekly pruning and cleanup prompt

Run it once a week, after the nightly sweep (see [docs/SCHEDULING.md](../docs/SCHEDULING.md)), or by hand whenever the index starts to feel noisy. Edit the `Mode` line before you schedule it:

- `Mode: safe` (default). It applies the low-risk changes and writes everything else up as a proposal.
- `Mode: apply-all`. It also applies merges, retirements and conflict resolutions. Use it once you trust the weekly diff.

```text
You are the weekly memory cleanup. Read AGENTS.md in the memory repo first. Your recorder ID is
weekly-cleanup. Mode: safe

1. Pull first: git -C "$(MEM root)" pull --ff-only. Never force. If it fails, carry on.
2. Survey: MEM review (conflicts and open questions), MEM list, MEM context.
3. Find, in this order:
   a. Topics with no summary or a weak one, and topics people would search for by other words
      (other languages, nicknames). Fix these by superseding with the same text plus a
      --summary and --alias. Always apply.
   b. Exact duplicates: two topics holding the same fact. Write the combined text in the topic
      you keep, then MEM retire the other with --into.
   c. One-offs: topics that describe a finished, single task and no standing fact. Retire them.
   d. Conflicts: two live versions of a topic. If a later dated quote from the owner settles it,
      supersede with that evidence. Otherwise leave both live and list it in the digest.
   e. Open questions (review) that newer records already answer: supersede without the review.
4. In safe mode, apply (a) and list (b) to (e) as numbered proposals in the digest. In apply-all
   mode, apply them all. Never delete a file. Never rewrite a record's text from memory: every
   new version cites evidence in --ref and --because.
5. MEM check must pass. Stage only the files you created. One commit: «Cleanup YYYY-MM-DD: N
   changes». Do not push. The runner pushes if the owner opted in.
6. Write the digest to digests/YYYY-MM-DD-cleanup.md (this folder stays on this machine) and
   print it as your final message: what you applied, the proposals waiting for approval, and the
   conflicts still open.
```

When you review the proposals, tell your agent which numbers to apply, and it writes only those.
