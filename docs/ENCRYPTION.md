# Encryption

**TL;DR:** keep the repo private, and turn on git-crypt for `memories/identity/` and `transcripts/`. GitHub and any clone without the key see ciphertext. Checkouts you unlock see plain text, so search, the brief and the nightly sweep work as before.

## What a private repo already gives you

A private GitHub repo is readable by you, by collaborators you add, by GitHub itself, and by any token or app with access to your account. For most preferences and project notes that's acceptable. For health, family, legal documents and full chat transcripts, I want one more layer: if the account or a token leaks, those files should still be unreadable.

## Options

| Tool | How it works | Search on the encrypted files | Fit here |
|---|---|---|---|
| **git-crypt** | A git filter. Files matching `.gitattributes` are encrypted when committed and decrypted on checkout. One symmetric key, or GPG users. | Works in unlocked checkouts (plain text on disk). Locked checkouts skip those files and say so. | **Recommended.** Transparent for agents once unlocked. |
| **age** | Encrypt individual files (`file.md.age`) with a public key. Small and modern. | Only after an explicit decrypt step. Diffs and grep see bytes. | Good for a handful of documents you rarely read. Awkward for records agents read daily. |
| **SOPS** | Encrypts values inside YAML, JSON, ENV or INI files, using age, PGP or a cloud KMS. | Keys stay readable, values don't. Markdown is treated as one binary blob. | Built for config secrets, not prose. |
| **Full-disk or encrypted volume** | Protects the copy on your laptop. | Unaffected. | Do it anyway. It does nothing for the copy on GitHub. |

## Set up git-crypt

```sh
# once, in your memory checkout
brew install git-crypt            # macOS; Debian or Ubuntu: sudo apt install git-crypt
scripts/encrypt.sh init           # encrypts memories/identity and transcripts (or: init all)
git commit -m "Encrypt identity and transcripts"
scripts/encrypt.sh export-key ~/memory.key   # store it in your password manager, never in the repo
```

From then on, new files in those folders reach GitHub encrypted. Check any time with:

```sh
scripts/encrypt.sh verify         # fails if something that should be encrypted is committed in plain text
```

On each machine where an agent needs those records:

```sh
git clone ... && cd my-memory
scripts/encrypt.sh unlock ~/memory.key
```

A clone that isn't unlocked still works. `mem check` reports «N locked (encrypted)», the brief counts them, and search tells the agent that locked records exist without guessing at them. Actors and the other categories stay readable.

## Trade-offs

- **Metadata stays visible.** git-crypt encrypts file contents only. File names (which contain the topic key), folder names, commit messages, file sizes and dates are readable to anyone who can see the repo. Use neutral keys in `identity/` (`identity/medical` rather than something descriptive) and neutral commit messages. The sweep prompt already asks for that.
- **History before encryption stays plain.** Turning git-crypt on protects new commits. Files committed earlier keep their plain-text versions in history. If that matters, start a fresh repo and copy the files in after `init`.
- **No revocation.** Anyone who ever had the key can decrypt everything committed with it. To rotate, create a new repo with a new key.
- **Key distribution is the real decision.** Every machine or cloud agent that unlocks the repo can read everything in scope. Give the key only to the machines that need identity or transcripts, typically your laptop and the one running the sweep. Other agents get a locked clone and lose nothing they should have had.
- **Encrypt everything?** `scripts/encrypt.sh init all` covers the whole `memories/` tree. Then any agent without the key sees no memory at all. That's the safest option and the least useful one; I keep instructions, preferences and projects readable.
- **Derived data stays local.** The semantic search cache in `.cache/` (gitignored) holds vectors for whatever was searched, identity included when named. Vectors aren't plain text, but treat them as sensitive and never commit them.
- **Merge conflicts on encrypted files** show up as binary conflicts. Rare here, because every write is a new file.

## Recovery

Lose the key and the encrypted files are gone for good. Keep it in your password manager and one offline backup.
