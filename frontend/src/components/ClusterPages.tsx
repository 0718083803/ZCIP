import { useEffect, useMemo, useState } from 'react'
import { AlertCircle, ArrowLeft, ArrowRight, MapPin, Search, Users } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import {
  clusterApi,
  unwrapPaginated,
  type Cluster,
  type ClusterProblem,
  type Paginated,
} from '../clusterApi'

function clusterStatus(cluster: Cluster) {
  if (cluster.verification_status === 'VERIFIED') {
    return { label: 'Verified', className: 'status-verified' }
  }
  if (cluster.status === 'VERIFIED') {
    return { label: 'Human Reviewed', className: 'status-reviewed' }
  }
  if (cluster.status === 'PENDING_REVIEW') {
    return { label: 'AI Suggested', className: 'status-suggested' }
  }
  return { label: cluster.status.replaceAll('_', ' '), className: 'status-neutral' }
}

function ClusterCard({ cluster }: { cluster: Cluster }) {
  const status = clusterStatus(cluster)
  return (
    <Link className="cluster-card" to={`/clusters/${cluster.id}`}>
      <div className="cluster-card-top">
        <span className="sector-tag">{cluster.category}</span>
        <span className={`cluster-status ${status.className}`}>{status.label}</span>
      </div>
      <h2>{cluster.title}</h2>
      <p>{cluster.description || cluster.core_problem}</p>
      <div className="cluster-coverage">
        <span><MapPin size={15} />{cluster.provinces.length ? cluster.provinces.join(', ') : 'Geography pending'}</span>
        <span><Users size={15} />{cluster.member_count} associated submission{cluster.member_count === 1 ? '' : 's'}</span>
      </div>
      {cluster.status === 'PENDING_REVIEW' && (
        <span className="cluster-caution">Preliminary grouping — human review required</span>
      )}
    </Link>
  )
}

export function ClusterDiscovery() {
  const pageSize = 12
  const [clusters, setClusters] = useState<Cluster[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [province, setProvince] = useState('')
  const [district, setDistrict] = useState('')
  const [category, setCategory] = useState('')
  const [verification, setVerification] = useState('')

  useEffect(() => {
    setLoading(true)
    setError('')
    const params = new URLSearchParams({ limit: String(pageSize), offset: String(offset) })
    if (category) params.set('category', category)
    clusterApi<Cluster[] | Paginated<Cluster>>(`/api/clusters?${params}`)
      .then((value) => {
        const page = unwrapPaginated(value)
        setClusters(page.items)
        setTotal(page.total)
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Could not load clusters.'))
      .finally(() => setLoading(false))
  }, [offset, category])

  const provinces = useMemo(
    () => [...new Set(clusters.flatMap((cluster) => cluster.provinces))].sort(),
    [clusters],
  )
  const districts = useMemo(
    () => [...new Set(clusters.flatMap((cluster) => cluster.districts))].sort(),
    [clusters],
  )
  const categories = useMemo(
    () => [...new Set(clusters.map((cluster) => cluster.category).filter(Boolean))].sort(),
    [clusters],
  )

  const visible = useMemo(() => clusters.filter((cluster) => {
    const haystack = `${cluster.title} ${cluster.description} ${cluster.core_problem} ${cluster.category}`.toLowerCase()
    const matchesSearch = !search || haystack.includes(search.toLowerCase())
    const matchesProvince = !province || cluster.provinces.includes(province)
    const matchesDistrict = !district || cluster.districts.includes(district)
    const matchesVerification =
      !verification ||
      (verification === 'VERIFIED' && cluster.verification_status === 'VERIFIED') ||
      (verification === 'PENDING_REVIEW' && cluster.status === 'PENDING_REVIEW') ||
      (verification === 'HUMAN_REVIEWED' && cluster.status === 'VERIFIED')
    return matchesSearch && matchesProvince && matchesDistrict && matchesVerification
  }), [clusters, search, province, district, verification])

  const reset = () => {
    setSearch('')
    setProvince('')
    setDistrict('')
    setCategory('')
    setVerification('')
    setOffset(0)
  }

  return (
    <section className="page cluster-page">
      <div className="page-heading">
        <span>National community intelligence</span>
        <h1>Recurring problem clusters</h1>
        <p>
          Explore related community reports. Similarity indicates a possible relationship,
          not proof of identical causes or a verified community finding.
        </p>
      </div>

      <div className="cluster-disclaimer">
        <AlertCircle size={18} />
        <span>Cluster intelligence is preliminary until human-reviewed and verified.</span>
      </div>

      <div className="cluster-filters">
        <label>
          <Search size={16} />
          <input
            aria-label="Search clusters"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search clusters"
          />
        </label>
        <select aria-label="Province" value={province} onChange={(event) => setProvince(event.target.value)}>
          <option value="">All provinces</option>
          {provinces.map((item) => <option key={item}>{item}</option>)}
        </select>
        <select aria-label="District" value={district} onChange={(event) => setDistrict(event.target.value)}>
          <option value="">All districts</option>
          {districts.map((item) => <option key={item}>{item}</option>)}
        </select>
        <select aria-label="Sector" value={category} onChange={(event) => { setCategory(event.target.value); setOffset(0) }}>
          <option value="">All sectors</option>
          {categories.map((item) => <option key={item}>{item}</option>)}
        </select>
        <select aria-label="Review status" value={verification} onChange={(event) => setVerification(event.target.value)}>
          <option value="">All statuses</option>
          <option value="PENDING_REVIEW">AI Suggested</option>
          <option value="HUMAN_REVIEWED">Human Reviewed</option>
          <option value="VERIFIED">Verified</option>
        </select>
        <button type="button" className="button secondary" onClick={reset}>Reset filters</button>
      </div>

      {loading && <div className="empty-state"><p>Loading cluster intelligence…</p></div>}
      {!loading && error && <div className="error"><AlertCircle size={18} />{error}</div>}
      {!loading && !error && !visible.length && (
        <div className="empty-state cluster-empty">
          <AlertCircle size={30} />
          <h2>No clusters are available yet</h2>
          <p>
            Cluster intelligence will become available as genuine community submissions
            are collected and related reports are reviewed by administrators.
          </p>
          <Link className="button" to="/challenges">Explore community challenges</Link>
        </div>
      )}
      {!loading && !error && visible.length > 0 && (
        <>
          <div className="cluster-results-summary">
            {total} cluster{total === 1 ? '' : 's'} found
          </div>
          <div className="cluster-grid">
            {visible.map((cluster) => <ClusterCard key={cluster.id} cluster={cluster} />)}
          </div>
          <div className="pagination" aria-label="Cluster pagination">
            <button
              type="button"
              className="button secondary"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - pageSize))}
            >
              <ArrowLeft size={16} />Previous
            </button>
            <span>Page {Math.floor(offset / pageSize) + 1}</span>
            <button
              type="button"
              className="button secondary"
              disabled={offset + pageSize >= total}
              onClick={() => setOffset(offset + pageSize)}
            >
              Next<ArrowRight size={16} />
            </button>
          </div>
        </>
      )}
    </section>
  )
}

