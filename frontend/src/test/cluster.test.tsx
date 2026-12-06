import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ClusterDiscovery, ClusterDetail } from '../components/ClusterPages'
import { ClusterAdministration } from '../components/ClusterAdministration'
import App from '../App'

const cluster = {
  id: 'cluster-1',
  title: 'Agricultural advisory gap',
  core_problem: 'Farmers need crop guidance',
  description: 'Reports describe unreliable agricultural extension guidance.',
  category: 'Agriculture',
  status: 'PENDING_REVIEW',
  verification_status: 'UNVERIFIED',
  created_at: '2026-01-01T00:00:00',
  updated_at: '2026-01-02T00:00:00',
  member_count: 1,
  provinces: ['Mashonaland Central'],
  districts: ['Bindura'],
  common_themes: ['Agriculture'],
  memberships: [{
    id: 'membership-1',
    problem_id: 'problem-1',
    similarity_score: 0.62,
    match_reason: 'Similar challenge titles',
    review_status: 'PENDING_REVIEW',
    created_at: '2026-01-01T00:00:00',
  }],
}

function mockJson(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  }))
}

afterEach(() => {
  vi.restoreAllMocks()
  window.history.pushState({}, '', '/')
})

describe('Zimbabwe problem report form', () => {
  it('preselects Zimbabwe and clears dependent location selections', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/locations/provinces')) {
        return mockJson([
          { id: 'province-1', name: 'Mashonaland Central', code: 'ZWMC' },
          { id: 'province-2', name: 'Harare', code: 'ZWHA' },
        ])
      }
      if (url.includes('/api/locations/districts')) {
        return mockJson([
          { id: 'district-1', name: 'Bindura', code: 'ZWMC01', province_id: 'province-1' },
        ])
      }
      if (url.includes('/api/locations/wards')) {
        return mockJson([
          { id: 'ward-1', name: 'Bindura Ward', code: 'ZWMC0101', district_id: 'district-1' },
        ])
      }
      return mockJson({}, 404)
    }))

    window.history.pushState({}, '', '/report')
    render(<App />)

    const country = await screen.findByLabelText('Country')
    expect(country).toHaveValue('Zimbabwe')

    const provinceSelect = screen.getByTestId('province-select')
    const districtSelect = screen.getByTestId('district-select')
    const wardSelect = screen.getByTestId('ward-select')
    expect(districtSelect).toBeDisabled()
    expect(wardSelect).toBeDisabled()

    await userEvent.selectOptions(provinceSelect, 'province-1')
    await screen.findByText('Bindura')
    expect(districtSelect).not.toBeDisabled()

    await userEvent.selectOptions(districtSelect, 'district-1')
    await screen.findByText('Bindura Ward')
    expect(wardSelect).not.toBeDisabled()

    await userEvent.selectOptions(wardSelect, 'ward-1')
    expect(wardSelect).toHaveValue('ward-1')

    await userEvent.selectOptions(provinceSelect, 'province-2')
    await waitFor(() => {
      expect(districtSelect).toHaveValue('')
      expect(wardSelect).toHaveValue('')
    })
  })
})

describe('AI Challenge Brief', () => {
  const problem = {
    id: 'problem-brief',
    title: 'Intermittent borehole',
    description: 'The community borehole stops operating during dry periods.',
    province: 'Masvingo',
    district: 'Masvingo',
    sector: 'Water',
    is_demo: false,
    status: 'AWAITING_VERIFICATION',
    verification_status: 'UNVERIFIED',
    analysis_status: 'COMPLETED',
    created_at: '2026-01-01T00:00:00',
    existing_attempts: '',
    additional_context: '',
    opportunities: [],
  }

  it('renders the available structured brief', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      if (url.endsWith('/api/problems/problem-brief')) return mockJson(problem)
      if (url.endsWith('/challenge-brief')) return mockJson({
        status: 'AVAILABLE',
        problem_summary: 'The borehole does not operate reliably during dry periods.',
        possible_contributing_factors: ['Pump maintenance may be inconsistent'],
        innovation_directions: ['Community maintenance planning'],
        investigation_questions: ['How often is the borehole unavailable?'],
        limitations: ['The submission does not establish the cause'],
      })
      return mockJson({}, 404)
    }))

    window.history.pushState({}, '', '/challenges/problem-brief')
    render(<App />)

    expect(await screen.findByText('AI Challenge Brief')).toBeInTheDocument()
    expect(screen.getByText('AI-generated · Preliminary analysis')).toBeInTheDocument()
    expect(screen.getByText('Understanding the challenge')).toBeInTheDocument()
    expect(screen.getByText(/does not operate reliably/i)).toBeInTheDocument()
    expect(screen.getByText('Possible contributing factors')).toBeInTheDocument()
    expect(screen.getByText('Innovation directions')).toBeInTheDocument()
    expect(screen.getByText('Questions worth investigating')).toBeInTheDocument()
  })

  it('renders loading and provider-unavailable states', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      if (url.endsWith('/api/problems/problem-brief')) return mockJson({ ...problem, analysis_status: 'PENDING_ANALYSIS', analysis_error: 'provider unavailable' })
      if (url.endsWith('/challenge-brief')) return mockJson({
        status: 'PROVIDER_UNAVAILABLE',
        problem_summary: '',
        possible_contributing_factors: [],
        innovation_directions: [],
        investigation_questions: [],
        limitations: [],
      })
      return mockJson({}, 404)
    }))

    window.history.pushState({}, '', '/challenges/problem-brief')
    render(<App />)

    expect(await screen.findByText(/AI analysis is temporarily unavailable/i)).toBeInTheDocument()
  })

  it('renders the not-analysed state', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      if (url.endsWith('/api/problems/problem-brief')) return mockJson({ ...problem, analysis_status: 'PENDING_ANALYSIS' })
      if (url.endsWith('/challenge-brief')) return mockJson({
        status: 'NOT_ANALYSED',
        problem_summary: '',
        possible_contributing_factors: [],
        innovation_directions: [],
        investigation_questions: [],
        limitations: [],
      })
      return mockJson({}, 404)
    }))

    window.history.pushState({}, '', '/challenges/problem-brief')
    render(<App />)

    expect(await screen.findByText('This challenge has not yet been analysed by AI.')).toBeInTheDocument()
  })
})

