/**
 * A blank line between list items ends the list.
 *
 * CommonMark reads `- a / - b / (blank) / - c` as one *loose* list of three,
 * so two lists you separated with a blank line render as one. In a field you
 * type into, the blank line is the separation you meant (2026-12-01: a task's
 * plan showed its two lists as one). Blank lines *inside* an item — a
 * continuation paragraph — are not between items, so they are left alone.
 */

type Node = {
  type: string
  children?: Node[]
  position?: { start: { line: number }; end: { line: number } }
  spread?: boolean | null
  ordered?: boolean | null
  start?: number | null
}

function split(list: Node): Node[] {
  const items = list.children ?? []
  const runs: Node[][] = [[]]
  items.forEach((item, i) => {
    const prev = items[i - 1]
    const gap = prev?.position && item.position && item.position.start.line - prev.position.end.line > 1
    if (gap) runs.push([])
    runs[runs.length - 1].push(item)
  })
  if (runs.length === 1) return [list]
  let offset = 0
  return runs.map((run) => {
    const start = list.ordered ? (list.start ?? 1) + offset : list.start
    offset += run.length
    return { ...list, children: run, start, spread: run.some((item) => item.spread) }
  })
}

function walk(node: Node) {
  if (!node.children) return
  node.children = node.children.flatMap((child) => {
    walk(child)
    return child.type === "list" ? split(child) : [child]
  })
}

export function remarkSplitLists() {
  return walk
}
