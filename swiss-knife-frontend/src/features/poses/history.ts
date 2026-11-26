/** 有上限的姿势撤销栈，值均为独立快照，不把可变Vue代理放入历史。 */
const copy = <State>(value: State): State => JSON.parse(JSON.stringify(value))
export function createPoseHistory<State>(initial: State, limit = 60) {
  let current = copy(initial),
    past: State[] = [],
    future: State[] = []
  return {
    get canUndo() {
      return past.length > 0
    },
    get canRedo() {
      return future.length > 0
    },
    commit(next: State) {
      if (JSON.stringify(current) === JSON.stringify(next)) return
      past.push(current)
      if (past.length > limit) past.shift()
      current = copy(next)
      future = []
    },
    undo() {
      const previous = past.pop()
      if (!previous) return null
      future.push(current)
      current = previous
      return copy(current)
    },
    redo() {
      const next = future.pop()
      if (!next) return null
      past.push(current)
      current = next
      return copy(current)
    },
  }
}
