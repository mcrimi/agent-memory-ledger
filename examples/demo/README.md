# Demo store

Everything here is fictional. «Sam Example» doesn't exist, and neither does any fact below.

Try it from the repository root:

```sh
export MEMORY_STORE=examples/demo
python3 memory.py context                        # the brief an agent loads
python3 memory.py search friday meeting          # ranked word search
python3 memory.py read preferences/meeting-times --history   # a superseded record
python3 memory.py review                         # a conflict and an open question
python3 memory.py read projects/book-club        # a retired topic, folded into preferences/books
python3 memory.py search allergy --category identity         # the sensitive category, on request only
unset MEMORY_STORE
```

| Topic | Shows |
|---|---|
| `preferences/meeting-times` | A quote superseded by a later correction |
| `projects/half-marathon` | A conflict: two live versions, April and May |
| `projects/garden-shed` | An open question (`review`) |
| `projects/book-club` | A retired topic folded into `preferences/books` |
| `projects/language-learning` | An agent's inference, with the agent as source |
| `preferences/units` | An import from a document actor |
| `preferences/coffee` | Aliases that make «café» and «espresso» findable |
| `identity/allergies` | The sensitive category, hidden from the brief |