describe('cluster discovery', () => {
  it('renders clusters and AI-suggested labels', async () => {
    vi.stubGlobal('fetch', vi.fn(() => mockJson({
      items: [cluster],
      total: 1,
      limit: 12,
      offset: 0,
    })))

    render(
      <MemoryRouter>
        <ClusterDiscovery />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Agricultural advisory gap')).toBeInTheDocument()
    expect(screen.getAllByText('AI Suggested').length).toBeGreaterThan(0)
    expect(screen.getByText(/preliminary grouping/i)).toBeInTheDocument()
  })

  it('filters clusters by search text', async () => {
    vi.stubGlobal('fetch', vi.fn(() => mockJson({
      items: [cluster, { ...cluster, id: 'cluster-2', title: 'Water supply interruptions', category: 'Water' }],
      total: 2,
      limit: 12,
      offset: 0,
    })))

    render(
      <MemoryRouter>
        <ClusterDiscovery />
      </MemoryRouter>,
    )

    await screen.findAllByText('Agricultural advisory gap')
    await userEvent.type(screen.getByLabelText('Search clusters'), 'water')
    expect(screen.queryByText('Agricultural advisory gap')).not.toBeInTheDocument()
    expect(screen.getByText('Water supply interruptions')).toBeInTheDocument()
  })

  it('renders an empty state when no cluster intelligence exists', async () => {
    vi.stubGlobal('fetch', vi.fn(() => mockJson({
      items: [],
      total: 0,
      limit: 12,
      offset: 0,
    })))

    render(
      <MemoryRouter>
        <ClusterDiscovery />
      </MemoryRouter>,
    )

    expect(await screen.findByText('No clusters are available yet')).toBeInTheDocument()
  })

  it('supports pagination with stable backend offsets', async () => {
    const requestedUrls: string[] = []
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      requestedUrls.push(url)
      const offset = url.includes('offset=12') ? 12 : 0
      return mockJson({
        items: offset === 0 ? [cluster] : [],
        total: 13,
        limit: 12,
        offset,
      })
    }))

    render(
      <MemoryRouter>
        <ClusterDiscovery />
      </MemoryRouter>,
    )

    await screen.findByText('Agricultural advisory gap')
    await userEvent.click(screen.getByRole('button', { name: /next/i }))
    await waitFor(() => expect(requestedUrls.some((url) => url.includes('offset=12'))).toBe(true))
  })
})

describe('cluster detail', () => {
  it('renders similarity as preliminary and provides a problem link', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      if (url.endsWith('/api/clusters/cluster-1')) return mockJson(cluster)
      if (url.endsWith('/api/problems/problem-1')) return mockJson({
        id: 'problem-1',
        title: 'Farmers cannot access advice',
        description: 'The local farming community needs timely crop guidance.',
        province: 'Mashonaland Central',
        district: 'Bindura',
        sector: 'Agriculture',
        is_demo: true,
        status: 'PENDING_ANALYSIS',
        verification_status: 'UNVERIFIED',
        created_at: '2026-01-01T00:00:00',
      })
      return mockJson({}, 404)
    }))

    render(
      <MemoryRouter initialEntries={['/clusters/cluster-1']}>
        <Routes>
          <Route path="/clusters/:id" element={<ClusterDetail />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Farmers cannot access advice')).toBeInTheDocument()
    expect(screen.getByText('Synthetic demo')).toBeInTheDocument()
    expect(screen.getByText(/62%/)).toBeInTheDocument()
    expect(screen.getByText(/preliminary indicator only/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /view submission/i })).toHaveAttribute(
      'href',
      '/challenges/problem-1',
    )
  })
})

