// A timed-out camera/model request can still finish later; dispose of that late resource.
export function bounded(task, milliseconds, disposeLate) {
  let timer
  let expired = false
  const pending = task()
  pending.then(value => { if (expired) disposeLate?.(value) }).catch(() => {})
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => { expired = true; reject(new Error('Timed out')) }, milliseconds)
  })
  return Promise.race([pending, timeout]).finally(() => clearTimeout(timer))
}
