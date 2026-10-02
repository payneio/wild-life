import { Navigate, useParams } from "react-router-dom"

/**
 * `/programs/:id` and `/projects/:id` → `/efforts/:id`, keeping the id.
 *
 * Efforts kept the ids of the programs and projects they replaced, so a link
 * written before the merge — in prose, a notification, a bookmark — still names
 * a row that exists; only its route moved.
 */
export function ToEffort() {
  const { id } = useParams()
  return <Navigate to={`/efforts/${id}`} replace />
}
