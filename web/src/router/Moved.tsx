import { Navigate, useParams } from "react-router-dom"

/**
 * An old detail route → its new one, keeping the id.
 *
 * Used where an object was renamed but kept its ids — programs and projects
 * became efforts; metric groups became panels — so a link written before the
 * change, in prose, a notification or a bookmark, still names a row that
 * exists; only its route moved.
 */
export function Moved({ base }: { base: string }) {
  const { id } = useParams()
  return <Navigate to={`/${base}/${id}`} replace />
}
