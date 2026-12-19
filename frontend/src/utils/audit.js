// Longer lists are summarized: the full list is in the message (on hover)
const MAX_LIST_ITEMS = 3

function formatValue(value) {
  if (!Array.isArray(value)) {
    return value
  }
  const shown = value.slice(0, MAX_LIST_ITEMS).join(', ')
  const hidden = value.length - MAX_LIST_ITEMS
  return hidden > 0 ? `${shown} +${hidden}` : shown
}

/**
 * One-line summary of what an audit entry is about: the object name, then
 * the event details (e.g. the names of the modified parameters).
 */
export function getAuditDetails(log) {
  // "changes" (before/after values) has its own display, see getAuditChanges
  const details = Object.entries(log.extra || {})
    .filter(([key]) => key !== 'changes')
    .map(([, value]) => formatValue(value))
  return [log.object_repr, ...details].filter(Boolean).join(' · ')
}

// Changes shown per entry; the full list is in the CSV export and the API
const MAX_CHANGES = 5

function formatChange(value) {
  if (value === null || value === undefined || value === '') {
    return '∅'
  }
  return Array.isArray(value) ? value.join(', ') : String(value)
}

/**
 * Before and after values of a modification, as
 * { shown: [{ field, old, new, masked }], hidden: number }.
 * Sensitive fields come with masked = true and no values.
 */
export function getAuditChanges(log) {
  const changes = Object.entries((log.extra || {}).changes || {})
  const shown = changes.slice(0, MAX_CHANGES).map(([field, change]) => ({
    field,
    masked: Boolean(change.masked),
    old: formatChange(change.old),
    new: formatChange(change.new),
  }))
  return { shown, hidden: Math.max(changes.length - MAX_CHANGES, 0) }
}
