import { useEffect, useMemo, useState } from 'react'
import { AlertCircle, CheckCircle2, Merge, Plus, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import {
  clusterApi,
  unwrapPaginated,
  type Cluster,
  type ClusterProblem,
  type Paginated,
} from '../clusterApi'

export function ClusterAdministration() {
  const [adminKey, setAdminKey] = useState('')
  const [clusters, setClusters] = useState<Cluster[]>([])
  const [problems, setProblems] = useState<ClusterProblem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [selectedProblem, setSelectedProblem] = useState<Record<string, string>>({})
  const [targetCluster, setTargetCluster] = useState<Record<string, string>>({})

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const [clusterValue, problemValue] = await Promise.all([
        clusterApi<Cluster[] | Paginated<Cluster>>('/api/clusters?limit=100&offset=0'),
        clusterApi<ClusterProblem[] | Paginated<ClusterProblem>>('/api/problems?limit=100&offset=0'),
      ])
      setClusters(unwrapPaginated(clusterValue).items)
      setProblems(unwrapPaginated(problemValue).items)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not load administrative data.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const pending = useMemo(
    () => clusters.filter((cluster) => cluster.status === 'PENDING_REVIEW'),
    [clusters],
  )

  const mutate = async (
    path: string,
    options: RequestInit,
    success: string,
  ) => {
    setError('')
    setNotice('')
    try {
      await clusterApi<unknown>(path, options, adminKey)
      setNotice(success)
      await load()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The operation failed.')
    }
  }

  const reviewCluster = async (cluster: Cluster, status: 'VERIFIED' | 'REJECTED') => {
    const approved = status === 'VERIFIED'
    if (!approved && !window.confirm('Reject this cluster suggestion? This is a review decision and can be changed later.')) return
    await mutate(
      `/api/clusters/${cluster.id}/review`,
      { method: 'PATCH', body: JSON.stringify({
        status,
        verification_status: approved ? 'VERIFIED' : 'UNVERIFIED',
        explanation: approved ? 'Cluster verified through the administrative interface' : 'Cluster suggestion rejected through the administrative interface',
      }) },
      approved ? 'Cluster approved and verified.' : 'Cluster rejected.',
    )
  }

  const addMembership = async (cluster: Cluster) => {
    const problemId = selectedProblem[cluster.id]
    if (!problemId) {
      setError('Select a submission before adding it to the cluster.')
      return
    }
    await mutate(
      `/api/clusters/${cluster.id}/membership`,
      { method: 'POST', body: JSON.stringify({
        problem_id: problemId,
        similarity_score: 0,
        match_reason: 'Administratively assigned during cluster review',
      }) },
      'Submission added to the cluster.',
    )
  }

  const removeMembership = async (cluster: Cluster, membershipId: string) => {
    if (!window.confirm('Remove this submission from the cluster?')) return
    await mutate(
      `/api/clusters/${cluster.id}/separate/${membershipId}`,
      { method: 'POST', body: '{}' },
      'Submission removed from the cluster.',
    )
  }

  const mergeCluster = async (source: Cluster) => {
    const targetId = targetCluster[source.id]
    if (!targetId) {
      setError('Select a target cluster before merging.')
      return
    }
    if (!window.confirm('Merge these clusters? This archives the source cluster and moves its submissions.')) return
    await mutate(
      `/api/clusters/${source.id}/merge`,
      { method: 'POST', body: JSON.stringify({
        target_cluster_id: targetId,
        explanation: 'Clusters merged through the administrative interface',
      }) },
      'Clusters merged successfully.',
    )
  }

  return (
    <section className="page cluster-admin">
      <div className="page-heading">
        <span>Protected administration</span>
        <h1>Cluster review</h1>
        <p>Review preliminary groupings and manage verified community intelligence.</p>
      </div>

      <div className="admin-key">
        <label>
          Administrative key
          <input
            type="password"
            value={adminKey}
            onChange={(event) => setAdminKey(event.target.value)}
            placeholder="Enter the key only for this session"
            autoComplete="off"
          />
        </label>
        <small>The key remains in memory and is not stored in browser storage.</small>
      </div>

      {error && <div className="error"><AlertCircle size={18} />{error}</div>}
      {notice && <div className="notice"><CheckCircle2 size={18} />{notice}</div>}

      {loading && <div className="empty-state"><p>Loading cluster reviews…</p></div>}
      {!loading && !clusters.length && (
        <div className="empty-state">
          <h2>No cluster suggestions are available</h2>
          <p>Suggestions will appear after genuine reports can be grouped and submitted for review.</p>
        </div>
      )}

      {!loading && clusters.length > 0 && (
        <div className="admin-cluster-list">
          {clusters.map((cluster) => (
            <article className="admin-cluster-card" key={cluster.id}>
              <div className="admin-cluster-heading">
                <div>
                  <span className="sector-tag">{cluster.category}</span>
                  <h2>{cluster.title}</h2>
                  <p>{cluster.description || cluster.core_problem}</p>
                </div>
                <div className="admin-status">
                  <b>{cluster.verification_status}</b>
                  <span>{cluster.status.replaceAll('_', ' ')}</span>
                </div>
              </div>

              {pending.some((item) => item.id === cluster.id) && (
                <div className="admin-actions">
                  <button
                    type="button"
                    className="button"
                    onClick={() => void reviewCluster(cluster, 'VERIFIED')}
                  >
                    Approve and verify
                  </button>
                  <button
                    type="button"
                    className="button secondary danger"
                    onClick={() => void reviewCluster(cluster, 'REJECTED')}
                  >
                    Reject suggestion
                  </button>
                </div>
              )}

              <div className="admin-memberships">
                <h3>Associated submissions ({cluster.member_count})</h3>
                {cluster.memberships.length ? cluster.memberships.map((membership) => (
                  <div className="admin-membership-row" key={membership.id}>
                    <div>
                      <Link to={`/challenges/${membership.problem_id}`}>
                        Submission {membership.problem_id.slice(0, 8)}
                      </Link>
                      <small>{membership.match_reason || 'No similarity explanation'}</small>
                    </div>
                    <button
                      type="button"
                      className="icon-button danger"
                      title="Remove submission"
                      onClick={() => void removeMembership(cluster, membership.id)}
                    >
                      <Trash2 size={16} />Remove
                    </button>
                  </div>
                )) : <p>No submissions are associated with this cluster.</p>}
              </div>

              <div className="admin-cluster-tools">
                <label>
                  Add submission
                  <select
                    value={selectedProblem[cluster.id] || ''}
                    onChange={(event) => setSelectedProblem((current) => ({
                      ...current,
                      [cluster.id]: event.target.value,
                    }))}
                  >
                    <option value="">Select a community submission</option>
                    {problems.map((problem) => (
                      <option key={problem.id} value={problem.id}>
                        {problem.title}{problem.is_demo ? ' — Synthetic demo' : ''}
                      </option>
                    ))}
                  </select>
                </label>
                <button type="button" className="button secondary" onClick={() => void addMembership(cluster)}>
                  <Plus size={16} />Add submission
                </button>

                <label>
                  Merge target
                  <select
                    value={targetCluster[cluster.id] || ''}
                    onChange={(event) => setTargetCluster((current) => ({
                      ...current,
                      [cluster.id]: event.target.value,
                    }))}
                  >
                    <option value="">Select target cluster</option>
                    {clusters.filter((item) => item.id !== cluster.id).map((item) => (
                      <option key={item.id} value={item.id}>{item.title}</option>
                    ))}
                  </select>
                </label>
                <button type="button" className="button secondary" onClick={() => void mergeCluster(cluster)}>
                  <Merge size={16} />Merge cluster
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
