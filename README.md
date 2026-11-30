# Hamiltonian Cycle Detector

Design a graph in a GUI, then press **Find Cycle** to see whether it has a
Hamiltonian cycle: a closed route that visits every node exactly once. If one
exists it is highlighted on the canvas and listed in the status bar; if not,
the status bar explains why (for example, "Node 'n3' has no outgoing edge").

## Requirements

- Python 3.10+
- PySide6

## Installation

1. **Clone the repo** (or download the source):
   ```bash
   git clone <repo-url>
   cd HamiltonianDetector
   ```

2. **Create and activate a virtual environment** (recommended):
   ```bash
   python -m venv venv

   # Windows
   venv\Scripts\activate

   # macOS / Linux
   source venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the app**:
   ```bash
   python main.py
   ```

5. **Run the tests** (optional, no GUI needed):
   ```bash
   python -m unittest
   ```

## Usage

### Modes

Select a mode from the toolbar (or press its key) before interacting with the canvas.

| Mode | Key | Action |
|------|-----|--------|
| **Node** | `N` | Left-click on empty canvas to place a node |
| **Edge** | `E` | Left-click and drag from one node to another to create an edge (`Esc` cancels) |
| **Move** | `M` | Left-click and drag a node to reposition it; edges follow automatically |

Duplicate edges and self-loops are not allowed. In directed graphs you can add
both A → B and B → A; they are drawn side by side.

### Finding a Hamiltonian cycle

Press **Find Cycle** (`Ctrl+R`). The search respects edge direction, including
graphs that mix directed and undirected edges.

The solver (`hamiltonian.py`) first runs quick checks that rule out most
graphs with an explanation (a node with no way in or out, a node with only
one neighbour, a graph that is not strongly connected, a bipartite graph with
unequal sides). It then runs an exact depth-first search with pruning and
memoisation (worst case `O(2^n · n²)`, like Held–Karp). Hand-drawn graphs are
answered instantly; for very large or dense graphs the search stops after a
fixed budget and reports the result as *inconclusive* rather than freezing the
window.

Any change to the graph clears the highlighted cycle. **Clear** removes everything.

### Editing

Right-click any **node** or **edge** to open a context menu with options to:
- Edit its name and colors
- Delete it (deleting a node also removes all connected edges)
- For edges: reassign the source or target node via dropdown

### Edge Direction

Use the **Edges** dropdown in the toolbar to set the global direction mode (Undirected / Directed).

Individual edges can override the global setting via their right-click context menu → Edit edge → Direction override.

If edges have conflicting overrides (a mix of directed and undirected), the global dropdown is greyed out and **Make All Directed** / **Make All Undirected** buttons appear to resolve the conflict.

### Dark Mode

Toggle **Dark Mode** in the toolbar. Nodes and edges that still use the default
colors switch to the new theme's defaults; any colors you customized are kept.

## Project layout

| File | Contents |
|------|----------|
| `main.py` | Main window, toolbar, themes, entry point |
| `canvas.py` | `GraphCanvas` widget plus the node/edge edit dialogs |
| `classes.py` | `Node` and `Edge` data models |
| `hamiltonian.py` | Qt-free Hamiltonian cycle solver |
| `tests/` | Solver tests, including a brute-force cross-check on random graphs |