describe('cluster administration', () => {
  it('approves a cluster suggestion and refreshes it', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string, options?: RequestInit) => {
      if (url.endsWith('/api/clusters?limit=100&offset=0')) return mockJson({
        items: [cluster],
        total: 1,
        limit: 100,
        offset: 0,
      })
      if (url.endsWith('/api/problems?limit=100&offset=0')) return mockJson({
        items: [],
        total: 0,
        limit: 100,
        offset: 0,
      })
      if (options?.method === 'PATCH') {
        return mockJson({ ...cluster, status: 'VERIFIED', verification_status: 'VERIFIED' })
      }
      return mockJson({}, 404)
    }))

    render(
      <MemoryRouter>
        <ClusterAdministration />
      </MemoryRouter>,
    )

    await screen.findByText('Agricultural advisory gap')
    await userEvent.click(screen.getByRole('button', { name: 'Approve and verify' }))
    await waitFor(() => expect(screen.getByText(/approved and verified/i)).toBeInTheDocument())
  })

  it('shows authentication/API failures clearly', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      if (url.includes('/api/clusters')) return mockJson({
        items: [cluster],
        total: 1,
        limit: 100,
        offset: 0,
      }, 403)
      return mockJson({ items: [], total: 0, limit: 100, offset: 0 })
    }))

    render(
      <MemoryRouter>
        <ClusterAdministration />
      </MemoryRouter>,
    )

    expect(await screen.findByText(/administrative key was rejected/i)).toBeInTheDocument()
  })

  it('supports reject, membership add/remove, and merge actions', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const target = {
      ...cluster,
      id: 'cluster-2',
      title: 'Crop advisory cluster',
      status: 'VERIFIED',
      verification_status: 'VERIFIED',
      memberships: [],
      member_count: 0,
    }
    vi.stubGlobal('fetch', vi.fn((url: string, options?: RequestInit) => {
      if (url.endsWith('/api/clusters?limit=100&offset=0')) return mockJson({
        items: [cluster, target],
        total: 2,
        limit: 100,
        offset: 0,
      })
      if (url.endsWith('/api/problems?limit=100&offset=0')) return mockJson({
        items: [{
          id: 'problem-2',
          title: 'Maize planting guidance',
          description: 'Farmers need planting guidance.',
          province: 'Mashonaland Central',
          district: 'Bindura',
          sector: 'Agriculture',
          is_demo: false,
          status: 'PENDING_ANALYSIS',
          verification_status: 'UNVERIFIED',
          created_at: '2026-01-01T00:00:00',
        }],
        total: 1,
        limit: 100,
        offset: 0,
      })
      if (options?.method === 'PATCH') return mockJson({ ...cluster, status: 'REJECTED' })
      if (options?.method === 'POST' && url.includes('/membership')) return mockJson({
        id: 'membership-2',
        problem_id: 'problem-2',
        similarity_score: 0,
        match_reason: 'Administratively assigned',
        review_status: 'PENDING_REVIEW',
        created_at: '2026-01-01T00:00:00',
      })
      if (options?.method === 'POST' && url.includes('/separate/')) return mockJson(target)
      if (options?.method === 'POST' && url.includes('/merge')) return mockJson(target)
      return mockJson({}, 404)
    }))

    render(
      <MemoryRouter>
        <ClusterAdministration />
      </MemoryRouter>,
    )

    await screen.findAllByText('Agricultural advisory gap')
    await userEvent.click(screen.getByRole('button', { name: 'Reject suggestion' }))
    await waitFor(() => expect(screen.getByText('Cluster rejected.')).toBeInTheDocument())

    const addSelect = screen.getAllByLabelText('Add submission')[0]
    await userEvent.selectOptions(addSelect, 'problem-2')
    await userEvent.click(screen.getAllByRole('button', { name: /add submission/i })[0])
    await waitFor(() => expect(screen.getByText('Submission added to the cluster.')).toBeInTheDocument())

    await userEvent.click(screen.getAllByRole('button', { name: /remove/i })[0])
    await waitFor(() => expect(screen.getByText('Submission removed from the cluster.')).toBeInTheDocument())

    const mergeSelect = screen.getAllByLabelText('Merge target')[0]
    await userEvent.selectOptions(mergeSelect, 'cluster-2')
    await userEvent.click(screen.getAllByRole('button', { name: /merge cluster/i })[0])
    await waitFor(() => expect(screen.getByText('Clusters merged successfully.')).toBeInTheDocument())
  })
})