export function ClusterDetail() {
  const { id } = useParams()
  const [cluster, setCluster] = useState<Cluster | null>(null)
  const [problems, setProblems] = useState<Record<string, ClusterProblem>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!id) return
    setLoading(true)
    setError('')
    clusterApi<Cluster>(`/api/clusters/${id}`)
      .then(async (result) => {
        setCluster(result)
        const records = await Promise.all(
          result.memberships.map((membership) =>
            clusterApi<ClusterProblem>(`/api/problems/${membership.problem_id}`)
              .then((problem) => [membership.problem_id, problem] as const)
              .catch(() => null),
          ),
        )
        setProblems(Object.fromEntries(records.filter((record): record is readonly [string, ClusterProblem] => record !== null)))
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : 'Could not load this cluster.'))
      .finally(() => setLoading(false))
  }, [id])

  if (loading) return <div className="page empty-state"><p>Loading cluster…</p></div>
  if (error) return <div className="page"><div className="error"><AlertCircle size={18} />{error}</div><Link className="back-link" to="/clusters">← Back to clusters</Link></div>
  if (!cluster) return <div className="page empty-state"><h2>Cluster not found</h2><Link className="button" to="/clusters">Browse clusters</Link></div>

  const status = clusterStatus(cluster)
  return (
    <section className="page cluster-detail">
      <Link className="back-link" to="/clusters">← All clusters</Link>
      <div className="cluster-detail-header">
        <div>
          <div className="cluster-card-top">
            <span className="sector-tag">{cluster.category}</span>
            <span className={`cluster-status ${status.className}`}>{status.label}</span>
          </div>
          <h1>{cluster.title}</h1>
          <p>{cluster.description || cluster.core_problem}</p>
        </div>
        <div className="cluster-member-total"><strong>{cluster.member_count}</strong><span>associated submissions</span></div>
      </div>

      <div className="cluster-disclaimer">
        <AlertCircle size={18} />
        <span>
          Preliminary similarity indicators are not proof of identical causes.
          {cluster.verification_status !== 'VERIFIED' ? ' This cluster is awaiting verification.' : ''}
        </span>
      </div>

      <div className="cluster-detail-layout">
        <div>
          <section className="detail-section">
            <span>Associated submissions</span>
            <h2>Community reports</h2>
            {cluster.memberships.length ? cluster.memberships.map((membership) => {
              const problem = problems[membership.problem_id]
              return (
                <article className="submission-card" key={membership.id}>
                  {problem ? (
                    <>
                      <div className="submission-heading">
                        <div>
                          {problem.is_demo && <span className="demo-tag">Synthetic demo</span>}
                          <h3>{problem.title}</h3>
                        </div>
                        <span className="submission-date">
                          {new Date(problem.created_at).toLocaleDateString()}
                        </span>
                      </div>
                      <p>{problem.description}</p>
                      <div className="submission-meta">
                        <span><MapPin size={14} />{problem.district_name || problem.district}, {problem.province_name || problem.province}</span>
                        <Link className="text-link" to={`/challenges/${problem.id}`}>View submission <ArrowRight size={14} /></Link>
                      </div>
                    </>
                  ) : (
                    <p>Submission details are unavailable.</p>
                  )}
                  <div className="similarity-evidence">
                    <strong>Similarity indicator: {(membership.similarity_score * 100).toFixed(0)}%</strong>
                    <span>{membership.match_reason || 'Baseline similarity details were not provided.'}</span>
                    <small>Preliminary indicator only — human review is required.</small>
                  </div>
                </article>
              )
            }) : <p>No submissions are currently associated with this cluster.</p>}
          </section>
        </div>
        <aside className="aside-panel">
          <h3>Geographic coverage</h3>
          {cluster.provinces.length ? <ul>{cluster.provinces.map((province) => <li key={province}>{province}</li>)}</ul> : <p>Geography pending.</p>}
          <h3>Districts</h3>
          {cluster.districts.length ? <ul>{cluster.districts.map((district) => <li key={district}>{district}</li>)}</ul> : <p>District information unavailable.</p>}
          <h3>Review status</h3>
          <p><b>{status.label}</b></p>
          <p>Cluster status: {cluster.status.replaceAll('_', ' ')}</p>
        </aside>
      </div>
    </section>
  )
}
