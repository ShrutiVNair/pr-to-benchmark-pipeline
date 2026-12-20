# The interface skeleton

How the pipeline handles pull requests that add a new public interface, and the trade-offs we argued through.

## The problem

Each task reuses the PR's own tests as a hidden grader. That works directly when the PR changes code that already exists, because the tests call functions the agent can already see. Any correct fix passes.

It breaks when the PR adds **new** public modules, classes or functions. The hidden tests import those new names by exact path, for example:

```python
from mypkg.storage.backend import StorageBackend
```

If the agent puts a correct implementation in `mypkg/store.py` instead, the tests cannot import it and the attempt scores 0. The grade then measures whether the agent guessed the file and symbol names, not whether it solved the problem.

## The decision rule: interface stability

The task type (bug fix, feature, API extension) is metadata only. It does not decide whether a task gets a skeleton. The decision is about whether the hidden tests can grade every valid solution:

| Interface | When | Skeleton |
|---|---|---|
| **Stable** | The change is observable through public APIs or entry points that already exist on the base commit. | No |
| **Unstable** | The PR adds new public APIs, new non-test source files the tests import, or changes entry-point-like files (CLI, routes, endpoints) without modifying an existing public API. | Yes |

On the 20-PR batch this split 9 tasks into "skeleton" and 11 into "no skeleton".

## What a skeleton contains

For every new source file the PR adds, take the merge-commit version and:

- **keep** imports, module-level constants, class definitions and exact function and method signatures;
- **replace** every function and method body with a one-line docstring that says *what* the symbol is for, followed by a bare `return`;
- **never add** anything the PR did not add. The skeleton is a strict subset of the reference solution.

The one-line docstring comes from the first sentence of the original docstring if there is one, otherwise a short line generated from the signature alone, otherwise a generic placeholder. All three pass through the same leak scrubber as the problem statement.

Example (synthetic):

```python
class StorageBackend:
    """In-memory storage backend for cached records."""

    def __init__(self, capacity: int = 128):
        """Create an empty backend with the given capacity."""
        return

    def get(self, key: str, default=None):
        """Return the stored value for a key."""
        return
```

The transform is an AST pass over each file. If a file does not parse, the pipeline keeps the original rather than writing a broken stub. A minimal version of the idea (illustrative, not the pipeline's code):

```python
import ast

class BlankBodies(ast.NodeTransformer):
    def _blank(self, node):
        doc = ast.get_docstring(node) or "Implement the documented behaviour for this interface."
        first = doc.strip().split("\n")[0].split(". ")[0].rstrip(".") + "."
        node.body = [ast.Expr(ast.Constant(first)), ast.Return(value=None)]
        return node

    def visit_FunctionDef(self, node):
        return self._blank(node)

    visit_AsyncFunctionDef = visit_FunctionDef

def blank_bodies(source: str) -> str:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source
    return ast.unparse(BlankBodies().visit(tree))
```

## Where the skeleton lives: baked in, not overlaid

Two options were considered:

1. Ship a separate `skeleton/` folder and overlay it onto a clean base checkout at run time.
2. Write the stubs straight into the vendored base repository that ships with the task.

We chose **baking in**. The usual objection is that the reference patch (base to merge) then no longer applies, because the stub files already exist. The fix is to compute the reference patch from the baked state (base + skeleton) to the merge state. After that:

- the shipped repository is exactly what the agent starts from, so the stored tree and the run-time tree cannot drift;
- the Dockerfile only unpacks, commits and installs; there is no conditional injection step;
- tasks are self-contained and build without access to the private source repository;
- for non-skeleton tasks the baked state equals the base, so nothing changes.

A browsable copy of each baked repository was kept for reviewers to confirm by eye that the stubs leak nothing.

## Proof that it does not leak

The no-op gate is the check. With only the stubs in place, the hidden tests must fail (reward 0). If the stubs carried any real logic, some tasks would pass the no-op run. All 20 tasks scored 0 on no-op and 1 on oracle.

## The guide file debate

Each skeleton task also shipped a `SKELETON_GUIDE.md` listing every file and symbol to implement. The reasoning: in a large repository, stub-like bodies are everywhere (abstract methods, protocol classes, no-op hooks), so an agent cannot easily tell our blanked stubs from code that was always empty. Localisation is also the hardest part of issue resolution.

A reviewer challenged this, and on the evidence they were partly right:

- The guide was generated from the patch, so it listed every symbol whose implementation the patch touched. In one task the PR had refilled a whole existing class, so the guide asked for the entire class while the instruction asked for two methods.
- Its header said the symbols were "new in this task", which was false for existing classes.
- The instruction told the agent to locate the stubs itself; the guide then handed over the full list. The two files encoded opposite intentions.

Where we landed: the guide is a good **audit** artefact for human reviewers and pipeline debugging. As an agent-facing file it can over-specify the answer and should either be removed or reworded to "symbols stubbed in this skeleton". The reviewer's suggested replacement for the agent: a one-line rule in the instruction that new stubs are blanked to a bare `return` and must be found and implemented in place.

The published pass@5 numbers were measured with the guide present.

## Should the skeleton go in the problem statement instead?

I asked whether it would be simpler to put the signatures in `instruction.md`. The answer was no. Spelling out the module layout, class names, constants and signatures in the prompt turns a code-reasoning task into fill-in-the-blanks and inflates scores. The line worth holding is between "underspecified but solvable" (fine, realistic) and "only solvable by guessing an arbitrary name" (unfair). Stub files at the real paths fix the second case without writing the design into the prompt.
